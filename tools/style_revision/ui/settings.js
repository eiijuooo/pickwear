export function mountSettings({root,data,esc,api}) {
  const IDKEY='style-revision-preview-id', SIGNAL='style-revision-preview-saved';
  let id=localStorage.getItem(IDKEY)||crypto.randomUUID(), profile=null, draft={target_audience:'',styles:[]}, epoch=0, busy=false;
  localStorage.setItem(IDKEY,id);
  const names=()=>draft.styles.map(k=>data.policy.styles.find(s=>s.key===k).name).join(' · ')||'지정 안 함';
  const say=(message,error=false)=>{const e=root.querySelector('#save-status');if(e){e.textContent=message;e.className='status'+(error?' error':'');}};
  function render(){
    root.innerHTML=`<div class="settings"><div class="steps"><span class="active"><b>1</b>사용자 설정</span><i class="line"></i><span><b>2</b>상품 찾기</span><i class="line"></i><span><b>3</b>완료</span></div><div class="intro"><div class="eyebrow">YOUR PREFERENCES</div><h1>어떤 스타일을 찾고 있나요?</h1><p class="muted">쇼핑 대상과 먼저 보고 싶은 스타일만 골라 주세요.</p></div><div class="card">
    <section class="settings-row"><div class="row-title"><span>01</span><h2>내 사용자 ID</h2></div><div><div class="id-field"><code id="profile-id">${esc(id)}</code><button class="secondary" id="copy-id">복사</button></div><small>이 브라우저에서는 같은 ID로 이어져요. 공용 사이트 로그인과는 별개예요.</small><details class="new-id"><summary>다른 사용자로 바꾸기</summary><label>기존 ID <input id="switch-id" placeholder="이전에 사용한 UUID" autocomplete="off"></label><div class="pills"><button id="load-id">이 ID 사용</button><button id="new-id">새 ID 만들기</button></div><small>이 미리보기 ID는 인증 수단이 아니에요. 개인·민감 정보는 저장하지 마세요.</small></details></div></section>
    <section class="settings-row"><div class="row-title"><span>02</span><h2>쇼핑 대상</h2></div><div><div class="pills audiences">${[['men','남성'],['women','여성'],['unisex','공용']].map(([key,name])=>`<button data-audience="${key}" aria-pressed="${draft.target_audience===key}">${draft.target_audience===key?'✓ ':''}${name}</button>`).join('')}</div><p class="settings-note" id="audience-note">${draft.target_audience==='unisex'?'공용으로 등록된 상품만 찾아요. 전체 상품과 달라요.':'남성·여성 선택에는 공용으로 등록된 상품도 포함돼요.'}</p></div></section>
    <section class="settings-row"><div class="row-title"><span>03</span><h2>스타일</h2></div><div><button id="no-style" class="no-style" aria-pressed="${!draft.styles.length}">${!draft.styles.length?'✓ ':''}지정 안 함 <small> · 검색 조건부터 살펴볼게요</small></button><div class="style-grid">${data.policy.styles.filter(s=>data.policy.recommended.includes(s.key)).map(s=>`<button class="style-tile" data-style="${s.key}" aria-pressed="${draft.styles.includes(s.key)}"><strong>${esc(s.name)}<span>${draft.styles.includes(s.key)?'✓':'＋'}</span></strong><small>${esc(s.description)}</small></button>`).join('')}</div><p class="settings-note">선택은 최대 2개. 둘 중 하나에 근거가 있는 상품을 우선하는 안이며, 비율은 입력하지 않아요.</p></div></section>
    <details><summary>이전에 저장한 설정은 어떻게 되나요?</summary><p class="muted">기존 핏·색 질문·여섯 유형 비율·수동 가중치는 legacy로 보존하고 이 스타일 모드에 자동 적용하지 않는 안입니다. 핏·색·상품 최대 가격은 상품 찾기에서, 전체 코디 예산은 코디 단계에서 지정합니다.</p></details>
    <div class="bottom"><div><strong id="selection-summary">${esc(names())}</strong><div id="save-status" class="status">${profile?'미리보기 저장값 복원됨':'아직 저장하지 않았어요'}</div><small>여기서 저장해도 실제 고객 설정은 바뀌지 않아요.</small></div><button class="primary" id="next">상품 찾기 →</button></div></div></div>`;
    root.querySelectorAll('[data-audience]').forEach(b=>b.onclick=()=>{draft.target_audience=b.dataset.audience;render();say('변경 사항을 확인한 뒤 상품 찾기를 눌러 주세요.');});
    root.querySelectorAll('[data-style]').forEach(b=>b.onclick=()=>{const k=b.dataset.style;if(draft.styles.includes(k))draft.styles=draft.styles.filter(x=>x!==k);else if(draft.styles.length<2)draft.styles=[...draft.styles,k];else return say('최대 2개까지 골라 주세요. 선택한 스타일을 다시 누르면 해제돼요.',true);render();});
    root.querySelector('#no-style').onclick=()=>{draft.styles=[];render();};
    root.querySelector('#copy-id').onclick=async()=>{try{await navigator.clipboard.writeText(id);say('ID를 복사했어요.');}catch{say('ID를 직접 선택해서 복사해 주세요.');}};
    root.querySelector('#new-id').onclick=()=>load(crypto.randomUUID());
    root.querySelector('#load-id').onclick=()=>load(root.querySelector('#switch-id').value.trim());
    root.querySelector('#next').onclick=saveProfile;
  }
  async function load(next){
    if(!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(next))return say('올바른 UUID를 입력해 주세요.',true);
    const token=++epoch;busy=false;profile=null;draft={target_audience:'',styles:[]};
    id=next;localStorage.setItem(IDKEY,id);render();say('이 ID의 설정을 확인 중이에요.');root.querySelector('#next').disabled=true;
    try{const r=await api('/api/profile?user_id='+encodeURIComponent(id));if(token!==epoch)return;profile=r.profile;draft=profile?{target_audience:profile.target_audience,styles:[...profile.styles]}:{target_audience:'',styles:[]};render();}
    catch{if(token===epoch){render();say('설정을 읽지 못했어요. ID를 다시 선택해 주세요.',true);root.querySelector('#next').disabled=true;}}
  }
  async function saveProfile(){
    if(busy)return;if(!draft.target_audience)return say('쇼핑 대상을 골라 주세요.',true);
    const token=epoch;busy=true;root.querySelectorAll('button,input').forEach(e=>e.disabled=true);say('미리보기 설정 저장 중…');
    try{const r=await api('/api/profile',{user_id:id,...draft,expected_version:profile?.version||0});if(token!==epoch)return;profile=r.profile;draft={target_audience:profile.target_audience,styles:[...profile.styles]};localStorage.setItem(SIGNAL,JSON.stringify({id,version:profile.version,at:Date.now()}));searchScreen();}
    catch(e){if(token===epoch){render();say(e.status===409?'다른 탭에서 설정이 바뀌었어요. ID를 다시 불러온 뒤 확인해 주세요.':'저장하지 못했어요. 입력을 유지했으니 다시 눌러 주세요.',true);}}
    finally{busy=false;}
  }
  function searchScreen(){
    root.innerHTML=`<div class="search-prototype"><div class="steps"><span><b>1</b>사용자 설정</span><i class="line"></i><span class="active"><b>2</b>상품 찾기</span><i class="line"></i><span><b>3</b>완료</span></div><h1>원하는 옷을 찾아보세요</h1><p>미리보기 저장 완료 · ${esc(names())}</p><small>사용자 ID ${esc(id)}</small><div class="card"><div class="input-row"><input aria-label="검색 조건 예시" placeholder="예: 검정색 레귤러핏 바지, 6만원 이하"><button id="prototype-search" class="primary">검색 연결 범위 보기</button></div><div class="warning" id="search-scope">검색·코디는 아직 새 스타일로 연결하지 않았습니다. 구성 확정 후 실제 고객 API로 검수합니다. 여기서는 ID별 설정 저장·복원만 동작합니다.</div></div><button id="back" style="margin-top:20px">사용자 설정으로 돌아가기</button></div>`;
    root.querySelector('#back').onclick=render;root.querySelector('#prototype-search').onclick=()=>{root.querySelector('#search-scope').textContent='실행한 검색 요청은 0건입니다. 문장 조건은 필터/순위 신호의 실제 적용 여부를 응답에서 확인하도록 개발할 예정입니다.';};
  }
  const onStorage=e=>{if(e.key===IDKEY&&e.newValue&&e.newValue!==id)load(e.newValue);if(e.key===SIGNAL){try{if(JSON.parse(e.newValue).id===id)load(id);}catch{}}};
  addEventListener('storage',onStorage);load(id);
  return ()=>{epoch++;removeEventListener('storage',onStorage);};
}
