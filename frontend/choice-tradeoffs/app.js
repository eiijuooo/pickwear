const $ = (s, root=document) => root.querySelector(s);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = v => Number(v).toLocaleString('ko-KR')+'원';
const date = v => v && Number.isFinite(new Date(v).getTime()) ? new Date(v).toLocaleDateString('ko-KR',{timeZone:'Asia/Seoul'}) : '미확인';
const vocabulary = {khaki:'카키',green:'녹색',black:'검정',white:'흰색',ivory:'아이보리',gray:'회색',beige:'베이지',brown:'갈색',blue:'파랑',navy:'네이비',regular:'레귤러',over:'오버',slim:'슬림',long:'긴',short:'짧은',sleeveless:'민소매',normal:'보통',thin:'얇음',thick:'두꺼움',none:'해당 없음'};
const words = v => vocabulary[v] || v || '미확인';
const slots = {top:'상의',bottom:'바지',outer:'아우터'};
const storageKey='pw-choice-tradeoffs-20261127-answers';
let data;
try {const response=await fetch('data.json');if(!response.ok)throw Error();data=await response.json();}
catch {$('#load-error').textContent='비교 자료를 불러오지 못했습니다. 미리보기 서버를 확인한 뒤 새로고침해 주세요.';throw Error('Review data unavailable');}
let records=[];
try {const saved=JSON.parse(localStorage.getItem(storageKey)||'[]');if(Array.isArray(saved))records=saved;} catch {}
let setIndex=0, selection=null, photoGoal=null, photoViews=0;
const revealed=new Set();
const names={current:'현재 유사도순',global_color:'전체 후보 색 우선',nearby_color:'가까운 유사도 안에서 색 우대'};
function product(p, withSlot=false) {
  return `<article class="product${p.locked?' locked':''}" data-item-id="${esc(p.item_id)}">${withSlot?`<span class="tag">${slots[p.slot]} · ${p.locked?'고정한 옷':'교체 대상'}</span>`:''}<img loading="lazy" src="images/${esc(p.item_id)}.image" alt="${esc(p.name)}"><h4>${esc(p.name)}</h4><p class="price">${money(p.price)}</p><small title="${esc(p.price_checked_at)}">가격 확인 ${date(p.price_checked_at)}</small><small>상품 ID ${esc(p.item_id)}</small><p>색 ${esc(words(p.color))}${p.curation_reasons?.includes('color_mismatch')?' (확인 필요)':''} · 핏 ${esc(words(p.fit))}</p>${withSlot?`<small>소매 ${esc(words(p.sleeve))} · 두께 ${esc(words(p.thickness))}</small>`:''}</article>`;
}
function photoCase(){return data.photo.find(p=>p.id===$('#cap').value);}
function photoOrders(){return $('#cap').value==='none'?[['P','current'],['Q','nearby_color'],['R','global_color']]:[['P','global_color'],['Q','current'],['R','nearby_color']];}
function renderPhoto(){
  const p=photoCase();$('#photo-details').open=false;
  $('#price-scope').textContent=p.price_max===null?'현재 적용: 상품 가격 상한 없음.':'현재 적용: 사진 검색 상품 각각 100,000원 이하.';
  $('#photo-groups').innerHTML=photoOrders().map(([label,method])=>`<section class="variant" data-photo-method="${method}"><h3>묶음 ${label}</h3><div class="products">${p.variants[method].rows.map(r=>product(r)).join('')}</div></section>`).join('');
  const unique=new Map(Object.values(p.variants).flatMap(v=>v.rows).map(r=>[r.item_id,r]));
  $('#photo-form [name=choice]').innerHTML='<option value="">선택 전</option><option value="none">고를 대체 상품 없음</option>'+[...unique.values()].map(r=>`<option value="${esc(r.item_id)}">${esc(r.item_id+' · '+r.name)}</option>`).join('');
  $('#photo-form').reset();$('#photo-form .saved').textContent='';
  $('#photo-metrics').innerHTML=`<p>${photoOrders().map(([l,m])=>`${l}: ${names[m]}`).join(' / ')}</p><p>같은 ${p.candidate_count}후보에서 순서만 비교했습니다. 새 안은 구간 최고 유사도와의 차이가 0.01 이하인 묶음 안에서만 색을 우대합니다. 사람에게 같은 정도로 닮았다고 검증된 임계값은 아닙니다.</p><div class="table-wrap"><table><tr><th>방식</th><th>색 일치 / 미확인</th><th>레귤러 속성</th><th>새로 진입 / 이탈 ID</th></tr>${Object.entries(p.variants).map(([k,v])=>`<tr><td>${names[k]}</td><td>${v.metrics.color_matches}/5 · ${v.metrics.color_unknown}</td><td>${v.metrics.regular_fit}/5</td><td>${v.metrics.entered.join(', ')||'없음'} / ${v.metrics.left.join(', ')||'없음'}</td></tr>`).join('')}</table></div><p>상위 5개 집합은 근접 색 우대에서 그대로입니다. 전체 색 우선은 상한이 없을 때 223,500원 오버핏을 올립니다. 10만원 상한에서는 다른 상품으로 바뀌므로 색·실루엣·가격을 함께 봐야 합니다.</p><p>0.005·0.02 구간도 격리 계산했습니다. 폭에 따라 승격 상품이 달라졌으므로 0.01을 최적값으로 판단하지 않습니다. 핏 우선은 기존 표본에서 변화가 없었습니다. 실루엣·포켓·실측 기장·동일 상품·새 사진 정확도는 이 숫자로 보장하지 않습니다.</p>`;
}
function outfitCase(){return data.outfits.find(c=>c.id===$('#case').value);}
function baseGroup(){return outfitCase().bases[$('#basis').value];}
function baseSet(){return baseGroup().sets[setIndex];}
function hasGoal(){return $('#long').value==='yes';}
function outfitOrders(){return data.outfits.indexOf(outfitCase())%2===0?[['P','current'],['Q','long_first']]:[['P','long_first'],['Q','current']];}
function orderRows(method){return baseSet().orders[hasGoal()?method:'current'];}
function selectedAlternative(){return selection?baseSet().orders.current.find(a=>a.item_id===selection.id):null;}
function renderBoard(){
  const base=baseSet(), chosen=selectedAlternative(), shown=chosen||base;
  $('#board').innerHTML=`<div class="total" data-total="${shown.total}">합계 ${money(shown.total)}<small>코디 예산 200,000원 · 남은 금액 ${money(shown.remaining)}</small></div><div class="products">${shown.items.map(p=>product(p,true)).join('')}</div>`;
  const old=base.items.find(p=>p.slot==='top');
  $('#swap-status').innerHTML=chosen?`<div class="swap-note">상의 교체 비교: ${esc(old.name)} → ${esc(chosen.name)}<br>원래 상의 대비 차액 ${chosen.delta>0?'+':''}${money(chosen.delta)} · 새 합계 ${money(chosen.total)}<br>고정 바지 ${esc(outfitCase().anchor.item_id)} 유지</div>`:'';
  $('#reset-swap').hidden=!chosen;
}
function alternative(a,method,label){
  return `<div class="alternative" data-alt-id="${esc(a.item_id)}">${product(a.top_item)}${hasGoal()?`<p>${a.goal_match===true?'긴팔 셔츠·니트 조건 일치':a.goal_match===null?'소매·종류 확인 필요':'그 밖의 상의'}</p>`:''}<p>교체 합계 ${money(a.total)}<br>원래 상의 대비 ${a.delta>0?'+':''}${money(a.delta)}</p><button data-alt="${esc(a.item_id)}" data-method="${method}" data-label="${label}">이 상의로 비교</button></div>`;
}
function renderOutfit(){
  const c=outfitCase(), group=baseGroup(), base=baseSet(), matches=base.metrics.long_first.matches;
  $('#long-state').textContent=hasGoal()?'긴팔 먼저 보기 켜짐: 비교 묶음 한쪽에서 기존 긴팔 셔츠·니트를 앞으로 옮깁니다. 대안 수·가격·점수는 그대로이며, 차액은 원래 상의 기준입니다.':'긴팔 먼저 보기 꺼짐: 두 묶음 모두 기본 대안 순서입니다. 원할 때만 위에서 긴팔 먼저 보기를 선택하세요.';
  $('#clear-long').hidden=!hasGoal();
  $('#sets').innerHTML=group.sets.map((s,i)=>`<button data-set="${i}" aria-pressed="${i===setIndex}">${i+1}안 · ${money(s.total)}</button>`).join('');
  let note=!base.items.some(p=>p.slot==='top')?'현재 세트에는 상의가 없어 상의 교체 대안도 없습니다. 상의 우선 검토안을 선택하면 이미 계산된 다른 구성을 볼 수 있습니다.':hasGoal()?(matches?`기존 대안 ${base.alternatives.length}개 중 긴팔 셔츠·니트 ${matches}개가 있습니다.${base.original_top_goal_match?' 원래 상의도 이 조건을 충족하므로 그대로 유지할 수 있습니다.':''}`:'반환된 상의 대안 안에 요청한 긴팔 셔츠·니트가 없습니다. 다른 세트를 확인해 주세요.'):'상의 조건 미지정: 두 묶음 모두 기존 대안 순서를 그대로 보여줍니다.';
  if(!base.outer_present)note+=' 이 세트에는 아우터가 없습니다. 긴팔로 교체해도 아우터가 생기지는 않습니다.';
  note+=' 아우터 제외·예산 변경은 실제 고객 화면에서 가능합니다. 이 비교 화면에서는 새 코디를 계산하지 않습니다.';
  $('#availability').textContent=note;
  renderBoard();
  $('#alternative-groups').innerHTML=outfitOrders().map(([label,method])=>`<section class="variant" data-order="${method}"><h3>대안 묶음 ${label}</h3>${orderRows(method).length?`<div class="products">${orderRows(method).map(a=>alternative(a,method,label)).join('')}</div>`:'<p>이 세트에서 반환된 상의 대안이 없습니다.</p>'}</section>`).join('');
  document.querySelectorAll('[data-set]').forEach(b=>b.onclick=()=>{setIndex=Number(b.dataset.set);selection=null;resetForm();renderOutfit();});
  document.querySelectorAll('[data-alt]').forEach(b=>b.onclick=()=>{selection={id:b.dataset.alt,method:b.dataset.method,label:b.dataset.label};renderBoard();$('#swap-status').scrollIntoView({block:'center'});});
  $('#outfit-metrics').innerHTML=`<p>${outfitOrders().map(([l,m])=>`${l}: ${!hasGoal()?'기존 순서':m==='current'?'기존 세트 점수순':'요청한 긴팔 셔츠·니트 우선'}`).join(' / ')}</p><p>현재 선택한 세트의 같은 ${base.alternatives.length}개 대안을 유지합니다. 반환 세트 수·교체 가능한 상품 수·개별 세트 점수는 늘어나지 않습니다.</p><div class="table-wrap"><table><tr><th>순서</th><th>첫 조건 일치 순위</th><th>앞 3개 중 일치</th><th>첫 대안 합계 / 기존 점수</th></tr>${['current','long_first'].map(method=>{const m=base.metrics[hasGoal()?method:'current'];return `<tr><td>${method==='current'?'기존':'비교안'}</td><td>${m.first_match??'없음'}</td><td>${m.top3_matches}</td><td>${m.first_total===null?'없음':money(m.first_total)+' / '+m.first_set_score.toFixed(4)}</td></tr>`;}).join('')}</table></div><p>가격·원래 코디의 차액은 각 대안에 표시했습니다. 긴팔을 앞에 놓으면 기존 점수순보다 낮은 점수나 높은 가격의 대안이 먼저 나올 수 있습니다. 고정 상품은 바뀌지 않습니다.</p>`;
}
function resetForm(){$('#outfit-form').reset();$('#outfit-form .saved').textContent='';$('#outfit-details').open=false;}
function resetOutfit(){setIndex=0;selection=null;resetForm();renderOutfit();}
function count(){$('#response-count').textContent=`직접 입력한 사람 응답 ${records.length}건`;}
function record(form, context){
  const who=$('#evaluator').value.trim(), answers=Object.fromEntries(new FormData(form));
  if(!who){$('.saved',form).textContent='아래 평가자 별칭을 적어 주세요.';$('#evaluator').focus();return;}
  if(!answers.choice||!answers.reason.trim()){$('.saved',form).textContent='선택과 이유를 적어 주세요.';return;}
  const next=[...records,{...context,answers,evaluator:who,catalog:data.catalog,source:'human-entered response, not automated QA',at:new Date().toISOString()}];
  try{localStorage.setItem(storageKey,JSON.stringify(next));records=next;count();$('.saved',form).textContent='이 브라우저에 기록했습니다. JSON을 내려받을 수 있습니다.';}
  catch{$('.saved',form).textContent='기록을 저장하지 못했습니다. 입력은 유지됩니다.';}
}
$('#photo-form').onsubmit=e=>{e.preventDefault();if(!photoGoal)return;record(e.currentTarget,{kind:'photo',goal:photoGoal,price_max:photoCase().price_max,methods:photoOrders(),revealed:revealed.has('photo-'+$('#cap').value)});};
$('#outfit-form').onsubmit=e=>{e.preventDefault();record(e.currentTarget,{kind:'outfit',case:outfitCase().id,basis:$('#basis').value,set:setIndex+1,wanted_long:hasGoal(),selected_alternative:selection,methods:outfitOrders(),revealed:revealed.has('outfit-'+outfitCase().id+'-'+$('#basis').value)});};
$('#photo-details').ontoggle=()=>{if($('#photo-details').open)revealed.add('photo-'+$('#cap').value);};
$('#outfit-details').ontoggle=()=>{if($('#outfit-details').open)revealed.add('outfit-'+outfitCase().id+'-'+$('#basis').value);};
$('#cap').onchange=renderPhoto;
$('#photo-goal').onchange=()=>{photoGoal=null;$('#photo-results').hidden=true;$('#show-photo').disabled=!$('#photo-goal').value;$('#photo-goal-status').textContent='선택한 기준으로 판단할 준비가 되면 결과 보기를 누르세요.';};
$('#show-photo').onclick=()=>{if(!$('#photo-goal').value)return;photoGoal={feature:$('#photo-goal').value,chosen_before_display:true,first_result_view_on_this_page:photoViews===0,previous_result_views:photoViews,at:new Date().toISOString()};renderPhoto();$('#photo-results').hidden=false;$('#photo-goal-status').textContent='판단 기준: '+$('#photo-goal').selectedOptions[0].textContent+' · 색 우대 세 방식의 같은 후보를 이 기준으로 비교해 주세요.'+(photoViews?' 앞서 본 결과를 다시 보는 기록이며 첫 판단과 구분합니다.':' 이 페이지에서 처음 결과를 여는 기록입니다.');photoViews++;};
$('#case').innerHTML=data.outfits.map(c=>`<option value="${c.id}">${esc(c.anchor.item_id)} · ${money(c.anchor.price)} · ${esc(c.taste_label)} 100%</option>`).join('');
for(const id of ['case','basis'])$('#'+id).onchange=resetOutfit;
$('#long').onchange=()=>{selection=null;resetForm();renderOutfit();};
$('#clear-long').onclick=()=>{$('#long').value='no';selection=null;resetForm();renderOutfit();$('#long').focus();};
$('#reset-swap').onclick=()=>{selection=null;renderBoard();};
for(const section of ['photo','outfit'])$('#'+section+'-tab').onclick=()=>{for(const id of ['photo','outfit']){$('#'+id).hidden=id!==section;$('#'+id+'-tab').setAttribute('aria-pressed',String(id===section));}};
$('#export').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify({catalog:data.catalog,scope:'Human responses only; automated QA excluded',records},null,2)],{type:'application/json'}));const link=document.createElement('a');link.href=url;link.download='choice-tradeoffs-'+new Date().toISOString().replace(/[:.]/g,'-')+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
renderPhoto();renderOutfit();count();
