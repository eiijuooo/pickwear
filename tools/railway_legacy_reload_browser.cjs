// Complements the real held-old-tab record after its selector failure.
// Only the previously verified static bundle is restored; every API uses production.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),base=path.join(root,'tmp/railway-functional-price-release-20261125');
const dir=path.join(base,'legacy-reload-complement');fs.mkdirSync(dir,{recursive:false});
const legacyRoot=path.join(root,'tmp/railway-guidance-release-20261124/dist');
const historical=JSON.parse(fs.readFileSync(path.join(root,'tmp/railway-guidance-release-20261124/checked-frontend.json')));
for(const [file,sha] of Object.entries(historical.assets))assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path.join(legacyRoot,file))).digest('hex'),sha);
const held=JSON.parse(fs.readFileSync(path.join(base,'held-old/verification.json')));
assert.equal(held.transition.status,409);assert(held.transition.body.reload_required);
const origin='https://frontend-production-4a46f225.up.railway.app';
const password=fs.readFileSync(path.join(root,'data/runtime/railway-20261123/demo-access.env'),'utf8').match(/^DEMO_PASSWORD=(.*)$/m)[1];
const ev={user:held.user,scope:'verified old static bundle with live new-price API, then actual reload to production bundle; complements held-old record, not a second price rollover',static_assets:historical.assets,responses:[],checks:[]};
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  const ctx=await browser.newContext({viewport:{width:1600,height:1000},httpCredentials:{username:'viewer',password,origin}});
  await ctx.addInitScript(id=>localStorage.setItem('customer_user_id',id),ev.user);let legacy=true;
  await ctx.route(origin+'/**',r=>{
   const url=new URL(r.request().url()),file=url.pathname==='/'?'index.html':url.pathname.slice(1);
   if(legacy&&r.request().method()==='GET'&&Object.hasOwn(historical.assets,file))return r.fulfill({path:path.join(legacyRoot,file),contentType:file.endsWith('.js')?'application/javascript':file.endsWith('.css')?'text/css':'text/html'});
   return r.continue();
  });
  const page=await ctx.newPage();page.on('response',r=>{if(new URL(r.url()).pathname.startsWith('/api/'))r.json().then(body=>ev.responses.push({status:r.status(),endpoint:new URL(r.url()).pathname,body})).catch(()=>{});});
  const wait=endpoint=>page.waitForResponse(r=>new URL(r.url()).pathname===endpoint,{timeout:30000});
  const board=async()=>{
   await page.locator('.product-grid .card').first().waitFor({timeout:30000});
   let p=wait('/api/personalized-search');await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('cotton fatigue pants wide fit beige');await p;
   const card=page.locator('.product-grid .card').filter({has:page.locator('a[href$="/2383006"]')});await card.waitFor();
   p=wait('/api/budget-set');await card.getByRole('button',{name:'이 옷으로 코디 ↗'}).click();const b=await(await p).json();
   await page.locator('.outfit-grid .card').first().waitFor();return b;
  };
  await page.goto(origin);await board();let p=wait('/api/outfit/swap');
  await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();
  let response=await p;assert.equal(response.status(),409);
  await page.getByText(held.transition.body.error,{exact:false}).first().waitFor();
  await page.screenshot({path:path.join(dir,'legacy-refresh-message.png'),fullPage:true});
  legacy=false;await page.reload();const current=await board();assert.equal(current.catalog_version,'v20261125-0215');
  ev.current_scripts=await page.locator('script[src]').evaluateAll(es=>es.map(e=>e.src));assert(ev.current_scripts.some(s=>s.endsWith('/index-CsPEnAJt.js')));
  p=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();
  response=await p;assert.equal(response.status(),200);const swap=await response.json(),alt=swap.alternatives[0];
  const total=current.sets[0].filter(r=>r.slot!==swap.swap_slot).reduce((s,r)=>s+r.price,0)+alt.price;assert.equal(total,alt.set_total_price);
  await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
  assert((await page.locator('.budget-summary').innerText()).includes(total.toLocaleString('ko-KR')+'원'));
  await page.screenshot({path:path.join(dir,'reloaded-real-production-replacement.png'),fullPage:true});
  assert(ev.responses.every(r=>!r.body.ai?.provider_calls));ev.pass=true;ev.checks.push({name:'visible refresh requirement, real reload fetches current bundle, new-price replacement succeeds',pass:true,total});
 }finally{await browser.close();}
})().catch(e=>{ev.error=String(e.message).replaceAll(password,'[REDACTED]');process.exitCode=1;}).finally(()=>{
 fs.writeFileSync(path.join(dir,'verification.json'),JSON.stringify(ev,null,2));console.log(JSON.stringify({pass:ev.pass,checks:ev.checks,error:ev.error}));
});
