(function(){
  var store={get:function(k){try{return localStorage.getItem(k)}catch(e){return null}},
             set:function(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
  document.querySelectorAll('[data-toggle]').forEach(function(box){
    var cls=box.getAttribute('data-toggle'), key='lf-v6-'+cls, saved=store.get(key);
    if(saved!==null) box.checked = saved==='1';
    var apply=function(){document.body.classList.toggle(cls, box.checked); store.set(key, box.checked?'1':'0');};
    box.addEventListener('change', apply); apply();
  });
  var f=document.getElementById('filter');
  var only=document.getElementById('with-names'), bare=function(s){  // letters without points, so that a plain word finds a pointed one
    return s.normalize('NFD').replace(/[\u0591-\u05BD\u05BF-\u05C7\u064B-\u0652\u0670\u0730-\u074A\u0308\u0304]/g,'').normalize('NFC').toLowerCase();};
  if(f){var run=function(){var q=bare(f.value.trim());
    document.querySelectorAll('table.abbr tbody tr').forEach(function(tr){
      if(tr.bare===undefined) tr.bare=bare(tr.textContent);
      tr.style.display = tr.bare.indexOf(q)>=0 && !(only&&only.checked&&!tr.classList.contains('nm')) ? '' : 'none';});
    document.querySelectorAll('table.plants').forEach(function(t){  // a letter with no row left is hidden with its heading
      var box=t.parentNode, on=[].some.call(t.tBodies[0].rows,function(r){return r.style.display!=='none'});
      box.style.display=box.previousElementSibling.style.display=on?'':'none';});};
    f.addEventListener('input',run); if(only) only.addEventListener('change',run);}
})();
