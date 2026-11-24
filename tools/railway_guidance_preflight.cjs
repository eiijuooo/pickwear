// Final targeted local compatibility checks; real service HTTP and test Redis.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const ROOT=path.resolve(__dirname,'..'),BASE=path.join(ROOT,'tmp/railway-guidance-release-20261124');
process.env.PICKWEAR_GUIDANCE_TEST_DIR=BASE;
const {start,sha}=require('./search_guidance_http_bridge.cjs');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const OUT=path.join(BASE,'preflight-browser-'+Date.now());fs.mkdirSync(OUT);
const ev={checks:[],responses:[],internalHTTP:[],bundles:{},blocked:[]};
const check=(name,pass,detail)=>{ev.checks.push({name,pass:!!pass,detail});assert.ok(pass,name);};
async function api(port,url,body){const r=await fetch(`http://127.0.0.1:${port}${url}`,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});return {status:r.status,body:await r.json()};}
const control=b=>api(19400,'/__test/control',b);
let bridge,browser;const pending=[];
(async()=>{
 const deadline=Date.now()+60000;
 for(const port of [19400,19402,19403,19406,19407]){
   while(true){
     try{const r=await api(port,'/health');if(r.status===200)break;}catch{}
     if(Date.now()>deadline)throw Error('isolated role not ready: '+port);
     await new Promise(r=>setTimeout(r,500));
   }
 }
 bridge=await start(ev);await control({});
 browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});ev.browser=browser.version();
 const context=await browser.newContext({viewport:{width:1600,height:1000},serviceWorkers:'block'});
 await context.route('**/*',route=>new URL(route.request().url()).origin===bridge.origins.current?route.continue():route.abort());
 const page=await context.newPage();
 page.on('response',r=>{if(r.url().includes('/api/')&&!r.url().includes('/api/images'))pending.push(r.json().then(body=>ev.responses.push({path:new URL(r.url()).pathname,status:r.status(),body})).catch(()=>{}));});
 await page.goto(bridge.origins.current);await page.locator('.product-grid .card').first().waitFor();
 let text=await page.locator('.result-preferences').innerText();
 check('new user receives defaults without outage warning',text.includes('기본값(미저장)')&&!text.includes('조회 실패'),text);
 await page.screenshot({path:path.join(OUT,'new-user.png')});
 await control({read_features_fail:true});
 const fault=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/recommend');await page.reload();const body=await(await fault).json();await page.waitForTimeout(100);
 check('new user actual Redis read denial retained',body.persona_source==='default'&&body.trace.some(t=>t.stage==='features'&&t.status==='fallback'));
 text=await page.locator('.result-preferences').innerText();
 check('confirmed outage uses temporary-default warning',text.includes('취향 조회 실패')&&text.includes('기본값(임시 적용)'),text);
 await page.screenshot({path:path.join(OUT,'new-user-redis-outage.png')});
 await control({});await page.waitForTimeout(5300);
 const input={user_id:'compat-'+Date.now(),query:'카키 바지 주말 산책',top_k:12,target_audience:'all',personalization_weight:.7};
 const current=await api(19400,'/api/personalized-search',input),old=await api(19407,'/api/personalized-search',input);
 const fields=['similarity_results','personalized_results','parsed_query','search_mode','personal_blend'];
 const pick=x=>Object.fromEntries(fields.map(k=>[k,x.body[k]]));
 check('gateway-only rollback preserves search candidates/order/scores',current.status===200&&old.status===200&&JSON.stringify(pick(current))===JSON.stringify(pick(old)),
   {before_sha256:sha(Buffer.from(JSON.stringify(pick(current)))),rollback_sha256:sha(Buffer.from(JSON.stringify(pick(old))))});
 ev.comparison={current,old};bridge.routes.current=19407;
 await page.reload();await page.locator('.product-grid .card').first().waitFor();
 const search=page.waitForResponse(r=>r.url().endsWith('/api/personalized-search'));await page.getByLabel('찾고 싶은 옷').fill(input.query);await search;await page.waitForTimeout(100);
 check('new frontend with old gateway and new search works',await page.locator('.product-grid .card').count()===12);
 await page.screenshot({path:path.join(OUT,'gateway-only-rollback.png')});
 bridge.setSearch(19406);const missing=page.waitForResponse(r=>r.url().endsWith('/api/personalized-search'));await page.getByLabel('찾고 싶은 옷').fill('바지');await missing;await page.waitForTimeout(100);
 check('missing legacy classification is unknown, not inferred',(await page.locator('.search-guidance').innerText()).includes('구분 정보 없음'));
 await page.screenshot({path:path.join(OUT,'legacy-classification.png')});
 ev.passed=true;
})().catch(e=>{ev.failure=String(e.stack||e);process.exitCode=1;}).finally(async()=>{
 await Promise.allSettled(pending);fs.writeFileSync(path.join(OUT,'verification.json'),JSON.stringify(ev,null,2));
 if(browser)await browser.close();if(bridge)bridge.close();console.log(JSON.stringify({out:OUT,passed:!!ev.passed,checks:ev.checks.length,failure:ev.failure}));
});
