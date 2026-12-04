// Explicit offline replay of recorded candidate responses. No real authentication or server persistence.
(()=>{
 const all=window.__DEMO_PREVIEW__,key=new URL(location.href).searchParams.get('person')||'jiwon',d=all.cases[key]||all.cases.jiwon;
 const clone=x=>JSON.parse(JSON.stringify(x)),meta={trace:[],request_id:'offline-response-replay',catalog_version:d.flow.search.catalog_version};
 const response=(body,status=200)=>Promise.resolve(new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}}));
 const error=(message,status=409)=>response({...meta,error:message},status);
 const records=d.flow.requests;let member=null,profile=d.features,wishes=[],closet=[],failWish=false,failSave=false;
 const known=[...d.flow.search.similarity_results,...d.flow.board.sets.flat(),...records.flatMap(r=>r.body?.alternatives||[])];
 const same=(a,b)=>JSON.stringify([...a].sort())===JSON.stringify([...b].sort());
 const wishRow=id=>{const item=known.find(i=>i.item_id===id);return item?{item_id:id,snapshot:clone(item),current:{available:true,price:item.price,item:clone(item),catalog_version:meta.catalog_version}}:null;};
 window.fetch=async(url,init={})=>{
  const u=new URL(String(url),'https://offline.example'),p=u.pathname,method=init.method||'GET',body=init.body?JSON.parse(init.body):{};
  if(p==='/api/account/me')return response({...meta,member});
  if(p==='/api/account/login'){
   if(body.username!=='preview'||body.password!=='preview-only-password')return error('상단의 ‘예제 로그인 채우기’를 사용해 주세요. 실제 비밀번호는 입력하지 마세요.',401);
   member={id:d.user_id,username:'preview',csrf:'offline-not-a-secret',expires_at:4102444800};return response({...meta,member});
  }
  if(p==='/api/account/register')return error('이 파일은 실제 가입을 하지 않습니다. 예제 로그인만 사용해 주세요.',422);
  if(p==='/api/account/logout'){member=null;return response({...meta,logged_out:true});}
  if(!member)return error('session_expired',401);
  if(p==='/api/styles')return response(clone(d.styles));
  if(p.startsWith('/api/features/'))return response(clone(profile));
  if(p==='/api/style-profile'){
   if(body.target_audience!==d.conditions.target||!same(body.style_ids,[d.conditions.style]))return error('이 미리보기는 '+d.conditions.name+'의 지정된 대상·스타일 응답만 재생합니다.');
   return response(clone(records.find(r=>r.path===p)?.body||{...meta,stored:true,applied_style:d.flow.search.applied_style}));
  }
  if(p==='/api/recommend')return d.recommend?response(clone(d.recommend)):error('제공된 사진과 예제 문장을 넣고 검색해 주세요.');
  if(p==='/api/personalized-search'){
   if(body.image_base64!==d.photo.split(',')[1]||!['',d.conditions.query].includes(body.query||''))return error('상단의 사진·문장 버튼을 사용해 주세요. 다른 입력의 결과를 새로 계산하지 않습니다.');
   return response(clone(body.query?d.flow.search:d.flow.photo));
  }
  if(p==='/api/wishlist')return response({...meta,items:clone(wishes)});
  if(p.startsWith('/api/wishlist/')){
   const id=decodeURIComponent(p.split('/')[3]);
   if(method==='POST'){if(failWish){failWish=false;return error('account_storage_unavailable',503);}const row=wishRow(id);if(!row)return error('이 상품의 찜 기록은 재생에 포함되지 않습니다.');if(!wishes.some(w=>w.item_id===id))wishes.unshift(row);return response({...meta,saved:true,item_id:id});}
   if(method==='DELETE'){wishes=wishes.filter(w=>w.item_id!==id);return response({...meta,saved:false,item_id:id});}
   return response({...meta,item:clone(wishes.find(w=>w.item_id===id))});
  }
  if(p==='/api/budget-set'){
   const r=records.find(r=>r.path===p);if(body.anchor_item_id!==d.flow.pants[0]||body.budget!==d.conditions.budget||body.season!==r.input.season||body.include_outer!==r.input.include_outer)return error('기록된 조건: 고정 '+d.flow.pants[0]+' · '+d.conditions.budget.toLocaleString()+'원 · '+(key==='jiwon'?'가을·아우터 포함':'여름·아우터 제외')+'를 선택해 주세요.');
   return response(clone(r.body));
  }
  if(p==='/api/outfit/swap'){
   const r=records.find(r=>r.path===p&&same(r.input.item_ids,body.item_ids)&&r.input.swap_slot===body.swap_slot&&(r.input.top_requirement||null)===(body.top_requirement||null));
   return r?response(clone(r.body)):error('이 구성·조건의 다음 대안은 재생 자료에 없습니다.');
  }
  if(p==='/api/closet'&&method==='GET')return response({...meta,outfits:clone(closet)});
  if(p==='/api/closet'&&method==='POST'){
   if(failSave){failSave=false;return error('account_storage_unavailable',503);}
   const actual=[d.flow.savedA,d.flow.savedB].find(x=>same(x.snapshot.items.map(i=>i.item_id),body.item_ids));if(!actual)return error('저장은 실제 검수한 후보 A·B 구성만 재생합니다.');
   let row=closet.find(x=>x.previewKey===body.idempotency_key);if(!row){row={...clone(actual),id:crypto.randomUUID(),source_id:actual.id,name:body.name,previewKey:body.idempotency_key};closet.unshift(row);}return response({...meta,saved:true,outfit:clone(row)});
  }
  if(p.startsWith('/api/closet/')){
   const id=p.split('/')[3],row=closet.find(x=>x.id===id);if(!row)return error('saved_outfit_not_found',404);
   if(method==='DELETE'){closet=closet.filter(x=>x.id!==id);return response({...meta,deleted:true});}
   if(p.endsWith('/edit')){const r=records.find(x=>x.path==='/api/closet/'+row.source_id+'/edit');return r?response({...clone(r.body),editing_saved_id:id}):error('실제 검수한 후보 A의 재편집만 재생합니다.');}
   return response({...meta,outfit:clone(row)});
  }
  if(p==='/api/events')return response({...meta,stored:true});
  return error('이 경로는 오프라인 재생에 포함되지 않습니다.');
 };
 const mapped=value=>{if(typeof value!=='string')return value;const m=value.match(/\/api\/images\/([^?]+)/);return m?all.images[m[1]]||'images/unavailable.svg':value;};
 const original=Element.prototype.setAttribute;Element.prototype.setAttribute=function(k,v){return original.call(this,k,this.tagName==='IMG'&&k==='src'?mapped(v):v);};
 const descriptor=Object.getOwnPropertyDescriptor(HTMLImageElement.prototype,'src');Object.defineProperty(HTMLImageElement.prototype,'src',{...descriptor,set(v){descriptor.set.call(this,mapped(v));}});
 const fill=(label,value)=>{const el=document.querySelector(`input[aria-label="${label}"]`);if(el){Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,value);el.dispatchEvent(new Event('input',{bubbles:true}));}};
 document.querySelector('#person').value=key;document.querySelector('#person').onchange=e=>location.search='?person='+e.target.value;
 document.querySelector('#fill-account').onclick=()=>{fill('아이디','preview');fill('비밀번호','preview-only-password');};
 document.querySelector('#fill-query').onclick=()=>fill('찾고 싶은 옷',d.conditions.query);
 document.querySelector('#fill-photo').onclick=()=>{const input=document.querySelector('input[type=file]');if(input){const bytes=Uint8Array.from(atob(d.photo.split(',')[1]),x=>x.charCodeAt(0)),dt=new DataTransfer();dt.items.add(new File([bytes],d.conditions.file,{type:'image/png'}));input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));}};
 document.querySelector('#wish-failure').onclick=()=>{failWish=true;document.querySelector('#preview-notice').textContent='다음 찜 실패를 재생합니다. 다시 누르면 재시도합니다.';};
 document.querySelector('#save-failure').onclick=()=>{failSave=true;document.querySelector('#preview-notice').textContent='다음 코디 저장 실패를 재생합니다.';};
 document.querySelector('#guide').textContent=d.conditions.name+' · '+(key==='jiwon'?'여성·클래식·가을·아우터 포함·20만원':'남성·스트릿·여름·아우터 제외·12만원')+' → 바지 '+d.flow.pants[0]+' → '+d.flow.swap1.item_id+' → '+d.flow.swap2.item_id+' → 후보 A 저장 → 다시 편집 → '+d.flow.savedB.snapshot.items.find(i=>i.slot==='top').item_id+' → 후보 B 저장';
})();
