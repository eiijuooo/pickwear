import {render,screen,cleanup} from '@testing-library/react';
import {afterEach,it,expect,vi} from 'vitest';
import {Product} from '../src/customer/Product';
import {ApiError} from '../src/api';
afterEach(cleanup);
it('uses server purchase metadata, keeps full sale price and prevents a multipack anchor',()=>{
 const pick=vi.fn();render(<Product item={{item_id:'1685307',name:'[3팩] 티셔츠',price:19900,brand:'b',
  purchase_unit:{kind:'multipack',count:3,price_scope:'whole_purchase',outfit_eligible:false},
  image_observation:{role:'product_information_not_garment',garment_visible:false,same_option_alternative_verified:false}}}
  app={{s:{},event:vi.fn()} as any} onPick={pick}/>);
 expect(screen.getByText('19,900원')).toBeTruthy();expect(screen.queryByText(/6,633/)).toBeNull();
 expect((screen.getByRole('button',{name:/묶음 상품은 코디 고정 제외/}) as HTMLButtonElement).disabled).toBe(true);
 expect(screen.getByText(/외형을 확인하기 어려워요/)).toBeTruthy();
 expect(new ApiError(400,{error:'invalid_anchor_item'}).message).toContain('다른 상품');
});
it('keeps an individually excluded item visible without calling it a multipack or unlabeled',()=>{
 render(<Product item={{item_id:'1370888',name:'반팔 티셔츠',price:19000,brand:'b',
  outfit_eligibility:{eligible:false,reason:'individual_outfit_review',scope:'outfit_and_swap_only'}}}
  app={{s:{},event:vi.fn()} as any} onPick={vi.fn()}/>);
 expect(screen.getByText('19,000원')).toBeTruthy();expect(screen.queryByText(/팩 묶음/)).toBeNull();
 expect((screen.getByRole('button',{name:/코디 고정 대상 제외/}) as HTMLButtonElement).disabled).toBe(true);
 expect(screen.getByText(/검색·판매처 확인은 가능/)).toBeTruthy();
});
