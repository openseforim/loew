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
  if(f){f.addEventListener('input',function(){var q=f.value.toLowerCase();
    document.querySelectorAll('table.abbr tbody tr').forEach(function(tr){
      tr.style.display = tr.textContent.toLowerCase().indexOf(q)>=0 ? '' : 'none';});
    document.querySelectorAll('table.plants').forEach(function(t){  // a letter with no row left is hidden with its heading
      var box=t.parentNode, on=[].some.call(t.tBodies[0].rows,function(r){return r.style.display!=='none'});
      box.style.display=box.previousElementSibling.style.display=on?'':'none';});});}
})();
