import {afterEach,expect,it,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {NextOutfitConditions} from '../src/customer/NextOutfitConditions';
import {SwapChange} from '../src/customer/SwapChange';
import {OutfitStyleSummary} from '../src/customer/OutfitStyleSummary';
import {initialControls,initialState,outfitPayload,requestIdentity,reducer} from '../src/state';
afterEach(cleanup);
it('separates directly supported outer from unclassified top and fixed pants',()=>{
 const style:any={style_ids:['classic'],label_scope:'published_partial_ai_labels',labeled_items:24,feature_version:1};
 const rows:any=[{slot:'outer',item_id:'outer',style_evidence:{support:1,status:'style_evidence'}},{slot:'top',item_id:'top',style_evidence:{support:0,status:'unlabeled'}},{slot:'bottom',item_id:'pants',style_evidence:{support:0,status:'unlabeled'}}];
 render(<OutfitStyleSummary style={style} rows={rows} anchor="pants" options={[]} changed={false}/>);
 expect(screen.getByText('직접 근거: 아우터').textContent).toBe('직접 근거: 아우터');
 expect(screen.getByText('아직 미분류: 상의 · 고정 바지')).toBeTruthy();
});
it('changes the next outfit conditions without submitting or changing search identity',()=>{
 const change=vi.fn();render(<NextOutfitConditions value={initialControls} change={change}/>);
 fireEvent.click(screen.getByText(/다음 코디 조건/));
 fireEvent.change(screen.getByLabelText('다음 코디 계절'),{target:{value:'fall'}});
 fireEvent.change(screen.getByLabelText('다음 코디 아우터'),{target:{value:'yes'}});
 expect(change.mock.calls).toEqual([[{season:'fall'}],[{include_outer:'yes'}]]);
 const s={...initialState('test'),controls:{...initialControls,query:'바지'}};
 const next=reducer(s,{type:'controls',value:{season:'fall',include_outer:'yes'}});
 expect(requestIdentity(next)).toBe(requestIdentity(s));
 expect(outfitPayload(next)).toMatchObject({season:'fall',include_outer:'yes',budget:200000});
});
it('shows the actual changed photos, API delta and unchanged slots without implying full style approval',()=>{
 const before:any={item_id:'old-top',name:'이전 상의'},after:any={item_id:'new-top',name:'새 상의',delta_price:-49110};
 const rows:any=[{...after,slot:'top'},{item_id:'pants',slot:'bottom'},{item_id:'outer',slot:'outer'}];
 render(<SwapChange value={{before,after,slot:'top',context:'exact'}} rows={rows}/>);
 expect(screen.getByText('바지 · 아우터 유지')).toBeTruthy();
 expect(screen.getByText('차액 -49,110원')).toBeTruthy();
 expect(screen.getAllByRole('img').map(i=>i.getAttribute('alt'))).toEqual(['이전 상의','새 상의']);
 expect(screen.getByText('현재 적용')).toBeTruthy();
});
