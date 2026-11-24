// Actual Railway HTTPS. Dedicated identity, exhausted common budgets, no response replay.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const ROOT=path.resolve(__dirname,'..'),BASE=path.join(ROOT,'tmp/v1-functional-review-20261124');
const OUT=path.join(BASE,'external-'+Date.now()),ORIGIN='https://frontend-production-4a46f225.up.railway.app';
const USER='functional-review-'+crypto.randomUUID();
const password=fs.readFileSync(path.join(ROOT,'data/runtime/railway-20261123/demo-access.env'),'utf8').match(/^DEMO_PASSWORD=([^\r\n]+)$/m)?.[1];
const hash=x=>crypto.createHash('sha256').update(x).digest('hex');
const ev={at:new Date().toISOString(),user:USER,scope:'Real deployed HTTPS; failure recovery only; no new provider budget',checks:[],responses:[],requests:[],blocked:[]};
const record=(name,pass,detail)=>ev.checks.push({name,pass:!!pass,detail});
const persist=()=>fs.writeFileSync(path.join(OUT,'verification.json'),JSON.stringify(ev,null,2));
async function main(){
 const baseline=JSON.parse(fs.readFileSync(path.join(BASE,'production-before.json')));
 assert(Date.now()-Date.parse(baseline.at)<30*60*1000);
 for(const s of Object.values(baseline.ai_service_state)) for(const kind of ['embedding','generation']) assert.equal(s.usage[kind].effective_remaining,0);
 assert.equal(baseline.uncached_photo.present,false);
 const photo=baseline.uncached_photo.file,photoHash=hash(fs.readFileSync(photo));
 assert.equal(photoHash,baseline.uncached_photo.sha256);
 fs.mkdirSync(OUT);
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 ev.browser=browser.version();const tasks=new Set();let page;
 try{
  const context=await browser.newContext({viewport:{width:1600,height:1000},deviceScaleFactor:1,serviceWorkers:'block',httpCredentials:{username:'viewer',password,origin:ORIGIN}});
  const health=await(await context.request.get(ORIGIN+'/health')).json();
  assert.equal(health.catalog_version,'v20261119-2200');
  assert.equal(health.ai_configuration.usage_policy.embedding_limit,'3');assert.equal(health.ai_configuration.usage_policy.generation_limit,'4');
  await context.addInitScript(id=>localStorage.setItem('customer_user_id',id),USER);
  await context.route('**/*',async route=>{
   const r=route.request(),u=new URL(r.url());let body;try{body=r.postDataJSON();}catch{}
   let allowed=u.origin===ORIGIN&&r.method()==='GET'&&!u.pathname.startsWith('/api/admin');
   if(['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname)&&r.method()==='GET')allowed=true;
   if(u.origin===ORIGIN&&r.method()==='POST'&&body?.user_id===USER){
    if(u.pathname==='/api/personalized-search')allowed=['','바지','바지 1원 이하'].includes(body.query||'')&&(!body.image_base64||hash(Buffer.from(body.image_base64,'base64'))===photoHash);
    else allowed=u.pathname==='/api/events';
   }
   if(u.origin===ORIGIN&&u.pathname.startsWith('/api/')&&!u.pathname.startsWith('/api/images')){
    const {image_base64,...safe}=body||{};ev.requests.push({at:Date.now(),path:u.pathname,method:r.method(),body:safe,image:!!image_base64,allowed});
   }
   if(!allowed){ev.blocked.push({host:u.hostname,path:u.pathname});return route.abort('blockedbyclient');}
   return route.continue();
  });
  page=await context.newPage();page.on('response',response=>{
   const u=new URL(response.url());if(u.origin!==ORIGIN||!u.pathname.startsWith('/api/')||u.pathname.startsWith('/api/images'))return;
   const task=(async()=>{try{ev.responses.push({path:u.pathname,http:response.status(),timing:response.request().timing(),body:await response.json()});persist();}catch{}})();
   tasks.add(task);task.finally(()=>tasks.delete(task));
  });
  const wait=()=>page.waitForResponse(r=>new URL(r.url()).pathname==='/api/personalized-search',{timeout:20000});
  const capture=async name=>{await page.screenshot({path:path.join(OUT,name+'.png'),fullPage:true,animations:'disabled'});};
  await page.goto(ORIGIN,{waitUntil:'domcontentloaded'});
  await page.locator('.product-grid .card').first().waitFor();
  await page.locator('.product-grid img').first().scrollIntoViewIfNeeded();
  await page.waitForFunction(()=>{const i=document.querySelector('.product-grid img');return i?.complete&&i.naturalWidth>0;});
  record('fresh viewer renders actual products',true);
  let pending=wait();await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('바지');let response=await pending;await response.json();
  await page.locator('.search-guidance').waitFor();
  const oldIds=await page.locator('.product-grid img').evaluateAll(xs=>xs.map(x=>x.getAttribute('src')));
  pending=wait();await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('바지 1원 이하');
  const transitional={heading:await page.locator('.section-title h1').first().innerText(),cards:await page.locator('.product-grid .card').count(),guidance:await page.locator('.search-guidance').innerText().catch(()=>''),oldIds};
  record('new input never claims previous cards are new results',transitional.cards===0,transitional);
  await capture('01-pending-new-query');
  response=await pending;const empty=await response.json();await page.locator('.empty').waitFor();
  record('zero results finish with an actionable empty state',response.ok()&&empty.similarity_results?.length===0&&!(await page.locator('.result-count').innerText()).includes('조회'),{request_id:empty.request_id,parsed:empty.parsed_query,conditions:empty.trace.find(x=>x.stage==='Q6'),text:await page.locator('.empty').innerText()});
  await capture('02-empty-results');
  pending=wait();await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('바지');await pending;
  pending=wait();await page.getByLabel('사진 올리기').setInputFiles(photo);response=await pending;const mixed=await response.json();
  await page.waitForTimeout(100);
  const guidance=await page.locator('.search-guidance').innerText();
  record('uncached combined input declares photo omitted',response.ok()&&mixed.search_mode==='keyword'&&guidance.includes('사진은 이번 결과에 반영되지 않았어요'),{request_id:mixed.request_id,mode:mixed.search_mode,guidance,ai:mixed.ai,trace:mixed.trace});
  await capture('03-photo-text-fallback');
  pending=wait();await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('');response=await pending;const failure=await response.json();
  await page.getByRole('button',{name:'사진 빼고 검색어 입력'}).waitFor();
  record('uncached photo reaches actual call-limit recovery UI',!response.ok()&&failure.error==='image_embedding_unavailable'&&failure.trace.some(x=>x.stage==='Q4'&&(x.failure_reason||x.note)==='ai_call_limit')&&await page.locator('.product-grid .card').count()===0&&!(await page.locator('.result-count').innerText()).includes('조회'),{request_id:failure.request_id,http:response.status(),alert:await page.getByRole('alert').innerText(),ai:failure.ai});
  await page.setViewportSize({width:390,height:844});await capture('04-photo-limit-mobile');
  pending=wait();await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('바지');
  await page.getByRole('button',{name:'사진 빼고 검색어 입력'}).click();
  const focused=await page.getByRole('textbox',{name:'찾고 싶은 옷'}).evaluate(e=>document.activeElement===e);
  response=await pending;const restored=await response.json();await page.locator('.product-grid .card').first().waitFor();
  record('photo removal preserves text/focus and real keyword recovery',focused&&await page.getByRole('textbox',{name:'찾고 싶은 옷'}).inputValue()==='바지'&&response.ok()&&restored.search_mode==='keyword'&&restored.similarity_results?.length>0,{request_id:restored.request_id,focused,count:restored.similarity_results?.length});
  record('390px recovery and taste controls remain accessible',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)&&await page.getByRole('button',{name:'취향 바꾸기',exact:true}).isVisible());
  await capture('05-recovered-keyword-mobile');
  await Promise.allSettled([...tasks]);
  record('observed API provider attempts remain zero',ev.responses.every(r=>!r.body.ai?.provider_calls));
 }finally{await browser.close();}
}
main().catch(e=>{ev.error=String(e.message).replaceAll(password||'__none__','[REDACTED]');process.exitCode=1;})
 .finally(()=>{if(fs.existsSync(OUT))persist();console.log(JSON.stringify({output:OUT,checks:ev.checks.map(({name,pass})=>({name,pass})),error:ev.error}));});
