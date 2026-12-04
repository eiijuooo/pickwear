import {describe,it,expect} from 'vitest';
import {render,screen,cleanup} from '@testing-library/react';
import {StyleResult} from '../src/customer/StyleResult';
import {searchGuidance} from '../src/searchGuidance';
import type {StyleContext} from '../src/styleTypes';
import type {SearchResponse} from '../src/types';
const context:StyleContext={preference_mode:'style_v2',style_ids:['minimal'],target_audience:'men',feature_version:1,policy_version:'p',label_version:'l',catalog_version:'v',label_scope:'ai_review_candidate_not_published',labeled_items:9,catalog_items:10246,bonus:.02};
const result:SearchResponse={request_id:'r',catalog_version:'v',trace:[],applied_style:context,style_coverage:{candidate_count:30,direct_match_count:0,states:{unlabeled:29,neutral_basic:1},selected_style_ids:['minimal'],scope:'returned_search_candidates_only'}};
describe('truthful partial style and color scope',()=>{
 it('no evidence does not claim a style effect',()=>{cleanup();render(<StyleResult style={context} result={result} order="personal" open={()=>{}}/>);expect(screen.getByText(/스타일 가산이 없어요/)).toBeTruthy();});
 it('similarity never claims preference applied',()=>{cleanup();render(<StyleResult style={context} result={result} order="similarity" open={()=>{}}/>);expect(screen.getByText(/현재 순위에는 스타일 미적용/)).toBeTruthy();expect(screen.queryByText(/개에 직접 근거/)).toBeNull();});
 it('server confirmed result selection overrides current form',()=>{cleanup();render(<StyleResult style={{...context,style_ids:['workwear']}} result={result} order="personal" open={()=>{}}/>);expect(screen.getByText(/minimal/)).toBeTruthy();expect(screen.queryByText(/workwear/)).toBeNull();});
 it('negative and conflict explanations use explicit response fields',()=>{
   const g=searchGuidance({...result,trace:[{stage:'Q6',conditions:{filters:{excluded_colors:['khaki'],colors:['navy']},conflicts:[{reason:'color_inclusion_exclusion_conflict',colors:['khaki']}]}}]});
   expect(g.filters).toEqual(['카키 제외 (등록된 주 색상)','네이비']);expect(g.unsupported[0]).toContain('포함과 제외가 겹쳐');
 });
 it('old response absence does not invent support',()=>{cleanup();render(<StyleResult style={context} result={{...result,style_coverage:undefined}} order="personal" open={()=>{}}/>);expect(screen.getByText(/직접 근거 수는 확인하지 못했어요/)).toBeTruthy();});
});
