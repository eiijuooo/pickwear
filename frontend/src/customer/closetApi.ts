import {request} from '../api';
import type {Item,OutfitResponse,Controls} from '../types';
import type {StyleContext} from '../styleTypes';
export type SavedOutfit={id:string;name:string;saved_at:number;snapshot:{
  items:Item[];total:number;remaining:number;catalog_version:string;outfit_policy:string;
  applied_style:StyleContext;params:Partial<Controls>&{anchor_item_id?:string};
};edit_available?:boolean;edit_error?:string;edit_basis?:{restored:Partial<Controls>;current:StyleContext};current?:{catalog_version:string;items:{item_id:string;catalog_present:boolean;current_price:number|null;price_changed:boolean;live_seller_stock_checked:false;eligibility?:{status:string;message:string}|null}[]}};
export type EditOutfit=OutfitResponse&{edit_params:Partial<Controls>&{anchor_item_id?:string};editing_saved_id:string};
export const closetApi={
  list:()=>request<{outfits:SavedOutfit[]}>('/api/closet'),
  detail:(id:string)=>request<{outfit:SavedOutfit}>('/api/closet/'+encodeURIComponent(id)),
  save:(body:unknown)=>request<{outfit:SavedOutfit;saved:boolean}>('/api/closet',body),
  delete:(id:string)=>request('/api/closet/'+encodeURIComponent(id),undefined,undefined,'DELETE'),
  edit:(id:string)=>request<EditOutfit>('/api/closet/'+encodeURIComponent(id)+'/edit',{}),
};
