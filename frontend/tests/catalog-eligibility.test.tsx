import {afterEach,expect,it,vi} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {Closet} from '../src/customer/Closet';
import {closetApi} from '../src/customer/closetApi';
import {OutfitPanel} from '../src/customer/OutfitPanel';
afterEach(()=>{cleanup();vi.restoreAllMocks();});

it('retains historical name and price, explains removal, and disables editing',async()=>{
 const row:any={id:'saved',name:'과거 코디',saved_at:1,snapshot:{items:[{item_id:'001',name:'과거 상품',price:19000,slot:'top'}],
  total:19000,remaining:1000,params:{budget:20000,target_audience:'women'},applied_style:{style_ids:[]}},
  current:{items:[{item_id:'001',catalog_present:false,price_changed:false,eligibility:{status:'excluded',message:'브라 판매 상품'}}]},
  edit_available:false,edit_error:'saved_items_removed_from_outfit_catalog'};
 vi.spyOn(closetApi,'list').mockResolvedValue({outfits:[row]} as any);
 vi.spyOn(closetApi,'detail').mockResolvedValue({outfit:row} as any);
 const edit=vi.fn();render(<Closet back={vi.fn()} edit={edit}/>);
 fireEvent.click(await screen.findByRole('button',{name:'코디 보기'}));
 expect(await screen.findByText(/과거 상품: 브라 판매 상품/)).toBeTruthy();
 expect(screen.getByText('저장 합계 19,000원')).toBeTruthy();
 expect((screen.getByRole('button',{name:'이 구성 다시 편집'}) as HTMLButtonElement).disabled).toBe(true);
 expect(screen.getByText(/저장본은 유지되며/)).toBeTruthy();expect(edit).not.toHaveBeenCalled();
});

it('removed fixed item offers reselection instead of endlessly retrying the removed ID',()=>{
 const controls={budget:200000,season:'winter',include_outer:'auto',set_count:3,target_audience:'women',query:''};
 const app:any={s:{controls,preferencesReady:true,confirmedRevision:1,preferenceRevision:1,styleOptions:[]},dispatch:vi.fn()};
 const outfit:any={s:{anchor:'removed',activeSet:0,controls,preferenceRevision:1,errorCode:'catalog_item_ineligible',error:'다른 상품을 선택해 주세요'},
  generate:vi.fn(),invalidateAlternatives:vi.fn(),setTopRequirement:vi.fn(),swap:vi.fn(),selectSet:vi.fn()};
 const back=vi.fn();render(<OutfitPanel app={app} outfit={outfit} back={back}/>);
 fireEvent.click(screen.getByRole('button',{name:'상품 찾기에서 다른 옷 고르기'}));
 expect(back).toHaveBeenCalledTimes(1);expect(outfit.generate).not.toHaveBeenCalled();
});
