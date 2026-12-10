// Isolated local Vite development servers, with stored response replay only.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createServer} from '../../frontend/node_modules/vite/dist/node/index.js';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const source=path.join(root,'output/ui-disclosure-20261204');
const out=path.join(root,'output/login-home-v3-20261209');
let adapter="localStorage.clear();sessionStorage.clear();\n"+fs.readFileSync(path.join(root,'tools/entry_preview/../ui_disclosure/adapter.js'),'utf8')
 .replace('let logged=true,',"let logged=!['login','register'].includes(new URLSearchParams(location.search).get('scene')||'login'),")
 .replace("if(p==='/api/account/login'){", "if(p==='/api/account/login'||p==='/api/account/register'){");
let scenes=fs.readFileSync(path.join(root,'tools/ui_disclosure/scenes.js'),'utf8')
 .replace("await click('시작하기');", "await click('탐색 시작');")
 .replace("if(name==='results')", "if(name==='login'||name==='register'||name==='home'||name==='settings'){await wait(()=>root().querySelector(name==='login'||name==='register'?'.member-form':'.member-home'));if(name==='register')await click('처음이라면 계정 만들기');if(name==='settings')await click('탐색 시작');}\n   if(name==='results')");
scenes=scenes.replace("x.textContent.trim()===text", "(x.textContent.trim()===text||(x.getAttribute('aria-labelledby')||'').split(' ').map(id=>document.getElementById(id)?.textContent||'').join(' ')===text||(text==='내 찜 상품'&&(x.getAttribute('aria-labelledby')||'').split(' ').map(id=>document.getElementById(id)?.textContent||'').join(' ')==='저장한 상품'))");
scenes=scenes.replace("if(name==='results')await results();", `
   if(name==='search'){await click('탐색 시작');await click('저장하고 상품 찾기 →');await wait(()=>root().querySelector('.search-inputs'));}
   if(name==='closet'||name==='empty-closet'){if(name==='empty-closet')window.__replayControls.emptyCloset();await wait(()=>root().querySelector('.customer-header'));await click('내 코디');await wait(()=>root().querySelector('.closet-page'));}
   if(name==='empty-wishlist'){window.__replayControls.emptyWishlist();await wait(()=>root().querySelector('.customer-header'));await click('내 찜 상품');await wait(()=>root().querySelector('.wishlist-panel'));}
   if(name==='delete'){await wait(()=>root().querySelector('.customer-header'));await click('내 코디');await click('코디 보기');await click('삭제');await wait(()=>root().querySelector('.saved-detail [role=alert]'));}
   if(name==='complete'){await results();await click('이 상품으로 선택 마치기 →',root().querySelector('.product-grid [data-item-id]'));await wait(()=>root().querySelector('.completion-page'));}
   if(name==='results')await results();`);
adapter=adapter.replace('warnings:()=>{warnings=true;}', 'warnings:()=>{warnings=true;},emptyCloset:()=>{closets=[];},emptyWishlist:()=>{wishes=[];}');
const controls=fs.readFileSync(path.join(root,'tools/entry_preview/controls.js'),'utf8').split("  const scene =")[0]+'})();';
const report=`setInterval(()=>{const node=document.getElementById('request-log');if(node)node.textContent=JSON.stringify((window.__replayRequests||[]).map(r=>({...r,path:r.path.replace(/\\/features\\/[^/]+/,'/features/:user')})),null,2);const qa=document.getElementById('font-log');if(qa)qa.textContent=JSON.stringify({status:document.fonts.status,fonts:['DM Sans','Noto Sans KR','Instrument Serif'].map(f=>({family:f,loaded:[...document.fonts].some(face=>face.family.replaceAll(String.fromCharCode(34),'')===f&&face.status==='loaded')})),requests:performance.getEntriesByType('resource').filter(r=>r.name.includes('fonts.gstatic.com')).map(r=>({status:r.responseStatus,bytes:r.encodedBodySize}))},null,2);},300);`;
for(const [version,port] of [['before',19807],['after',19808]]){
 const appRoot=version==='before'?path.join(out,'baseline/frontend'):path.join(root,'frontend');
 const server=await createServer({root:appRoot,configFile:path.join(root,'frontend/vite.config.ts'),
  define:{'import.meta.env.VITE_ACCOUNT_AUTH':'"1"','import.meta.env.VITE_STYLE_V2':'"1"'},
  server:{host:'127.0.0.1',port,strictPort:true,fs:{allow:[root]}},
  plugins:[{name:'isolated-replay',enforce:'pre',configureServer(s){
   s.middlewares.use((req,res,next)=>{
    const url=new URL(req.url,'http://local');let text,type='text/javascript';
    if(url.pathname.startsWith('/__target/')){const file=path.resolve(root,'pickwear-login-home-handoff/시안',decodeURIComponent(url.pathname.slice(10)));const base=path.join(root,'pickwear-login-home-handoff/시안');if(file.startsWith(base+path.sep)&&fs.existsSync(file)){res.setHeader('Content-Type',file.endsWith('.html')?'text/html; charset=utf-8':file.endsWith('.png')?'image/png':'image/jpeg');res.end(fs.readFileSync(file));return;}}
    if(url.pathname==='/__review/data.js')text=fs.readFileSync(path.join(source,'replay-data.js'));
    if(url.pathname==='/__review/adapter.js')text=adapter;
    if(url.pathname==='/__review/scenes.js')text=scenes;
    if(url.pathname==='/__review/controls.js')text=controls+report;
    if(url.pathname.startsWith('/images/')){const file=path.join(source,'images',path.basename(url.pathname));if(fs.existsSync(file)){text=fs.readFileSync(file);type=file.endsWith('.svg')?'image/svg+xml':'image/jpeg';}}
    if(url.pathname.startsWith('/api/')){res.statusCode=503;res.end('Local replay only; no API proxy.');return;}
    if(text!==undefined){res.setHeader('Content-Type',type);res.end(text);return;}next();
   });
  },transformIndexHtml:{order:'pre',handler(html){return html.replace('<body>',`<body><style>.account-strip>span,.header-account>span{font-size:0}.account-strip>span:after,.header-account>span:after{content:'계정 표시 가림';font-size:13px}.header-account>span b{display:none}</style><aside id="preview-info" style="font:13px/1.5 system-ui;padding:8px 16px;background:var(--pw-surface);border-bottom:1px solid var(--pw-line)">실제 React 개발 서버 · 저장된 예제 응답 재생 / 실제 인증·서버 저장 검수 아님. 실제 비밀번호 입력 금지. <button id="fill-account">예제 로그인 값 채우기</button><span id="preview-status"></span><details><summary>요청 기록 (입력·계정 값 제외)</summary><pre id="request-log"></pre></details></aside><script src="/__review/data.js"></script><script src="/__review/adapter.js"></script>`).replace('</body>','<script defer src="/__review/controls.js"></script><script defer src="/__review/scenes.js"></script></body>');}}
  },{name:'review-font-report',transformIndexHtml:{order:'post',handler(html){return html.replace('<pre id="request-log">','<pre id="font-log"></pre><pre id="request-log">');}}}]});
 await server.listen();console.log(`${version}: http://127.0.0.1:${port}/`);
}
