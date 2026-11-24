// Incremental final-bundle verification against real HTTP + Redis, not API replay.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const {start,ROOT,BASE,sha}=require('./search_guidance_http_bridge.cjs');
const OUT=path.join(BASE,'final-browser-'+Date.now());fs.mkdirSync(OUT);
const ev={checks:[],responses:[],internalHTTP:[],bundles:{},blocked:[],captures:[]};
const check=(name,pass,details)=>{ev.checks.push({name,pass:!!pass,details});assert.ok(pass,name);};
async function api(url,body){const r=await fetch('http://127.0.0.1:19400'+url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});return r.json();}
const control=b=>api('/__test/control',b);
let bridge,browser;const pending=[];
async function capture(page,name){await page.screenshot({path:path.join(OUT,name+'.png'),fullPage:false});ev.captures.push({file:name+'.png',sha256:sha(fs.readFileSync(path.join(OUT,name+'.png')))});}
(async()=>{
 bridge=await start(ev);await control({});
 const user='final-confirmed-'+Date.now();ev.user=user;
 ev.readiness=[];
 for(let attempt=0;attempt<3;attempt++){
   const ready=await api('/api/features/'+user);ev.readiness.push(ready);
   if(!ready.degraded?.includes('redis'))break;
   await new Promise(r=>setTimeout(r,5300));
 }
 // Set an independent test user's starting state with the real selection endpoint.
 const seed=await api('/api/onboarding/select',{user_id:user,persona_scores:{quality:97,practical:.6,basic:.6,value:.6,trendsetter:.6,color_point:.6}});
 check('real server normalization',seed.stored&&seed.persona_scores.quality===95,seed);
 browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});ev.browser=browser.version();
 const context=await browser.newContext({viewport:{width:390,height:844},deviceScaleFactor:1,serviceWorkers:'block'});
 await context.addInitScript(id=>localStorage.setItem('customer_user_id',id),user);
 await context.route('**/*',route=>{const u=new URL(route.request().url());if(u.origin!==bridge.origins.current){ev.blocked.push(u.origin);return route.abort();}return route.continue();});
 const page=await context.newPage();
 page.on('response',r=>{if(r.url().includes('/api/')&&!r.url().includes('/api/images'))pending.push(r.json().then(body=>ev.responses.push({path:new URL(r.url()).pathname,status:r.status(),body})).catch(()=>{}));});
 await page.goto(bridge.origins.current);await page.locator('.product-grid .card').first().waitFor();
 const opener=page.getByRole('button',{name:'취향 바꾸기',exact:true});await opener.click();
 const slider=page.locator('.persona-range').filter({hasText:'품질 중시형'}).getByRole('slider');
 check('initial stored ratios restored in UI',await slider.inputValue()==='95');
 await control({search_ms:800});
 const selected=page.waitForResponse(r=>r.url().endsWith('/api/onboarding/select'));
 const refreshed=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/recommend');
 await slider.focus();await page.keyboard.press('End');await page.keyboard.press('ArrowLeft');await page.waitForTimeout(100);await page.keyboard.press('ArrowLeft');
 const response=await (await selected).json();await page.waitForTimeout(120);
 check('fractional edit uses confirmed server value immediately',Number(await slider.inputValue())===response.persona_scores.quality,{stored:response.persona_scores,slider:await slider.inputValue()});
 check('old results accurately retained until refresh',(await page.locator('.result-preferences').innerText()).includes('이전 결과 표시 중'));
 await refreshed;await page.waitForTimeout(100);await page.keyboard.press('Escape');
 check('updated results no stale preference warning',!(await page.locator('.result-preferences').innerText()).includes('이전 결과 표시 중'));
 await control({features_ms:700});
 const reload=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/recommend');await page.reload();await reload;await page.waitForTimeout(100);await opener.click();
 check('reload equals confirmed saved value',Number(await slider.inputValue())===response.persona_scores.quality);await page.keyboard.press('Escape');
 await capture(page,'confirmed-restored');
 await control({read_features_fail:true});const fallback=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/recommend');await page.reload();const fallbackBody=await(await fallback).json();await page.waitForTimeout(100);
 check('real Redis read fault yields default source',fallbackBody.persona_source==='default'&&fallbackBody.degraded.includes('redis'));
 const text=await page.locator('.result-preferences').innerText();
 check('fallback defaults not labelled as stored taste results',text.includes('기본값(미저장)')&&text.includes('저장된 취향 조회 실패 · 기본 취향 결과')&&!text.includes('이전 결과 표시 중'),text);
 await capture(page,'redis-default-fallback');
 await control({});await page.waitForTimeout(5300);
 const recovered=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/recommend');await page.reload();check('original stored taste returns after read recovery',(await(await recovered).json()).persona_source==='stored');await page.waitForTimeout(100);
 await page.getByLabel('찾고 싶은 옷').fill('카키 바지 주말 산책');await page.waitForResponse(r=>r.url().endsWith('/api/personalized-search'));await page.waitForTimeout(100);
 ev.mobile=await page.evaluate(()=>({viewport:[innerWidth,innerHeight],dpr:devicePixelRatio,scrollWidth:document.documentElement.scrollWidth,firstProductTop:document.querySelector('.product-grid .card').getBoundingClientRect().top+scrollY}));
 check('final mobile no overflow',ev.mobile.scrollWidth===390);await capture(page,'final-mobile');
 await page.setViewportSize({width:1600,height:1000});ev.desktop=await page.evaluate(()=>['.header-inner','main','footer'].map(selector=>{const e=document.querySelector(selector),s=getComputedStyle(e);return {selector,boxSizing:s.boxSizing,width:s.width,maxWidth:s.maxWidth,paddingLeft:s.paddingLeft,paddingRight:s.paddingRight,borderLeft:s.borderLeftWidth,borderRight:s.borderRightWidth,boundingWidth:e.getBoundingClientRect().width};}));
 check('1440px box preserved',ev.desktop.every(x=>x.boundingWidth===1440));await capture(page,'final-desktop');ev.passed=true;
})().catch(e=>{ev.failure=String(e.stack||e);process.exitCode=1;}).finally(async()=>{await Promise.allSettled(pending);fs.writeFileSync(path.join(OUT,'verification.json'),JSON.stringify(ev,null,2));if(browser)await browser.close();if(bridge)bridge.close();console.log(JSON.stringify({out:OUT,passed:!!ev.passed,failure:ev.failure,checks:ev.checks.length}));});
