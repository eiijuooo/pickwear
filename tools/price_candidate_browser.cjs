// Actual fixed role images and new Redis/MinIO. No response replay or provider calls.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),base=path.join(root,'tmp/v1-price-preview-20261124');
const phase=process.argv[2];assert(['after','restored'].includes(phase));
const out=path.join(base,'browser-'+phase);fs.mkdirSync(out,{recursive:false});
const password=fs.readFileSync(path.join(base,'private.env'),'utf8').match(/^SITE_PASSWORD=(.*)$/m)[1];
const origin='http://127.0.0.1:19780',expected=phase==='after'?39500:55300;
const ev={phase,scope:'TEST ONLY price candidate; actual HTTP, no response replay',checks:[],http:[]};
const save=()=>fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(ev,null,2));
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  const context=await browser.newContext({viewport:{width:1600,height:1000},httpCredentials:{username:'viewer',password,origin},serviceWorkers:'block'});
  await context.addInitScript(()=>localStorage.setItem('customer_user_id','price-browser-verification'));
  await context.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
  const page=await context.newPage();page.on('response',r=>{
   const p=new URL(r.url()).pathname;if(!p.startsWith('/api/')||p.startsWith('/api/images'))return;
   r.json().then(body=>{ev.http.push({path:p,status:r.status(),body});save();}).catch(()=>{});
  });
  const wait=p=>page.waitForResponse(r=>new URL(r.url()).pathname===p,{timeout:20000});
  await page.goto(origin);await page.locator('.product-grid .card').first().waitFor();
  let pending=wait('/api/personalized-search');await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('cotton fatigue pants regular fit forest');
  const result=await(await pending).json();const item=[...result.similarity_results].find(x=>x.item_id==='2383020');assert(item);
  const card=page.locator('.product-grid .card').filter({has:page.locator('a[href$="/2383020"]')});await card.waitFor();
  assert.equal(item.price,expected);assert((await card.innerText()).includes(expected.toLocaleString('ko-KR')+'원'));
  const date=phase==='after'?'2026. 11. 24.':'2026. 10. 27.';assert((await card.innerText()).includes(date));
  ev.checks.push({name:'actual card price and checked date',pass:true,item_id:item.item_id,price:item.price,date:item.price_checked_at});
  await card.screenshot({path:path.join(out,'price-card.png')});
  pending=wait('/api/budget-set');await card.getByRole('button',{name:'이 옷으로 코디 ↗'}).click();const board=await(await pending).json();
  const rows=board.sets[0],anchor=rows.find(x=>x.locked);assert.equal(anchor.item_id,'2383020');assert.equal(anchor.price,expected);
  const sum=rows.reduce((s,x)=>s+x.price,0);assert.equal(rows[0].set_total_price,sum);
  assert((await page.locator('.budget-summary').innerText()).includes(sum.toLocaleString('ko-KR')+'원'));
  pending=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();
  const swap=await(await pending).json();assert(swap.alternatives.length);const alt=swap.alternatives[0];
  const old=rows.find(x=>x.slot===swap.swap_slot);assert.equal(alt.delta_price,alt.price-old.price);
  await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
  assert.equal(alt.set_total_price,sum+alt.delta_price);assert((await page.locator('.budget-summary').innerText()).includes(alt.set_total_price.toLocaleString('ko-KR')+'원'));
  assert.equal(await page.locator('.outfit-grid .card').filter({has:page.locator('a[href$="/2383020"]')}).locator('.badge').count(),1);
  ev.checks.push({name:'anchor price, outfit sum and real slot replacement',pass:true,anchor:anchor.item_id,before:sum,after:alt.set_total_price,delta:alt.delta_price});
  await page.screenshot({path:path.join(out,'outfit-replaced.png'),fullPage:true});
  assert(ev.http.every(r=>!r.body.ai?.provider_calls));ev.checks.push({name:'observed provider attempts zero',pass:true});
 }finally{await browser.close();}
})().catch(e=>{ev.error=String(e.message).replaceAll(password,'[REDACTED]');process.exitCode=1;}).finally(()=>{save();console.log(JSON.stringify({phase,checks:ev.checks,error:ev.error}));});
