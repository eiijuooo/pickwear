import {beforeEach,expect,it} from 'vitest';
import {isIdentityEvent,readOrCreateCustomerId} from '../src/customer/identity';
beforeEach(()=>localStorage.clear());
it('gives the parent and profile hook the same ID on the very first render',()=>{
 const parent=readOrCreateCustomerId();expect(parent).toBeTruthy();
 expect(localStorage.getItem('customer_user_id')).toBe(parent);expect(readOrCreateCustomerId()).toBe(parent);
});
it('ignores another tab preference event for identity remounts',()=>{
 expect(isIdentityEvent(new StorageEvent('storage',{key:'style_profile_updated',newValue:'id:revision'}))).toBe(false);
 expect(isIdentityEvent(new StorageEvent('storage',{key:'customer_user_id',newValue:crypto.randomUUID()}))).toBe(true);
 expect(isIdentityEvent(new Event('customer-id-changed'))).toBe(true);
});
