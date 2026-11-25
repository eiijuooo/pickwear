import type {Item, SearchResponse, OutfitResponse, SwapResponse, Persona} from '../src/types';
export type Taste = 'value' | 'quality';
export type Snapshot = {board:OutfitResponse; swaps:(SwapResponse|null)[]};
export type Fixtures = {
  catalog:string; scope:string; original_sha256:string; personas:Persona[]; tastes:Record<Taste,SearchResponse>;
  photo:SearchResponse; keyword:SearchResponse; keywordTastes:Record<Taste,SearchResponse>; boards:Record<Taste,Record<string,Snapshot>>;
  evaluation:Record<string,unknown>;
};
export const money=(n:number)=>n.toLocaleString('ko-KR')+'원';
export const image=(item:Item)=>'/images/'+item.item_id+'.image';
export const queryExample='카키 바지';
export const SAVE_DELAY=350;
export const sleep=(ms:number)=>new Promise<void>(r=>setTimeout(r,ms));
export function storedTaste(key:string):Taste {return localStorage.getItem(key)==='quality'?'quality':'value';}
export function record(variant:string,action:string,detail:unknown={}) {
  const key='choice-events:'+variant;
  const rows=JSON.parse(localStorage.getItem(key)||'[]');
  rows.push({at:new Date().toISOString(),action,detail,scope:'preview-browser-only'});
  localStorage.setItem(key,JSON.stringify(rows));
}
export function download(name:string,value:unknown) {
  const blob=new Blob([JSON.stringify(value,null,2)],{type:'application/json'}), url=URL.createObjectURL(blob);
  const a=document.createElement('a');a.href=url;a.download=name;a.click();URL.revokeObjectURL(url);
}
