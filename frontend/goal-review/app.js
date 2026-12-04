const $ = (selector, root = document) => root.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = value => Number(value).toLocaleString('ko-KR') + '원';
const checkedDate = value => value && Number.isFinite(new Date(value).getTime())
  ? new Date(value).toLocaleDateString('ko-KR', {timeZone:'Asia/Seoul'}) : '확인 정보 없음';
const storageKey = 'pw-goal-review-20261126-responses';
const data = await fetch('data.json').then(r => {if (!r.ok) throw Error('비교 자료를 열 수 없습니다'); return r.json();});
let records;
try { records = JSON.parse(localStorage.getItem(storageKey) || '[]'); } catch { records = []; }
const seen = new Set();
const drafts = new Map();
let positions = {X:0,Y:0}, replacements = {};
const labels = {regular:'레귤러',over:'오버',slim:'슬림',khaki:'카키',green:'녹색',brown:'갈색',black:'검정',white:'흰색',gray:'회색',beige:'베이지',navy:'네이비',blue:'파랑',red:'빨강',long:'긴',short:'짧은',sleeveless:'민소매',none:'해당 없음',thin:'얇음',normal:'보통',thick:'두꺼움'};
const slotNames = {top:'상의',bottom:'바지',outer:'아우터'};
const checkNames = {top_exists:'상의 포함',long_pants:'긴 바지',non_slim_top:'슬림이 아닌 상의',non_slim_pants:'슬림이 아닌 바지',long_sleeved_layer:'긴소매 상의 또는 아우터',shirt_or_knit:'셔츠 또는 니트',long_sleeved_top:'긴소매 상의'};
const display = value => labels[value] || value || '확인 정보 없음';
function product(item, withSlot=false) {
  return `<article class="product${item.locked?' locked':''}" data-item-id="${esc(item.item_id)}">${withSlot?`<span class="tag">${slotNames[item.slot]} · ${item.locked?'고정한 옷':'교체 대상'}</span>`:''}<img loading="lazy" src="images/${esc(item.item_id)}.image" alt="${esc(item.name)}"><h4>${esc(item.name)}</h4><p class="price">${money(item.price)}</p><small title="${esc(item.price_checked_at)}">가격 확인 ${esc(checkedDate(item.price_checked_at))}</small><small>상품 ID ${esc(item.item_id)}</small><p>색 ${esc(display(item.color))}${item.curation_reasons?.includes('color_mismatch')?' (색 확인 필요)':''} · 핏 ${esc(display(item.fit))}</p>${withSlot?`<small>소매 ${esc(display(item.sleeve))} · 기장 ${esc(display(item.length))} · 두께 ${esc(display(item.thickness))}</small>`:''}</article>`;
}
function notify(form, text) { $('.saved', form).textContent = text; }
function saveRecord(form, payload) {
  const evaluator = $('#evaluator').value.trim();
  if (!evaluator) { notify(form,'아래 평가자 별칭을 먼저 적어 주세요.'); $('#evaluator').focus(); return; }
  const answers = Object.fromEntries(new FormData(form));
  if (!answers.choice || !answers.reason.trim() || (payload.kind==='photo' && !answers.similarity)) {
    notify(form,'선택과 이유를 모두 적어 주세요.'); return;
  }
  const row = {...payload, evaluator, answers, recordedAt:new Date().toISOString(),
    source:'human-entered form, not automatic observation', catalog:data.catalog_version};
  const next = [...records, row];
  try { localStorage.setItem(storageKey, JSON.stringify(next)); records=next;
    notify(form,'이 브라우저에 기록했습니다. 아래에서 JSON을 내려받을 수 있어요.'); count();
  } catch { notify(form,'브라우저에 저장하지 못했습니다. 입력은 유지되니 기록을 다시 시도해 주세요.'); }
}
function count() { $('#record-count').textContent = `기록된 사람 응답 ${records.length}건`; }
function renderPhoto() {
  const goal = $('#goal').value;
  $('#photo-details').open=false;
  $('#goal-description').textContent = goal==='color'?'카키·녹색 바지를 찾습니다. 밝기와 핏 차이는 허용합니다.':'레귤러 핏 바지를 찾습니다. 색상 차이는 허용합니다.';
  const methods = goal==='color'?[['P','current'],['Q',goal]]:[['P',goal],['Q','current']];
  $('#photo-lists').innerHTML = methods.map(([label,method])=>`<section class="variant"><h3>묶음 ${label}</h3><div class="products">${data.photo.variants[method].map(item=>product(item)).join('')}</div></section>`).join('');
  const unique = new Map(methods.flatMap(([,m])=>data.photo.variants[m]).map(i=>[i.item_id,i]));
  $('#photo-form [name=choice]').innerHTML = '<option value="">선택 전</option><option value="none">고를 대체 상품 없음</option>'+[...unique.values()].map(i=>`<option value="${esc(i.item_id)}">${esc(i.item_id+' · '+i.name)}</option>`).join('');
  $('#photo-form').reset(); notify($('#photo-form'),'');
  const stat=data.photo.goals[goal];
  $('#photo-diagnostics').innerHTML = `<p>${methods.map(([l,m])=>`${l}: ${m==='current'?'현재 유사도순':'선택 속성 일치 우선'}`).join(' / ')}</p><p>같은 최초 150후보 중 조건에 맞는 상품 ${stat.initial_q5_matches}개. 성별 필터 이후 ${data.photo.conditions.eligible}후보를 유지해 순서만 비교했습니다.</p><div class="diagnostics"><table><tr><th>방식</th><th>상위 5개 속성 일치</th><th>첫 일치 순위</th><th>상위 5개 ID</th></tr>${Object.entries(stat.ranked_comparison).map(([k,s])=>`<tr><td>${k==='current'?'현재':'특징 우선'}</td><td>${s.top5_matches}/5 · 미확인 ${s.top5_unknown}</td><td>${s.first_match_rank??'없음'}</td><td>${s.top5_ids.join(', ')}</td></tr>`).join('')}</table></div><p>최초 150후보 밖에도 속성상 일치하는 상품 ${stat.eligible_catalog_matches_outside_q5}개가 있습니다. 그중 벡터 없는 상품 ${stat.no_vector_among_outside}개. 검색 누락 진단용 개수이며 정식 재현율이나 사람의 적합 판정은 아닙니다.</p><p>원본 상품 ID 미확인 → 동일 상품 순위 미판정. 포켓·실측 기장·새 사진 정확도와 구매 의향도 미확인입니다.</p>`;
}
$('#photo-form').addEventListener('submit', event => {event.preventDefault(); saveRecord(event.currentTarget,{kind:'photo',goal:$('#goal').value,conditionsSeen:seen.has('photo-'+$('#goal').value)});});
$('#photo-details').addEventListener('toggle',()=>{if($('#photo-details').open)seen.add('photo-'+$('#goal').value);});
function currentCase() { return data.outfits.find(c=>c.id===$('#case').value); }
function reviewForm(label, record) {
  const key=[currentCase().id,$('#purpose').value,label,positions[label]].join(':');
  return `<form class="response outfit-response" data-label="${label}" data-entry="${esc(key)}"><h3>묶음 ${label}에 대한 내 선택</h3><label>입을 조합인가요? <select name="choice"><option value="">선택 전</option><option>그대로 입겠다</option><option>한 벌 바꾸면 입겠다</option><option>고를 조합이 없다</option></select></label><label>고를 수 있었던 실제 상의 대안 <select name="alternative"><option value="">선택 안 함</option><option value="none">고를 대안 없음</option>${record.alternatives.map(a=>`<option value="${esc(a.item_id)}">${esc(a.item_id+' · '+a.name)}</option>`).join('')}</select></label><label>이유 <textarea name="reason" rows="3" placeholder="상황·소매·두께·가격 중 선택에 영향을 준 점"></textarea></label><button type="submit">이 판단 기록</button><p class="saved" role="status"></p></form>`;
}
function renderOutfit() {
  const c=currentCase(), purpose=$('#purpose').value;
  $('#purpose-description').textContent=purpose==='walk'?'목표: 늦가을에 편하게 걷고 카페에 가기. 먼저 실제로 입을 옷과 바꾸고 싶은 옷을 골라 보세요.':'목표: 늦가을에 단정한 차림으로 외출하기. 긴팔 셔츠·니트가 있는 조합과 교체 대안을 비교해 보세요.';
  $('#fixed-constraint').textContent=c.anchor.fit==='slim' && purpose==='walk'?'고정 바지는 카탈로그상 슬림입니다. 이번 산책 비교의 “슬림 제외” 기준과 충돌하지만, 사용자가 고정한 바지는 유지합니다. 상의 교체만으로 이 충돌이 없어지지는 않습니다.':`고정 바지 ${c.anchor.item_id} · ${money(c.anchor.price)} · 예산 20만원`;
  $('#outfit-lists').innerHTML=Object.entries(c.views).map(([label,view])=>{
    const index=positions[label], record=view.sets[index], alt=record.alternatives.find(a=>a.item_id===replacements[label]);
    const shown=alt||record;
    const noTop=!shown.items.some(i=>i.slot==='top');
    return `<section class="variant" data-view="${label}"><h3>묶음 ${label}</h3><div class="set-tabs">${view.sets.map((_,i)=>`<button data-label="${label}" data-set="${i}" aria-pressed="${i===index}">${i+1}안</button>`).join('')}</div><div class="totals" data-total="${shown.total}">합계 ${money(shown.total)}<small>예산 20만원 · 남은 금액 ${money(shown.remaining)}</small></div>${alt?`<div class="swap-note" role="status">상의 대안 비교: ${esc(record.items.find(i=>i.slot==='top').name)} → ${esc(alt.name)}<br>차액 ${alt.delta>0?'+':''}${money(alt.delta)} · 새 합계 ${money(alt.total)}<br><button data-reset="${label}">원래 세트 보기</button></div>`:''}${noTop?`<p class="notice">이 세트에는 상의가 없습니다. ${view.summary.with_top===0?'이 묶음의 다른 세트에도 상의가 없습니다. 실제 앱에서는 아우터 제외나 예산 변경을 사용할 수 있습니다.':'다른 세트를 확인하거나 실제 앱에서 아우터 제외·예산 변경을 할 수 있습니다.'}</p>`:''}<div class="products">${shown.items.map(i=>product(i,true)).join('')}</div><details><summary>실제 상의 대안 ${record.alternatives.length}개 보기</summary>${record.alternatives.length?`<p>원래 세트에서 상의 하나만 바꾼 계산 결과입니다. 바지는 유지됩니다.</p><div class="alternatives">${record.alternatives.map(a=>`<article class="alternative"><img loading="lazy" src="images/${esc(a.item_id)}.image" alt="${esc(a.name)}"><p>${esc(a.name)}</p><p>교체 합계 ${money(a.total)} · 차액 ${a.delta>0?'+':''}${money(a.delta)}</p><button data-swap-label="${label}" data-swap-id="${esc(a.item_id)}">이 상의로 비교</button></article>`).join('')}</div>`:'<p>이 세트에서는 상의 교체 대안을 고를 수 없습니다. 실제 앱에서 다른 세트·아우터 제외·예산 변경을 확인해 주세요.</p>'}</details>${reviewForm(label,record)}</section>`;
  }).join('');
  document.querySelectorAll('[data-set]').forEach(button=>button.onclick=()=>{positions[button.dataset.label]=Number(button.dataset.set);delete replacements[button.dataset.label];renderOutfit();});
  document.querySelectorAll('[data-swap-id]').forEach(button=>button.onclick=()=>{const label=button.dataset.swapLabel;replacements[label]=button.dataset.swapId;renderOutfit();$(`[data-view="${label}"] .swap-note`).scrollIntoView({block:'center'});});
  document.querySelectorAll('[data-reset]').forEach(button=>button.onclick=()=>{delete replacements[button.dataset.reset];renderOutfit();});
  document.querySelectorAll('.outfit-response').forEach(form=>{
    for(const [name,value] of Object.entries(drafts.get(form.dataset.entry)||{})) form.elements.namedItem(name).value=value;
    form.oninput=()=>drafts.set(form.dataset.entry,Object.fromEntries(new FormData(form)));
    form.onsubmit=event=>{event.preventDefault();const label=form.dataset.label;saveRecord(form,{kind:'outfit',case:c.id,purpose,view:label,set:positions[label]+1,previewedAlternative:replacements[label]||null,conditionsSeen:seen.has('outfit-'+c.id+'-'+purpose)});};
  });
  $('#outfit-diagnostics').innerHTML=`<p>사전에 정한 카탈로그 조건의 집계입니다. “충족”은 실제 착용 의향·편안함·보온을 검증한 뜻이 아닙니다.</p><div class="diagnostics"><table><tr><th>묶음·방식</th><th>반환 / 상의 / 교체 가능</th><th>선택한 세트의 조건 관찰</th></tr>${Object.entries(c.views).map(([label,v])=>{const base=v.sets[positions[label]];const rec=base.alternatives.find(a=>a.item_id===replacements[label])||base;const check=rec.checks[purpose];return `<tr><td>${label} · ${v.method==='current'?'현재 규칙':'상의 먼저·아우터 선택'}</td><td>${v.summary.sets} / ${v.summary.with_top} / ${v.summary.swappable_top_sets}</td><td>${({pass:'속성 조건 충족',fail:'불충족 조건 있음',unknown:'미확인 속성 있음'})[check.status]}<br>${Object.entries(check.checks).map(([k,value])=>esc(checkNames[k])+': '+(value===null?'미확인':value?'충족':'불충족')).join('<br>')}</td></tr>`;}).join('')}</table></div><p>카탈로그 최저가 조합액: 바지·상의·아우터 3종 ${money(c.minimum_budget.current)} / 바지·상의 2종 ${money(c.minimum_budget.top_first)}. 현재 규칙은 상의 없는 세트도 반환합니다. 이 금액은 요청한 3세트·착용 적합성을 보장하지 않습니다.</p><p>바뀐 것은 조합 순서와 아우터 선택 여부입니다. 상품·세트 점수식, 취향 비율, 가격은 그대로입니다. 얇은 긴팔이나 민소매가 남는 사례와 고정 바지의 핏 충돌을 별도로 확인해 주세요.</p>`;
}
$('#outfit-details').addEventListener('toggle',()=>{if($('#outfit-details').open)seen.add('outfit-'+$('#case').value+'-'+$('#purpose').value);});
$('#case').innerHTML=data.outfits.map(c=>`<option value="${c.id}">${c.anchor.item_id} · ${money(c.anchor.price)} · ${esc(c.taste_label)} 100%</option>`).join('');
function resetOutfit(){positions={X:0,Y:0};replacements={};$('#outfit-details').open=false;renderOutfit();}
$('#case').onchange=resetOutfit; $('#purpose').onchange=resetOutfit; $('#goal').onchange=renderPhoto;
for (const name of ['photo','outfit']) $(`#${name}-tab`).onclick=()=>{for(const n of ['photo','outfit']){$('#'+n).hidden=n!==name;$(`#${n}-tab`).setAttribute('aria-pressed',String(n===name));}};
$('#export').onclick=()=>{
  const result={catalog:data.catalog_version,scope:'Human-entered answers; not automatic browser results',photoSamples:1,providerCalls:0,records};
  const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));
  const link=document.createElement('a');link.href=url;link.download='choice-goal-responses-'+new Date().toISOString().replace(/[:.]/g,'-')+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
renderPhoto();renderOutfit();count();
