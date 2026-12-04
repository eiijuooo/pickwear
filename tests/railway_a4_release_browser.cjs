// Real isolated nginx/API/Redis/MinIO. No response replay or supplier allowance.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),cp=require('node:child_process');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const ROOT=path.resolve(__dirname,'..'),BASE='http://127.0.0.1:19694';
const OUT=path.join(ROOT,'tmp/railway-a4-release-20261127/browser');fs.mkdirSync(OUT,{recursive:true});
const QUERY='바지 10만원 이하로 찾고 있어요. 몸에 달라붙지 않고 넉넉했으면 좋겠어요.';
const RELATIVE='이 사진 속 반바지랑 비슷한데, 이것보다는 통이 조금 좁았으면 좋겠어요. 여름에 많이 걸을 때 입으려고요.';
const PHOTO=path.join(ROOT,'output/railway-demo-20261204/테스트 바지.png');
const seed=JSON.parse(fs.readFileSync(path.join(ROOT,'tmp/search-a4-20261127/final-combined-cached-vectors.json'),'utf8'));
const [intentKey,intentValue]=Object.entries(seed.success_cache).find(([key])=>key.startsWith('cache:search_intent:'));
function cache(enabled){
 const code="import json,sys;from common.redis_state import RedisState;s=RedisState();v=json.load(sys.stdin);s.set(v['key'],v['value'],86400) if v['enabled'] else s.run(lambda p:p.delete(s.key(v['key'])))";
 const r=cp.spawnSync('docker',['exec','-i','pw-a4-production-20261127-search','python','-c',code],{input:JSON.stringify({key:intentKey,value:intentValue,enabled}),encoding:'utf8'});
 assert.equal(r.status,0,'isolated cache toggle');
}
const evidence={scope:'real nginx/API/Redis/MinIO; approved success cache; new provider calls 0',responses:[],screens:[],checks:[]};
const save=()=>fs.writeFileSync(path.join(OUT,'verification.json'),JSON.stringify(evidence,null,2));
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  const context=await browser.newContext({viewport:{width:1440,height:1000},serviceWorkers:'block'});
  await context.addInitScript(()=>localStorage.setItem('customer_user_id','a4-production-source-browser-20261127'));
  await context.route('**/*',route=>new URL(route.request().url()).origin===BASE?route.continue():route.abort());
  const page=await context.newPage();page.setDefaultTimeout(25000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const shot=async name=>{await page.locator('.product-grid img').evaluateAll(xs=>Promise.all(xs.slice(0,5).map(i=>{i.loading='eager';return i.decode().catch(()=>null);})));await page.screenshot({path:path.join(OUT,name+'.png'),fullPage:true});evidence.screens.push(name);};
  const search=async(name,query)=>{
   await page.getByLabel('찾고 싶은 옷',{exact:true}).fill(query);
   const response=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/personalized-search');
   await page.getByRole('button',{name:'찾기 →',exact:true}).click();
   const r=await response,body=await r.json();assert.equal(r.status(),200);assert.equal(body.catalog_version,'v20261125-0215');assert.equal(body.ai.provider_calls,0);
   const request=JSON.parse(r.request().postData());
   evidence.responses.push({name,request:{has_text:!!request.query,has_photo:!!request.image_base64},body});save();
   await page.waitForFunction(()=>!document.querySelector('.loading'));
   const order=page.getByRole('button',{name: /^(관련도순|사진과 비슷한 순)$/});if(await order.count())await order.click();
   return body;
  };
  await page.goto(BASE);await page.getByRole('button',{name:'시작하기'}).click();
  await page.getByRole('button',{name:'남성',exact:true}).click();
  await page.getByRole('button',{name:'상품 찾기 →',exact:true}).click();
  await page.getByLabel('찾고 싶은 옷',{exact:true}).waitFor();
  const text=await search('text-cache',QUERY);
  assert.equal(text.parsed_query.fit,'over');assert(await page.getByText(/추가 해석을 반영했어요: 오버핏/).isVisible());
  await page.getByLabel('사진 올리기').setInputFiles(PHOTO);
  const combined=await search('combined-cache',QUERY);
  assert.deepEqual(combined.trace.find(x=>x.stage==='Q4').vector_inputs,['text','image']);
  assert.equal(combined.trace.find(x=>x.stage==='Q3').ai_status,'cache');
  assert(combined.similarity_results.every(x=>x.price<=100000));
  assert.deepEqual(combined.similarity_results.slice(0,5).map(x=>x.item_id),seed.result.results.slice(0,5).map(x=>x.item_id));
  await page.locator('details.conditions > summary').click();
  await page.locator('.search-results').scrollIntoViewIfNeeded();await shot('combined-1440');
  await page.setViewportSize({width:390,height:844});await shot('combined-390');
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.setViewportSize({width:1440,height:1000});
  const relative=await search('relative-cache',RELATIVE);
  assert.equal(relative.parsed_query.fit,null);
  if(!await page.locator('details.conditions').getAttribute('open'))await page.locator('details.conditions > summary').click();
  assert((await page.locator('.compact-conditions').innerText()).includes('통이 조금 좁'));
  await shot('relative-unresolved');
  cache(false);
  const limited=await search('a4-limit-keeps-vectors',QUERY);
  assert.deepEqual(limited.trace.find(x=>x.stage==='Q4').vector_inputs,['text','image']);
  assert.equal(limited.trace.find(x=>x.stage==='Q3').failure_reason,'ai_call_limit');
  assert.equal(limited.parsed_query.fit,null);assert(limited.similarity_results.every(x=>x.price<=100000));
  assert(await page.getByText(/추가 해석 없이 확인된 조건/).isVisible());await shot('a4-limit-fallback');
  cache(true);
  const recovered=await search('cache-restored',QUERY);
  assert.equal(recovered.parsed_query.fit,'over');
  assert.deepEqual(recovered.similarity_results.map(x=>x.item_id),combined.similarity_results.map(x=>x.item_id));
  const omitted=await search('uncached-text-photo-omitted','바지 1원 이하');
  assert.equal(omitted.search_mode,'keyword');assert.equal(omitted.results.length,0);
  assert(await page.getByText('사진은 이번 결과에 반영되지 않았어요. 검색어로만 찾았어요.',{exact:true}).isVisible());
  assert.equal(await page.locator('.product-grid .product-card').count(),0);await shot('empty-photo-omitted');
  await page.getByRole('button',{name:'사진 제거',exact:true}).click();
  assert.equal(await page.getByLabel('찾고 싶은 옷',{exact:true}).inputValue(),'바지 1원 이하');
  assert(await page.getByLabel('찾고 싶은 옷',{exact:true}).evaluate(x=>x===document.activeElement));
  const keyword=await search('keyword-recovery','바지');assert(keyword.results.length>0);
  await page.reload();await page.getByLabel('찾고 싶은 옷',{exact:true}).waitFor();
  await page.getByRole('button',{name:'사용자 설정',exact:true}).click();
  assert.equal(await page.getByRole('button',{name:'남성',exact:true}).getAttribute('aria-pressed'),'true');
  evidence.checks=['text A4 cache to UI','combined dual vectors and A4 cache','same server top5 and price cap',
   'relative fit guarded','A4 allowance fallback preserves vectors and price','cache recovery same ranks',
   'photo omitted keyword empty clears old cards','remove photo keeps text/focus','keyword recovery','saved target restores'];
  assert.deepEqual(errors,[]);evidence.pass=true;save();await context.close();
 }catch(error){evidence.error=error.message;save();throw error;}
 finally{cache(true);await browser.close();}
 console.log(JSON.stringify({out:OUT,pass:evidence.pass,checks:evidence.checks}));
})().catch(e=>{console.error(e.message);process.exitCode=1;});
