import {useRef} from 'react';
export async function originalFile() {
  const response=await fetch('/original.png');
  if(!response.ok)throw new Error('제공된 사진을 읽지 못했어요.');
  return new File([await response.blob()],'테스트 바지.png',{type:'image/png'});
}
export async function isOriginal(file:File,sha:string) {
  const digest=await crypto.subtle.digest('SHA-256',await file.arrayBuffer());
  return Array.from(new Uint8Array(digest)).map(v=>v.toString(16).padStart(2,'0')).join('')===sha;
}
export function PhotoPicker({choose,name,onError}:{choose:(f:File)=>void;name?:string;onError:(s:string)=>void}) {
  const input=useRef<HTMLInputElement>(null);
  return <section className="preview-photo-picker" aria-label="검색 사진 선택">
    <img src="/original.png" alt="과제에 사용할 바지 사진"/>
    <div><strong>{name?'선택한 사진: '+name:'사진으로 비슷한 옷 찾기'}</strong>
      <div className="preview-photo-actions">
        <button onClick={()=>void originalFile().then(choose).catch(e=>onError(e.message))}>제공된 사진 선택</button>
        <label>내 파일에서 선택<input ref={input} aria-label="비교할 사진 선택" type="file" accept="image/png,image/jpeg" onChange={e=>{const f=e.target.files?.[0];if(f)choose(f);e.target.value='';}}/></label>
      </div>
      <small>테스트 바지.png 한 장의 기존 결과를 재생합니다. 선택 후 검색을 눌러 주세요.</small>
      <a href="/original.png" download="테스트 바지.png">원본 사진 내려받기</a>
    </div>
  </section>;
}
