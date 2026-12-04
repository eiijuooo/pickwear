import {act, cleanup, fireEvent, render, renderHook, screen, waitFor} from '@testing-library/react';
import {afterEach, beforeEach, expect, it, vi} from 'vitest';
import {CustomerFlow} from '../src/customer/Customer';
import {useApp} from '../src/useApp';
import {api} from '../src/api';
import {initialControls} from '../src/state';
import {rememberChoices, restoredChoices} from '../src/preferenceChoices';
vi.mock('../src/customer/journeyStorage',()=>({saveJourney:vi.fn().mockResolvedValue(undefined),markPage:vi.fn()}));
vi.mock('../src/api',()=>({ApiError:class extends Error {},readImage:vi.fn(),imageUrl:(id:string)=>'/api/images/'+id,
  api:{personas:vi.fn(),features:vi.fn(),recommend:vi.fn(),search:vi.fn(),onboarding:vi.fn(),select:vi.fn(),event:vi.fn(),outfit:vi.fn(),swap:vi.fn()}}));
const meta={request_id:'r',catalog_version:'v',trace:[]};
const scores={a:70,b:30};
beforeEach(()=>{
  vi.clearAllMocks();localStorage.clear();sessionStorage.clear();
  vi.spyOn(window,'scrollTo').mockImplementation(()=>{});
  vi.mocked(api.personas).mockResolvedValue({...meta,personas:[],default_scores:scores});
  vi.mocked(api.features).mockResolvedValue({...meta,features:{},persona_source:'default'});
  vi.mocked(api.recommend).mockResolvedValue({...meta,recommendations:[]});
  vi.mocked(api.onboarding).mockResolvedValue({...meta,stored:true,source:'rule',persona_scores:scores});
  vi.mocked(api.select).mockResolvedValue({...meta,stored:true,persona_scores:scores});
});
afterEach(()=>{cleanup();vi.restoreAllMocks();});
const ready=async()=>{fireEvent.click(screen.getByRole('button',{name:'시작하기'}));await waitFor(()=>expect(screen.getByText('취향 미설정')).toBeTruthy());};
const active=()=>document.querySelector('.customer-steps [aria-current=step]')?.textContent;

it('opens the welcome screen then settings; a default user proceeds once without a save or clickable steps',async()=>{
  render(<CustomerFlow/>);await ready();
  expect(active()).toBe('1사용자 설정');expect(screen.queryByLabelText('찾고 싶은 옷')).toBeNull();
  expect(document.querySelector('.customer-steps button')).toBeNull();expect(api.recommend).not.toHaveBeenCalled();
  expect(screen.queryByText('닫기 ×')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));await screen.findByLabelText('찾고 싶은 옷');
  expect(active()).toBe('2상품 찾기');expect(api.select).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'사용자 설정'}));
  expect(active()).toBe('1사용자 설정');expect(screen.queryByLabelText('찾고 싶은 옷')).toBeNull();expect(screen.queryByRole('dialog')).toBeNull();
});

it('waits through analysis and the in-flight save before entering step 2, without resaving',async()=>{
  let finish!:(value:any)=>void;
  vi.mocked(api.select).mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve;}));
  render(<CustomerFlow/>);await ready();fireEvent.click(screen.getByRole('button',{name:'남성'}));
  fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));
  await waitFor(()=>expect(api.select).toHaveBeenCalledTimes(1),{timeout:2500});
  expect(active()).toBe('1사용자 설정');expect(screen.queryByLabelText('찾고 싶은 옷')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));
  await act(async()=>finish({...meta,stored:true,persona_scores:scores}));
  await screen.findByLabelText('찾고 싶은 옷');expect(active()).toBe('2상품 찾기');expect(api.select).toHaveBeenCalledTimes(1);
});

it('keeps failed inputs on step 1 and permits an explicit retry before proceeding',async()=>{
  vi.mocked(api.select).mockRejectedValueOnce(new Error('isolated save failure'));
  render(<CustomerFlow/>);await ready();fireEvent.click(screen.getByRole('button',{name:'여성'}));
  fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));await screen.findByRole('button',{name:'다시 저장'},{timeout:2500});
  expect(active()).toBe('1사용자 설정');expect(screen.getByRole('button',{name:'여성'}).getAttribute('aria-pressed')).toBe('true');
  await waitFor(()=>expect((screen.getByRole('button',{name:'다시 저장'}) as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(screen.getByRole('button',{name:'다시 저장'}));await screen.findByText('저장 완료');
  expect(active()).toBe('1사용자 설정');fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));await screen.findByLabelText('찾고 싶은 옷');
  expect(api.select).toHaveBeenCalledTimes(2);
});

it('loads a returning user’s server-confirmed settings before allowing continuation',async()=>{
  vi.mocked(api.features).mockResolvedValueOnce({...meta,persona_source:'stored',features:{persona_scores:scores,preferences:{target_audience:'women',preferred_fit:'over'}}});
  render(<CustomerFlow/>);fireEvent.click(screen.getByRole('button',{name:'시작하기'}));await screen.findByText('저장된 취향');
  expect(screen.getByRole('button',{name:'여성'}).getAttribute('aria-pressed')).toBe('true');
  expect(screen.getByRole('button',{name:'오버핏'}).getAttribute('aria-pressed')).toBe('true');
  expect(active()).toBe('1사용자 설정');expect(api.select).not.toHaveBeenCalled();
});

it('deduplicates repeated save calls for the same in-flight revision',async()=>{
  let finish!:(value:any)=>void;vi.mocked(api.select).mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve;}));
  const {result}=renderHook(()=>useApp({enabled:false}));await waitFor(()=>expect(result.current.s.preferencesReady).toBe(true));
  act(()=>result.current.ratios(scores));await waitFor(()=>expect(api.select).toHaveBeenCalledTimes(1));
  await act(async()=>{void result.current.save();void result.current.save();});
  await act(async()=>finish({...meta,stored:true,persona_scores:scores}));
  expect(api.select).toHaveBeenCalledTimes(1);expect(result.current.s.saveStatus).toBe('저장 완료');
});

it('restores browser question choices only when they still match the server-confirmed preferences',()=>{
  rememberChoices('u',{...initialControls,target_audience:'men',fit_pref:'regular',color_pref:'neutral',price_pref:'low'},{...scores,c:0});
  expect(restoredChoices('u',{b:30,a:70},'men','regular')).toEqual({color_pref:'neutral',price_pref:'low'});
  expect(restoredChoices('u',{b:30,a:70,c:0},'men','regular')).toEqual({color_pref:'neutral',price_pref:'low'});
  expect(restoredChoices('u',{a:100},'men','regular')).toEqual({});
  expect(restoredChoices('u',scores,'women','regular')).toEqual({});
});
