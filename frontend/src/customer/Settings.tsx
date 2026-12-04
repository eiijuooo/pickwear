import {useState} from 'react';
import {WEIGHTS, WEIGHT_MAX} from '../config';
import type {useApp} from '../useApp';
import {CriteriaEditor} from './CriteriaEditor';
import './settings.css';
export {quickRatios} from './CriteriaEditor';
const questions = [
  ['target_audience','01','쇼핑 대상',[['all','전체'],['women','여성'],['men','남성']]],
  ['fit_pref','02','핏',[['slim','슬림핏'],['regular','레귤러핏'],['over','오버핏'],['any','상관없음']]],
  ['color_pref','03','색',[['neutral','무채색 위주'],['colorful','색 있는 옷도 좋아요'],['any','상관없음']]],
  ['price_pref','04','가격 성향',[['low','저렴하게'],['medium','적당히'],['high','좋으면 비싸도'],['any','상관없음']]],
] as const;
export function Settings({app,proceed,waiting=false}:{app:ReturnType<typeof useApp>;proceed:()=>void;waiting?:boolean}) {
  const {s}=app;
  const [description,setDescription]=useState('');
  const pending=['저장 중…','변경 사항 저장 대기','취향 분석 대기','취향 분석 중…'].includes(s.saveStatus);
  return <section className="settings-card surface" aria-label="사용자 설정">
    <header className="section-heading"><h1>사용자 설정</h1></header>
    <p className="muted">설정을 확인한 뒤 상품 찾기를 눌러 주세요.</p>
    <fieldset className="settings-fields" disabled={!s.preferencesReady||waiting}>
      <div className="question-grid">{questions.map(([key,number,title,options])=><div className="settings-row" role="group" aria-labelledby={'question-'+key} key={key}>
        <strong className="settings-row-label" id={'question-'+key}><span className="question-number">{number}</span>{title}</strong>
        <div className="settings-row-options"><div className="choices">{options.map(([value,label])=><button key={value} aria-pressed={s.controls[key]===value} onClick={()=>app.preferences({[key]:value,description:''})}>{s.controls[key]===value&&<span aria-hidden="true">✓ </span>}{label}</button>)}</div>
        {key==='target_audience'&&<small>여성·남성 결과에는 공용 상품도 포함돼요.</small>}
        {key==='color_pref'&&<small>취향 비율을 계산하는 기준이에요. 상품 색 필터는 검색 조건에서 확인해 주세요.</small>}
        {key==='price_pref'&&<small>취향에 반영하는 가격 성향이에요. 상품별 최대 가격은 검색어에 ‘6만원 이하’처럼 적어 주세요.</small>}
      </div></div>)}</div>
      <CriteriaEditor app={app}/>
      <p className="type-scope">상품에 등록된 속성과 가격으로 계산해요. 실제 유행이나 원단 품질을 측정한 결과는 아니에요. 검색에서는 ‘설정 반영순’에 적용되며, 코디와 교체에서는 후보 선택과 상품 점수에 반영돼요.</p>
      <details><summary>자유 문장으로 취향 분석 (선택)</summary><textarea aria-label="내 취향을 문장으로" value={description} maxLength={1000} onChange={e=>setDescription(e.target.value)} placeholder="자주 입는 옷이나 피하고 싶은 스타일"/><button disabled={!description.trim()||pending} onClick={()=>app.preferences({description})}>문장 분석 후 저장</button><small>규칙과 AI 분석을 사용하며, 실패 시 규칙 결과로 대체돼요.</small></details>
      <details><summary>고급 · 단품 추천 가중치{Object.keys(s.controls.weights).length>0?' · 직접 설정 적용 중':''}</summary><p>검색어 없이 둘러보는 단품 추천에만 적용돼요. 직접 정한 항목은 유형별 기본 가중치보다 우선하며, 검색·코디·교체에는 전달되지 않아요.</p>{Object.entries(WEIGHTS).map(([key,label])=><label key={key}>{label}<input type="range" min="0" max={WEIGHT_MAX} step="0.1" value={s.controls.weights[key]??s.results?.applied_weights?.[key]??1} onChange={e=>app.dispatch({type:'controls',value:{weights:{...s.controls.weights,[key]:Number(e.target.value)}}})}/></label>)}<button onClick={()=>app.dispatch({type:'controls',value:{weights:{}}})}>유형 혼합값 사용</button></details>
    </fieldset>
    <footer className="settings-footer"><div role="status"><strong>{s.preferencesReady?s.saveStatus:'저장된 설정을 불러오는 중…'}</strong>{waiting&&<p>저장이 끝나면 상품 찾기로 이동해요.</p>}{s.errorCode==='preference_not_saved'&&<button disabled={pending||waiting} onClick={()=>void app.save()}>다시 저장</button>}{s.saveStatus==='분석 실패'&&<button onClick={()=>app.preferences({})}>분석 다시 시도</button>}{s.saveStatus==='취향 복원 확인 실패'&&<p>새로고침 후 설정을 다시 확인해 주세요.</p>}</div><button className="primary" aria-busy={waiting} disabled={waiting} onClick={proceed}>상품 찾기 →</button></footer>
  </section>;
}
