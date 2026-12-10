// Read-only audit of every supplied color row and the final source.
const fs=require('node:fs'),path=require('node:path'),postcss=require('../../frontend/node_modules/postcss');
const root=path.resolve(__dirname,'../..'),out=path.join(root,'output/burgundy-theme-20261209');
const rows=JSON.parse(fs.readFileSync(path.join(out,'color-map.json')));
function selectors(rule){let own=rule.selector.split(',').map(s=>s.trim());if(rule.parent?.type==='rule')return selectors(rule.parent).flatMap(parent=>own.map(s=>s.includes('&')?s.replaceAll('&',parent):parent+' '+s));return own;}
const norm=s=>s.replace(/(?<!:):before/g,'::before').replace(/(?<!:):after/g,'::after').replace(/nth-child\(2n\)/g,'nth-child(even)').replace(/[\s"']/g,'');
function rules(dir){const values=[];for(const f of fs.readdirSync(dir,{recursive:true}).filter(f=>f.endsWith('.css')&&!f.endsWith('pickwear-theme.css'))){postcss.parse(fs.readFileSync(path.join(dir,f),'utf8')).walkDecls(d=>{if(d.parent.type==='rule')for(const sel of selectors(d.parent))values.push({file:'frontend/src/'+f,line:d.source.start.line,selector:sel,property:d.prop,value:d.value});});}return values;}
const before=rules(path.join(out,'baseline/frontend/src')),after=rules(path.join(root,'frontend/src'));
const audit=rows.map((r,i)=>{const names=r['현재 선택자'].split(',').map(norm);const match=x=>x.property===r['속성']&&names.includes(norm(x.selector));return {id:i+1,selector:r['현재 선택자'],property:r['속성'],expected:r['바꿀 토큰'],before:before.filter(match),after:after.filter(match)};});
const replacements={
44:['frontend/src/pickwear-theme.css','--accent: var(--pw-accent)','T1 별칭을 테마 파일로 이동'],
45:['frontend/src/pickwear-theme.css','--muted: var(--pw-muted)','T1 별칭을 테마 파일로 이동'],
46:['frontend/src/pickwear-theme.css','--border: var(--pw-line)','T1 별칭을 테마 파일로 이동'],
113:['frontend/src/customer/header.css','.pickwear .logo,.pickwear .wordmark','F3 공통 워드마크의 ink 사용'],
206:['frontend/src/customer/header.css','.pickwear .customer-header','X3 별도 계정 띠를 공통 머리말로 통합'],
208:['frontend/src/customer/customer.css','.pickwear{','기본 ink 상속'],
209:['frontend/src/customer/header.css','.pickwear .logo span,.pickwear .wordmark span','F3 공통 워드마크 점으로 대체'],
217:['frontend/src/customer/header.css','.pickwear .customer-header nav button{','C6 채움 없는 메뉴로 교체'],
218:['frontend/src/customer/header.css','button[aria-current=page]','C6 aria-current 밑줄 메뉴로 교체']};
const exceptions={6:'C2 선택된 타일의 글자는 accent 상속; soft 위 soft 글자 방지',11:'T6/C8 하트 그림자 제거',12:'C8 focus 토큰 우선',93:'같은 색의 예산 전용 chart-track 토큰',142:'F4 읽는 설명은 대비가 있는 muted 유지',167:'장식 대비를 유지한 muted 토큰',196:'C2 선택 바탕 accent-soft 우선',198:'T6 그림자는 허용 위치지만 필수 아님; 제거',231:'C2 선택 타일의 accent 글자 우선'};
for(const row of audit){
 if(replacements[row.id]){const [file,needle,note]=replacements[row.id],lines=fs.readFileSync(path.join(root,file),'utf8').split('\n');const line=lines.findIndex(s=>s.includes(needle))+1;if(!line)throw new Error('missing replacement '+row.id);row.replacement={file,line,note};row.status='replaced';}
 else if(!row.after.length)throw new Error('unresolved source row '+row.id);
 else if(!row.after.some(x=>x.value.includes(row.expected))){if(!exceptions[row.id])throw new Error('unexplained token '+row.id);row.note=exceptions[row.id];row.status='resolved-by-component-rule';}
 else row.status='token-applied';
}
fs.writeFileSync(path.join(out,'color-audit.json'),JSON.stringify(audit,null,2));
console.log(JSON.stringify({rows:audit.length,missing:audit.filter(r=>!r.after.length).map(r=>({id:r.id,s:r.selector,p:r.property,expected:r.expected})),different:audit.filter(r=>r.after.length&&!r.after.some(x=>x.value.includes(r.expected))).map(r=>({id:r.id,s:r.selector,p:r.property,expected:r.expected,actual:r.after.map(x=>x.value)}))},null,2));
