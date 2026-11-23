// One real photo upload in AI OFF. This cannot certify A3/similarity quality.
const fs=require('node:fs'),path=require('node:path');
const { chromium }=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),origin='https://frontend-production-4a46f225.up.railway.app';
const photo=process.argv[2];if(!photo||!fs.existsSync(photo))throw Error('Existing test photograph path required');
const values=Object.fromEntries(fs.readFileSync(path.join(root,'data/runtime/railway-20261123/.env'),'utf8').trim().split(/\r?\n/).map(l=>{const i=l.indexOf('=');return[l.slice(0,i),l.slice(i+1)];}));
const out=path.join(root,'tmp/railway-20261123/photo-off-'+Date.now());fs.mkdirSync(out,{recursive:true});
const result={scope:'actual HTTPS photo upload with AI OFF; no provider key, no actual A3 success',input_filename:path.basename(photo)};
let browser;
(async()=>{
 browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 const context=await browser.newContext({viewport:{width:1600,height:1000},httpCredentials:{username:'viewer',password:values.SITE_PASSWORD}});
 const health=await context.request.get(origin+'/health').then(r=>r.json());if(health.ai_configuration?.ai_disabled!==true)throw Error('AI OFF required');
 const page=await context.newPage();await page.goto(origin,{waitUntil:'domcontentloaded'});await page.locator('.product-grid .card').first().waitFor();
 const pending=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/personalized-search'&&r.request().method()==='POST');
 await page.getByLabel('사진 올리기').setInputFiles(photo);
 const response=await pending;result.http=response.status();result.response=await response.json();
 await page.getByRole('alert').waitFor();result.visible_message=await page.getByRole('alert').innerText();
 result.explicit_disabled_label=result.response.error==='image_embedding_unavailable'&&result.visible_message.includes('AI OFF');
 result.upload_confirmed=result.response.trace?.some(x=>x.stage==='upload'&&x.status==='executed')===true;
 result.no_provider_call=result.response.ai?.provider_calls===0;
 result.photo_search_status='unverified: no actual A3 and no photo similarity result';
 await page.screenshot({path:path.join(out,'photo-ai-off.png'),fullPage:true});
 if(!result.upload_confirmed||!result.no_provider_call)throw Error('Upload/provider boundary requires inspection');
 result.observation_complete=true;
})().catch(e=>{result.error=String(e.stack);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({evidence:out,observation_complete:result.observation_complete,error:result.error}));});
