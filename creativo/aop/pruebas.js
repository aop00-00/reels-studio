// Pruebas de lógica sin navegador. Se usa la misma fuente del taller.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const nodes = {};
const context = {
  document:{getElementById:id=>nodes[id]??={},addEventListener(){}},
  window:{}, crypto:require('node:crypto'),assert,
  catalog:JSON.parse(fs.readFileSync('plantillas.json','utf8')).plantillas
};
const code=fs.readFileSync('app.js','utf8').split("fetch('data')")[0];
vm.runInNewContext(code+`
data={examples:[],items:[],templates:catalog,pillars:['fitness'],sources:{demo:{a:[{i:1,f:2,t:'Texto'}]}}};
for(const t of catalog){
  create(t.id);
  for(tab=0;tab<5;tab++)render();
  assert.ok(issues().length);
  p.source='demo';
  for(const s of p.scenes)Object.assign(s,{text:'Texto',shot:'Cara',reason:'Gancho',ready:true,clip:'a',start:'0',end:'0'});
  assert.equal(issues().length,0);
  assert.equal(range(p.scenes[0]).fin,2);
  assert.equal(heard(p.scenes[0]),'Texto');
  p.signature=signature();p.approved=true;
  p.scenes[0].end='5';montage();assert.equal(p.approved,false);
}
assert.equal(ratios({Alcance:100,Guardados:3})[0],3);
assert.equal(ratios({Alcance:0,Guardados:3})[0],null);
assert.equal(ratios({Alcance:100})[0],null);
assert.equal(ratios({Alcance:100,Guardados:0})[0],0);
data.items=Array.from({length:6},(_,i)=>({...p,results:[{Alcance:100,Guardados:i},{},{}]}));
assert.ok(results().includes('mediana 2.50%'));
`,context);
console.log('OK · cinco plantillas, cinco vistas, cortes, aprobación y métricas');
