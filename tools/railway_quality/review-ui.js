// Self-contained review. No service writes and no implicit human decisions.
const KEY='railway-quality-review-draft-v3',started=new Date().toISOString();
const choices={},areas={},buttons={};let previousSeconds=0;
const $=s=>document.querySelector(s),E=(t,text)=>{const e=document.createElement(t);if(text!==undefined)e.textContent=text;return e;};
const cardMap=Object.fromEntries(data.cards.map(c=>[c.card_id,c]));
const bindings=['observation_sha256','original_image_sha256','policy_sha256','label_candidate_sha256','review_fingerprint'];
const allowed=c=>c.kind==='product'?['okay','modify','hold']:['wear','swap','none'];
const bound=c=>Object.fromEntries(['card_id','item_id',...bindings].map(k=>[k,c[k]??null]));
function message(text){$('#message').textContent=text;}
function payload(kind){
 const decisions=data.cards.filter(c=>choices[c.card_id]).map(c=>({...bound(c),...choices[c.card_id]}));
 return {review_version:data.review_version,data_sha256:dataHash,source:'human_explicit_choices',submission_kind:kind,
  reviewer:$('#reviewer').value.trim(),decisions,reviewed:decisions.length,unreviewed:data.cards.length-decisions.length,
  modified:decisions.filter(r=>r.decision==='modify').length,held:decisions.filter(r=>r.decision==='hold').length,
  saved_at:new Date().toISOString(),started_at:started,
  elapsed_seconds:previousSeconds+Math.round((Date.now()-Date.parse(started))/1000),
  duration_basis:'time page open, not independently measured human effort',publication_approved:false};
}
function update(){
 const count=Object.keys(choices).length;
 $('#status').textContent=`판단 ${count}/${data.cards.length} · 미선택 ${data.cards.length-count}개`;
 $('#partial').disabled=!count||!$('#reviewer').value.trim();
 $('#final').disabled=count!==data.cards.length||!$('#reviewer').value.trim();
 for(const [id,list] of Object.entries(buttons))list.forEach(b=>b.setAttribute('aria-pressed',String(choices[id]?.decision===b.dataset.choice)));
}
function persist(){
 update();try{localStorage.setItem(KEY,JSON.stringify({...payload('draft'),comments:Object.fromEntries(Object.entries(areas).map(([id,a])=>[id,a.value]))}));
  message('이 브라우저에 임시 보관됨 · 파일 저장이나 최종 제출은 아직 아닙니다.');
 }catch{message('이 환경에서는 임시 보관이 제한돼요. 선택한 판단을 JSON으로 내려받아 주세요.');}
}
function restore(doc){
 if(doc.source!=='human_explicit_choices'||!Array.isArray(doc.decisions))throw Error('사람 판단 JSON 형식이 아닙니다.');
 const next={},seen=new Set();let rejected=0;
 for(const row of doc.decisions){
  const id=row.card_id||'product:'+row.item_id,c=cardMap[id];
  if(seen.has(id))throw Error('중복 카드가 있어 가져오지 않았습니다.');seen.add(id);
  if(!c){rejected++;continue;}
  const old=!row.review_fingerprint&&c.accepted_prior_label_hashes?.includes(row.label_candidate_sha256);
  const matches=bindings.every(k=>k==='review_fingerprint'&&old||k==='label_candidate_sha256'&&old||row[k]===c[k]);
  if(row.item_id!==(c.item_id??null)||!matches||!allowed(c).includes(row.decision)){rejected++;continue;}
  next[id]={decision:row.decision,comment:String(row.comment||''),at:row.at||doc.saved_at};
 }
 for(const id of Object.keys(choices))delete choices[id];Object.assign(choices,next);
 $('#reviewer').value=String(doc.reviewer||'');previousSeconds=Number(doc.elapsed_seconds)||0;
 for(const [id,area] of Object.entries(areas))area.value=choices[id]?.comment||doc.comments?.[id]||'';
 update();return {accepted:Object.keys(next).length,rejected};
}
function addControls(container,c){
 const opts=E('div');opts.className='choices';buttons[c.card_id]=[];
 const labels=c.kind==='product'?['괜찮음','수정','보류']:['그대로 입을 만함','한 벌 바꾸고 싶음','고를 만한 안이 없음'];
 allowed(c).forEach((key,index)=>{const b=E('button',labels[index]);b.dataset.choice=key;b.setAttribute('aria-pressed','false');
  b.onclick=()=>{choices[c.card_id]={decision:key,comment:areas[c.card_id].value,at:new Date().toISOString()};persist();};
  buttons[c.card_id].push(b);opts.append(b);});
 const area=E('textarea');area.placeholder='이유나 고른 교체 대안이 있다면 한 줄만 적어 주세요.';area.setAttribute('aria-label',c.title+' 의견');
 area.oninput=()=>{if(choices[c.card_id])choices[c.card_id].comment=area.value;persist();};areas[c.card_id]=area;
 container.append(opts,area);
}
const names={spring:'봄',summer:'여름',fall:'가을',winter:'겨울',short:'반소매',long:'긴팔',thin:'얇음',normal:'일반 두께',thick:'두꺼움'};
for(const [index,c] of data.cards.entries()){
 const a=E('article');a.dataset.cardId=c.card_id;a.append(E('h2',`${index+1}. ${c.kind==='product'?c.proposed:c.title}`));
 if(c.kind==='product'){
  const grid=E('div');grid.className='card';const img=E('img');img.src=c.picture.url;img.alt=c.title;
  const body=E('div');body.append(E('p',c.title),E('p',c.reason),E('small',`상품 ${c.item_id}${c.held?' · 자동 보류 유지':''}`));
  addControls(body,c);const detail=E('details');detail.append(E('summary','원응답 · 근거 해시 · 자동 판정'),E('pre',JSON.stringify(c.detail,null,2)));body.append(detail);grid.append(img,body);a.append(grid);
 }else{
  a.append(E('p',c.reason));const pair=E('div');pair.className='outfits';
  for(const phase of ['before','after']){
   const col=E('div');col.append(E('h3',`${phase==='before'?'기존 발행 9개':'수정 후보'} · ${c[phase].total.toLocaleString()}원`));
   const list=E('div');list.className='items';
   for(const i of c[phase].items){const cell=E('div'),img=E('img');img.src=i.picture.url;img.alt=i.name;
    const at=i.catalog_attributes,e=i.evidence;
    cell.append(img,E('p',`${i.locked?'고정 · ':''}${i.name}`),E('p',`${i.price.toLocaleString()}원`),
     E('p',`${(at.season||[]).map(x=>names[x]||x).join('·')} / ${names[at.sleeve]||at.sleeve||'소매 미확인'} / ${names[at.thickness]||at.thickness||'두께 미확인'}`),
     E('p',e.support>0?'이 상품에 선택 스타일 직접 근거':e.status==='unlabeled'?'아직 미분류':e.status==='held'?'판정 보류':e.status==='neutral_basic'?'중립 기본템':'선택 스타일 직접 근거 없음'));list.append(cell);
   }col.append(list);
   const alternatives=E('details');alternatives.append(E('summary',`실제 상의 교체 대안 ${c[phase].top_swap.length}개`));
   const swaps=E('div');swaps.className='items';
   for(const i of c[phase].top_swap){const cell=E('div'),img=E('img');img.src=i.picture.url;img.alt=i.name;
    const at=i.catalog_attributes;
    cell.append(img,E('p',`${i.id} · ${i.name}`),E('p',`${i.price.toLocaleString()}원 · 차액 ${i.delta_price>0?'+':''}${i.delta_price.toLocaleString()}원`),
     E('p',`교체 후 합계 ${i.set_total_price.toLocaleString()}원`),
     E('small',`${names[at.sleeve]||at.sleeve||'소매 미확인'} · ${names[at.thickness]||at.thickness||'두께 미확인'} · 고정/나머지 상품 유지`));swaps.append(cell);
   }alternatives.append(swaps);col.append(alternatives);pair.append(col);
  }a.append(pair,E('p',`고정 ${c.anchor} · 예산 ${c.budget.toLocaleString()}원`));if(c.note)a.append(E('p',c.note));addControls(a,c);
 }
 $('#cards').append(a);
}
const pack=data.pack_example,im=E('img');im.src=pack.picture.url;im.alt='1685307 실제 포장 대표 사진';$('#pack').append(im,E('p',pack.note));
$('#detail').textContent=JSON.stringify({review_version:data.review_version,data_sha256:dataHash,policy:data.policy,bonus:data.bonus,
 labels:{published:data.existing_published_count,new_candidate:data.new_candidate_count,held:data.held_count},seasonal:data.seasonal_comparisons},null,2);
