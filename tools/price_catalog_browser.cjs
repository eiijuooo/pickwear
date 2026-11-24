// Actual isolated role-image HTTP: catalog changes while an outfit stays open.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),cp=require('node:child_process');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),out=path.join(root,'tmp/v1-price-review-20261125');
const mode=process.argv[2];assert(['before-fix','after-fix'].includes(mode));
const runId=process.argv[3]||mode;assert(/^[a-z0-9-]+$/.test(runId));
const dir=path.join(out,'browser-'+runId);fs.mkdirSync(dir,{recursive:false});
const origin='http://127.0.0.1:19880';
const password=fs.readFileSync(path.join(out,'private.env'),'utf8').match(/^SITE_PASSWORD=(.*)$/m)[1];
const ev={mode,scope:'real HTTP and role /state transition; AI OFF; no replay',responses:[],checks:[]};
function save(){fs.writeFileSync(path.join(dir,'verification.json'),JSON.stringify(ev,null,2));}
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  const ctx=await browser.newContext({viewport:{width:1600,height:1000},httpCredentials:{username:'viewer',password,origin},serviceWorkers:'block'});
  await ctx.addInitScript(id=>localStorage.setItem('customer_user_id',id),'price-transition-'+mode);
  await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
  const page=await ctx.newPage();page.on('response',r=>{
   const endpoint=new URL(r.url()).pathname;if(!endpoint.startsWith('/api/')||endpoint.startsWith('/api/images'))return;
   r.json().then(body=>{ev.responses.push({endpoint,status:r.status(),body});save();}).catch(()=>{});
  });
  const wait=endpoint=>page.waitForResponse(r=>new URL(r.url()).pathname===endpoint,{timeout:25000});
  await page.goto(origin);await page.locator('.product-grid .card').first().waitFor();
  let pending=wait('/api/personalized-search');await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('cotton fatigue pants wide fit beige');
  const search=await(await pending).json();assert.equal(search.catalog_version,'v20261119-2200');
  const card=page.locator('.product-grid .card').filter({has:page.locator('a[href$="/2383006"]')});await card.waitFor();
  assert((await card.innerText()).includes('63,200원'));
  pending=wait('/api/budget-set');await card.getByRole('button',{name:'이 옷으로 코디 ↗'}).click();
  const before=await(await pending).json();assert.equal(before.catalog_version,'v20261119-2200');
  await page.locator('.outfit-grid .card').first().waitFor();
  pending=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();
  const oldSwap=await(await pending).json();assert.equal(oldSwap.catalog_version,before.catalog_version);
  await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().waitFor();
  ev.before={board:before,swap:oldSwap};await page.screenshot({path:path.join(dir,'old-price-alternatives.png'),fullPage:true});save();
  cp.execFileSync(path.join(root,'.venv/Scripts/python.exe'),['tools/price_role_validation.py','activate','--label','transition-'+runId],{cwd:root,timeout:180000,stdio:'pipe'});
  const refreshed=mode==='after-fix'?wait('/api/budget-set'):null;
  pending=wait('/api/outfit/swap');await page.locator('.alternatives').getByRole('button',{name:'더 보기',exact:true}).click();
  const newSwap=await(await pending).json();assert.equal(newSwap.catalog_version,'v20261125-0215');
  ev.newSwap=newSwap;
  if(mode==='before-fix'){
   const anchor=page.locator('.outfit-grid .card').filter({has:page.locator('a[href$="/2383006"]')});
   ev.defect={old_board_catalog:before.catalog_version,new_swap_catalog:newSwap.catalog_version,
    anchor_still_old_price:(await anchor.innerText()).includes('63,200원'),new_alternatives_visible:await page.locator('.alternative-grid .card').count()};
   assert(ev.defect.anchor_still_old_price);assert(ev.defect.new_alternatives_visible>0);
   const replacement=newSwap.alternatives[0];
   await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
   const oldRows=before.sets[0];const mixedSum=oldRows.filter(r=>r.slot!==newSwap.swap_slot).reduce((a,r)=>a+r.price,0)+replacement.price;
   ev.defect.mixed_displayed_item_sum=mixedSum;ev.defect.server_new_catalog_total=replacement.set_total_price;
   ev.defect.total_mismatch=mixedSum!==replacement.set_total_price;
   assert(ev.defect.total_mismatch);await page.screenshot({path:path.join(dir,'reproduced-mixed-price.png'),fullPage:true});
  }else{
   const board=await(await refreshed).json();assert.equal(board.catalog_version,newSwap.catalog_version);
   const anchor=page.locator('.outfit-grid .card').filter({has:page.locator('a[href$="/2383006"]')});
   await anchor.getByText('55,300원',{exact:true}).waitFor();
   assert.equal(await page.locator('.alternative-grid .card').count(),0);
   await page.getByRole('status').filter({hasText:'상품 정보'}).waitFor();
   pending=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();
   const swap=await(await pending).json();assert.equal(swap.catalog_version,board.catalog_version);assert(swap.alternatives.length);
   const alt=swap.alternatives[0],rows=board.sets[0],sum=rows.filter(r=>r.slot!==swap.swap_slot).reduce((s,r)=>s+r.price,0)+alt.price;
   assert.equal(sum,alt.set_total_price);
   await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
   assert((await page.locator('.budget-summary').innerText()).includes(sum.toLocaleString('ko-KR')+'원'));
   assert((await anchor.innerText()).includes('55,300원'));
   ev.checks.push({name:'catalog mismatch invalidates old board and alternatives, refreshes then swaps',pass:true,
     anchor:'2383006',anchor_price:55300,sum,delta:alt.delta_price});
   await page.screenshot({path:path.join(dir,'new-price-replaced.png'),fullPage:true});
   await page.setViewportSize({width:390,height:844});
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   await page.screenshot({path:path.join(dir,'390-price-board.png'),fullPage:true});
  }
  assert(ev.responses.every(r=>!r.body.ai?.provider_calls));
 }finally{await browser.close();}
})().catch(e=>{ev.error=String(e.message).replaceAll(password,'[REDACTED]');process.exitCode=1;}).finally(()=>{save();console.log(JSON.stringify({mode,defect:ev.defect,checks:ev.checks,error:ev.error}));});
