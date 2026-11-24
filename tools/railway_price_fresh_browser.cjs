// Actual new browser profile after publication; no API response replay.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),base=path.join(root,'tmp/railway-functional-price-release-20261125');
const dir=path.join(base,'fresh-price-browser-'+(process.argv[2]||'r1'));fs.mkdirSync(dir,{recursive:false});
const expected=JSON.parse(fs.readFileSync(path.join(base,'price-live.json')));
const origin='https://frontend-production-4a46f225.up.railway.app';
const password=fs.readFileSync(path.join(root,'data/runtime/railway-20261123/demo-access.env'),'utf8').match(/^DEMO_PASSWORD=(.*)$/m)[1];
const ev={user:'price-fresh-'+crypto.randomUUID(),scope:'new profile actual HTTPS after price publication',responses:[],checks:[]};
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 let page;
 try{
  const ctx=await browser.newContext({viewport:{width:1600,height:1000},httpCredentials:{username:'viewer',password,origin}});
  await ctx.addInitScript(id=>localStorage.setItem('customer_user_id',id),ev.user);
  page=await ctx.newPage();
  page.on('response',r=>{
   const endpoint=new URL(r.url()).pathname;
   if(endpoint.startsWith('/api/')&&!endpoint.startsWith('/api/images'))r.json().then(body=>ev.responses.push({endpoint,status:r.status(),body})).catch(()=>{});
  });
  const wait=endpoint=>page.waitForResponse(r=>new URL(r.url()).pathname===endpoint,{timeout:30000});
  await page.goto(origin);await page.locator('.product-grid .card').first().waitFor({timeout:30000});
  let pending=wait('/api/personalized-search');await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('유니폼브릿지 바지 6만원 이하');
  const search=await(await pending).json();assert.equal(search.catalog_version,expected.version);assert.equal(search.ai.provider_calls,0);
  assert(search.results.every(r=>r.price<=60000));assert(search.results.some(r=>r.item_id==='2383006'));
  const card=page.locator('.product-grid .card').filter({has:page.locator('a[href$="/2383006"]')});await card.waitFor();
  await card.getByText('55,300원',{exact:true}).waitFor();assert((await card.innerText()).includes('2026. 11. 25.'));
  await page.waitForFunction(()=>{const i=document.querySelector('.product-grid img');return i?.complete&&i.naturalWidth>0;});
  await page.screenshot({path:path.join(dir,'price-filter-and-date.png'),fullPage:true});
  pending=wait('/api/budget-set');await card.getByRole('button',{name:'이 옷으로 코디 ↗'}).click();
  const board=await(await pending).json();assert.equal(board.catalog_version,expected.version);
  await page.locator('.outfit-grid .card').first().waitFor();const rows=board.sets[0];
  const anchor=rows.find(r=>r.locked);assert.equal(anchor.item_id,'2383006');assert.equal(anchor.price,55300);
  pending=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();
  const swap=await(await pending).json();assert.equal(swap.catalog_version,expected.version);
  const alt=swap.alternatives[0],total=rows.filter(r=>r.slot!==swap.swap_slot).reduce((s,r)=>s+r.price,0)+alt.price;
  assert.equal(total,alt.set_total_price);await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
  const summary=await page.locator('.budget-summary').innerText();assert(summary.includes(total.toLocaleString('ko-KR')+'원'));
  assert(summary.includes((200000-total).toLocaleString('ko-KR')+'원'));
  for(const img of await page.locator('.outfit-grid img').all())await img.scrollIntoViewIfNeeded();
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('.outfit-grid img')).every(i=>i.complete&&i.naturalWidth>0));
  await page.screenshot({path:path.join(dir,'new-price-outfit-replaced.png'),fullPage:true});
  ev.checks.push({name:'new tab prices, dates, filter, fixed outfit and replaced sum',pass:true,anchor:anchor.item_id,price:anchor.price,total,remaining:200000-total});
  assert(ev.responses.every(r=>r.status===200&&!r.body.ai?.provider_calls));ev.pass=true;
 }catch(e){if(page)await page.screenshot({path:path.join(dir,'failure.png'),fullPage:true}).catch(()=>{});throw e;}
 finally{await browser.close();}
})().catch(e=>{ev.error=String(e.message).replaceAll(password,'[REDACTED]');process.exitCode=1;}).finally(()=>{
 fs.writeFileSync(path.join(dir,'verification.json'),JSON.stringify(ev,null,2));console.log(JSON.stringify({pass:ev.pass,checks:ev.checks,error:ev.error}));
});
