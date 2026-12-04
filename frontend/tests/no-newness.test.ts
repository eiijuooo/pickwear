import {expect,it} from 'vitest';
import {WEIGHTS} from '../src/config';
import {initialState,recommendPayload} from '../src/state';
it('keeps four existing weights and omits obsolete preference controls',()=>{
 expect(Object.keys(WEIGHTS)).toEqual(['personalization','price','diversity','exploration']);
 const state=initialState('isolated');
 expect(state.controls).not.toHaveProperty('newness_pref');
 expect(recommendPayload(state)).not.toHaveProperty('freshness_weight');
});
