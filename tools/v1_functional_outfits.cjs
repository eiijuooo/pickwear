const assert=require('node:assert/strict');
async function run(h){
 const {page,ev,record,capture,wait,search,photo}=h;
 const money=n=>n.toLocaleString('ko-KR')+'원';
 let response=wait('/api/personalized-search');await page.getByLabel('사진 올리기').setInputFiles(photo);await response;
 response=wait('/api/personalized-search');await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('');const found=await(await response).json();
 await page.getByRole('button',{name:'개인화순',exact:true}).click();
 const anchor=found.personalized_results[0].item_id;
 response=wait('/api/budget-set');await page.locator('.product-grid .card').first().getByRole('button',{name:'이 옷으로 코디 ↗',exact:true}).click();let board=await(await response).json();
 record('anchored outfit keeps actual selected product in every set',board.sets.length>0&&board.sets.every(rows=>rows.some(x=>x.item_id===anchor&&x.locked)),{anchor,request_id:board.request_id,sets:board.sets});
 if(board.sets.length>1)await page.locator('.set-tabs button').nth(1).click();
 const active=Math.min(1,board.sets.length-1),rows=board.sets[active];
 const total=rows.reduce((s,x)=>s+x.price,0),display=await page.locator('.budget-summary').innerText();
 record('set selection displays actual prices, total and remaining budget',rows[0].set_total_price===total&&display.includes(money(total))&&display.includes(money(board.budget-total)),{rows,total,display});
 response=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();let swap=await(await response).json();assert(swap.alternatives.length);
 const replacement=swap.alternatives[0];await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
 const newRows=rows.map(x=>x.slot===swap.swap_slot?replacement:x),newTotal=newRows.reduce((s,x)=>s+x.price,0);
 record('replacement keeps anchor and uses server total matching actual item prices',await page.locator('.outfit-grid .badge').count()===1&&replacement.set_total_price===newTotal&&(await page.locator('.budget-summary').innerText()).includes(money(newTotal)),{anchor,replacement,newRows,newTotal});await capture('04-anchored-replaced');
 response=wait('/api/budget-set');await page.getByLabel('예산 원').fill('1');const shortfall=await(await response).json();
 record('insufficient budget removes unusable outfit and gives actual minimum',!!shortfall.budget_shortfall&&await page.locator('.outfit-grid .card').count()===0,{request_id:shortfall.request_id,shortfall:shortfall.budget_shortfall});
 response=wait('/api/budget-set');await page.getByRole('button',{name:'최소 예산으로 올리기',exact:true}).click();board=await(await response).json();
 record('restoring required budget rebuilds anchored valid sets',board.sets.length>0&&board.sets.every(rows=>rows.some(x=>x.item_id===anchor)&&rows.reduce((s,x)=>s+x.price,0)===rows[0].set_total_price),{budget:board.budget,sets:board.sets,request_id:board.request_id});
 // At the actual minimum there are very few valid alternatives. No catalog edits or fabricated exhaustion.
 const seen=new Set(),batches=[];
 response=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();swap=await(await response).json();
 for(let n=0;n<12;n++){
  const ids=swap.alternatives.map(x=>x.item_id);assert(ids.every(id=>!seen.has(id)));ids.forEach(id=>seen.add(id));
  batches.push({request_id:swap.request_id,ids,empty_reason:swap.empty_reason});if(!ids.length)break;
  response=wait('/api/outfit/swap');await page.getByRole('button',{name:'더 보기',exact:true}).click();swap=await(await response).json();
 }
 record('more alternatives excludes prior IDs and reports real exhaustion',!swap.alternatives.length&&await page.getByRole('button',{name:'더 보기',exact:true}).isDisabled(),{batches,copy:await page.locator('.alternatives').innerText()});await capture('05-exhausted');
 await page.setViewportSize({width:390,height:844});await capture('06-mobile-outfit');
 record('390px browser outfit and alternatives stay within document width',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),{viewport:390,deviceScale:1});
 await page.getByRole('button',{name:'① 옷 찾기'}).click();await page.locator('.product-grid .card').first().waitFor();
 await capture('07-mobile-search');record('390px updated search keeps taste action accessible',await page.getByRole('button',{name:'취향 바꾸기',exact:true}).isVisible()&&await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),{firstCard:await page.locator('.product-grid .card').first().evaluate(el=>el.getBoundingClientRect().top+scrollY)});
}
module.exports={run};
