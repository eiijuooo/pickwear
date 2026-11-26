export const STUDY_KEY='choice-first-use-v2';
export type Study={id:string;firstVariant:string;visits:{variant:string;at:string;mode:string}[];automation:boolean};
export function study():Study|undefined {
  try{return JSON.parse(localStorage.getItem(STUDY_KEY)||'null')||undefined;}catch{return undefined;}
}
export function automatedReview(){return study()?.automation===true||localStorage.getItem('choice-automation')==='1';}
export function visit(variant:string):Study {
  const sideBySide=window.top!==window;
  const current=study()||{id:reviewParticipant(),firstVariant:sideBySide?'동시 비교 · 첫 사용 아님':variant,visits:[],automation:automatedReview()};
  current.visits.push({variant,at:new Date().toISOString(),mode:sideBySide?'side_by_side':'single'});
  localStorage.setItem(STUDY_KEY,JSON.stringify(current));return current;
}
export function eventKey(variant:string){return 'choice-flow-events:'+study()?.id+':'+variant;}
export function events(variant:string){return JSON.parse(localStorage.getItem(eventKey(variant))||'[]');}
export function reviewParticipant(){
  let id=study()?.id||localStorage.getItem('choice-review-participant');
  if(!id){id=crypto.randomUUID();localStorage.setItem('choice-review-participant',id);}return id;
}
export function beginNewStudy(variant:string){
  const prior=study();if(prior)localStorage.setItem(STUDY_KEY+':archive:'+prior.id,JSON.stringify(prior));
  localStorage.removeItem(STUDY_KEY);localStorage.setItem('choice-review-participant',crypto.randomUUID());visit(variant);location.reload();
}