$('#reviewer').oninput=persist;
for(const [id,kind] of [['partial','draft'],['final','final']])$('#'+id).onclick=()=>{
 const doc=payload(kind);if(!doc.reviewer||!doc.decisions.length||kind==='final'&&doc.unreviewed){message('검수자와 필요한 판단을 먼저 입력해 주세요.');return;}
 persist();const url=URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)],{type:'application/json'}));const a=E('a');
 a.href=url;a.download=`railway-quality-${kind}-${new Date().toISOString().replace(/[:.]/g,'-')}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 message(`${kind==='draft'?'부분 판단':'최종 판단'} JSON 내려받기를 시작했습니다. 브라우저 다운로드 목록에서 저장 완료를 확인해 주세요. 운영 발행은 별도입니다.`);
};
$('#import').onchange=async event=>{const f=event.target.files?.[0];if(!f)return;try{const r=restore(JSON.parse(await f.text()));persist();message(`근거가 같은 ${r.accepted}개 복원 · 근거 변경/알 수 없는 ${r.rejected}개는 재확인 필요`);}catch(e){message(e.message);}finally{event.target.value='';}};
try{const saved=localStorage.getItem(KEY);if(saved){const r=restore(JSON.parse(saved));message(`임시 판단 ${r.accepted}개 복원 · 근거가 바뀐 ${r.rejected}개는 선택하지 않았습니다.`);}}catch{message('자동 복원이 제한돼요. 저장한 JSON을 가져올 수 있습니다.');}
update();
