// Local byte-preserving proxy with explicit response holds / socket faults.
// API computation and persistence always run in the real isolated services.
const fs=require('node:fs'),path=require('node:path'),http=require('node:http');
async function start(dist,ev){
 const gates=new Map();let dropInternal=false,dropFront=false;
 const internal=http.createServer((req,res)=>{
  const row={at:Date.now(),path:req.url,request_id:req.headers['x-request-id'],allow:req.headers['x-ai-allow']};ev.internal.push(row);
  if(dropInternal){dropInternal=false;row.fault='actual_tcp_close';req.socket.destroy();return;}
  const up=http.request({host:'127.0.0.1',port:19402,path:req.url,method:req.method,headers:req.headers},r=>{
   row.status=r.statusCode;res.writeHead(r.statusCode,r.headers);r.pipe(res);
  });up.on('error',()=>{res.destroy();});req.pipe(up);
 });await new Promise(r=>internal.listen(19401,'127.0.0.1',r));
 const front=http.createServer(async(req,res)=>{
  const url=new URL(req.url,'http://test');
  if(!url.pathname.startsWith('/api/')){
   const file=path.resolve(dist,url.pathname==='/'?'index.html':url.pathname.slice(1));
   if(!file.startsWith(dist+path.sep)||!fs.existsSync(file)){res.writeHead(404);res.end();return;}
   res.setHeader('Content-Type',file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html');res.end(fs.readFileSync(file));return;
  }
  const chunks=[];for await(const part of req)chunks.push(part);const bytes=Buffer.concat(chunks);
  let data;try{data=JSON.parse(bytes);}catch{}const {image_base64,...input}=data||{};
  const row={at:Date.now(),path:url.pathname,input,has_image:!!image_base64,method:req.method};
  const record=!url.pathname.startsWith('/api/images/');if(record)ev.http.push(row);
  if(dropFront&&url.pathname==='/api/personalized-search'){row.fault='frontend_tcp_close';req.socket.destroy();return;}
  const gate=gates.get(url.pathname);if(gate)gates.delete(url.pathname);
  const up=http.request({host:'127.0.0.1',port:19400,path:req.url,method:req.method,headers:req.headers},r=>{
   const parts=[];r.on('data',b=>parts.push(b));r.on('end',async()=>{
    const body=Buffer.concat(parts);row.http=r.statusCode;row.server_finished=Date.now();
    if(record)try{row.body=JSON.parse(body);}catch{}
    if(gate){row.held=true;gate.seen(row);await gate.released;}
    row.released=Date.now();if(!res.destroyed){res.writeHead(r.statusCode,r.headers);res.end(body);}
   });
  });up.on('error',e=>{row.error=e.code;res.destroy();});up.end(bytes);
 });await new Promise(r=>front.listen(0,'127.0.0.1',r));
 return {origin:`http://127.0.0.1:${front.address().port}`,
  setDist:value=>{dist=path.resolve(value);},
  holdNext:p=>{let seen,release;const observed=new Promise(r=>seen=r),released=new Promise(r=>release=r);gates.set(p,{seen,released});return{observed,release};},
  dropInternal:()=>dropInternal=true,dropFront:()=>dropFront=true,restoreFront:()=>dropFront=false,
  close:()=>{for(const s of [front,internal]){s.closeAllConnections();s.close();}}};
}
module.exports={start};
