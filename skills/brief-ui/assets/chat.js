(function(){
  var $=function(s,r){return (r||document).querySelector(s);},$$=function(s,r){return [].slice.call((r||document).querySelectorAll(s));};
  var b=window.GleanBridge,bridge=!!(b&&typeof b.postMessage==='function');
  var tb=$('#toolbar'),all=$('#all'),go=$('#go'),cnt=$('#cnt'),tot=$('#tot'),picks=$$('.pick');
  function refresh(){
    var n=0;picks.forEach(function(p){var c=p.closest('.card');c.classList.toggle('sel',p.checked);if(p.checked)n++;});
    if(cnt)cnt.textContent=n;if(tot)tot.textContent=picks.length;
    if(go){go.disabled=n===0||!bridge;go.textContent=n>0?'Ignore '+n+' selected':'Ignore selected';}
    if(tb)tb.classList.toggle('has',n>0);
    if(all){all.checked=picks.length>0&&n===picks.length;all.indeterminate=n>0&&n<picks.length;}
  }
  var iall=$('#iall'),ugo=$('#undo-go'),icnt=$('#icnt');
  function ipicks(){return $$('.ipick');}
  function irefresh(){var ps=ipicks(),n=ps.filter(function(p){return p.checked;}).length;
    if(icnt)icnt.textContent=n;if(ugo){ugo.disabled=n===0||!bridge;ugo.textContent=n>0?'Undo '+n+' selected':'Undo selected';}
    if(iall){iall.checked=ps.length>0&&n===ps.length;iall.indeterminate=n>0&&n<ps.length;}}
  function lock(){$$('[data-act]').forEach(function(x){x.disabled=true;});if(go)go.disabled=true;if(all)all.disabled=true;$$('.note,#redo-go').forEach(function(x){x.disabled=true;});picks.forEach(function(p){p.disabled=true;});
    if(ugo)ugo.disabled=true;if(iall)iall.disabled=true;ipicks().forEach(function(p){p.disabled=true;});}
  var KEYS=['must','waitingYou','waiting','review'];
  function recount(){
    var cards=$$('.card'),by=function(k){return cards.filter(function(c){return c.dataset.sec===k;});};
    var max=function(l){return l.reduce(function(m,c){return Math.max(m,+c.dataset.days||0);},0);};
    $$('[data-calc]').forEach(function(e){if(!e.dataset.calc)return;var k=e.dataset.calc.split(':'),v=k[0]==='vip'?cards.filter(function(c){return c.dataset.vip==='1';}).length:k[0]==='sec'?by(k[1]).length:max(by(k[1]));
      e.textContent=v;var t=e.closest('.kpi');if(t)t.classList.toggle('zero',!v);});
    KEYS.forEach(function(k){var h=document.getElementById('sec-'+k);if(!h)return;var n=by(k).length;h.hidden=!n;var p=$('.n',h);if(p)p.textContent=n;});
    $$('.kpi').forEach(function(a){var t=document.getElementById(a.dataset.jump);a.classList.toggle('nolink',!t||t.hidden);});
  }
  // The card goes into the Ignored grid at once and the tiles recount. The tile says Ignoring until the agent draws the board again.
  function optimistic(ns){
    var g=$('#igrid');if(!g)return;
    ns.forEach(function(n){var c=$('.card[data-n="'+n+'"]');if(!c)return;var t=document.createElement('div');t.className='itile pending';
      t.innerHTML='<span class="inum">\u2026</span><div class="itxt"><b></b><span></span></div><span class="days ok">Ignoring\u2026</span>';
      $('b',t).textContent=$('.who > span',c).textContent;$('.itxt span',t).textContent=$('.who b',c).textContent;g.appendChild(t);c.parentNode.removeChild(c);});
    picks=$$('.pick');$('#ign').hidden=false;$('#ign-n').textContent=g.children.length;recount();refresh();
  }
  function send(ctx,label,ns){b.postMessage({actionId:'act-'+ctx,type:'glean-send-message',metadata:{displayLabel:label,context:ctx}});if(ns)optimistic(ns);lock();}
  picks.forEach(function(p){p.addEventListener('change',refresh);});
  if(all)all.addEventListener('change',function(){picks.forEach(function(p){p.checked=all.checked;});refresh();});
  $$('[data-selsec]').forEach(function(x){x.addEventListener('click',function(){picks.forEach(function(p){if(p.closest('.card').dataset.sec===x.dataset.selsec)p.checked=true;});refresh();});});
  // the chip says Rewriting until the agent draws the board again with the new text
  function busy(ns){ns.forEach(function(n){var ch=$('#card-'+n+' .dchip');if(ch){ch.textContent='Rewriting\u2026';ch.className='dchip busy';}});}
  function subj(n){var c=$('.card[data-n="'+n+'"]');return c?$('.who > span',c).textContent:'';}
  function clean(t){return (t||'').replace(/\s+/g,' ').trim().slice(0,300);}
  $$('[data-act]').forEach(function(x){x.addEventListener('click',function(){
    if(!bridge)return;var a=x.dataset.act,n=x.dataset.n;
    if(a==='redo'){var f=$('#fb-'+n),t=clean(f&&f.value);if(!t){if(f)f.focus();return;}busy([n]);return send('Redo '+n+': '+t,'Rewrite “'+subj(n)+'”: '+t,null);}
    var ig=a==='ignore';
    send((ig?'Ignore ':'Undo ')+n,(ig?'Ignore ':'Restore ')+'“'+x.dataset.subject+'”',ig?[n]:null);});});
  var rgo=$('#redo-go'),fball=$('#fb-all');
  function dpicked(){return picks.filter(function(p){return p.checked&&p.closest('.card').dataset.draft==='1';}).map(function(p){return p.closest('.card').dataset.n;});}
  function drefresh(){var d=dpicked().length;
    if(rgo){rgo.disabled=!d||!bridge||!clean(fball&&fball.value);rgo.textContent=d?'Re-write '+d+' selected':'Re-write selected';}}
  picks.forEach(function(p){p.addEventListener('change',drefresh);});if(all)all.addEventListener('change',drefresh);
  $$('[data-selsec]').forEach(function(x){x.addEventListener('click',drefresh);});if(fball)fball.addEventListener('input',drefresh);
  if(rgo)rgo.addEventListener('click',function(){var ns=dpicked(),t=clean(fball&&fball.value);if(bridge&&ns.length&&t){busy(ns);}if(bridge&&ns.length&&t)send('Redo '+ns.join(',')+': '+t,'Rewrite '+ns.length+' drafts: '+t,null);});
  if(go)go.addEventListener('click',function(){
    if(!bridge)return;var ns=picks.filter(function(p){return p.checked;}).map(function(p){return p.closest('.card').dataset.n;});
    if(ns.length)send('Ignore '+ns.join(','),'Ignore '+ns.length+' selected',ns);});
  var reduce=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;
  $$('[data-jump]').forEach(function(a){a.addEventListener('click',function(e){
    var t=document.getElementById(a.dataset.jump);e.preventDefault();if(!t)return;
    t.scrollIntoView({behavior:reduce?'auto':'smooth',block:'start'});t.classList.remove('flash');void t.offsetWidth;t.classList.add('flash');});});
  $$('.ipick').forEach(function(p){p.addEventListener('change',irefresh);});
  if(iall)iall.addEventListener('change',function(){ipicks().forEach(function(p){p.checked=iall.checked;});irefresh();});
  if(ugo)ugo.addEventListener('click',function(){if(!bridge)return;var ns=ipicks().filter(function(p){return p.checked;}).map(function(p){return p.value;});
    if(ns.length)send('Undo '+ns.join(','),'Restore '+ns.length+' selected',null);});
  if(!bridge){lock();var nb=$('#nobridge');if(nb)nb.hidden=false;}
  refresh();drefresh();
})();
