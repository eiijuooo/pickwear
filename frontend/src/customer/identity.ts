// Establish the identity before mounting the profile hook. A later preference
// storage event must never turn an initially empty parent key into a new mount.
import {MEMBER_MODE} from '../memberSession';
export function readOrCreateCustomerId() {
  if(MEMBER_MODE){const id=sessionStorage.getItem('member_user_id');if(!id)throw new Error('로그인이 필요해요.');return id;}
  let id=localStorage.getItem('customer_user_id');
  if(!id){id=crypto.randomUUID();localStorage.setItem('customer_user_id',id);}
  return id;
}
export function isIdentityEvent(event:Event) {
  if(MEMBER_MODE)return false;
  return event.type!=='storage'||(event as StorageEvent).key===null||(event as StorageEvent).key==='customer_user_id';
}
