const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const {start}=require('./v1_functional_bridge.cjs');
const ROOT=path.resolve(__dirname,'..'),BASE=path.join(ROOT,'tmp/v1-functional-review-20261124');
const mode=process.argv[2]||'before',dist=path.resolve(process.argv[3]||path.join(ROOT,'tmp/railway-guidance-release-20261124/dist'));
const OUT=path.join(BASE,mode+'-'+Date.now());fs.mkdirSync(OUT);
const ev={mode,dist,at:new Date().toISOString(),scope:'Real Edge/frontend -> HTTP gateway/search/rec -> isolated Redis 7.4; cached A3; injected latency/transport/Redis ACL faults; sample-image store adapter',checks:[],http:[],internal:[],captures:[]};
const record=(name,pass,detail)=>{ev.checks.push({name,pass:!!pass,detail});persist();};
const persist=()=>fs.writeFileSync(path.join(OUT,'verification.json'),JSON.stringify(ev,null,2));
const faults=async body=>{const r=await fetch('http://127.0.0.1:19400/__test/control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});assert(r.ok);};
const until=async(promise,ms=15000)=>Promise.race([promise,new Promise((_,r)=>setTimeout(()=>r(Error('held upstream response did not arrive')),ms))]);
async function main(){
 await faults({});const bridge=await start(dist,ev);
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 ev.browser=browser.version();let page;
 try{
  const ctx=await browser.newContext({viewport:{width:1600,height:1000},deviceScaleFactor:1,serviceWorkers:'block'});
  const user='isolated-functional-'+crypto.randomUUID();ev.user=user;
  await ctx.addInitScript(id=>localStorage.setItem('customer_user_id',id),user);
  await ctx.route('**/*',r=>new URL(r.request().url()).origin===bridge.origin?r.continue():r.abort('blockedbyclient'));
  page=await ctx.newPage();
  const wait=p=>page.waitForResponse(r=>new URL(r.url()).pathname===p,{timeout:20000});
  const capture=async name=>{await page.screenshot({path:path.join(OUT,name+'.png'),fullPage:true,animations:'disabled'});ev.captures.push(name+'.png');persist();};
  const search=async text=>{const r=wait('/api/personalized-search');await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill(text);return(await r).json();};
  const photo=path.join(ROOT,'output/railway-demo-20261204/테스트 바지.png');
  let response=wait('/api/recommend');await page.goto(bridge.origin);await response;await page.locator('.product-grid .card').first().waitFor();
  if(mode==='supplement'||mode==='general-only'){
   await require('./v1_functional_supplement.cjs').run({page,ctx,bridge,ev,record,capture,wait,search,user});return;
  }
  await search('바지');
  let hold=bridge.holdNext('/api/personalized-search');
  await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('카키 바지 주말 산책');await until(hold.observed);
  const pending={heading:await page.locator('.section-title h1').first().innerText(),cards:await page.locator('.product-grid .card').count(),guide:await page.locator('.search-guidance').innerText().catch(()=>''),loading:await page.locator('.loading').count()};
  record('pending changed input does not present previous cards as its result',pending.cards===0,pending);
  await capture('01-pending-search');response=wait('/api/personalized-search');hold.release();const textResult=await(await response).json();ev.textResult=textResult;
  // Previous alternatives must not remain selectable as budget/context changes.
  response=wait('/api/budget-set');await page.getByRole('button',{name:'옷을 고르지 않고 코디 추천받기 →'}).click();const general=await(await response).json();ev.general=general;
  assert(general.sets.length>=2);
  response=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();const firstSwap=await(await response).json();assert(firstSwap.alternatives.length);
  await page.locator('.alternative-grid button').first().waitFor();
  hold=bridge.holdNext('/api/budget-set');await page.getByLabel('예산 원').fill('100000');await until(hold.observed);
  const stale={alternatives:await page.locator('.alternative-grid .card').count(),enabled:await page.locator('.alternative-grid button:not([disabled])').count(),budget:await page.getByLabel('예산 원').inputValue()};
  record('budget change invalidates old replacement actions',stale.enabled===0,stale);await capture('02-stale-alternatives');
  response=wait('/api/budget-set');hold.release();await response;
  response=wait('/api/budget-set');await page.getByLabel('예산 원').fill('200000');await response;
  // A held swap reply, then a budget+set change, must not replace the latest set/pool.
  hold=bridge.holdNext('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();const oldSwap=await until(hold.observed);
  response=wait('/api/budget-set');await page.getByLabel('예산 원').fill('210000');const newerBoard=await(await response).json();
  await page.locator('.set-tabs button').nth(1).click();hold.release();await page.waitForTimeout(200);
  record('late swap cannot leak into a newer board/set',await page.locator('.alternative-grid .card').count()===0&&await page.locator('.set-tabs button').nth(1).getAttribute('aria-pressed')==='true',{stale_request:oldSwap.body.request_id,new_request:newerBoard.request_id});
  if(mode==='before')return;
  await require('./v1_functional_scenarios.cjs').run({page,ctx,bridge,ev,record,capture,wait,search,faults,until,photo,user});
 }catch(e){ev.error=String(e.message);if(page)await page.screenshot({path:path.join(OUT,'failure.png'),fullPage:true}).catch(()=>{});throw e;}
 finally{await faults({});await browser.close();bridge.close();persist();}
}
main().catch(e=>{process.exitCode=1;ev.error=String(e.message);}).finally(()=>{persist();console.log(JSON.stringify({out:OUT,checks:ev.checks.map(({name,pass})=>({name,pass})),error:ev.error}));});
