import type {Page} from './journeyStorage';
const STEPS = [{page: 'settings', number: '1', title: '사용자 설정'}, {page: 'search', number: '2', title: '상품 찾기'}, {page: 'complete', number: '3', title: '완료'}] as const;
export function StepIndicator({page}: {page: Page}) {
  return <ol className="customer-steps" aria-label="진행 단계">
    {STEPS.map(step => <li key={step.page} aria-current={page === step.page ? 'step' : undefined}>
      <span className="step-number">{step.number}</span><span>{step.title}</span>
    </li>)}
  </ol>;
}
