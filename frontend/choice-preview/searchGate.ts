// Preview-only explicit submit gate. The production App keeps its original auto-search behavior.
export function createSearchGate() {
  let open=false;
  const waiters=new Set<()=>void>();
  return {
    invalidate(){open=false;},
    submit(){open=true;for(const run of [...waiters])run();},
    wait(signal?:AbortSignal):Promise<void>{
      if(signal?.aborted)return Promise.reject(new DOMException('Aborted','AbortError'));
      if(open)return Promise.resolve();
      return new Promise((resolve,reject)=>{
        const cleanup=()=>{waiters.delete(done);signal?.removeEventListener('abort',cancel);};
        const done=()=>{cleanup();resolve();};
        const cancel=()=>{cleanup();reject(new DOMException('Aborted','AbortError'));};
        waiters.add(done);signal?.addEventListener('abort',cancel,{once:true});
      });
    }
  };
}
