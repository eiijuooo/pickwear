// Actual isolated API only. No response replay, outside origin, or generation routes.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const ROOT=path.resolve(__dirname,'..'),ORIGIN=process.argv[2]||'http://127.0.0.1:19683',LABEL=process.argv[3]||'before';
const OUT=path.join(ROOT,'tmp/v1-combined-search-20261127',LABEL+'-browser-'+Date.now());fs.mkdirSync(OUT);
const password=fs.readFileSync(path.join(ROOT,'tmp/v1-demo-polish-20261126/frontend.env'),'utf8').split(/\r?\n/).find(s=>s.startsWith('SITE_PASSWORD=')).slice(14);
const PHOTO=path.join(ROOT,'output/railway-demo-20261204/테스트 바지.png');
const cases=[['price','이런 바지 중 6만원 이하'],['black','모양은 비슷하게, 색은 검정으로'],['exclude','카키는 빼고 주말에 편하게 입을 바지']];
const evidence={origin:ORIGIN,label:LABEL,scope:'Actual isolated nginx/API; zero provider allowance; no human evaluator',responses:[],screens:[],checks:[]};
const save=()=>fs.writeFileSync(path.join(OUT,'verification.json'),JSON.stringify(evidence,null,2));
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{
 const ctx=await browser.newContext({viewport:{width:1440,height:1000},httpCredentials:{username:'viewer',password},serviceWorkers:'block'});
 await ctx.addInitScript(()=>localStorage.setItem('customer_user_id','combined-browser-20261127'));
 await ctx.route('**/*',r=>{const u=new URL(r.request().url());if(u.origin!==ORIGIN)return r.abort();if(['/api/onboarding','/api/explain-results'].includes(u.pathname))return r.abort();return r.continue();});
 const page=await ctx.newPage();page.setDefaultTimeout(20000);
 const shoot=async name=>{await page.locator('img:visible').evaluateAll(xs=>Promise.all(xs.map(i=>{i.loading='eager';return i.decode().catch(()=>null);})));evidence.screens.push({name,placeholders:await page.locator('.placeholder').count()});await page.screenshot({path:path.join(OUT,name+'.png'),fullPage:true});};
 const wait=()=>{const p=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/personalized-search');p.catch(()=>{});return p;};
 const receive=async(id,promise)=>{const r=await promise,b=await r.json();assert.equal(r.status(),200);assert.equal(b.catalog_version,'v20261125-0215');assert.equal(b.ai.provider_calls,0);await page.waitForFunction(()=>!document.querySelector('.loading'));evidence.responses.push({id,status:r.status(),body:b});save();return b;};
 const search=async(id,text)=>{const next=wait();await page.getByLabel('찾고 싶은 옷',{exact:true}).fill(text);return receive(id,next);};
 await page.goto(ORIGIN);await page.locator('.demo-item').first().waitFor();let next=wait();await page.getByLabel('사진 올리기').setInputFiles(PHOTO);await receive('photo',next);await page.getByRole('button',{name:'유사도순',exact:true}).click();
 for(const [id,query]of cases){
  const combined=await search(id+'-combined',query);assert.equal(combined.search_mode,'keyword');assert(await page.getByText('사진은 이번 결과에 반영되지 않았어요. 검색어로만 찾았어요.',{exact:true}).isVisible());
  const detail=page.locator('details.conditions');if(!(await detail.getAttribute('open')))await detail.locator('summary').click();
  evidence.checks.push({case:id,photoOmissionVisible:true,conditionText:await page.locator('.compact-conditions').innerText()});
  if(id==='price')assert(combined.similarity_results.every(x=>x.price<=60000));
  await shoot(id+'-combined-1440');await page.setViewportSize({width:390,height:844});await shoot(id+'-combined-390');assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await page.setViewportSize({width:1440,height:1000});
  next=wait();await page.getByRole('button',{name:'사진 제거',exact:true}).click();const text=await receive(id+'-text',next);assert.equal(await page.getByLabel('찾고 싶은 옷',{exact:true}).inputValue(),query);assert.deepEqual(text.similarity_results.map(x=>[x.item_id,x.price,x.score]),combined.similarity_results.map(x=>[x.item_id,x.price,x.score]));
  if(id!=='exclude'){next=wait();await page.getByLabel('사진 올리기').setInputFiles(PHOTO);await receive(id+'-combined-repeat',next);}
 }
 const empty=await search('empty','바지 1원 이하');assert.equal(empty.results.length,0);assert.equal(await page.locator('.demo-item').count(),0);assert(await page.getByText(/맞는 옷을 찾지 못했어요/).isVisible());await shoot('empty');
 const retry=await search('keyword-recovery','바지');assert(retry.results.length);assert(await page.locator('.demo-item').count());evidence.checks.push({emptyClearsCards:true,keywordRecovery:true});
 await search('cached-control-text','카키 바지 주말 산책');next=wait();await page.getByLabel('사진 올리기').setInputFiles(PHOTO);const control=await receive('cached-control-combined',next);const q4=control.trace.find(t=>t.stage==='Q4');assert.deepEqual(q4.vector_inputs,['text','image']);assert.equal(q4.source,'cache');await shoot('cached-control');
 if(LABEL==='after'){await search('exclude-final',cases[2][1]);assert(await page.getByText(/색 제외 조건은 적용되지 않았어요/).isVisible());evidence.checks.push({unsupportedExclusionVisible:true});}
 evidence.pass=true;await ctx.close();
}catch(e){evidence.error=e.message;throw e;}finally{await browser.close();save();}console.log(JSON.stringify({out:OUT,pass:evidence.pass,checks:evidence.checks}));})().catch(e=>{console.error(e.message);process.exitCode=1;});
