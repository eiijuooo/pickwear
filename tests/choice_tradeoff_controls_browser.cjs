// Browser regression for changed controls only; no API calls or fabricated human answers.
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ROOT=path.resolve(__dirname,'..'),ORIGIN='http://127.0.0.1:19681',URL=ORIGIN+'/tradeoffs-refined-20261127/index.html';
const OUT=path.join(ROOT,'tmp/v1-environment-review-20261127','controls-'+Date.now());fs.mkdirSync(OUT);
const data=JSON.parse(fs.readFileSync(path.join(ROOT,'output/v1-choice-preview-20261125/tradeoffs-refined-20261127/data.json'),'utf8'));
const evidence={url:URL,scope:'Static response comparison; no human evaluation',checks:[],errors:[],requests:[]};
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{
 for(const width of [1440,390]){
  const ctx=await browser.newContext({viewport:{width,height:width===390?844:1000}}),page=await ctx.newPage();
  await ctx.route('**/*',r=>r.request().url().startsWith(ORIGIN+'/')?r.continue():r.abort());
  page.on('request',r=>evidence.requests.push({method:r.method(),url:r.url()}));page.on('pageerror',e=>evidence.errors.push(e.message));
  const shot=async name=>{await page.locator('img:visible').evaluateAll(xs=>Promise.all(xs.map(i=>{i.loading='eager';return i.decode().catch(()=>null);})));assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await page.screenshot({path:path.join(OUT,name+'-'+width+'.png'),fullPage:true});};
  await page.goto(URL);await page.locator('#photo-goal').waitFor();assert(await page.locator('#photo-results').isHidden());assert(await page.locator('#show-photo').isDisabled());assert.equal(await page.locator('#long').inputValue(),'no');await shot('initial');
  await page.locator('#photo-goal').selectOption('fit');assert(await page.locator('#photo-results').isHidden());await page.locator('#show-photo').click();assert(await page.locator('#photo-results').isVisible());assert((await page.locator('#photo-goal-status').innerText()).includes('핏'));
  await page.locator('#cap').selectOption('100000');const p=data.photo.find(p=>p.id==='100000');for(const [key,v]of Object.entries(p.variants))assert.deepEqual(await page.locator(`[data-photo-method="${key}"] .product`).evaluateAll(xs=>xs.map(x=>x.dataset.itemId)),v.rows.map(r=>r.item_id));await shot('explicit-price-cap');
  await page.locator('#photo-goal').selectOption('color');assert(await page.locator('#photo-results').isHidden());await page.locator('#show-photo').click();assert((await page.locator('#photo-goal-status').innerText()).includes('첫 판단과 구분'));
  await page.locator('#outfit-tab').click();await page.locator('#case').selectOption('1734014-value');await page.locator('[data-set="1"]').click();const base=data.outfits.find(c=>c.id==='1734014-value').bases.top_first.sets[1];
  const ids=method=>page.locator(`[data-order="${method}"] [data-alt-id]`).evaluateAll(xs=>xs.map(x=>x.dataset.altId));
  for(const method of ['current','long_first'])assert.deepEqual(await ids(method),base.orders.current.map(a=>a.item_id));assert(await page.locator('#clear-long').isHidden());
  await page.locator('#long').selectOption('yes');assert.deepEqual(await ids('long_first'),base.orders.long_first.map(a=>a.item_id));assert.equal(await page.locator('[data-set="1"]').getAttribute('aria-pressed'),'true');
  await page.locator('[data-order="long_first"] [data-alt="4672712"]').click();assert((await page.locator('#swap-status').innerText()).includes('+9,000원'));assert.equal(await page.locator('#board .total').getAttribute('data-total'),'198900');assert((await page.locator('#availability').innerText()).includes('아우터가 없습니다'));await shot('higher-cost-long-shirt');
  await page.locator('#clear-long').click();assert.equal(await page.locator('#long').inputValue(),'no');assert.equal(await page.locator('#long').evaluate(e=>e===document.activeElement),true);assert.equal(await page.locator('.swap-note').count(),0);assert.equal(await page.locator('#board .total').getAttribute('data-total'),String(base.total));for(const method of ['current','long_first'])assert.deepEqual(await ids(method),base.orders.current.map(a=>a.item_id));await shot('disabled-original-order');
  await page.locator('#basis').selectOption('current');assert.equal(await page.locator('[data-alt]').count(),0);assert((await page.locator('#availability').innerText()).includes('상의가 없어'));assert((await page.locator('#availability').innerText()).includes('실제 고객 화면'));await shot('no-top');
  await page.locator('#basis').selectOption('top_first');await page.locator('#case').selectOption('1734014-quality');await page.locator('#long').selectOption('yes');const c=data.outfits.find(c=>c.id==='1734014-quality').bases.top_first.sets[0];assert.equal(c.orders.current[0].item_id,c.orders.long_first[0].item_id);assert.equal(await page.locator('[data-order="long_first"] [data-alt]').first().getAttribute('data-alt'),'3487595');
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('pw-choice-tradeoffs-20261127-answers')||'[]').length),0);
  evidence.checks.push({width,criterionBeforeResults:true,explicitLongOptIn:true,disableRestoresSameSet:true,priceCeiling:true,expensiveAlternative:198900,noTopNotice:true,alreadyFirstUnchanged:true,humanAnswers:0});await ctx.close();
 }
 assert.deepEqual(evidence.errors,[]);assert(evidence.requests.every(r=>r.method==='GET'&&!r.url.includes('/api/')));
}finally{await browser.close();fs.writeFileSync(path.join(OUT,'verification.json'),JSON.stringify(evidence,null,2));}console.log(JSON.stringify({out:OUT,checks:evidence.checks}));})().catch(e=>{fs.writeFileSync(path.join(OUT,'failure.txt'),e.stack);console.error(e.message);process.exitCode=1;});
