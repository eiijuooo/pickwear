// Actual nginx -> isolated API observations. No response fixtures or provider calls.
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),out=path.join(root,'tmp/v1-demo-state-20261126','before-'+Date.now());
fs.mkdirSync(out,{recursive:true});
const password=fs.readFileSync(path.join(root,'tmp/v1-demo-polish-20261126/frontend.env'),'utf8').split(/\r?\n/).find(l=>l.startsWith('SITE_PASSWORD=')).slice(14);
const origin='http://127.0.0.1:19683',ev={scope:'production nginx, actual isolated APIs, zero provider allowance',responses:[],observations:[]};
const save=()=>fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(ev,null,2));
(async()=>{
 const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  const ctx=await b.newContext({viewport:{width:390,height:844},httpCredentials:{username:'viewer',password}});
  await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
  const p=await ctx.newPage();
  p.on('response',r=>{const endpoint=new URL(r.url()).pathname;if(endpoint.startsWith('/api/')&&!endpoint.includes('/images/'))r.json().then(body=>{ev.responses.push({endpoint,status:r.status(),body});save();}).catch(()=>{});});
  const settle=async()=>{await p.locator('.demo-grid>.demo-item').first().waitFor();await p.waitForFunction(()=>!document.querySelector('.loading'));};
  const shot=async name=>{await p.locator('img').evaluateAll(xs=>xs.forEach(i=>i.loading='eager'));await p.waitForTimeout(300);await p.screenshot({path:path.join(out,name+'.png'),fullPage:true});await p.screenshot({path:path.join(out,name+'-viewport.png')});};
  await p.goto(origin);await settle();ev.user=await p.evaluate(()=>localStorage.getItem('customer_user_id'));
  for(const width of [390,1440]){await p.setViewportSize({width,height:width===390?844:1000});await p.evaluate(()=>scrollTo(0,0));await shot('initial-'+width);}
  await p.getByLabel('사진 올리기',{exact:true}).setInputFiles(path.join(root,'output/railway-demo-20261204/테스트 바지.png'));await p.locator('.demo-grid [data-item-id="5339819"]').waitFor();await settle();
  for(const width of [390,1440]){await p.setViewportSize({width,height:width===390?844:1000});await p.evaluate(()=>scrollTo(0,0));await shot('photo-'+width);ev.observations.push({kind:'first viewport',width,rects:await p.locator('.demo-grid>.demo-item').first().evaluate(e=>Object.fromEntries(['.item-image','h3','.item-price','.primary'].map(s=>{const r=e.querySelector(s).getBoundingClientRect();return[s,{top:r.top,bottom:r.bottom}]})))});}
  await p.getByRole('button',{name:'두 상품 비교',exact:true}).click();await p.getByRole('button',{name:'비교에 담기',exact:true}).nth(0).click();await p.getByRole('button',{name:'비교에 담기',exact:true}).nth(0).click();
  ev.compared=await p.locator('.compare-grid h3').allTextContents();await p.getByRole('button',{name:'비교 닫기',exact:true}).click();
  ev.closeFocus=await p.evaluate(()=>({tag:document.activeElement.tagName,text:document.activeElement.textContent?.slice(0,70)}));
  await p.getByRole('button',{name:'두 상품 비교 (2)',exact:true}).click();ev.reopened=await p.locator('.compare-grid h3').allTextContents();
  await p.getByRole('button',{name:'개인화순',exact:true}).click();ev.sorted=await p.locator('.compare-grid h3').allTextContents();
  await p.getByLabel('찾고 싶은 옷',{exact:true}).fill('티셔츠');ev.immediateEdit={cards:await p.locator('.demo-grid>.demo-item').count(),heading:await p.locator('.result-heading').innerText(),compareOpen:await p.locator('.compare-panel').count()};
  await settle();ev.changed={heading:await p.locator('.result-heading').innerText(),compare:await p.locator('.compare-panel').count(),statuses:await p.locator('[role=status]').allTextContents()};await shot('changed-comparison');
  await p.getByRole('button',{name:'사진 제거',exact:true}).click();ev.removed={query:await p.getByLabel('찾고 싶은 옷',{exact:true}).inputValue(),focused:await p.getByLabel('찾고 싶은 옷',{exact:true}).evaluate(e=>e===document.activeElement)};
  await settle();save();await ctx.close();
 }finally{await b.close();}
})().catch(e=>{ev.error=String(e.stack);process.exitCode=1;}).finally(()=>{save();console.log(JSON.stringify({out,observations:ev.observations,closeFocus:ev.closeFocus,compared:ev.compared,reopened:ev.reopened,sorted:ev.sorted,immediateEdit:ev.immediateEdit,changed:ev.changed,removed:ev.removed,error:ev.error}));});
