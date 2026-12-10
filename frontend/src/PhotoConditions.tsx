import type {SearchResponse} from './types';

export function PhotoConditions({result}:{result:SearchResponse}) {
  const photo=result.photo_conditions;
  if(!photo)return null;
  return <div className="photo-conditions" aria-label="사진에서 읽은 조건">
    <b>사진에서 읽은 조건</b>
    <span className="condition-chip">품목 · {photo.category.value ? `${photo.category.value} 추정` : '별도 판별 안 함'}</span>
    <span className="condition-chip">색 · {photo.family_label ? `${photo.primary_color_label||photo.family_label} 추정` : '확인 어려움'}</span>
    {photo.neckline?.label&&<span className="condition-chip">목 형태 · {photo.neckline.label} 추정</span>}
    {photo.category_source==='text'&&<p>검색 품목은 문장에 적은 {photo.text_categories?.join('·')||'조건'}을 우선했어요.</p>}
    {photo.category_filter_applied&&<p>사진에서 확인한 품목으로 찾았어요. 다른 품목을 원하면 문장에 적어 주세요.</p>}
    <p>{photo.ranking_status==='applied' ? '같은 색 계열에 가산점만 더했어요. 다른 색 상품도 남아 있어요.' :
      photo.ranking_status==='explicit_text_color_priority' ? '색은 문장에 적은 조건을 우선 적용했어요.' :
      photo.ranking_status==='no_matching_candidate' ? '이번 후보에는 색 가산점을 받은 상품이 없어요.' :
      photo.ranking_status==='photo_vector_not_used' ? '사진 벡터를 사용하지 못해 색 보정도 적용하지 않았어요.' :
      photo.ranking_status==='color_attribute_disabled' ? '색 반영 설정이 꺼져 있어 가산점을 적용하지 않았어요.' :
      photo.reason==='photo_analysis_unavailable'||photo.reason==='photo_analysis_contract_invalid' ?
      '사진의 추가 조건을 확인하지 못했어요. 성공한 사진 검색 결과와 문장 조건은 유지했어요.' :
      photo.reason==='target_garment_ambiguous' ? '사진에서 찾으려는 옷 한 벌을 구분하기 어려워 추가 조건을 적용하지 않았어요.' :
      '사진에서 주된 색을 확실히 구분하기 어려워 색 보정을 적용하지 않았어요.'}</p>
  </div>;
}
