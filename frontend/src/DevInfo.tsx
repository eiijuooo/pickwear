import type {ReactNode} from 'react';
// A presentation toggle only. No storage, API, authentication, or ranking changes.
export function developerInfoEnabled(){return new URLSearchParams(window.location.search).get('dev')==='1';}
export function DevInfo({children}:{children:ReactNode}){return developerInfoEnabled()?<>{children}</>:null;}
