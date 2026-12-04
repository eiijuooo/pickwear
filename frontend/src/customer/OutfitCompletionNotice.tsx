import type {OutfitResponse} from '../types';

export function OutfitCompletionNotice({info,onNoOuter,onSearch}:{info?:OutfitResponse['outfit_context'];onNoOuter:()=>void;onSearch?:()=>void}){
  if(!info)return null;
  if(info.status==='selection_limit_reached')return <div className="notice" role="status"><strong>현재 후보의 조합을 모두 확인하기에는 범위가 넓어요.</strong><p>일부 계산 결과를 최선의 코디로 보여드리지 않았어요. 옷 하나를 고정하거나 검색 조건을 좁혀 다시 요청해 주세요.</p>{onSearch&&<button onClick={onSearch}>검색에서 옷 고르기</button>}</div>;
  if(info.status==='fixed_top_needs_unprovided_inner')return <div className="notice" role="status">
    <strong>{info.anchor_name} · 별도 이너 확인이 필요해요.</strong>
    <p>상품 사진에서 별도 이너를 함께 입은 니트 베스트예요. 현재 코디는 상의 한 벌만 담아 별도 이너를 표시·합산할 수 없어요. 다른 상의를 고정하거나 고정을 해제해 주세요.</p>
  </div>;
  if(info.status!=='base_slots_present')return <div className="notice" role="status">
    <p>현재 조건에서 상의와 바지를 모두 담은 코디를 만들지 못했어요. 예산이나 고정 상품을 바꿔 주세요.</p>
    {info.can_omit_outer&&<button onClick={onNoOuter}>아우터 제외하고 다시 찾기</button>}
  </div>;
  return info.selection.outer_omitted?<p className="notice">아우터 자동 조건에서 예산 안에 상의와 바지를 함께 담기 위해 아우터를 뺐어요.</p>:null;
}
