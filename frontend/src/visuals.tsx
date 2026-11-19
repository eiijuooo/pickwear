import type { Persona } from './types';
export function personaSummary(personas:Persona[],ratios:Record<string,number>){
  return personas.filter(p=>(ratios[p.key]||0)>0).sort((a,b)=>ratios[b.key]-ratios[a.key]).slice(0,3).map(p=>`${p.name} ${Math.round(ratios[p.key])}`).join(' · ');
}
// SVG geometry from the supplied design; no prototype data or calculations.
export function Icon({name}:{name:'search'|'image'|'sliders'}){
  return <svg aria-hidden="true" width={name==='sliders'?16:20} height={name==='sliders'?16:20} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    {name==='search'?<><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/></>:name==='image'?<><rect x="3" y="3" width="18" height="18" rx="4"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m3 17 5-5 4 4 3-3 6 6"/></>:<><path d="M4 7h6m4 0h6M4 17h10m4 0h2"/><circle cx="12" cy="7" r="2"/><circle cx="16" cy="17" r="2"/></>}
  </svg>;
}
