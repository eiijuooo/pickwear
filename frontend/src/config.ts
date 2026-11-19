export const APP_NAME = "Pickwear";
export const DEBOUNCE_MS = 400;
export const RANK_MS = 2000;
export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
export const API_BASE = import.meta.env.VITE_API_BASE_URL || "";
export const BUDGETS = [150000, 200000, 300000, 500000];
export const WEIGHTS = {
  personalization: "취향 반영",
  price: "가격",
  diversity: "다양성",
  freshness: "신상품",
  exploration: "탐색",
};
export const WEIGHT_MAX = 5;
export const BUDGET_WARN = 0.85;
