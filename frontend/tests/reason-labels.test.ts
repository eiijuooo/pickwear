import { describe, expect, it } from 'vitest';
import { displayLabel } from '../src/labels';

describe('actual recommendation reason labels', () => {
  it.each([
    ['session_interest_match', '관심 종류와 일치'],
    ['mab_exploration', '새로운 발견'],
    ['bandit_reward_exploration', '반응 기록을 반영한 탐색'],
    ['query_intent_match', '검색 의도와 일치'],
    ['recent_click_similarity', '최근 본 옷과 비슷'],
    ['ranking_score', '추천 점수 기준'],
  ])('renders %s without changing the reason code', (code, label) => {
    expect(displayLabel(code)).toBe(label);
  });
  it('preserves unknown codes instead of inventing a reason', () => {
    expect(displayLabel('unrecognized_reason')).toBe('unrecognized_reason');
  });
});
