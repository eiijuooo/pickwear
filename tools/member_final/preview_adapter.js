// Standalone, explicitly labelled response replay. Never sends credentials or requests.
(()=>{
 const data=window.__MEMBER_PREVIEW__,records=data.records;
 const clone=x=>JSON.parse(JSON.stringify(x));
 const response=(body,status=200)=>Promise.resolve(new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}}));
 const find=(path,method='POST',predicate=()=>true)=>records.find(r=>r.path===path&&r.method===method&&r.status===200&&predicate(r))?.body;
 const originalMember=find('/api/account/register').member;
 let logged=false,member=clone(originalMember),profile=null,items=[],lastBoard=null,swapCount=0,failSave=false,failDelete=false;
 const error=(message,status=409)=>response({error:message,trace:[],request_id:'preview-response-replay',catalog_version:'v20261125-0215'},status);
 const auth=()=>logged?null:error('session_expired',401);
 window.fetch=async(url,init={})=>{
  const u=new URL(String(url),'https://member.test'),path=u.pathname,method=init.method||'GET',body=init.body?JSON.parse(init.body):{};
  if(path==='/api/account/me')return response({member:logged?member:null});
  if(path==='/api/account/register'||path==='/api/account/login'){
   if(path.endsWith('/register'))return error('이 미리보기는 실제 가입을 하지 않아요. 로그인 화면에서 ‘미리보기 계정 채우기’를 눌러 주세요.',422);
   if(body.username!=='preview'||body.password!=='preview-only-password')return error('예제 계정만 사용할 수 있어요. 상단 ‘미리보기 계정 채우기’를 눌러 주세요. 실제 비밀번호를 입력하지 마세요.',401);
   logged=true;member={...clone(originalMember),username:'preview',csrf:'preview-not-a-secret'};
   return response({member});
  }
  if(path==='/api/account/logout'){logged=false;return response({logged_out:true});}
  if(auth())return auth();
  if(path==='/api/styles')return response(clone(find(path,'GET')));
  if(path.startsWith('/api/features/')){
   const r=clone(records.find(r=>r.path.startsWith('/api/features/')&&r.status===200)?.body);
   if(profile){r.features.preferences=profile.preferences;r.features.feature_version=profile.feature_version;r.features.style_version=profile.feature_version;}
   return response(r);
  }
  if(path==='/api/style-profile'){
   if(body.target_audience!=='women'||JSON.stringify(body.style_ids)!==JSON.stringify(['classic']))return error('이 파일은 여성·클래식의 실제 검수 응답을 재생해요. 다른 설정은 배포 전 실제 API 검수 범위와 구분해 주세요.');
   profile=clone(find(path));return response(profile);
  }
  if(path==='/api/recommend')return response(clone(find(path,'GET')));
  if(path==='/api/personalized-search'){
   const row=records.find(r=>r.path===path&&r.status===200&&r.input.query===body.query);
   if(!row||body.image_base64!==data.photo.split(',')[1])return error('이 파일은 제공된 원본 사진과 예제 문장의 실제 응답만 재생해요. 상단에서 원본 사진과 예제 검색어를 채워 주세요.');
   return response(clone(row.body));
  }
  if(path==='/api/budget-set'){
   const row=records.find(r=>r.path===path&&r.status===200&&r.input.season===body.season&&r.input.include_outer===body.include_outer);
   if(!row||body.anchor_item_id!=='4239128'||body.budget!==200000)return error('재생은 고정 바지4239128·예산20만원·가을/아우터 포함 조건에 한정돼요.');lastBoard=clone(row.body);swapCount=0;return response(lastBoard);
  }
  if(path==='/api/outfit/swap'){
   const rows=records.filter(r=>r.path===path&&r.status===200&&r.input.top_requirement===body.top_requirement&&JSON.stringify(r.input.item_ids)===JSON.stringify(body.item_ids));
   const row=rows[Math.min(swapCount++,rows.length-1)];if(!row)return error('이 조건의 교체 응답은 이 파일에 없어요.');
   return response(clone(row.body));
  }
  if(path==='/api/closet'&&method==='GET')return response({outfits:items});
  if(path==='/api/closet'&&method==='POST'){
   if(failSave){failSave=false;return error('account_storage_unavailable',503);}
   const base=clone(find(path).outfit),known=records.flatMap(r=>[...(r.body?.sets||[]).flat(),...(r.body?.alternatives||[])]);
   // Replay only an actually validated composition; never calculate prices in the screen.
   const same=body.item_ids.every(id=>base.snapshot.items.some(i=>i.item_id===id));
   if(!same)return error('이 파일의 저장 예시는 얇은 긴팔 5795949로 교체한 실제 검수 구성에 한정돼요. 먼저 첫 번째 얇은 긴팔을 적용하는 단계까지 진행해 주세요.');
   const existing=items.find(i=>i.previewKey===body.idempotency_key);
   if(existing)return response({outfit:existing,saved:true});
   base.id=crypto.randomUUID();base.previewKey=body.idempotency_key;base.name=body.name;
   items.unshift(base);return response({outfit:base,saved:true});
  }
  if(path.startsWith('/api/closet/')){
   const id=path.split('/')[3],row=items.find(i=>i.id===id);if(!row)return error('saved_outfit_not_found',404);
   if(method==='DELETE'){if(failDelete){failDelete=false;return error('account_storage_unavailable',503);}items=items.filter(i=>i.id!==id);return response({deleted:true});}
   if(path.endsWith('/edit'))return response(clone(records.find(r=>r.path.endsWith('/edit')&&r.status===200).body));
   const detail=records.find(r=>r.path.startsWith('/api/closet/')&&!r.path.endsWith('/edit')&&r.method==='GET'&&r.status===200)?.body?.outfit;
   return response({outfit:{...row,edit_basis:clone(detail?.edit_basis||null),edit_available:detail?.edit_available}});
  }
  if(path==='/api/events')return response({stored:true});
  return error('이 화면 항목은 응답 재생에 포함되지 않았어요.');
 };
 const mapped=value=>{if(typeof value!=='string')return value;const match=value.match(/\/api\/images\/([^?]+)/);return match&&data.images[match[1]]||value;};
 const original=Element.prototype.setAttribute;
 Element.prototype.setAttribute=function(k,v){return original.call(this,k,this.tagName==='IMG'&&k==='src'?mapped(v):v);};
 const descriptor=Object.getOwnPropertyDescriptor(HTMLImageElement.prototype,'src');
 Object.defineProperty(HTMLImageElement.prototype,'src',{...descriptor,set(value){descriptor.set.call(this,mapped(value));}});
 const fill=(label,value)=>{const input=document.querySelector(`input[aria-label="${label}"]`);if(!input)return;
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,value);input.dispatchEvent(new Event('input',{bubbles:true}));};
 document.getElementById('fill-account').onclick=()=>{fill('아이디','preview');fill('비밀번호','preview-only-password');};
 document.getElementById('fill-query').onclick=()=>fill('찾고 싶은 옷',data.query);
 document.getElementById('fill-photo').onclick=()=>{const input=document.querySelector('input[type=file]');if(!input)return;const binary=Uint8Array.from(atob(data.photo.split(',').pop()),c=>c.charCodeAt(0));const dt=new DataTransfer();dt.items.add(new File([binary],'검수 원본.png',{type:'image/png'}));input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));};
 document.getElementById('save-failure').onclick=()=>{failSave=true;document.getElementById('preview-notice').textContent='다음 저장 요청에 실패 응답을 재생합니다.';};
 document.getElementById('delete-failure').onclick=()=>{failDelete=true;document.getElementById('preview-notice').textContent='다음 삭제 요청에 실패 응답을 재생합니다.';};
 document.getElementById('expire').onclick=()=>{logged=false;document.getElementById('preview-notice').textContent='다음 내 코디 조회에서 만료 안내가 나타납니다.';};
})();
