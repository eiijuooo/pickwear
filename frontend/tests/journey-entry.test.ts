import {beforeEach, afterEach, expect, it, vi} from 'vitest';
import {loadJourney} from '../src/customer/journeyStorage';
beforeEach(()=>{sessionStorage.clear();localStorage.clear();localStorage.setItem('customer_user_id','current');});
afterEach(()=>vi.restoreAllMocks());
const visit=(type:string)=>Object.defineProperty(performance,'getEntriesByType',{configurable:true,value:()=>[{type}]});
it('rejects direct entry even when a new tab inherited a completed marker',async()=>{
  visit('navigate');sessionStorage.setItem('customer_journey_v1',JSON.stringify({complete:true,user:'current',tab:'copied',page:'search'}));
  expect(await loadJourney()).toBeUndefined();expect(sessionStorage.getItem('customer_journey_v1')).toBeNull();
});
it('does not restore an incomplete or another user’s search on reload',async()=>{
  visit('reload');
  for(const data of [{complete:false,user:'current'},{complete:true,user:'different'}]){
    sessionStorage.setItem('customer_journey_v1',JSON.stringify({...data,page:'search',tab:'other'}));
    expect(await loadJourney()).toBeUndefined();
  }
});
