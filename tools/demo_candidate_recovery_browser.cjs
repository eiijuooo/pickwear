// Focused live flow: no cached vector -> photo error -> keyword -> fixed outfit -> swap.
// Uses only the preserved test origin/identity and zero provider limits. No response replay.
const fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const ROOT=path.resolve(__dirname,'..'),ORIGIN='http://127.0.0.1:19683';
const VIEWPORT={width:390,height:844},REQUEST_TIMEOUT_MS=20000,COMMAND_TIMEOUT_MS=45000,MAX_ANCHOR_PRICE=100000;
const OUT=path.join(ROOT,'tmp/v1-demo-recovery-20261126','browser-'+Date.now());fs.mkdirSync(OUT,{recursive:true});
const read=p=>JSON.parse(fs.readFileSync(path.join(ROOT,p),'utf8'));
const USER=read('tmp/v1-demo-state-20261126/browser-1795696227256/verification.json').user;
const password=fs.readFileSync(path.join(ROOT,'tmp/v1-demo-polish-20261126/frontend.env'),'utf8').split(/\r?\n/).find(s=>s.startsWith('SITE_PASSWORD=')).slice(14);
const FIXTURE='tmp/v1-demo-candidate-20261126/browser-1795690330248/candidate-start-390.png';
const ev={scope:'production candidate nginx -> real isolated API/Redis/MinIO; no response replay',user:USER,requests:[],responses:[],checks:[],screens:[]};
const save=()=>fs.writeFileSync(path.join(OUT,'verification.json'),JSON.stringify(ev,null,2));
const docker=(...args)=>cp.execFileSync('docker',args,{encoding:'utf8',timeout:COMMAND_TIMEOUT_MS}).trim();
const money=n=>new Intl.NumberFormat('ko-KR').format(n)+'원';
function guard(){
 for(const role of ['api-gateway','search-engine']){
  const row=JSON.parse(docker('inspect','pw-demo-candidate-20261126-'+role))[0];
  const env=Object.fromEntries(row.Config.Env.map(s=>[s.slice(0,s.indexOf('=')),s.slice(s.indexOf('=')+1)]));
  for(const key of ['AI_RUN_EMBEDDING_LIMIT','AI_RUN_GENERATION_LIMIT','AI_DAILY_LIMIT'])assert.equal(env[key],'0');
  assert.equal(env.REDIS_KEY_PREFIX,'demo-candidate:');assert.equal(env.LLM_API_KEY,'isolated-invalid-placeholder');
 }
 return docker('exec','pw-demo-candidate-20261126-redis','redis-cli','--scan','--pattern','demo-candidate:*').split('\n').filter(k=>k.startsWith('demo-candidate:ai:')||k.startsWith('demo-candidate:metrics:ai_calls:'));
}
function seedImages(){
 const pool=docker('exec','pw-demo-candidate-20261126-redis','redis-cli','--raw','GET','demo-candidate:cache:outfit_pool:'+USER);
 const file=path.join(OUT,'requested-assets.json');fs.writeFileSync(file,JSON.stringify({responses:ev.responses,pool:pool?JSON.parse(pool):null}));
 ev.assetPreparation=cp.execFileSync(path.join(ROOT,'.venv/Scripts/python.exe'),['tools/demo_candidate_assets.py',file],{cwd:ROOT,encoding:'utf8',env:{...process.env,PYTHONUTF8:'1'}}).trim();
}
(async()=>{
 ev.countersBefore=guard();const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});let p;
 try{
  const ctx=await browser.newContext({viewport:VIEWPORT,httpCredentials:{username:'viewer',password},serviceWorkers:'block'});
  await ctx.route('**/*',r=>new URL(r.request().url()).origin===ORIGIN?r.continue():r.abort());
  await ctx.addInitScript(user=>localStorage.setItem('customer_user_id',user),USER);
  p=await ctx.newPage();p.setDefaultTimeout(REQUEST_TIMEOUT_MS);
  p.on('request',r=>{const endpoint=new URL(r.url()).pathname;if(endpoint.startsWith('/api/')&&!endpoint.includes('/images/'))ev.requests.push({endpoint,method:r.method()});});
  p.on('response',r=>{const endpoint=new URL(r.url()).pathname;if(endpoint.startsWith('/api/')&&!endpoint.includes('/images/'))r.json().then(body=>{ev.responses.push({endpoint,status:r.status(),body});save();}).catch(()=>{});});
  const wait=endpoint=>p.waitForResponse(r=>new URL(r.url()).pathname===endpoint);
  const settled=async()=>{await p.waitForFunction(()=>!document.querySelector('.loading'));};
  const snap=async name=>{
   await p.locator('img').evaluateAll(xs=>xs.forEach(i=>i.loading='eager'));
   await p.waitForFunction(()=>Array.from(document.images).every(i=>i.complete));
   ev.screens.push({name,placeholders:await p.locator('.placeholder').count(),broken:await p.locator('img').evaluateAll(xs=>xs.filter(i=>!i.naturalWidth).map(i=>i.getAttribute('src')))});
   await p.screenshot({path:path.join(OUT,name+'-full.png'),fullPage:true});await p.screenshot({path:path.join(OUT,name+'-viewport.png')});save();
  };
  await p.goto(ORIGIN);await p.locator('.demo-grid>.demo-item').first().waitFor();
  const featuresBefore=await(await p.request.get(ORIGIN+'/api/features/'+USER)).json();
  let pending=wait('/api/personalized-search');
  await p.getByLabel('사진 올리기',{exact:true}).setInputFiles(path.join(ROOT,FIXTURE));
  const failed=await pending;assert.equal(failed.status(),503);ev.photoFailure=await failed.json();
  assert.equal(ev.photoFailure.error,'image_embedding_unavailable');assert.equal(ev.photoFailure.ai.provider_calls,0);
  assert(ev.photoFailure.trace.some(t=>t.stage==='Q4'&&t.failure_reason==='ai_call_limit'));
  await p.getByRole('button',{name:'사진 빼고 검색어 입력',exact:true}).waitFor();
  assert.equal(await p.locator('.demo-grid>.demo-item').count(),0);assert.equal(await p.locator('.compact-conditions').count(),0);assert.equal(await p.locator('.loading').count(),0);
  ev.failureText=await p.getByRole('alert').innerText();await p.evaluate(()=>scrollTo(0,0));await snap('photo-limit-error');
  const query=p.getByLabel('찾고 싶은 옷',{exact:true});await query.fill('바지');
  pending=wait('/api/personalized-search');await p.getByRole('button',{name:'사진 빼고 검색어 입력',exact:true}).click();
  assert.equal(await query.inputValue(),'바지');assert(await query.evaluate(e=>e===document.activeElement));
  const recovered=await pending;assert.equal(recovered.status(),200);ev.keyword=await recovered.json();await settled();
  await p.locator('.demo-grid>.demo-item').first().waitFor();await p.getByRole('button',{name:'유사도순',exact:true}).click();
  assert.equal(ev.keyword.search_mode,'keyword');assert(!ev.keyword.upload_id);assert.equal(ev.keyword.ai.provider_calls,0);
  assert(ev.keyword.trace.some(t=>t.stage==='Q4'&&t.input_types?.length===1&&t.input_types[0]==='text'&&!t.vector_inputs?.length));
  assert.equal(await p.locator('.selected-photo').count(),0);assert.equal(await p.getByRole('alert').count(),0);
  const ids=ev.keyword.similarity_results.map(i=>i.item_id);
  assert.deepEqual(await p.locator('.demo-grid>.demo-item').evaluateAll(xs=>xs.map(e=>e.dataset.itemId)),ids);
  ev.keywordHeading=await p.locator('.result-heading').innerText();ev.keywordConditions=await p.locator('.compact-conditions').innerText();
  assert(ev.keywordHeading.includes('“바지”'));assert(!ev.keywordHeading.includes('사진'));assert(!ev.keywordConditions.includes('사진을 유사도 검색에 사용'));
  ev.checks.push({name:'uncached photo limit -> no stale cards -> retained keyword/focus -> real keyword IDs/title',request_ids:[ev.photoFailure.request_id,ev.keyword.request_id]});
  await p.evaluate(()=>scrollTo(0,0));await snap('keyword-recovered');
  const anchor=ev.keyword.similarity_results.find(i=>i.slot==='bottom'&&i.price<MAX_ANCHOR_PRICE);assert(anchor);ev.anchor=anchor;
  pending=wait('/api/budget-set');await p.locator('.demo-grid>[data-item-id="'+anchor.item_id+'"]').getByRole('button',{name:'이 옷으로 코디 →',exact:true}).click();
  ev.board=await(await pending).json();await settled();await p.locator('.board-overview').waitFor();assert.equal(ev.board.catalog_version,'v20261125-0215');
  const setIndex=ev.board.sets.findIndex(rows=>rows.some(i=>i.slot==='top'&&!i.locked));assert(setIndex>=0);
  await p.locator('.set-tabs button').nth(setIndex).click();const rows=ev.board.sets[setIndex];
  assert(rows.some(i=>i.item_id===anchor.item_id&&i.locked));assert.equal(rows.reduce((sum,i)=>sum+i.price,0),rows[0].set_total_price);
  pending=wait('/api/outfit/swap');await p.getByRole('button',{name:'상의 바꾸기',exact:true}).click();ev.swap=await(await pending).json();await p.locator('.swap-alternatives').waitFor();
  assert(ev.swap.alternatives.length);save();seedImages();
  const chosen=ev.swap.alternatives[0],previous=rows.find(i=>i.slot==='top');
  const total=rows.filter(i=>i.slot!=='top').reduce((sum,i)=>sum+i.price,0)+chosen.price;
  assert.equal(chosen.set_total_price,total);assert.equal(chosen.delta_price,chosen.price-previous.price);
  await p.locator('.swap-alternatives [data-item-id="'+chosen.item_id+'"]').getByRole('button',{name:'이 옷으로 교체',exact:true}).click();await p.locator('.swap-feedback').waitFor();
  assert.equal(await p.locator('.demo-outfit-grid [data-item-id="'+anchor.item_id+'"]').count(),1);
  assert.equal(await p.locator('.demo-outfit-grid .slot[data-slot="top"] [data-item-id="'+chosen.item_id+'"]').count(),1);
  assert((await p.locator('.swap-feedback').innerText()).includes(money(total)));assert((await p.locator('.board-overview').innerText()).includes(money(total)));
  ev.swapSummary={fixed_item:anchor.item_id,old_top:previous.item_id,new_top:chosen.item_id,old_total:rows[0].set_total_price,new_total:total,delta:chosen.delta_price,remaining:ev.board.budget-total};
  ev.checks.push({name:'same recovery session -> fixed pants -> real top alternative -> actual sum/delta/remaining',request_ids:[ev.board.request_id,ev.swap.request_id]});
  await p.locator('.swap-feedback').scrollIntoViewIfNeeded();await snap('keyword-outfit-swapped');
  const featuresAfter=await(await p.request.get(ORIGIN+'/api/features/'+USER)).json();
  assert.deepEqual(featuresBefore.features.persona_scores,featuresAfter.features.persona_scores);
  assert.equal(ev.requests.filter(r=>r.endpoint==='/api/onboarding'||r.endpoint==='/api/onboarding/select').length,0);
  assert(ev.responses.every(r=>!r.body.ai?.provider_calls));ev.countersAfter=guard();assert.deepEqual(ev.countersAfter,ev.countersBefore);
  ev.checks.push({name:'zero provider attempts; taste values unchanged; no taste save request'});await ctx.close();
 }catch(e){ev.error=String(e.stack);if(p)await p.screenshot({path:path.join(OUT,'failure.png'),fullPage:true}).catch(()=>{});process.exitCode=1;}
 finally{await browser.close();save();console.log(JSON.stringify({out:OUT,checks:ev.checks,screens:ev.screens,swapSummary:ev.swapSummary,error:ev.error}));}
})();
