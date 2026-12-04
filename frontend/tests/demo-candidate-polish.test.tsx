import {afterEach,describe,it,expect,vi} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {ResultPreferences} from '../src/SearchContext';
import {initialState} from '../src/state';
import {Compare} from '../demo-candidate/Compare';
import {ItemCard} from '../demo-candidate/ItemCard';
import Candidate from '../demo-candidate/Candidate';
import {api} from '../src/api';
import type {useApp} from '../src/useApp';
const setup=vi.hoisted(()=>({app:undefined as unknown}));
vi.mock('../src/useApp',()=>({useApp:()=>setup.app}));
afterEach(()=>{cleanup();vi.restoreAllMocks();});
const item={item_id:'a',name:'시험 상품',brand:'test',price:15000};
function state(){const s=initialState('test');return {...s,preferencesReady:true,personas:[{key:'sample',name:'동적 유형',description:'설명',color:'#123',profile:{}}],confirmedRatios:{sample:100},ratios:{sample:100},resultRatios:{sample:20},saved:true,resultSaved:true,saveStatus:'저장 완료',order:'similarity' as const,results:{request_id:'r',catalog_version:'v',trace:[],similarity_results:[item],personalized_results:[item]},preferenceRevision:1,confirmedRevision:1,resultPreferenceRevision:0};}
describe('candidate separates confirmed preferences from visible results',()=>{
 it('uses saved ratios without claiming similarity order used old preferences',()=>{render(<ResultPreferences state={state()} open={()=>{}} compact/>);expect(screen.getByText('저장된 취향')).toBeTruthy();expect(screen.getByText('동적 유형 100%')).toBeTruthy();expect(screen.getByText('취향 변경은 개인화순에 적용돼요. 현재 유사도순은 유지돼요.')).toBeTruthy();expect(screen.queryByText('현재 결과의 취향 기준')).toBeNull();});
 it('keeps previous-result warning for personalized order during saving',()=>{render(<ResultPreferences state={{...state(),order:'personal',saveStatus:'저장 중…'}} open={()=>{}} compact/>);expect(screen.getByText('아직 이전 취향으로 계산한 결과예요.')).toBeTruthy();expect(screen.getByText('현재 결과의 취향 기준')).toBeTruthy();expect(screen.getByText(/저장 중/)).toBeTruthy();});
 it('keeps default, saving failure and actual fallback distinct',()=>{const s=state();render(<ResultPreferences state={{...s,saved:false,saveStatus:'저장 실패 · 다시 저장해 주세요',results:{...s.results,persona_source:'default',trace:[{stage:'features',status:'fallback',source:'fallback'}]}}} open={()=>{}} compact/>);expect(screen.getByText('기본 취향 · 미저장')).toBeTruthy();expect(screen.getByText(/취향 조회 실패/)).toBeTruthy();});
});
it('lets a chosen comparison item be removed without changing product data',()=>{const remove=vi.fn();render(<Compare items={[item]} close={()=>{}} pick={()=>{}} remove={remove}/>);expect(screen.getByText('1/2개 선택')).toBeTruthy();fireEvent.click(screen.getByRole('button',{name:'시험 상품 비교에서 빼기'}));expect(remove).toHaveBeenCalledWith('a');});
it('provides the existing unanchored outfit action even after a previous pick',()=>{const s={...state(),anchor:'previous'};const patch=vi.fn();setup.app={s,patch,dispatch:vi.fn()};vi.spyOn(window,'scrollTo').mockImplementation(()=>{});render(<Candidate/>);fireEvent.click(screen.getByRole('button',{name:'옷을 고르지 않고 코디 추천받기 →'}));expect(patch).toHaveBeenCalledWith({screen:'board',anchor:undefined,refresh:1});});
it('keeps cached generated reason and its evidence label distinct from a template',async()=>{vi.spyOn(api,'explain').mockResolvedValue({request_id:'r',catalog_version:'v',trace:[{stage:'A5',source:'cache'}],reason_source:'llm',reasons:['상품 근거 문장'],reason_basis:['recommendation_evidence']});const app={s:{user:'test'},fail:vi.fn()} as unknown as ReturnType<typeof useApp>;render(<ItemCard item={item} app={app} reference="r"/>);fireEvent.click(screen.getByText('이유 문장 보기'));expect(await screen.findByText(/AI 문장 · 캐시 · 추천 계산 근거/)).toBeTruthy();expect(api.explain).toHaveBeenCalledWith({user_id:'test',item_ids:['a'],context:'',result_request_id:'r'});});
