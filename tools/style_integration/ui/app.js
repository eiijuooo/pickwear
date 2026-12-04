const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const qa=new URLSearchParams(location.search).get('qa')==='1';
const draftKey='style-review-draft-v1-'+(qa?'qa':'human'),decisions=new Map();
const names={okay:'괜찮음',correct:'수정',hold:'보류'};
let session=crypto.randomUUID(),active=0,last=performance.now(),busy=false;
setInterval(()=>{const now=performance.now();if(!document.hidden)active+=now-last;last=now;},500);
const data=await(await fetch('/api/data')).json();
document.querySelector('#cards').innerHTML=data.cards.map((c,i)=>`<article class="card" data-card="${esc(c.id)}"><h2>${i+1}. ${esc(c.role)}</h2>${c.release_representative?'<p><strong>발행 대표 · 이 카드부터 확인</strong></p>':''}<div class="images">${c.images.map((im,n)=>`<figure><img src="${esc(im.url)}" alt="${esc(im.name)}"><figcaption>${esc(im.caption||'')}${im.caption?' · ':''}${esc(im.item_id)} · ${esc(im.name)}</figcaption></figure>`).join('')}</div><p class="labels">제안: ${esc(c.labels.flat().join(' · ')||'특정 스타일 근거 없음')}</p><ul class="evidence">${c.evidence.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>${c.problem?`<p class="problem">${esc(c.problem)}</p>`:''}<label class="check"><input type="checkbox" data-bulk> 이 카드를 확인했고 일괄 괜찮음에 포함</label><div class="decisions">${[['okay','괜찮음'],['correct','수정'],['hold','보류']].map(([k,n])=>`<button data-decision="${k}" aria-pressed="false">${n}</button>`).join('')}</div><textarea class="decision-note" placeholder="수정·보류가 필요한 부분만 한 줄 (수정 시 필수)" aria-label="${i+1}번 의견"></textarea><details><summary>원응답 · 관찰 불가 · 검사 근거</summary><pre>${esc(JSON.stringify(c.detail,null,2))}</pre></details></article>`).join('');
const cardFor=id=>[...document.querySelectorAll('.card')].find(c=>c.dataset.card===id);
const representativeIds=data.cards.filter(c=>c.release_representative).map(c=>c.id);
function message(text,error=false){for(const el of document.querySelectorAll('[data-save-result]')){el.textContent=text;el.classList.toggle('error',error);}}
function progress(){
 const saved=representativeIds.filter(id=>data.reviews?.[id]?.source==='human').length;
 document.querySelector('#progress').textContent=`대표 저장 ${saved}/${representativeIds.length} · 전체 사람 검수 ${data.human.reviewed}/12 · 수정 ${data.human.corrected} · 보류 ${data.human.held}`;
 document.querySelector('#pending').textContent=busy?'저장 중…':`미저장 ${decisions.size}개`;
 document.querySelector('#save-bottom').textContent=busy?'저장 중…':`선택한 판단 저장${decisions.size?' ('+decisions.size+'개)':''}`;
}
function persist(){try{sessionStorage.setItem(draftKey,JSON.stringify({session,active,reviewer:document.querySelector('#reviewer').value,
 policy:data.policy,choices:[...decisions].map(([id,decision])=>({id,decision,note:cardFor(id).querySelector('textarea').value,
 checked:cardFor(id).querySelector('[data-bulk]').checked,evidence_sha256:data.cards.find(c=>c.id===id).evidence_sha256}))}));}catch{}}
