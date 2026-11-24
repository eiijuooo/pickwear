// Hold an actual HTTPS tab across publication; never replay API responses.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),base=path.join(root,'tmp/railway-functional-price-release-20261125');
const mode=process.argv[2];assert(['old','new'].includes(mode));
const dir=path.join(base,'held-'+mode);fs.mkdirSync(dir,{recursive:false});
const origin='https://frontend-production-4a46f225.up.railway.app';
const password=fs.readFileSync(path.join(root,'data/runtime/railway-20261123/demo-access.env'),'utf8').match(/^DEMO_PASSWORD=(.*)$/m)[1];
const ev={mode,user:'price-release-'+crypto.randomUUID(),scope:'actual HTTPS tab held across code/price publication',responses:[],checks:[]};
const save=()=>fs.writeFileSync(path.join(dir,'verification.json'),JSON.stringify(ev,null,2));
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const baseline=JSON.parse(fs.readFileSync(path.join(base,'pre-deploy.json')));
 assert.equal(baseline.photo_cache.usage.embedding.effective_remaining,0);
 assert.equal(baseline.photo_cache.usage.generation.effective_remaining,0);
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 let page;
 try{
  const ctx=await browser.newContext({viewport:{width:1600,height:1000},httpCredentials:{username:'viewer',password,origin},serviceWorkers:'block'});
  await ctx.addInitScript(id=>localStorage.setItem('customer_user_id',id),ev.user);
  await ctx.route('**/*',route=>{
   const r=route.request(),u=new URL(r.url());
   if(r.method()==='GET'&&(u.origin===origin||['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname)))return route.continue();
   if(r.method()==='POST'&&u.origin===origin){const b=r.postDataJSON();
    if(b?.user_id===ev.user&&!b.image_base64&&!b.description&&['/api/personalized-search','/api/events','/api/onboarding/select','/api/budget-set','/api/outfit/swap'].includes(u.pathname))return route.continue();}
   return route.abort();
  });
  page=await ctx.newPage();page.on('response',r=>{
   const endpoint=new URL(r.url()).pathname;if(!endpoint.startsWith('/api/')||endpoint.startsWith('/api/images'))return;
   r.json().then(body=>{ev.responses.push({at:new Date().toISOString(),endpoint,status:r.status(),body});save();}).catch(()=>{});
  });
  const wait=endpoint=>page.waitForResponse(r=>new URL(r.url()).pathname===endpoint,{timeout:30000});
  const openBoard=async()=>{
   await page.goto(origin);await page.locator('.product-grid .card').first().waitFor({timeout:30000});
   let p=wait('/api/personalized-search');await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('cotton fatigue pants wide fit beige');
   const search=await(await p).json();assert.equal(search.ai.provider_calls,0);
   const card=page.locator('.product-grid .card').filter({has:page.locator('a[href$="/2383006"]')});await card.waitFor();
   p=wait('/api/budget-set');await card.getByRole('button',{name:'이 옷으로 코디 ↗'}).click();
   const board=await(await p).json();assert(board.sets?.length);await page.locator('.outfit-grid .card').first().waitFor();return board;
  };
  ev.before=await openBoard();assert.equal(ev.before.catalog_version,'v20261119-2200');
  ev.loadedScripts=await page.locator('script[src]').evaluateAll(es=>es.map(e=>e.src));
  let p=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();
  ev.beforeSwap=await(await p).json();assert(ev.beforeSwap.alternatives.length);
  await page.locator('.alternatives').getByRole('button',{name:'더 보기',exact:true}).waitFor();
  await page.screenshot({path:path.join(dir,'before-price.png'),fullPage:true});
  fs.writeFileSync(path.join(dir,'ready.json'),JSON.stringify({at:new Date().toISOString(),user:ev.user,loadedScripts:ev.loadedScripts}));save();
  console.log(JSON.stringify({mode,ready:true}));
  const marker=path.join(base,'price-live.json');const deadline=Date.now()+3*60*60*1000;
  while(!fs.existsSync(marker)){assert(Date.now()<deadline,'publication not signalled');if(fs.existsSync(path.join(base,'stop-browsers')))return;await sleep(1500);}
  const expected=JSON.parse(fs.readFileSync(marker));
  const refresh=mode==='new'?wait('/api/budget-set'):null;
  p=wait('/api/outfit/swap');await page.locator('.alternatives').getByRole('button',{name:'더 보기',exact:true}).click();
  const response=await p;ev.transition={status:response.status(),body:await response.json()};
  let board;
  if(mode==='old'){
   assert.equal(response.status(),409);assert(ev.transition.body.reload_required);
   await page.getByText('상품 가격이 갱신되었습니다. 새로고침한 뒤 다시 교체해 주세요.',{exact:true}).waitFor();
   await page.screenshot({path:path.join(dir,'refresh-required.png'),fullPage:true});
   ev.checks.push({name:'old JS cannot receive mixed-price alternatives; refresh message visible',pass:true});
   board=await openBoard();
  }else{
   assert.equal(response.status(),200);board=await(await refresh).json();
   assert.equal(await page.locator('.alternative-grid .card').count(),0);
   ev.checks.push({name:'new JS discards old alternatives and reloads board on version change',pass:true});
  }
  assert.equal(board.catalog_version,expected.version);ev.after=board;
  const rows=board.sets[0],anchor=rows.find(r=>r.locked);assert.equal(anchor.item_id,'2383006');assert.equal(anchor.price,expected.anchor_price);
  const card=page.locator('.outfit-grid .card').filter({has:page.locator('a[href$="/2383006"]')});
  await card.getByText(expected.anchor_price.toLocaleString('ko-KR')+'원',{exact:true}).waitFor();
  p=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();
  const swap=await(await p).json();assert.equal(swap.catalog_version,expected.version);assert(swap.alternatives.length);ev.afterSwap=swap;
  const alt=swap.alternatives[0],sum=rows.filter(r=>r.slot!==swap.swap_slot).reduce((s,r)=>s+r.price,0)+alt.price;
  assert.equal(sum,alt.set_total_price);
  await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
  assert((await page.locator('.budget-summary').innerText()).includes(sum.toLocaleString('ko-KR')+'원'));
  ev.checks.push({name:'new-price anchor and swap sum match real item prices',pass:true,anchor:anchor.item_id,anchor_price:anchor.price,sum,delta:alt.delta_price});
  await page.screenshot({path:path.join(dir,'new-price-replaced.png'),fullPage:true});
  assert(ev.responses.every(r=>!r.body.ai?.provider_calls));ev.pass=true;
 }catch(e){if(page)await page.screenshot({path:path.join(dir,'failure.png'),fullPage:true}).catch(()=>{});throw e;}
 finally{await browser.close();}
})().catch(e=>{ev.error=String(e.message).replaceAll(password,'[REDACTED]');process.exitCode=1;}).finally(()=>{save();console.log(JSON.stringify({mode,pass:ev.pass,checks:ev.checks,error:ev.error}));});
