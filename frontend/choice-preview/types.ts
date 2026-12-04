import type {Item, SearchResponse, OutfitResponse, SwapResponse, Persona} from '../src/types';
import {eventKey,study} from './study';
export type Taste = 'value' | 'quality';
export type Snapshot = {board:OutfitResponse; swaps:(SwapResponse|null)[]};
export type Fixtures = {
  catalog:string; scope:string; original_sha256:string; personas:Persona[]; tastes:Record<Taste,SearchResponse>;
  photo:SearchResponse; keyword:SearchResponse; keywordTastes:Record<Taste,SearchResponse>; boards:Record<Taste,Record<string,Snapshot>>;
  evaluation:Record<string,unknown>;
  noOuterBoards?:Record<Taste,Record<string,Snapshot>>;
  boardExtras?:Record<Taste,Record<string,Record<string,SwapResponse>[]>>;
  seasonReview?:{historical_output_reproduced:boolean;runs:Record<string,{board:OutfitResponse;summary:{sets:number;swappable_top_sets:number;totals:number[]}}>};
  missingTopFacts?:Record<string,{remaining:number;affordable_top_count:number;cheapest_catalog_top:{item_id:string;price:number}}>
};
export async function loadFixtures():Promise<Fixtures>{
  const [base,extra]=await Promise.all([fetch('/data.json').then(r=>r.json()),fetch('/followup.json').then(r=>r.json())]);
  if(base.catalog!==extra.catalog)throw new Error('미리보기 카탈로그 버전이 다릅니다.');
  return {...base,...extra};
}
export const money=(n:number)=>n.toLocaleString('ko-KR')+'원';
export const image=(item:Item)=>'/images/'+item.item_id+'.image';
export const queryExample='카키 바지';
export const SAVE_DELAY=350;
export const sleep=(ms:number)=>new Promise<void>(r=>setTimeout(r,ms));
export function storedTaste(key:string):Taste {return localStorage.getItem(key)==='quality'?'quality':'value';}
export function record(variant:string,action:string,detail:unknown={}) {
  const key=eventKey(variant);
  const rows=JSON.parse(localStorage.getItem(key)||'[]');
  rows.push({at:new Date().toISOString(),action,detail,studyId:study()?.id,scope:'preview-browser-only',automation:study()?.automation??false});
  localStorage.setItem(key,JSON.stringify(rows));
}
export function download(name:string,value:unknown) {
  const blob=new Blob([JSON.stringify(value,null,2)],{type:'application/json'}), url=URL.createObjectURL(blob);
  const a=document.createElement('a');a.href=url;a.download=name;a.click();URL.revokeObjectURL(url);
}
