// Read-only external authorization boundary and current evaluation display.
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const ROOT=path.resolve(__dirname,'..'),OUT=path.join(ROOT,'tmp/v1-functional-review-20261124','admin-'+Date.now());fs.mkdirSync(OUT);
const customer='https://frontend-production-4a46f225.up.railway.app',admin='https://dashboard-production-c9bab703.up.railway.app';
function secret(file,key){return fs.readFileSync(path.join(ROOT,'data/runtime/railway-20261123',file),'utf8').split(/\r?\n/).find(l=>l.startsWith(key+'=')).slice(key.length+1);}
const ev={at:new Date().toISOString(),scope:'read only: no execution/AI buttons',checks:[]};
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  const guest=await browser.newContext();ev.checks.push({name:'anonymous admin blocked',pass:(await guest.request.get(admin)).status()===401});await guest.close();
  const viewer=await browser.newContext({httpCredentials:{username:'viewer',password:secret('demo-access.env','DEMO_PASSWORD')}});
  const blocked=await viewer.request.get(customer+'/api/admin/stats');ev.checks.push({name:'customer admin API blocked',pass:blocked.status()===404,status:blocked.status()});
  ev.checks.push({name:'viewer cannot authenticate on admin',pass:(await viewer.request.get(admin)).status()===401});await viewer.close();
  const operator=await browser.newContext({httpCredentials:{username:'operator',password:secret('dashboard-access.env','DASHBOARD_SITE_PASSWORD'),origin:admin},viewport:{width:1600,height:1050},serviceWorkers:'block'});
  const page=await operator.newPage();await page.goto(admin,{waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:'지표',exact:true}).click();
  const panel=page.getByRole('tabpanel').filter({visible:true});
  const report=panel.getByText(/ab-20261119-134004-7e7b7449/).first();await report.waitFor({timeout:45000});
  ev.report=await report.innerText();ev.metrics=await panel.getByTestId('stMetricValue').allTextContents();
  ev.checks.push({name:'actual current catalog evaluation shown',pass:ev.report.includes('v20261119-2200'),report:ev.report});
  await page.screenshot({path:path.join(OUT,'metrics.png'),fullPage:true,animations:'disabled'});
 }finally{await browser.close();}
})().catch(e=>{ev.error=String(e.message).slice(0,500);process.exitCode=1;}).finally(()=>{fs.writeFileSync(path.join(OUT,'verification.json'),JSON.stringify(ev,null,2));console.log(JSON.stringify({out:OUT,...ev}));});
