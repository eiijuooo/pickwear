import {afterEach,describe,it,expect,vi} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {StyleSettings} from '../src/customer/StyleSettings';
import {OutfitStyleSummary} from '../src/customer/OutfitStyleSummary';
import {searchGuidance} from '../src/searchGuidance';
import type {Item,SearchResponse} from '../src/types';
import type {StyleContext} from '../src/styleTypes';
const style={style_ids:['workwear'],label_scope:'published_partial_ai_labels',labeled_items:9,feature_version:2} as StyleContext;
afterEach(()=>{cleanup();vi.restoreAllMocks();});
describe('actual evidence and next-action feedback',()=>{
 it('retries a failed save without replacing the unsaved selection by a restore',()=>{
  const save=vi.fn(),retryRestore=vi.fn();const app={s:{user:'u',preferencesReady:true,controls:{},style,styleDraft:['casual'],error:'저장 실패',errorCode:'preference_not_saved'},save,retryRestore} as unknown as Parameters<typeof StyleSettings>[0]['app'];
  render(<StyleSettings app={app} proceed={()=>{}}/>);
  fireEvent.click(screen.getByRole('button',{name:'다시 저장'}));
  expect(save).toHaveBeenCalledOnce();expect(retryRestore).not.toHaveBeenCalled();expect(app.s.styleDraft).toEqual(['casual']);
 });
 it('shows restore failure and retry before disabled inputs',()=>{
  const retryRestore=vi.fn();const app={s:{user:'u',preferencesReady:false,controls:{},style,error:'설정을 불러오지 못했어요.'},retryRestore} as unknown as Parameters<typeof StyleSettings>[0]['app'];
  const {container}=render(<StyleSettings app={app} proceed={()=>{}}/>);
  const alert=screen.getByRole('alert'),fields=container.querySelector('fieldset')!;
  expect(alert.compareDocumentPosition(fields)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'서버 설정 다시 불러오기'}));expect(retryRestore).toHaveBeenCalledOnce();
 });
 it('reports clipboard success and failure without changing stored identity',async()=>{
  const writeText=vi.fn().mockResolvedValue(undefined);Object.defineProperty(navigator,'clipboard',{value:{writeText},configurable:true});
  const app={s:{user:'id-example',preferencesReady:true,controls:{},style},patch:vi.fn()} as unknown as Parameters<typeof StyleSettings>[0]['app'];
  render(<StyleSettings app={app} proceed={()=>{}}/>);fireEvent.click(screen.getByRole('button',{name:'ID 복사'}));
  await screen.findByText('ID를 복사했어요.');expect(writeText).toHaveBeenCalledWith('id-example');
  writeText.mockRejectedValueOnce(new Error('blocked'));fireEvent.click(screen.getByRole('button',{name:'ID 복사'}));
  await screen.findByText('복사하지 못했어요. 위 ID를 선택해 복사해 주세요.');expect(app.patch).not.toHaveBeenCalled();
 });
 it('fixed evidence does not claim the new top or entire outfit matches',()=>{
  const rows=[{item_id:'pants',slot:'bottom',locked:true,style_evidence:{support:1,status:'style_evidence'}},{item_id:'top',slot:'top',style_evidence:{support:0,status:'unlabeled'}}] as Item[];
  render(<OutfitStyleSummary style={style} rows={rows} changed={false}/>);
  expect(screen.getByText(/직접 근거: 고정 바지/)).toBeTruthy();
  expect(screen.getByText('아직 미분류: 상의')).toBeTruthy();
  expect(screen.queryByText(/이 코디를 만든 스타일/)).toBeNull();
 });
 it('unselected and neutral are not unclassified or style matches',()=>{
  render(<OutfitStyleSummary style={style} rows={[{item_id:'n',name:'중립',brand:'',price:10000,slot:'top',style_evidence:{support:0,status:'neutral_basic',matched_styles:[]}}]} changed={false}/>);
  expect(screen.getByText('이 세트에는 선택 스타일의 직접 근거가 없어요.')).toBeTruthy();
  expect(screen.queryByText(/상의는 아직 미분류/)).toBeNull();
 });
 it('color guidance changes only when backend confirms reviewed families',()=>{
  const r={trace:[{stage:'Q6',conditions:{filters:{excluded_colors:['khaki']},color_basis:'registered_main_and_reviewed_item_family'}}]} as unknown as SearchResponse;
  expect(searchGuidance(r).filters).toEqual(['카키 제외 (등록 색상·확인된 색상계열)']);
  expect(searchGuidance(r).scopeNotes.join()).toContain('일부 상품에서 확인한 색상계열');
 });
});
