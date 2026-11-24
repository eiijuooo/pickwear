// Transparent local HTTP proxies. No API responses are replayed or manufactured.
const fs=require('node:fs'),path=require('node:path'),http=require('node:http'),crypto=require('node:crypto');
const ROOT=path.resolve(__dirname,'..'), BASE=process.env.PICKWEAR_GUIDANCE_TEST_DIR||path.join(ROOT,'tmp/search-guidance-integration-20261124');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
async function start(evidence) {
  let searchPort=19402,dropOnce=false;
  const routes={current:19400,before:19404,old:19407};
  const server=http.createServer((req,res)=>{
    const record={path:req.url,request_id:req.headers['x-request-id'],ai_allow:req.headers['x-ai-allow'],at:Date.now(),target:searchPort};
    evidence.internalHTTP.push(record);
    if(dropOnce&&req.url==='/search'){dropOnce=false;record.fault='socket_closed_before_response';req.socket.destroy();return;}
    const upstream=http.request({hostname:'127.0.0.1',port:searchPort,path:req.url,method:req.method,headers:req.headers},r=>{
      record.status=r.statusCode;res.writeHead(r.statusCode,r.headers);r.pipe(res);
    });
    upstream.on('error',e=>{record.error=e.code;if(!res.headersSent)res.writeHead(502);res.end();});req.pipe(upstream);
  });
  await new Promise(r=>server.listen(19401,'127.0.0.1',r));
  const sources={current:path.join(BASE,'dist'),before:path.join(ROOT,'tmp/v1-search-guidance-20261124/after-dist'),old:path.join(ROOT,'tmp/v1-search-guidance-20261124/before-dist')};
  const fronts={},origins={};
  for(const [name,folder] of Object.entries(sources)) {
    const front=http.createServer((req,res)=>{
      const pathname=new URL(req.url,'http://test').pathname;
      if(pathname.startsWith('/api/')){
        const request=http.request({hostname:'127.0.0.1',port:routes[name],path:req.url,method:req.method,headers:req.headers},r=>{res.writeHead(r.statusCode,r.headers);r.pipe(res);});
        request.on('error',()=>{if(!res.headersSent)res.writeHead(502);res.end();});req.pipe(request);return;
      }
      const relative=pathname==='/'?'index.html':pathname.slice(1),file=path.resolve(folder,relative);
      if(!file.startsWith(folder+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);res.end();return;}
      res.setHeader('Content-Type',file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':file.endsWith('.woff2')?'font/woff2':'text/html');res.end(fs.readFileSync(file));
    });
    await new Promise(r=>front.listen(0,'127.0.0.1',r));fronts[name]=front;origins[name]=`http://127.0.0.1:${front.address().port}`;
    const index=fs.readFileSync(path.join(folder,'index.html'));
    evidence.bundles[name]=['index.html',...[...index.toString().matchAll(/(?:src|href)="(\/assets\/[^"?#]+\.(?:js|css))"/g)].map(m=>m[1].slice(1))].map(file=>({file,sha256:sha(fs.readFileSync(path.join(folder,file)))}));
  }
  return {origins,routes,setSearch:p=>searchPort=p,dropNext:()=>dropOnce=true,close:()=>{server.closeAllConnections();server.close();for(const s of Object.values(fronts)){s.closeAllConnections();s.close();}}};
}
module.exports={start,ROOT,BASE,sha};