function renderCard(card){
 const id=card.dataset.card,decision=decisions.get(id)||data.reviews?.[id]?.decision;
 card.querySelectorAll('[data-decision]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.decision===decision)));
 let state=card.querySelector('.card-save-state');if(!state){state=document.createElement('p');state.className='card-save-state';state.setAttribute('role','status');card.querySelector('.decisions').after(state);}
 state.textContent=decisions.has(id)?`${names[decision]} 선택 · 아직 저장 안 됨`:decision?`저장 완료 · ${names[decision]}`:'아직 판단하지 않음';
 state.classList.toggle('pending',decisions.has(id));
}
function choose(card,decision,checked=false){
 const old=data.reviews?.[card.dataset.card],note=card.querySelector('textarea').value;
 if(old?.decision===decision&&(old.note||'')===note)decisions.delete(card.dataset.card);else decisions.set(card.dataset.card,decision);
 if(!checked)card.querySelector('[data-bulk]').checked=false;
 renderCard(card);progress();persist();
}
for(const [id,r] of Object.entries(data.reviews||{})){
  const card=document.querySelector(`[data-card="${id}"]`);if(!card)continue;
  card.querySelectorAll('[data-decision]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.decision===r.decision)));
  card.querySelector('textarea').value=r.note||'';
}
document.querySelectorAll('.card').forEach(renderCard);
document.querySelectorAll('[data-decision]').forEach(b=>b.onclick=()=>choose(b.closest('.card'),b.dataset.decision));
document.querySelectorAll('[data-bulk]').forEach(box=>box.onchange=()=>{
 const card=box.closest('.card');
 if(box.checked)choose(card,'okay',true);else {decisions.delete(card.dataset.card);renderCard(card);progress();persist();}
});
document.querySelectorAll('.decision-note').forEach(n=>n.oninput=()=>{
  const card=n.closest('.card'),selected=card.querySelector('[data-decision][aria-pressed="true"]');
  if(selected)choose(card,selected.dataset.decision,card.querySelector('[data-bulk]').checked);
});
function lock(value){busy=value;document.querySelectorAll('#reviewer,#bulk,#save,#save-bottom,[data-decision],[data-bulk],.decision-note').forEach(x=>x.disabled=value);progress();}
async function save(onlyIds=null){
 if(busy)return;
 const reviewer=document.querySelector('#reviewer').value.trim();
 if(!reviewer){message('검수자 이름/별칭을 입력한 뒤 저장해 주세요.',true);document.querySelector('#reviewer').focus();return;}
 const selected=[...decisions].filter(([id])=>!onlyIds||onlyIds.includes(id)).map(([id,decision])=>({card_id:id,decision,
 evidence_sha256:data.cards.find(c=>c.id===id).evidence_sha256,note:cardFor(id).querySelector('textarea').value}));
 if(!selected.length){message('새로 저장할 판단이 없어요. 확인한 카드의 체크 또는 판단 버튼을 선택해 주세요.');return;}
 const invalid=selected.find(x=>x.decision==='correct'&&!x.note.trim());
 if(invalid){message('수정을 선택한 카드에 이유를 한 줄 적어 주세요.',true);cardFor(invalid.card_id).querySelector('textarea').focus();return;}
 lock(true);message(`${selected.length}개 판단 저장 중…`);
 try{
  const body={reviewer,session_id:session,active_ms:Math.round(active),decisions:selected};
  const r=await fetch('/api/reviews'+(qa?'?qa=1':''),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const v=await r.json();if(!r.ok)throw Error(v.error||'request_failed');
  data.human=v.human;data.reviews||={};
  for(const item of selected){data.reviews[item.card_id]={...item,source:qa?'automation':'human'};decisions.delete(item.card_id);const card=cardFor(item.card_id);card.querySelector('[data-bulk]').checked=false;renderCard(card);}
  message(`${v.saved}개 판단 저장 완료 · 선택하지 않은 카드는 그대로입니다.`);
 }catch(e){const known={review_card_changed_reload_required:'카드 근거가 바뀌었습니다. 새로고침 후 해당 카드만 다시 확인해 주세요.',
  reviewer_and_session_required:'검수자 이름/별칭을 확인해 주세요.',explicit_decisions_required:'저장할 판단을 먼저 선택해 주세요.'};
  message('저장하지 못했어요. '+(known[e.message]||'선택은 유지했습니다. 연결을 확인한 뒤 다시 저장해 주세요.'),true);
 }finally{lock(false);persist();}
}
document.querySelector('#save').onclick=()=>save();document.querySelector('#save-bottom').onclick=()=>save();
document.querySelector('#bulk').onclick=()=>{
 const selected=[...document.querySelectorAll('[data-bulk]:checked')];
 if(!selected.length){message('직접 확인한 카드의 체크박스를 먼저 선택해 주세요.');return;}
 selected.forEach(b=>choose(b.closest('.card'),'okay',true));save(selected.map(b=>b.closest('.card').dataset.card));
};
document.querySelector('#reviewer').oninput=persist;
try{const draft=JSON.parse(sessionStorage.getItem(draftKey)||'null');if(draft){
 document.querySelector('#reviewer').value=draft.reviewer||'';session=draft.session||session;active=draft.active||0;
 if(draft.policy===data.policy){let restored=0;for(const choice of draft.choices||[]){
  const info=data.cards.find(c=>c.id===choice.id),card=cardFor(choice.id);
  if(!card||info.evidence_sha256!==choice.evidence_sha256||!names[choice.decision])continue;
  const confirmed=data.reviews?.[choice.id];if(confirmed?.decision===choice.decision&&(confirmed.note||'')===(choice.note||''))continue;
  card.querySelector('textarea').value=choice.note||'';card.querySelector('[data-bulk]').checked=!!choice.checked;
  decisions.set(choice.id,choice.decision);renderCard(card);restored++;
 }if(restored)message(`미저장 판단 ${restored}개를 복원했습니다. 확인 후 저장해 주세요.`);}
}}catch{}
progress();if(qa)document.querySelector('.eyebrow').textContent='자동 검수 채널 · 사람 검수에 포함하지 않음';
window.addEventListener('beforeunload',e=>{persist();if(decisions.size){e.preventDefault();e.returnValue='';}});
const httpChecks=['final-http'].flatMap(k=>data.automatic[k]||[]),browserChecks=['final-browser'].flatMap(k=>data.automatic[k]||[]);
const passed=httpChecks.filter(c=>c.passed).length,failed=httpChecks.filter(c=>!c.passed).length;
document.querySelector('#summary').innerHTML=`<p>실제 HTTP·Redis 검사 ${passed} 통과 / ${failed} 실패 · 브라우저 ${browserChecks.filter(c=>c.passed).length} 통과</p><p>사람 정확도·만족도 미측정. 현재 후보에는 실제 AI 라벨 후보 9개를 연결했습니다. 기존 시험 라벨의 기능 검수는 별도 근거입니다.</p><p>라벨링 원장 누적 ${data.usage.generation_attempts}회 · 이번 추가 0회 · 누적 토큰 비용 $${data.usage.known_actual_usd.toFixed(6)} (세전 추산). 고객 검색 검수는 별도: 임베딩 ${data.usage_scope?.search_new_embedding||0}회·생성 ${data.usage_scope?.search_new_generation||0}회.</p><ul>${data.notes.map(x=>`<li>${esc(x)}</li>`).join('')}</ul><p>작은 로고의 큰 그래픽 오인은 보류했습니다. 미니멀 직접 근거는 이번 표본에 없으며, 전체 상품 분류가 아닙니다.</p>`;
document.querySelector('#checks-detail').textContent=JSON.stringify(data.automatic,null,2);
document.querySelector('#versions').textContent=JSON.stringify({policy:data.policy,scope:data.scope,images:data.images,completion:data.completion},null,2);
document.querySelector('#screens').innerHTML=(data.screen_paths||['/release-screens/settings-1440.png','/release-screens/settings-390.png']).map(x=>`<a href="${esc(x)}"><img src="${esc(x)}" alt="실제 API 연결 화면" onerror="this.parentElement.remove()"></a>`).join('');
