// Full React app -> actual HTTP gateway/search/rec -> dedicated Redis.
// AI uses imported successful embedding cache and explicitly injected A4/photo faults.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const {start,ROOT,BASE,sha}=require('./search_guidance_http_bridge.cjs');
const OUT=path.join(BASE,'browser-'+Date.now());fs.mkdirSync(OUT,{recursive:true});
const photo=path.join(ROOT,'output/railway-demo-20261204/테스트 바지.png');
const query='카키 바지 주말 산책';
const ev={scope:'real local HTTP services and Redis; cached successful A3, injected A4/faults; local sample image store',checks:[],responses:[],requests:[],internalHTTP:[],blocked:[],bundles:{},captures:[],errors:[]};
const check=(name,pass,detail)=>{ev.checks.push({name,pass:!!pass,detail});assert.ok(pass,name);};
const api=async(port,url,body)=>{
 const r=await fetch(`http://127.0.0.1:${port}${url}`,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 return {status:r.status,body:await r.json()};
};
const control=body=>api(19400,'/__test/control',body);
let bridge,browser;
const pending=[];
const faultsOnly=process.argv.includes('--faults');
const remaining=process.argv.includes('--remaining')||faultsOnly;
async function pageFor(name,user) {
 const context=await browser.newContext({viewport:{width:390,height:844},deviceScaleFactor:1,serviceWorkers:'block'});
 await context.addInitScript(id=>localStorage.setItem('customer_user_id',id),user);
 const origin=bridge.origins[name];
 await context.route('**/*',route=>{
   const u=new URL(route.request().url());
   if(u.origin!==origin){ev.blocked.push({url:u.origin+u.pathname});return route.abort();}
   return route.continue(); // actual APIs MUST reach the real servers.
 });
 const page=await context.newPage();page.on('pageerror',e=>ev.errors.push(String(e)));
 page.on('request',req=>{if(!req.url().includes('/api/'))return;let body=req.postDataJSON();if(body?.image_base64)body={...body,image_base64:'sha256:'+sha(Buffer.from(body.image_base64,'base64'))};ev.requests.push({at:Date.now(),page:name,path:new URL(req.url()).pathname,body});});
 page.on('response',r=>{if(r.url().includes('/api/')&&!r.url().includes('/api/images/'))pending.push(r.json().then(body=>ev.responses.push({at:Date.now(),page:name,path:new URL(r.url()).pathname,status:r.status(),body})).catch(()=>{}));});
 await page.goto(origin);await page.locator('.product-grid .card').first().waitFor({timeout:20000});
 return page;
}
async function next(page,url,action) {
 const waiting=page.waitForResponse(r=>new URL(r.url()).pathname===url,{timeout:20000});await action();const r=await waiting;const body=await r.json();await page.waitForTimeout(100);return {status:r.status(),body};
}
async function capture(page,name){const file=path.join(OUT,name+'.png');await page.screenshot({path:file,fullPage:true});ev.captures.push({file,sha256:sha(fs.readFileSync(file))});}
async function measure(page,name){await page.evaluate(()=>scrollTo(0,0));const m=await page.evaluate(()=>{const p=document.querySelector('.product-grid .card').getBoundingClientRect();const b=[...document.querySelectorAll('button')].find(b=>b.textContent==='취향 바꾸기')?.getBoundingClientRect();return {viewport:[innerWidth,innerHeight],dpr:devicePixelRatio,overflow:document.documentElement.scrollWidth-innerWidth,firstProductTop:p.top+scrollY,scrollToSeeProduct:Math.max(0,p.top-innerHeight),tasteButton:b?{top:b.top,bottom:b.bottom,left:b.left,right:b.right}:null};});ev[name]=m;await capture(page,name);return m;}
async function editAndWait(page,action,path='/api/personalized-search') {
 const saved=page.waitForResponse(r=>r.url().endsWith('/api/onboarding/select'));
 const result=page.waitForResponse(r=>new URL(r.url()).pathname===path);
 result.catch(()=>{});
 await action();const response=await saved;check('real preference select stored',response.status()===200&&(await response.json()).stored);await result;await page.waitForTimeout(120);
}
(async()=>{
 bridge=await start(ev);await control({});
 browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});ev.browser=browser.version();
 if (!remaining) {
 // Compare actual HTTP output, not the recorded UI response JSON.
 const image=fs.readFileSync(photo).toString('base64');
 for(const phase of ['text','photo','combined']){
   const body={user_id:'http-compare-'+phase,query:phase==='photo'?'':query,top_k:12,target_audience:'all',personalization_weight:.7,...(phase==='text'?{}:{image_base64:image})};
   const a=await api(19404,'/api/personalized-search',body),b=await api(19400,'/api/personalized-search',body);
   check(phase+' real HTTP succeeds',a.status===200&&b.status===200,{before:a.status,after:b.status});
   const fields=['similarity_results','personalized_results','parsed_query','search_mode','personal_blend'];
   const pick=v=>Object.fromEntries(fields.map(k=>[k,v[k]]));
   check(phase+' exact candidates/order/scores/conditions',JSON.stringify(pick(a.body))===JSON.stringify(pick(b.body)));
   check(phase+' zero provider calls',a.body.ai.provider_calls===0&&b.body.ai.provider_calls===0);
   ev.responses.push({phase,before:a,after:b});
 }
 const before=await pageFor('before','http-ui-before');
 await next(before,'/api/personalized-search',()=>before.getByLabel('찾고 싶은 옷').fill(query));
 await measure(before,'mobile-before');await before.context().close();
 }
 const page=await pageFor('current','http-ui-'+Date.now());
 if (!remaining) {
 check('unset taste not labelled saved',(await page.locator('.result-preferences').innerText()).includes('기본값(미저장)'));
 await next(page,'/api/personalized-search',()=>page.getByLabel('찾고 싶은 옷').fill(query));
 const m=await measure(page,'mobile-after');
 check('390px no overflow',m.overflow===0);check('guidance moves first product upward',m.firstProductTop<ev['mobile-before'].firstProductTop);
 check('taste button reachable inside viewport',m.tasteButton.right<=390&&m.tasteButton.bottom<=844);
 check('A4 timeout customer explanation once',await page.getByText('검색어 해석이 늦어, 확인된 조건으로 결과를 찾았어요.',{exact:true}).count()===1);
 check('technical degraded code hidden by default',!(await page.locator('body').innerText()).includes('ai_interpretation'));
 check('rank-only pants khaki',(await page.locator('.condition-lines').innerText()).includes('순위에 반영 바지 · 카키'));
 await page.locator('.search-guidance summary').click();check('actual cached text vector confirmed',(await page.locator('.search-guidance').innerText()).includes('문장 전체를 유사도 검색'));await page.locator('.search-guidance summary').click();
 await next(page,'/api/personalized-search',()=>page.getByLabel('사진 올리기').setInputFiles(photo));await capture(page,'combined');
 check('both inputs truly vectorized',ev.responses.filter(r=>r.page==='current'&&r.path==='/api/personalized-search').at(-1).body.trace.some(t=>t.stage==='Q4'&&t.vector_inputs?.join(',')==='text,image'));
 // Actual selected options -> pending onboarding -> Redis select -> refreshed results.
 }
 if (!faultsOnly) {
 const opener=page.getByRole('button',{name:'취향 바꾸기',exact:true});
 if (remaining) {
   ev.reused_evidence='browser-1795507814152/verification.json and browser-1795507593844/verification.json';
   await next(page,'/api/personalized-search',()=>page.getByLabel('사진 올리기').setInputFiles(photo));
 }
 await opener.click();
 await editAndWait(page,()=>page.getByLabel('쇼핑 대상').selectOption('men'));
 await editAndWait(page,()=>page.getByRole('button',{name:'레귤러',exact:true}).click());
 await page.keyboard.press('Escape');
 if (!remaining) await next(page,'/api/personalized-search',()=>page.getByLabel('찾고 싶은 옷').fill(''));
 const saves=()=>ev.requests.filter(r=>r.path==='/api/onboarding/select').length;
 const count=saves();await page.getByRole('button',{name:'유사도순',exact:true}).click();await page.getByRole('button',{name:'개인화순',exact:true}).click();await page.waitForTimeout(450);check('sort does not save',saves()===count);
 await opener.click();const quality=page.locator('.persona-range').filter({hasText:'품질 중시형'}).getByRole('slider');
 await control({save_ms:600,search_ms:900});
 const saved=page.waitForResponse(r=>r.url().endsWith('/api/onboarding/select'));
 await quality.focus();await page.keyboard.press('End');await page.keyboard.press('ArrowLeft');await page.waitForTimeout(100);await page.keyboard.press('ArrowLeft');
 await page.waitForTimeout(500);check('saving visible',(await page.locator('.result-preferences').innerText()).includes('저장 중'));
 await saved;await page.waitForTimeout(100);
 check('save completion distinct from result refresh',(await page.locator('.result-preferences').innerText()).includes('저장 완료 · 이전 결과 표시 중 · 결과 갱신 중'));
 await page.waitForResponse(r=>new URL(r.url()).pathname==='/api/personalized-search');await page.waitForTimeout(100);
 check('focused slider survives refresh',await quality.evaluate(el=>el===document.activeElement));
 await control({});await page.keyboard.press('Escape');await capture(page,'saved-refreshed');
 // ACL denies HSET only to the isolated gateway identity; real Redis transaction fails.
 await control({save_fail:true});await opener.click();await quality.focus();
 const failed=page.waitForResponse(r=>r.url().endsWith('/api/onboarding/select'));await page.keyboard.press('ArrowLeft');check('real Redis save failure',(await failed).status()===503);await page.keyboard.press('Escape');await page.waitForTimeout(100);
 check('failed save labelled and retry offered',(await page.locator('.result-preferences').innerText()).includes('저장 실패')&&await page.getByRole('alert').getByRole('button',{name:'취향 다시 저장',exact:true}).count()===1);await capture(page,'save-failed');
 await control({});await page.waitForTimeout(5300); // existing Redis reconnect cooldown, unchanged.
 let retrySuccess=false;
 for(let attempt=0;attempt<2;attempt++){
   const retry=await next(page,'/api/onboarding/select',()=>page.getByRole('alert').getByRole('button',{name:'취향 다시 저장',exact:true}).click());
   ev.checks.push({name:'manual retry response',pass:retry.status===200,detail:{attempt:attempt+1,status:retry.status}});
   if(retry.status===200){await page.waitForResponse(r=>new URL(r.url()).pathname==='/api/personalized-search');retrySuccess=true;break;}
   await page.waitForTimeout(5300);
 }
 check('manual retry eventually confirms actual Redis save',retrySuccess);
 await control({features_ms:800});
 const restored=await next(page,'/api/recommend',()=>page.reload());check('restored response is stored',restored.body.persona_source==='stored');
 await opener.click();const confirmed=ev.responses.filter(r=>r.path==='/api/onboarding/select'&&r.status===200).at(-1).body.persona_scores.quality;
 check('actual reload restores server-confirmed latest ratio',Number(await quality.inputValue())===confirmed,{restored:Number(await quality.inputValue()),confirmed});check('audience fit restored',await page.getByLabel('쇼핑 대상').inputValue()==='men'&&await page.getByRole('button',{name:'레귤러',exact:true}).getAttribute('aria-pressed')==='true');await page.keyboard.press('Escape');await control({});
 // Real fixed outfit and swap, using actual API prices and sums.
 await next(page,'/api/personalized-search',()=>page.getByLabel('사진 올리기').setInputFiles(photo));await page.getByRole('button',{name:'유사도순',exact:true}).click();
 const search=ev.responses.filter(r=>r.page==='current'&&r.path==='/api/personalized-search').at(-1).body;
 const anchor=search.similarity_results[0].item_id;
 const outfit=await next(page,'/api/budget-set',()=>page.locator('.product-grid .card').first().getByRole('button',{name:'이 옷으로 코디 ↗'}).click());
 check('fixed product in every actual set',outfit.body.sets.length>1&&outfit.body.sets.every(s=>s.some(i=>i.item_id===anchor)));
 await page.locator('.set-tabs button').nth(1).click();
 const swap=await next(page,'/api/outfit/swap',()=>page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로'}).first().click());
 check('actual swap alternatives',swap.body.alternatives.length>0);
 await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();await page.waitForTimeout(150);
 const alternative=swap.body.alternatives[0],rows=outfit.body.sets[1].map(i=>i.slot===swap.body.swap_slot?alternative:i);
 check('swap total equals actual prices',rows.reduce((s,i)=>s+i.price,0)===alternative.set_total_price&&(await page.locator('.budget-summary').innerText()).includes(alternative.set_total_price.toLocaleString('ko-KR')));
 check('fixed product remains visible',(await page.locator('.outfit-grid').innerText()).includes(search.similarity_results[0].name));await capture(page,'outfit-swapped');
 }
 if(faultsOnly){ev.reused_evidence='browser-1795507593844, browser-1795507814152, browser-1795508011032';await page.waitForTimeout(5300);}
 // Completed photo errors, one internal attempt each; no provider attempted.
 for(const fault of faultsOnly?['connection']:['limit','timeout','connection']){
   await control({photo:fault});await next(page,'/api/recommend',()=>page.reload());
   const startCount=ev.internalHTTP.length;
   const failedPhoto=await next(page,'/api/personalized-search',()=>page.getByLabel('사진 올리기').setInputFiles(photo));
   const reason=failedPhoto.body.trace.find(t=>t.stage==='Q4')?.failure_reason;
   const expected={limit:'ai_call_limit',timeout:'timeout',connection:'provider_transport_or_server'}[fault];
   check(fault+' original reason reaches UI',failedPhoto.status===503&&reason===expected,{reason});
   const attempts=ev.internalHTTP.slice(startCount).filter(r=>r.path==='/search');
   check(fault+' terminal error not retried',attempts.length===1,{internal:attempts.length,provider:failedPhoto.body.ai.provider_calls,request_id:failedPhoto.body.request_id,
     accounting:failedPhoto.body.ai.count_source,independent_provider_audit:'final test Redis ledger and guarded provider boundary'});
   await capture(page,'photo-'+fault);
   // Enter text, then remove photo before debounce; preserve value and focus.
   await page.getByLabel('찾고 싶은 옷').fill('바지');
   const recovery=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/personalized-search');
   await page.getByRole('button',{name:'사진 빼고 검색어 입력',exact:true}).click();
   check(fault+' removal preserves text and focus',await page.getByLabel('찾고 싶은 옷').inputValue()==='바지'&&await page.getByLabel('찾고 싶은 옷').evaluate(el=>el===document.activeElement));
   const body=await (await recovery).json();check(fault+' actual keyword recovery',body.search_mode==='keyword'&&body.similarity_results.length>0);await page.waitForTimeout(100);
 }
 await control({photo:'limit'});await next(page,'/api/personalized-search',()=>page.getByLabel('사진 올리기').setInputFiles(photo));
 check('combined keyword omits photo honestly',(await page.locator('.search-guidance').innerText()).includes('사진은 이번 결과에 반영되지 않았어요'));
 await control({});await page.context().close();
 // Genuine gateway->search HTTP disconnect; the existing second attempt disallows AI.
 bridge.dropNext();const from=ev.internalHTTP.length;
 const retried=await api(19400,'/api/personalized-search',{user_id:'http-transport',query:'바지',top_k:12,target_audience:'all'});
 const attempts=ev.internalHTTP.slice(from).filter(r=>r.path==='/search');
 check('transport retry remains 2 attempts and no extra AI',retried.status===200&&attempts.length===2&&attempts[0].ai_allow==='1'&&attempts[1].ai_allow==='0'&&retried.body.ai.provider_calls===0,attempts);
 // Rolling order: old frontend/gateway + new search, then new gateway, then frontend.
 const old=await pageFor('old','http-rolling-old');
 await next(old,'/api/personalized-search',()=>old.getByLabel('찾고 싶은 옷').fill(query));
 check('old frontend old gateway new search works',await old.locator('.product-grid .card').count()===12);await capture(old,'rolling-search-first');
 bridge.routes.old=19400;await next(old,'/api/personalized-search',()=>old.getByLabel('찾고 싶은 옷').fill('바지'));
 check('old frontend new gateway works',await old.locator('.product-grid .card').count()===12);await old.context().close();
 bridge.setSearch(19406);const compatibility=await pageFor('current','http-rolling-new');
 await next(compatibility,'/api/personalized-search',()=>compatibility.getByLabel('찾고 싶은 옷').fill(query));
 check('new frontend old response says no classification',(await compatibility.locator('.search-guidance').innerText()).includes('구분 정보 없음'));
 check('old response does not claim original text vector usage',!(await compatibility.locator('.search-guidance').innerText()).includes('문장 전체'));await capture(compatibility,'old-api-response');await compatibility.context().close();bridge.setSearch(19402);
 await Promise.all(pending);check('no page errors',ev.errors.length===0);ev.passed=true;
})().catch(error=>{ev.failure=String(error.stack||error);process.exitCode=1;}).finally(async()=>{
 await Promise.allSettled(pending);fs.writeFileSync(path.join(OUT,'verification.json'),JSON.stringify(ev,null,2));
 if(browser)await browser.close();if(bridge)bridge.close();console.log(JSON.stringify({folder:OUT,passed:ev.passed||false,failure:ev.failure,checks:ev.checks.length}));
});
