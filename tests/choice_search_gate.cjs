const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ts=require('../frontend/node_modules/typescript');
const source=fs.readFileSync(path.join(__dirname,'../frontend/choice-preview/searchGate.ts'),'utf8');
const js=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
const exportsObject={};new Function('exports',js)(exportsObject);
(async()=>{
 const gate=exportsObject.createSearchGate();let displayed=0;
 const first=gate.wait().then(()=>displayed++);await Promise.resolve();assert.equal(displayed,0);
 gate.submit();await first;assert.equal(displayed,1);
 await gate.wait().then(()=>displayed++);assert.equal(displayed,2);
 gate.invalidate();const controller=new AbortController();
 const stale=gate.wait(controller.signal).then(()=>displayed++,e=>assert.equal(e.name,'AbortError'));
 controller.abort();await stale;gate.submit();await Promise.resolve();assert.equal(displayed,2);
 gate.invalidate();const second=gate.wait().then(()=>displayed++);await Promise.resolve();assert.equal(displayed,2);gate.submit();await second;assert.equal(displayed,3);
 console.log('4 explicit-submit / saved-result / cancellation / re-selection checks passed; no network');
})().catch(e=>{console.error(e);process.exitCode=1;});
