import {useEffect, useState} from 'react';
import {adjustRatios} from '../state';
import type {useApp} from '../useApp';

const TOTAL_PERCENT = 100;
const DEFAULT_PRIMARY_PERCENT = 70;
const PRESETS = [100, 70, 50] as const;
const PAIR_STORAGE_PREFIX = 'customer_quick_types:';
const MAX_RATIO_FRACTION_DIGITS = 20;
type Pair = {primary:string; secondary:string};
type Draft = Pair & {signature:string; applied?:boolean};

export function quickRatios(keys:string[], primary:string, secondary:string, weight=DEFAULT_PRIMARY_PERCENT) {
  return Object.fromEntries(keys.map(key=>[key,key===primary?(secondary?weight:TOTAL_PERCENT):key===secondary?TOTAL_PERCENT-weight:0]));
}

function signature(ratios:Record<string,number>) {
  return JSON.stringify(Object.keys(ratios).filter(key=>ratios[key]!==0).sort().map(key=>[key,ratios[key]]));
}

function rememberedPair(user:string, current:string, keys:string[]):Pair|undefined {
  try {
    const saved=JSON.parse(localStorage.getItem(PAIR_STORAGE_PREFIX+user)||'null');
    if(saved?.signature===current&&keys.includes(saved.primary)&&
       (saved.secondary===''||keys.includes(saved.secondary)&&saved.secondary!==saved.primary))return saved;
  } catch { /* A browser hint never replaces the server ratios. */ }
}

function rememberPair(user:string, value:Draft) {
  try {localStorage.setItem(PAIR_STORAGE_PREFIX+user,JSON.stringify(value));} catch { /* Keep server saving available. */ }
}

function percentage(value:number) {
  return value.toLocaleString('ko-KR',{maximumFractionDigits:MAX_RATIO_FRACTION_DIGITS})+'%';
}

export function CriteriaEditor({app}:{app:ReturnType<typeof useApp>}) {
  const {s}=app,keys=s.personas.map(p=>p.key),current=signature(s.ratios);
  const [draft,setDraft]=useState<Draft>();
  const ranked=keys.filter(key=>s.ratios[key]>0).sort((a,b)=>s.ratios[b]-s.ratios[a]);
  const pair=draft?.signature===current?draft:rememberedPair(s.user,current,keys)||
    {primary:ranked[0]||keys[0]||'',secondary:ranked[1]||''};
  const choose=(next:Pair)=>setDraft({...next,signature:current});
  const matches=(weight:number)=>!!pair.primary&&signature(quickRatios(keys,pair.primary,pair.secondary,weight))===current;
  const hasPreset=PRESETS.some(weight=>(weight===TOTAL_PERCENT||!!pair.secondary)&&matches(weight));

  // Remember equal-weight primary/secondary labels only after server confirmation.
  // The hint is ignored if any server ratio changes; it contains no ranking data.
  useEffect(()=>{
    if(draft?.applied&&s.saved&&signature(s.confirmedRatios)===draft.signature&&current===draft.signature)
      rememberPair(s.user,draft);
  },[draft,s.saved,s.confirmedRatios,current,s.user]);

  const apply=(weight:number)=>{
    if(!pair.primary||(weight!==TOTAL_PERCENT&&!pair.secondary))return;
    const next=quickRatios(keys,pair.primary,pair.secondary,weight);
    setDraft({primary:pair.primary,secondary:weight===TOTAL_PERCENT?'':pair.secondary,signature:signature(next),applied:true});
    if(!s.saved||signature(next)!==current)app.ratios(next);
  };

  return <section className="criteria-editor" aria-labelledby="criteria-heading">
    <h2 id="criteria-heading">추천 유형과 비율</h2>
    <p className="muted">유형을 고른 뒤 반영 비율을 누르면 저장돼요.</p>
    <div className="settings-row" role="group" aria-labelledby="primary-type-label">
      <strong className="settings-row-label" id="primary-type-label">주로 반영할 유형</strong>
      <div className="choices type-cards">{s.personas.map(p=><button key={p.key} aria-label={p.name} aria-pressed={pair.primary===p.key}
        onClick={()=>choose({primary:p.key,secondary:pair.secondary===p.key?pair.primary:pair.secondary})}>
        <strong>{pair.primary===p.key&&<span aria-hidden="true">✓ </span>}{p.name}</strong><small>{p.description}</small>
      </button>)}</div>
    </div>
    <div className="settings-row" role="group" aria-labelledby="secondary-type-label">
      <strong className="settings-row-label" id="secondary-type-label">함께 반영할 유형</strong>
      <div className="choices"><button aria-pressed={!pair.secondary} onClick={()=>choose({...pair,secondary:''})}>
        {!pair.secondary&&<span aria-hidden="true">✓</span>}없음
      </button>{s.personas.filter(p=>p.key!==pair.primary).map(p=><button key={p.key} aria-pressed={pair.secondary===p.key}
        onClick={()=>choose({...pair,secondary:p.key})}>{pair.secondary===p.key&&<span aria-hidden="true">✓</span>}{p.name}</button>)}</div>
    </div>
    <div className="settings-row ratio-presets" role="group" aria-labelledby="ratio-preset-label">
      <strong className="settings-row-label" id="ratio-preset-label">반영 비율</strong>
      <div><div className="choices">{PRESETS.map(weight=><button key={weight}
        disabled={!pair.primary||(weight!==TOTAL_PERCENT&&!pair.secondary)}
        aria-pressed={(weight===TOTAL_PERCENT||!!pair.secondary)&&matches(weight)} onClick={()=>apply(weight)}>
        {(weight===TOTAL_PERCENT||!!pair.secondary)&&matches(weight)&&<span aria-hidden="true">✓</span>}{weight}:{TOTAL_PERCENT-weight}
      </button>)}<span className="ratio-order">주로 : 함께</span></div>
      {!pair.secondary&&<small>함께 반영할 유형이 없으면 100:0으로 적용해요.</small>}</div>
    </div>
    <div className="criteria-current" aria-label="현재 반영 비율">
      <div><strong>{['저장 중…','변경 사항 저장 대기'].includes(s.saveStatus)||s.errorCode==='preference_not_saved'?'저장할 비율':'현재 비율'}</strong>{!hasPreset&&<small>지금 비율을 유지하고 있어요. 새 비율을 누르기 전에는 바뀌지 않아요.</small>}</div>
      <ul>{s.personas.filter(p=>(s.ratios[p.key]||0)>0).map(p=><li key={p.key}>{p.name} <b>{percentage(s.ratios[p.key])}</b></li>)}</ul>
    </div>
    <details className="ratios-details"><summary>현재 비율 확인 · 직접 조절</summary>{s.personas.map(p=><label className="persona-range" key={p.key}>
      <span>{p.name}<b>{percentage(s.ratios[p.key]||0)}</b></span><small>{p.description}</small>
      <input aria-label={p.name+' 비율'} type="range" min="0" max={TOTAL_PERCENT} step="1" value={s.ratios[p.key]||0}
        onChange={e=>app.ratios(adjustRatios(s.ratios,p.key,Number(e.target.value)))}/>
    </label>)}<small>대상·핏·비율은 서버에 저장해요. 색·가격 성향의 선택 항목은 이 브라우저에서 함께 기억해요.</small></details>
  </section>;
}
