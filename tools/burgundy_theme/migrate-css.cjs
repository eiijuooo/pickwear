// One-time source migration and evidence for the supplied color replacement list.
const fs = require('node:fs'), path = require('node:path');
const postcss = require('../../frontend/node_modules/postcss');
const root = path.resolve(__dirname, '../..');
const out = path.join(root, 'output/burgundy-theme-20261209');
const rows = JSON.parse(fs.readFileSync(path.join(out, 'color-map.json')));
const normalize = s => s.toLowerCase().replace(/[\s"']/g, '');
const audit = rows.map((r, i) => ({id:i+1, ...r, matches:[]}));
const files = fs.readdirSync(path.join(root,'frontend/src'), {recursive:true})
  .filter(p => p.endsWith('.css') && p !== 'pickwear-theme.css');
const changes=[];
function fallback(hex, prop, sel) {
  const color = hex.toLowerCase();
  if (/focus/.test(sel)) return '--pw-focus';
  if (/error|danger/.test(sel)) return /background/.test(prop)?'--pw-error-bg':/border/.test(prop)?'--pw-error-line':'--pw-error';
  if (/notice|warning|season-note|purchase-note/.test(sel)) return /background/.test(prop)?'--pw-warning-bg':/border/.test(prop)?'--pw-warning-line':'--pw-warning';
  const candidates=rows.filter(r=>r['현재 값'].toLowerCase()===color && r['바꿀 토큰'].startsWith('--pw-'));
  const exact=candidates.find(r=>r['속성']===prop);
  if(exact && !['#fff','#1d4038','#39594e','#f7f6f2'].includes(color))return exact['바꿀 토큰'];
  if(color==='#fff'||color==='#ffffff')return prop==='color'?'--pw-on-accent':'--pw-bg';
  if(/border/.test(prop)) return /input|select|button/.test(sel)?'--pw-line-strong':'--pw-line';
  if(/background/.test(prop))return /image|photo|collage/.test(sel)?'--pw-image':/pressed|selected|active/.test(sel)?'--pw-accent-soft':'--pw-surface';
  if(candidates.length)return candidates[0]['바꿀 토큰'];
  if(/color|fill|stroke/.test(prop))return '--pw-muted';
  return '--pw-line';
}
for(const file of files){
  const p=path.join(root,'frontend/src',file), css=postcss.parse(fs.readFileSync(p,'utf8'));
  css.walkDecls(d=>{
    const sel=d.parent.selector||'', orig=d.value, prop=d.prop;
    const matches=audit.filter(r=>normalize(r['현재 선택자'])===normalize(sel)&&r['속성']===prop&&orig.toLowerCase().includes(r['현재 값'].toLowerCase()));
    for(const row of matches)row.matches.push({file,line:d.source.start.line,selector:sel});
    if(prop==='box-shadow')d.value=/drawer|modal/.test(sel)?'var(--pw-shadow-lg)':'none';
    else if(prop==='filter'&&/drop-shadow/.test(orig))d.value='none';
    else {
      d.value=orig.replace(/#[0-9a-f]{3,8}\b/gi,hex=>{
        const row=matches.find(r=>r['현재 값'].toLowerCase()===hex.toLowerCase());
        const token=row?.['바꿀 토큰'];
        return token==='transparent'?'transparent':token?.startsWith('--pw-')?`var(${token})`:`var(${fallback(hex,prop,sel)})`;
      }).replace(/\bwhite\b/g,'var(--pw-bg)').replace(/\bblack\b/g,'var(--pw-ink)');
      // Non-token alpha colors were decorative shadows/surfaces, never garment colors.
      if(/rgba?\(/.test(d.value))d.value=d.value.replace(/rgba?\([^)]*\)/g,/overlay|scrim|backdrop/.test(sel)?'var(--pw-overlay)':'var(--pw-line)');
    }
    if(prop==='font-family')d.value='var(--pw-font)';
    if(prop==='font-size'){
      const n=parseFloat(orig);
      if(orig.endsWith('px')&&n<13)d.value='13px';
      if(/button/.test(sel))d.value='14px';
      if(/input|select|textarea/.test(sel))d.value='16px';
    }
    if(prop==='border-radius' && !['0','0px','50%'].includes(orig)){
      d.value=/chip|pill|badge|tag/.test(sel)?'var(--pw-r-pill)':/button|input|select|textarea|tile/.test(sel)?'var(--pw-r-control)':/panel|drawer|modal|form|summary|detail|settings|notice|error/.test(sel)?'var(--pw-r-panel)':'var(--pw-r-card)';
    }
    if(d.important&&/complete-outfit/.test(sel))d.important=false;
    if(prop.startsWith('--')&&['--accent','--muted','--border'].includes(prop))d.remove();
    if(d.value!==orig)changes.push({file,line:d.source.start.line,selector:sel,property:prop,before:orig,after:d.value});
  });
  fs.writeFileSync(p,css.toString());
}
fs.writeFileSync(path.join(out,'color-migration.json'),JSON.stringify({rows:audit,changes},null,2));
console.log(JSON.stringify({files:files.length,changes:changes.length,exactRows:audit.filter(r=>r.matches.length).length,totalRows:rows.length}));
