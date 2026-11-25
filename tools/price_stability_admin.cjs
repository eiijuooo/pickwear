// Read-only real HTTPS evaluation provenance; no execution buttons or provider calls.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),out=path.join(root,'tmp/v1-price-stability-20261125','admin-'+Date.now());
fs.mkdirSync(out,{recursive:true});
const origin='https://dashboard-production-c9bab703.up.railway.app';
const password=fs.readFileSync(path.join(root,'data/runtime/railway-20261123/dashboard-access.env'),'utf8').match(/^DASHBOARD_SITE_PASSWORD=(.*)$/m)[1].trim();
const ev={at:new Date().toISOString(),scope:'actual HTTPS browser; metrics tab read only'};
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try {
  const ctx=await browser.newContext({httpCredentials:{username:'operator',password,origin},viewport:{width:1600,height:1100},serviceWorkers:'block'});
  const page=await ctx.newPage();await page.goto(origin,{waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:'지표',exact:true}).click();
  const panel=page.getByRole('tabpanel').filter({visible:true});
  await panel.getByText('평가와 현재 카탈로그가 다릅니다.',{exact:true}).first().waitFor({timeout:45000});
  ev.visibleText=await panel.innerText();
  ev.checks={old_evaluation:ev.visibleText.includes('평가 버전 v20261119-2200'),current_catalog:ev.visibleText.includes('현재 v20261125-0215'),mismatch_warning:ev.visibleText.includes('평가와 현재 카탈로그가 다릅니다.')};
  assert(Object.values(ev.checks).every(Boolean));
  await page.screenshot({path:path.join(out,'evaluation-provenance.png'),fullPage:true});
 } finally { await browser.close(); }
})().catch(e=>{ev.error=String(e.message).replaceAll(password,'[REDACTED]');process.exitCode=1;})
.finally(()=>{fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(ev,null,2));console.log(JSON.stringify({out,checks:ev.checks,error:ev.error}));});
