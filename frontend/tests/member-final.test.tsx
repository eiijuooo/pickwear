import {afterEach,expect,it,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {StyleSettings} from '../src/customer/StyleSettings';
import {OutfitChoices} from '../src/customer/OutfitChoices';
import {styleText} from '../src/customer/SavedConditions';
import {OutfitAmount} from '../src/customer/OutfitAmount';
import {TopConditionPanel} from '../src/customer/TopConditionPanel';
afterEach(cleanup);
const styles=[{key:'minimal',name:'미니멀',description:'old',selectable:false},...['캐주얼','스트릿','클래식','워크웨어','스포티','로맨틱'].map((name,i)=>({key:String(i),name,description:'서버 설명',selectable:true}))];
it.each([['minimal'],['minimal','2']])('restores inactive choices without new cards or silent removal: %s',(...ids)=>{
 const patch=vi.fn();const app:any={s:{controls:{target_audience:'women'},preferencesReady:true,styleDraft:ids,styleOptions:styles,style:{labeled_items:24},saveStatus:'저장 완료'},patch,preferences:vi.fn()};
 const {container}=render(<StyleSettings app={app} proceed={vi.fn()}/>);
 expect(container.querySelectorAll('.style-options button')).toHaveLength(6);
 expect(screen.queryByText(/지원 준비 중/)).toBeNull();
 expect(screen.getByText(/현재 스타일 우대에는 적용하지 않아요/)).toBeTruthy();
 expect(patch).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'미니멀 이전 선택 해제'}));
 expect(patch.mock.calls[0][0].styleDraft).toEqual(ids.filter(x=>x!=='minimal'));
 expect(styleText(ids,styles)).toContain('이전 선택 · 현재 우대 미적용');
 expect(styleText(ids,styles)).not.toContain('둘 중 하나');
});
it('thumbnail selection applies exactly the clicked set without computing composition',()=>{
 const choose=vi.fn();const rows:any=[[{item_id:'001',name:'바지',set_total_price:12300}],[{item_id:'002',name:'다른 바지',set_total_price:15500}]];
 render(<OutfitChoices sets={rows} active={0} busy={false} choose={choose}/>);
 expect(screen.getByRole('button',{name:'조합 1 선택 · 적용 중'}).getAttribute('aria-pressed')).toBe('true');
 fireEvent.click(screen.getByRole('button',{name:'조합 2 선택'}));expect(choose).toHaveBeenCalledWith(1);
 expect(screen.getAllByRole('img')).toHaveLength(2);
});
it('compact amount keeps overspend visible and detail collapsed',()=>{
 const {container}=render(<OutfitAmount rows={[{item_id:'a',name:'상품',price:120,set_total_price:120}] as any} budget={100} changed/>);
 expect(screen.getByRole('alert').textContent).toContain('예산을 초과');
 expect(screen.getByText('새 합계 120원')).toBeTruthy();
 expect(container.querySelector('details')!.open).toBe(false);
});
it('folds controls but keeps the actual selected thin top condition readable',()=>{
 const {container}=render(<TopConditionPanel value="thin_long_sleeve"><button>대안 요청</button></TopConditionPanel>);
 expect(screen.getByText(/상의 조건 · 얇은 긴팔/)).toBeTruthy();
 expect(container.querySelector('details')!.open).toBe(false);
 container.querySelector('details')!.open=true;
 expect(screen.getByRole('button',{name:'대안 요청'})).toBeTruthy();
});
