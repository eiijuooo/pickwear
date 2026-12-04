import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {OutfitCompletionNotice} from '../src/customer/OutfitCompletionNotice';
import {OutfitStyleSummary} from '../src/customer/OutfitStyleSummary';
const info={policy_version:'complete-first-v1',status:'base_slots_present',anchor_requires_inner:false,
  can_omit_outer:true,external_owned_clothes_assumed:false,wearing_suitability_verified:false,selection:{}};
afterEach(cleanup);

it('does not invent an included inner or offer outer removal to fix a fixed vest',()=>{
  const omit=vi.fn();render(<OutfitCompletionNotice info={{...info,status:'fixed_top_needs_unprovided_inner',anchor_name:'니트 베스트',anchor_requires_inner:true,can_omit_outer:false}} onNoOuter={omit}/>);
  expect(screen.getByText(/별도 이너 확인/)).toBeTruthy();
  expect(screen.queryByRole('button')).toBeNull();expect(omit).not.toHaveBeenCalled();
});
it('makes explicit outer relaxation a deliberate action and reports auto omission',()=>{
  const omit=vi.fn();const {rerender}=render(<OutfitCompletionNotice info={{...info,status:'no_complete_base'}} onNoOuter={omit}/>);
  fireEvent.click(screen.getByRole('button',{name:'아우터 제외하고 다시 찾기'}));expect(omit).toHaveBeenCalledOnce();
  rerender(<OutfitCompletionNotice info={{...info,selection:{outer_omitted:true}}} onNoOuter={omit}/>);
  expect(screen.getByText(/아우터 자동 조건/)).toBeTruthy();
});
it('removes the only direct style attribution after a real row replacement; OR is not balance',()=>{
  const style={style_ids:['casual','classic'],labeled_items:24,feature_version:1,label_scope:'published_partial_ai_labels'} as any;
  const shirt={item_id:'shirt',slot:'top',style_evidence:{support:1,status:'style_evidence'}} as any;
  const props={style,anchor:'pants',changed:false};
  const {rerender}=render(<OutfitStyleSummary {...props} rows={[shirt]}/>);
  expect(screen.getByText(/직접 근거: 상의/)).toBeTruthy();
  rerender(<OutfitStyleSummary {...props} rows={[{...shirt,item_id:'replacement',style_evidence:{support:0,status:'unlabeled'}}]}/>);
  expect(screen.getByText(/직접 근거가 없어요/)).toBeTruthy();expect(screen.getByText(/균형 있게 섞는다는 뜻은 아니/)).toBeTruthy();
});
