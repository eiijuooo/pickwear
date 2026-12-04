import {useEffect,useState} from 'react';
import {imageUrl} from '../api';
import type {StyleOption} from '../styleTypes';
import type {SavedOutfit} from './closetApi';
import {money} from '../Card';

const TARGET:Record<string,string>={all:'전체',men:'남성',women:'여성',unisex:'공용'};
const SEASON:Record<string,string>={spring:'봄',summer:'여름',autumn:'가을',fall:'가을',winter:'겨울'};
const OUTER:Record<string,string>={auto:'자동',yes:'포함',no:'제외',exclude:'제외',include:'포함',off:'제외',on:'포함'};
export const targetName=(key?:string|null)=>key?TARGET[key]||'확인 필요':'지정 안 함';
export const seasonName=(key?:string|null)=>key?SEASON[key]||'확인 필요':'지정 안 함';
export function styleText(ids:string[],options:StyleOption[]) {
  if(!ids.length)return '지정 안 함';
  const names=ids.map(id=>{const o=options.find(o=>o.key===id);return (o?.name||'이름 확인 필요')+(o?.selectable===false?' (이전 선택 · 현재 우대 미적용)':'');});
  const effective=ids.filter(id=>options.find(o=>o.key===id)?.selectable!==false);
  return names.join(' · ')+(effective.length===2?' — 둘 중 하나에 맞는 상품을 우대':'');
}
export function SavedImage({id,name,compact=false}:{id:string;name:string;compact?:boolean}) {
  const [missing,setMissing]=useState(false);
  useEffect(()=>setMissing(false),[id]);
  return <div className="saved-image">{missing?<span role="img" aria-label={`${name} 사진을 불러올 수 없음`}>{compact?'사진 없음':'사진을 불러올 수 없어요'}</span>:<img src={imageUrl(id)} alt={name} onError={()=>setMissing(true)}/>}</div>;
}
export function SavedConditions({record,options}:{record:SavedOutfit;options:StyleOption[]}) {
  const p=record.snapshot.params,basis=record.edit_basis;
  return <><details><summary>저장한 조건 · 상품 정보</summary><p>쇼핑 대상 {targetName(p.target_audience)} · 계절 {seasonName(p.season)}</p>
    <p>스타일 {styleText(record.snapshot.applied_style.style_ids,options)}</p>
    <p>상의 {p.top_requirement?'등록된 얇은 긴팔':'조건 없음'} · 아우터 {OUTER[p.include_outer||'auto']||'확인 필요'} · 예산 {money(p.budget||record.snapshot.total+record.snapshot.remaining)}</p>
    <p>옵션·사이즈는 판매처에서 확인해 주세요. 실시간 재고는 확인하지 않았어요. 사진은 현재 제공 이미지예요.</p>
  </details><details><summary>다시 편집할 때 적용되는 조건</summary>
    <p>저장 당시 상품 구성·고정 상품·예산·계절·상의 조건·아우터 설정을 가져와요. 지금 화면에서 바꾼 편집 조건은 대신 적용하지 않아요.</p>
    <p>현재 계정의 쇼핑 대상·스타일과 최신 상품 가격·자격으로 다시 확인해요. 확인할 수 없으면 편집을 멈추고, 저장한 코디는 그대로 남겨요.</p>
    {basis&&<p>현재 쇼핑 대상 {targetName(basis.current.target_audience)} · 스타일 {styleText(basis.current.style_ids,options)}</p>}
    <p>다른 탭에서 설정이 바뀌었다면 편집 요청 시점의 서버 설정이 적용돼요.</p>
  </details></>;
}
