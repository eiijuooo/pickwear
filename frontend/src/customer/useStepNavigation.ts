import {useEffect, useState} from 'react';
import type {State} from '../state';
const PENDING = ['저장 중…', '변경 사항 저장 대기', '취향 분석 대기', '취향 분석 중…'];
export function useStepNavigation(state: State, enter: () => Promise<void>) {
  const [requested, setRequested] = useState(false);
  const [entering, setEntering] = useState(false);
  const failed = state.errorCode === 'preference_not_saved' || state.saveStatus === '분석 실패' || state.saveStatus === '취향 복원 확인 실패';
  const pending = !state.preferencesReady || PENDING.includes(state.saveStatus);
  const confirmed = state.preferenceRevision === state.confirmedRevision;
  useEffect(() => {
    if (!requested || entering) return;
    if (failed) {setRequested(false); return;}
    if (pending || !confirmed) return;
    setEntering(true);
    void enter().finally(() => {setEntering(false); setRequested(false);});
  }, [requested, entering, failed, pending, confirmed, enter]);
  return {proceed: () => setRequested(true), waiting: requested || entering, pending, failed};
}
