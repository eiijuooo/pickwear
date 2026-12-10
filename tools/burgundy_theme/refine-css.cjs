const fs=require('node:fs'),path=require('node:path');
const postcss=require('../../frontend/node_modules/postcss');
const dir=path.resolve(__dirname,'../../frontend/src');
const files=fs.readdirSync(dir,{recursive:true}).filter(p=>p.endsWith('.css')&&!['pickwear-theme.css','customer/header.css','customer/entry.css'].includes(p));
for(const name of files){
 const file=path.join(dir,name),root=postcss.parse(fs.readFileSync(file,'utf8'));
 root.walkRules(r=>{
  // The shared header owns these rules in one place, including mobile.
  if(/customer-header|\.logo\b|customer-footer|account-strip|member-brand/.test(r.selector)){
   const keep=r.selectors.filter(s=>!/customer-header|\.logo\b|customer-footer|account-strip|member-brand/.test(s));
   if(!keep.length){r.remove();return;}r.selectors=keep;
  }
  if(r.selector==='.pickwear .app-shell'){
   r.removeAll();r.append({prop:'max-width',value:'var(--pw-max)'},{prop:'padding',value:'0 var(--pw-gutter)'},{prop:'margin',value:'auto'});
  }
  const set=(prop,value)=>{r.nodes.filter(n=>n.prop===prop).forEach(n=>n.remove());r.append({prop,value});};
  if(r.selector===':root'){set('color','var(--pw-ink)');set('background','var(--pw-bg)');set('font-family','var(--pw-font)');}
  if(r.selector==='.pickwear'){set('font-size','16px');set('font-family','var(--pw-font)');set('color','var(--pw-ink)');set('word-break','keep-all');set('overflow-wrap','anywhere');}
  if(r.selector==='.pickwear button'){set('min-height','48px');set('padding','11px 20px');set('font-size','14px');set('font-weight','500');set('border-radius','var(--pw-r-control)');set('transition','background .15s,border-color .15s');}
  if(r.selector==='.pickwear button:disabled')set('opacity','.48');
  if(r.selector.includes(':focus-visible')){set('outline','3px solid var(--pw-focus)');set('outline-offset','4px');}
  if(r.selector==='.pickwear .primary,.pickwear button[aria-pressed=true]')r.selector='.pickwear .primary';
  if(/aria-pressed=true/.test(r.selector)&&!r.selector.includes('svg')&&!r.selector.includes('small')){
   set('background','var(--pw-accent-soft)');set('color','var(--pw-accent)');set('border-color','var(--pw-accent)');set('font-weight','600');
  }
  if(/\.style-options.*small/.test(r.selector))set('color','inherit');
  if(r.selector==='.pickwear input,.pickwear select,.pickwear textarea'){set('font-size','16px');set('min-height','48px');set('border-radius','var(--pw-r-control)');}
  if(r.selector==='.pickwear small,.pickwear .muted')set('font-size','13px');
  if(r.selector==='.pickwear h1'){set('font-size','clamp(28px,3vw,38px)');set('font-weight','600');set('line-height','1.3');set('letter-spacing','-.035em');}
  if(r.selector==='.pickwear h2'){set('font-size','22px');set('font-weight','600');}
  if(r.selector==='.pickwear h3'){set('font-size','16px');set('font-weight','600');}
  if(r.selector==='.pickwear .surface')set('border-radius','var(--pw-r-panel)');
  if(r.selector==='.member-customer .surface,.member-customer .product-card'){
   r.selector='.member-customer .product-card';set('border-radius','var(--pw-r-card)');
  }
  if(r.selector==='.pickwear .product-price strong'){set('font-size','17px');set('font-weight','600');}
  if(r.selector==='.pickwear .outfit-button'){set('background','var(--pw-accent-soft)');set('color','var(--pw-accent)');set('border-color','var(--pw-accent-line)');set('font-size','14px');set('font-weight','500');}
  if(r.selector==='.pickwear .error'){set('color','var(--pw-error)');set('background','var(--pw-error-bg)');set('border-color','var(--pw-error-line)');}
  if(r.selector==='.pickwear .notice'){set('color','var(--pw-warning)');set('background','var(--pw-warning-bg)');set('border-color','var(--pw-warning-line)');}
  if(r.selector==='.pickwear .fallback-line'){set('background','var(--pw-surface)');set('border-left','2px solid var(--pw-accent)');set('color','var(--pw-ink-2)');}
  if(r.selector==='.pickwear .wish-button'){set('background','var(--pw-bg)');set('color','var(--pw-accent)');set('border','1px solid var(--pw-line)');set('box-shadow','none');}
  if(r.selector==='.pickwear .complete-outfit'){set('background','var(--pw-bg)');set('color','var(--pw-accent)');set('border','1px solid var(--pw-line-strong)');}
  if(r.selector==='.pickwear .product-price span'){set('color','var(--pw-accent)');}
  if(r.selector==='.pickwear .budget-segments')set('background','var(--pw-chart-track)');
  if(r.selector==='.pickwear .settings-footer>.primary')set('font-size','14px');
  if(/\.member-entry$/.test(r.selector)){r.remove();return;}
  r.walkDecls(d=>{
   if(d.prop==='color'&&['var(--pw-subtle)','var(--pw-accent-mid)'].includes(d.value)&&!/spark|cursor|art-plus|svg/.test(r.selector))d.value='var(--pw-muted)';
   if(d.prop==='font-size'&&/input|select|textarea/.test(r.selector))d.value='16px';
   if(d.prop==='font-size'&&r.selector.includes('button'))d.value='14px';
  });
 });
 root.walkAtRules(r=>{if(r.nodes&&!r.nodes.length)r.remove();});
 fs.writeFileSync(file,root.toString());
}
const file=path.join(dir,'customer/customer.css');
fs.appendFileSync(file,`
.pickwear button[aria-pressed=true]:not(.primary):not(.wish-button){background:var(--pw-accent-soft);color:var(--pw-accent);border-color:var(--pw-accent);font-weight:600}
.pickwear .wish-button[aria-pressed=true]{background:var(--pw-bg);color:var(--pw-accent);border-color:var(--pw-line)}
.pickwear .primary:hover{border-color:var(--pw-accent-hover)}
.pickwear button[aria-busy=true]{cursor:wait}
.pickwear input[aria-invalid=true]{border-color:var(--pw-error)}
.pickwear .error::before,.pickwear .wish-error::before{content:'⚠';display:inline-block;margin-right:8px}
.pickwear .wish-error{padding:12px;background:var(--pw-error-bg);border:1px solid var(--pw-error-line);border-radius:var(--pw-r-panel)}
.pickwear .product-price,.pickwear .saved-total,.pickwear .budget-summary{font-variant-numeric:tabular-nums}
.pickwear .illustration-guidance{font-size:13px;color:var(--pw-accent)}
`);
