// Full unchanged frontend + isolated real gateway/Redis. No operational writes.
const fs=require('node:fs'),http=require('node:http'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const gateway='http://127.0.0.1:18000',root=path.resolve(__dirname,'..');
const out=path.join(root,'evaluation/reports/v1_storage_browser_'+new Date().toISOString().replace(/[:.]/g,'-'));
fs.mkdirSync(out,{recursive:true});
const evidence={scope:'headless Edge + isolated real gateway/Redis; no supplier calls',requests:[],blocked:[]};
const files=new Map();
for(const name of ['index.html',...fs.readdirSync(path.join(root,'frontend/dist/assets')).map(n=>'assets/'+n)])
 files.set('/'+name,fs.readFileSync(path.join(root,'frontend/dist',name)));
const server=http.createServer((req,res)=>{const name=req.url==='/'?'/index.html':req.url.split('?')[0];
 if(!files.has(name)){res.writeHead(404);return res.end();}
 res.setHeader('Content-Type',name.endsWith('.js')?'text/javascript':name.endsWith('.css')?'text/css':'text/html');res.end(files.get(name));});
let browser;
(async()=>{
 const health=await fetch(gateway+'/health').then(r=>r.json());evidence.health=health;
 assert.equal(health.ai_configuration.ai_disabled,true);
 const personas=await fetch(gateway+'/api/personas').then(r=>r.json());
 const user='browser-isolated-'+Date.now();evidence.user=user;
 const post=async(url,body)=>{const r=await fetch(gateway+url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});assert.equal(r.status,200);return r.json();};
 await post('/api/onboarding',{user_id:user,target_audience:'women',fit_pref:'over'});
 await post('/api/onboarding/select',{user_id:user,persona_scores:personas.default_scores});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const origin='http://127.0.0.1:'+server.address().port;
 browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 const context=await browser.newContext({viewport:{width:1600,height:1000},serviceWorkers:'block'});
 await context.addInitScript(id=>localStorage.setItem('customer_user_id',id),user);
 let delayNext=false,delayed=false;
 await context.route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url());
  if(u.origin!==origin){evidence.blocked.push(u.origin+u.pathname);return route.abort();}
  if(!u.pathname.startsWith('/api/'))return route.continue();
  if(u.pathname.startsWith('/api/images/')&&process.env.V1_TEST_REAL_IMAGES==='1'){
   // Read-only unchanged image objects; preference/recommendation traffic stays isolated.
   const image=await context.request.get('http://127.0.0.1:3000'+u.pathname+u.search);
   return route.fulfill({response:image});
  }
  if(!['/api/personas','/api/recommend','/api/onboarding/select','/api/events'].includes(u.pathname)&&!u.pathname.startsWith('/api/features/')){
   evidence.blocked.push(u.pathname);return route.abort();}
  const row={path:u.pathname,at:Date.now(),method:req.method(),body:req.postDataJSON()};evidence.requests.push(row);
  let response;
  try {response=await context.request.fetch(gateway+u.pathname+u.search,{method:req.method(),data:req.postData()||undefined,headers:{'Content-Type':'application/json'}});}
  catch(error){row.transport_error=String(error);await route.abort().catch(()=>{});return;}
  row.status=response.status();row.response=await response.json();row.end=Date.now();
  if(u.pathname==='/api/recommend'&&delayNext){delayNext=false;delayed=true;row.injected_delay_ms=1500;await new Promise(r=>setTimeout(r,1500));}
  await route.fulfill({response});
 });
 const page=await context.newPage();await page.goto(origin);await page.waitForSelector('.card');
 await page.locator('.taste').click();const slider=page.locator('.persona-range input').first();await slider.waitFor();
 await slider.focus();evidence.input_times=[Date.now()];await page.keyboard.press('ArrowRight');
 evidence.input_times.push(Date.now());await page.keyboard.press('ArrowRight');
 const final=await page.locator('.persona-range input').evaluateAll(nodes=>nodes.map(n=>Number(n.value)));
 await page.waitForTimeout(1800);
 assert.equal(await slider.evaluate(n=>document.activeElement===n),true);
 const saves=evidence.requests.filter(r=>r.path==='/api/onboarding/select');assert.equal(saves.length,1);
 evidence.last_values=final;evidence.debounce_ms=saves[0].at-evidence.input_times[1];
 const features=await fetch(gateway+'/api/features/'+user).then(r=>r.json());evidence.features=features;
 assert.equal(features.features.preferences.target_audience,'women');
 assert.equal(features.features.preferences.preferred_fit,'over');
 assert.deepEqual(features.features.persona_scores,Object.fromEntries(Object.entries(saves[0].response.persona_scores).filter(([,v])=>v>0)));
 assert.ok(evidence.debounce_ms>=390,'400ms debounce with scheduler tolerance');
 await page.reload();await page.waitForSelector('.card');await page.locator('.taste').click();
 await page.waitForTimeout(300);
 const restored=await page.locator('.persona-range input').evaluateAll(nodes=>nodes.map(n=>Number(n.value)));
 assert.deepEqual(restored,final);evidence.restored=restored;
 delayNext=true;await slider.focus();await page.keyboard.press('ArrowRight');
 for(let n=0;n<60&&!delayed;n++)await page.waitForTimeout(50);
 assert.ok(delayed,'old real recommendation response delayed');
 await page.keyboard.press('ArrowRight');const raceFinal=await slider.inputValue();
 await page.waitForTimeout(2600);
 const recs=evidence.requests.filter(r=>r.path==='/api/recommend');
 assert.deepEqual(await page.locator('.product-grid h3').allTextContents(),recs.at(-1).response.recommendations.map(i=>i.name));
 assert.equal(await slider.evaluate(n=>document.activeElement===n),true);
 evidence.race={final:raceFinal,old_request_id:recs.find(r=>r.injected_delay_ms)?.response.request_id,new_request_id:recs.at(-1).response.request_id,pass:true};
 await page.reload();await page.waitForSelector('.card');await page.locator('.taste').click();
 assert.equal(await slider.inputValue(),raceFinal);
 await page.screenshot({path:path.join(out,'restored.png'),fullPage:true});
 evidence.pass=true;
})().catch(e=>{evidence.error=String(e.stack);process.exitCode=1;}).finally(async()=>{
 fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(evidence,null,2));
 if(browser)await browser.close();server.close();console.log(out);console.log(evidence.error||'passed');
});
