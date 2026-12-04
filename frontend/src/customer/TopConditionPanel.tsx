import type {ReactNode} from 'react';
import type {TopRequirement} from '../types';

/** Only controls fold; the selected server-backed condition remains visible. */
export function TopConditionPanel({value,children}:{value?:TopRequirement;children:ReactNode}) {
  return <details className="top-condition-panel">
    <summary>상의 조건 · {value?'얇은 긴팔':'지정 안 함'} <span>변경</span></summary>
    {children}
  </details>;
}
