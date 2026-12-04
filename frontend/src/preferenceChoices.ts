import type {Controls} from './types';
const PREFIX = 'customer_question_choices:';
const COLORS = ['neutral', 'colorful', 'any'];
const PRICES = ['low', 'medium', 'high', 'any'];

function signature(scores: Record<string, number>, target: string, fit: string) {
  // /select returns zero-weight entries; /features omits them. These describe
  // the same saved preferences and must produce the same browser signature.
  return JSON.stringify([target, fit, Object.keys(scores).filter(key => scores[key] !== 0).sort().map(key => [key, scores[key]])]);
}

// The API persists audience, fit and ratios. Keep the two questionnaire choices
// on this browser only, and reuse them only if the server-confirmed values match.
export function rememberChoices(user: string, controls: Controls, scores: Record<string, number>) {
  try {
    localStorage.setItem(PREFIX + user, JSON.stringify({
      signature: signature(scores, controls.target_audience, controls.fit_pref),
      color_pref: controls.color_pref, price_pref: controls.price_pref,
    }));
  } catch { /* A storage restriction must not turn a successful API save into failure. */ }
}

export function restoredChoices(user: string, scores: Record<string, number>, target: string, fit: string): Partial<Controls> {
  try {
    const value = JSON.parse(localStorage.getItem(PREFIX + user) || 'null');
    if (value?.signature === signature(scores, target, fit) &&
        COLORS.includes(value.color_pref) && PRICES.includes(value.price_pref))
      return {color_pref: value.color_pref, price_pref: value.price_pref};
  } catch { /* Ignore invalid browser metadata; server preferences remain authoritative. */ }
  return {};
}
