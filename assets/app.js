
(function(){
  document.querySelectorAll('.tab').forEach(function(t){
    t.addEventListener('click',function(){
      var root=t.closest('.run-view')||document;  // demo.html holds several runs; tabs act on their own run
      root.querySelectorAll('.tab').forEach(function(x){x.classList.remove('active');});
      root.querySelectorAll('.panel').forEach(function(x){x.classList.remove('active');});
      t.classList.add('active');
      var p=root.querySelector('.panel[data-panel="'+t.getAttribute('data-tab')+'"]');
      if(p){p.classList.add('active');}
    });
  });
  // Open the tab that holds a linked story (#story_key)
  if(location.hash){
    var target=document.getElementById(decodeURIComponent(location.hash.slice(1)));
    var panel=target&&target.closest('.panel');
    if(panel){var tab=document.querySelector('.tab[data-tab="'+panel.getAttribute('data-panel')+'"]');if(tab){tab.click();}target.scrollIntoView();}
  }
  var input=document.getElementById('search'),box=document.getElementById('results');
  var index=window.SWARM_INDEX||[],prefix=window.SWARM_PREFIX||'';
  input.addEventListener('input',function(){
    var q=input.value.trim().toLowerCase();
    while(box.firstChild){box.removeChild(box.firstChild);}
    if(q.length<2){box.hidden=true;return;}
    var terms=q.split(/\s+/),hits=index.filter(function(e){return terms.every(function(w){return e.text.indexOf(w)>=0;});}).slice(0,60);
    if(!hits.length){var none=document.createElement('div');none.className='result';none.textContent='No matches in any run.';box.appendChild(none);}
    hits.forEach(function(e){
      var a=document.createElement('a');a.className='result';
      a.href=window.SWARM_DEMO?'#'+encodeURIComponent(e.run_id+'~'+(e.anchor||'')):prefix+'runs/'+e.run_id+'.html#'+encodeURIComponent(e.anchor||'');
      var b=document.createElement('b');b.textContent=e.title;var s=document.createElement('span');
      s.textContent=e.run_label+' | '+e.collector+(e.source?' | '+e.source:'')+(e.score!=null?' | score '+e.score:'');
      a.appendChild(b);a.appendChild(s);box.appendChild(a);
    });
    box.hidden=false;
  });
  // Architecture diagram pop-up: the sidebar button opens it; Close, Esc or a click outside closes it.
  var ab=document.getElementById('arch-btn'),ad=document.getElementById('arch');
  if(ab&&ad){
    ab.addEventListener('click',function(){if(ad.showModal){ad.showModal();}else{ad.setAttribute('open','');}});
    ad.addEventListener('click',function(ev){if(ev.target===ad||(ev.target.closest&&ev.target.closest('.arch-close'))){if(ad.close){ad.close();}else{ad.removeAttribute('open');}}});
  }
  document.addEventListener('keydown',function(ev){if(ev.key==='/'&&document.activeElement!==input&&!(ad&&ad.open)){ev.preventDefault();input.focus();}
    if(ev.key==='Escape'){box.hidden=true;}});
})();
