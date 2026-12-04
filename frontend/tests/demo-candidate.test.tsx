import {describe,it,expect,vi} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {Compare} from '../demo-candidate/Compare';
import {Conditions} from '../demo-candidate/Conditions';
import {ItemCard} from '../demo-candidate/ItemCard';
import type {useApp} from '../src/useApp';
import {feedbackFor,feedbackIsCurrent} from '../demo-candidate/swapFeedback';
import {initialState,reducer,outfitContext} from '../src/state';
import type {Item} from '../src/types';
const bottom:Item={item_id:'fixed',name:'바지',brand:'test',price:88200,slot:'bottom',locked:true,set_total_price:136080};
const top:Item={item_id:'before',name:'원래 상의',brand:'test',price:27890,slot:'top',set_total_price:136080};
const outer:Item={item_id:'outer',name:'아우터',brand:'test',price:19990,slot:'outer',set_total_price:136080};
const next:Item={item_id:'after',name:'다른 상의',brand:'test',price:33900,slot:'top',set_total_price:142090,delta_price:6010};
function state(){let s={...initialState('isolated'),screen:'board' as const,anchor:'fixed',board:{request_id:'outfit',catalog_version:'v-price',trace:[],budget:200000,set_count:1,sets:[[top,bottom,outer]]}};
 return reducer(s,{type:'swap',key:'0:top',context:outfitContext(s),value:{request_id:'swap',catalog_version:'v-price',trace:[],swap_slot:'top',alternatives:[next],empty_reason:null}});}
describe('candidate feedback uses only an accepted current API alternative',()=>{
 it('shows the response total/delta only after reducer accepted the same replacement',()=>{const s=state(),f=feedbackFor(s,next)!;expect(feedbackIsCurrent(s,f)).toBe(false);const changed=reducer(s,{type:'replace',item:next,slot:'top',context:s.swapContext});expect(feedbackIsCurrent(changed,f)).toBe(true);expect(f.after.delta_price).toBe(6010);expect(changed.board?.sets[0].find(i=>i.item_id==='fixed')).toMatchObject({price:88200,locked:true});});
 it('hides old swap feedback after budget, preference, set or catalog changes',()=>{const s=state(),f=feedbackFor(s,next)!;const changed=reducer(s,{type:'replace',item:next,slot:'top',context:s.swapContext});for(const patch of [{activeSet:1},{preferenceRevision:1},{controls:{...changed.controls,budget:210000}},{board:{...changed.board!,catalog_version:'another'}}])expect(feedbackIsCurrent({...changed,...patch},f)).toBe(false);});
 it('rejects stale response context without announcing a successful replacement',()=>{const s=state(),f=feedbackFor(s,next)!;const changed=reducer(s,{type:'controls',value:{budget:210000}});const rejected=reducer(changed,{type:'replace',item:next,slot:'top',context:s.swapContext});expect(feedbackIsCurrent(rejected,f)).toBe(false);});
 it('does not compare price as material quality or fabricate a missing persona score',()=>{cleanup();let chosen='';render(<Compare items={[bottom,next]} close={()=>{}} pick={i=>{chosen=i.item_id;}}/>);expect(screen.getByText(/소재 품질의 실측값이 아닙니다/)).toBeTruthy();expect(screen.getAllByText('후보 내 취향 점수 미제공')).toHaveLength(2);fireEvent.click(screen.getAllByRole('button',{name:'이 옷으로 코디 →'})[1]);expect(chosen).toBe('after');cleanup();});
});
describe('candidate condition summary',()=>{
 it('keeps the product name visible and records image_error if a thumbnail fails',()=>{cleanup();const event=vi.fn().mockResolvedValue(undefined);const app={s:{user:'isolated'},event,fail:vi.fn()} as unknown as ReturnType<typeof useApp>;render(<ItemCard item={bottom} app={app} reference="actual-result"/>);fireEvent.error(screen.getByRole('img'));expect(screen.getByText(/사진을 불러오지 못했어요/)).toBeTruthy();expect(event).toHaveBeenCalledWith('image_error',bottom,'actual-result');cleanup();});
 it('keeps omitted-photo and fallback visible once, with ranking distinct from filters',()=>{cleanup();render(<Conditions result={{request_id:'test',catalog_version:'v',search_mode:'keyword',parsed_query:{residual:'주말 산책'},trace:[{stage:'Q3',status:'fallback'},{stage:'Q4',input_types:['image','text'],status:'fallback'},{stage:'Q6',conditions:{filters:{},ranking:{category:'pants',color:'khaki'}}}]}}/>);expect(screen.getAllByText(/사진은 이번 결과에 반영되지/)).toHaveLength(1);expect(screen.getAllByText(/추가 해석 없이/)).toHaveLength(1);expect(screen.getByText(/바지 · 카키/)).toBeTruthy();expect(screen.queryByText('문장 전체를 유사도 검색에 사용했어요.')).toBeNull();cleanup();});
 it('does not infer conditions from legacy responses',()=>{cleanup();render(<Conditions result={{request_id:'old',catalog_version:'v',parsed_query:{},trace:[]}}/>);expect(screen.getByText(/필터·순위 구분 정보 없음/)).toBeTruthy();cleanup();});
});
