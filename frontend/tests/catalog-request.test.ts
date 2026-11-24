import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../src/api';
afterEach(()=>vi.unstubAllGlobals());
it('marks the guarded swap without changing its strict body or other API requests',async()=>{
 const fetcher=vi.fn().mockResolvedValue({ok:true,json:async()=>({})});vi.stubGlobal('fetch',fetcher);
 const input={user_id:'u',budget:200000,item_ids:['pants','top'],swap_slot:'top'};
 await api.swap(input);
 expect(fetcher.mock.calls[0][1].headers['X-Catalog-Guard']).toBe('1');
 expect(JSON.parse(fetcher.mock.calls[0][1].body)).toEqual(input);
 await api.outfit({user_id:'u',budget:200000});
 expect(fetcher.mock.calls[1][1].headers).not.toHaveProperty('X-Catalog-Guard');
});
