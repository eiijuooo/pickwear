// Hold the bytes of a real HTTP response across an isolated catalog transition.
// No manufactured responses; the old request is allowed to reach its real backend.
const fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),base=path.join(root,'tmp/v1-price-stability-20261125');
const out=path.join(base,'browser-'+Date.now());fs.mkdirSync(out);
const origin='http://127.0.0.1:19980',old='v20261119-2200',next='v20261125-0215';
const password=fs.readFileSync(path.join(base,'runtime.env'),'utf8').match(/^SITE_PASSWORD=(.*)$/m)[1].trim();
const ev={scope:'real isolated HTTP, real delayed response bytes, real catalog pointers/restarts',responses:[],checks:[]};
function save(){fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(ev,null,2));}
function transition(action,label){cp.execFileSync(path.join(root,'.venv/Scripts/python.exe'),['tools/price_stability_transition.py',action,'--label',label],{cwd:root,timeout:240000,stdio:'pipe'});}
function gate(){let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};}
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 let page;
 try{
  const ctx=await browser.newContext({viewport:{width:1440,height:1000},httpCredentials:{username:'viewer',password,origin},serviceWorkers:'block'});
  await ctx.addInitScript(()=>localStorage.setItem('customer_user_id','isolated-price-race'));
  await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
  page=await ctx.newPage();page.on('response',r=>{const endpoint=new URL(r.url()).pathname;if(endpoint.startsWith('/api/')&&!endpoint.includes('/images'))r.json().then(body=>{ev.responses.push({endpoint,status:r.status(),body});save();}).catch(()=>{});});
  const wait=(endpoint,version)=>page.waitForResponse(async r=>new URL(r.url()).pathname===endpoint&&(!version||(await r.json()).catalog_version===version),{timeout:35000});
  await page.goto(origin);await page.locator('.product-grid .card').first().waitFor();
  const held=gate(),release=gate();let hold=true;
  await page.route('**/api/personalized-search',async route=>{
   if(!hold)return route.continue();hold=false;
   const response=await route.fetch();const body=await response.json();ev.heldSearch=body;held.resolve();await release.promise;
   try{await route.fulfill({response});ev.oldSearchReleased=true;}catch{ev.oldSearchCancelled=true;}
  });
  await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('cotton fatigue pants wide fit beige');await held.promise;
  assert.equal(ev.heldSearch.catalog_version,old);assert.equal(await page.locator('.product-grid .card').count(),0);
  transition('activate','forward-search');
  let pending=wait('/api/personalized-search',next);await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('유니폼브릿지 바지 6만원 이하');
  const search=await(await pending).json();await page.locator('.product-grid .card').first().waitFor();
  const ids=await page.locator('.product-grid .card a[href*="/products/"]').evaluateAll(els=>els.map(e=>e.getAttribute('href')));
  release.resolve();await page.waitForTimeout(800);
  assert.deepEqual(await page.locator('.product-grid .card a[href*="/products/"]').evaluateAll(els=>els.map(e=>e.getAttribute('href'))),ids);
  ev.checks.push({name:'late old search cannot replace current cards or conditions',pass:true,request_id:search.request_id});
  await page.screenshot({path:path.join(out,'late-search.png'),fullPage:true});
  await page.unroute('**/api/personalized-search');
  transition('rollback','rollback-before-swap');
  await page.reload();await page.locator('.product-grid .card').first().waitFor();
  pending=wait('/api/personalized-search',old);await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('cotton fatigue pants wide fit beige');await pending;
  const card=page.locator('.product-grid .card').filter({has:page.locator('a[href$="/2383006"]')});await card.waitFor();
  pending=wait('/api/budget-set',old);await card.getByRole('button',{name:'이 옷으로 코디 ↗'}).click();ev.oldBoard=await(await pending).json();
  await page.locator('.outfit-grid .card').first().waitFor();
  const swapHeld=gate(),swapRelease=gate();let holdSwap=true;
  await page.route('**/api/outfit/swap',async route=>{
   if(!holdSwap)return route.continue();holdSwap=false;const response=await route.fetch();ev.heldSwap=await response.json();swapHeld.resolve();await swapRelease.promise;
   try{await route.fulfill({response});ev.oldSwapReleased=true;}catch{ev.oldSwapCancelled=true;}
  });
  await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();await swapHeld.promise;
  assert.equal(ev.heldSwap.catalog_version,old);transition('activate','forward-swap');
  pending=wait('/api/budget-set',next);await page.getByRole('spinbutton',{name:'예산 원'}).fill('210000');
  const board=await(await pending).json();ev.newBoard=board;await page.locator('.outfit-grid .card').first().waitFor();
  swapRelease.resolve();await page.waitForTimeout(700);assert.equal(await page.locator('.alternative-grid .card').count(),0);
  const anchor=page.locator('.outfit-grid .card').filter({has:page.locator('a[href$="/2383006"]')});await anchor.getByText('55,300원',{exact:true}).waitFor();
  pending=wait('/api/outfit/swap',next);await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();
  const swap=await(await pending).json();const alt=swap.alternatives[0];assert(alt);
  const sum=board.sets[0].filter(r=>r.slot!==swap.swap_slot).reduce((n,r)=>n+r.price,0)+alt.price;assert.equal(sum,alt.set_total_price);
  await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
  assert((await page.locator('.budget-summary').innerText()).includes(sum.toLocaleString('ko-KR')+'원'));
  ev.checks.push({name:'late old swap excluded, fixed item and new total match',pass:true,sum,anchor:'2383006',anchor_price:55300,request_id:swap.request_id});
  await page.screenshot({path:path.join(out,'late-swap.png'),fullPage:true});
  await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.screenshot({path:path.join(out,'390-board.png'),fullPage:true});
  assert(ev.responses.every(r=>!r.body.ai?.provider_calls));
 }catch(e){if(page)await page.screenshot({path:path.join(out,'failure.png'),fullPage:true}).catch(()=>{});throw e;}
 finally{await browser.close();}
})().catch(e=>{ev.error=String(e.message).replaceAll(password,'[REDACTED]');process.exitCode=1;}).finally(()=>{save();console.log(JSON.stringify({out,checks:ev.checks,error:ev.error}));});
