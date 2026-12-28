// Pruebas de lógica sin navegador. Se usa la misma fuente del taller.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const nodes = {};
const context = {
  document:{getElementById:id=>nodes[id]??={},addEventListener(){},querySelectorAll:()=>[]},
  window:{}, crypto:require('node:crypto'),assert,setTimeout(){},clearTimeout(){},
  catalog:JSON.parse(fs.readFileSync('plantillas.json','utf8')).plantillas,
  drafts:JSON.parse(fs.readFileSync('ejemplos.json','utf8')).ejemplos
};
const code=fs.readFileSync('app.js','utf8').split("ask('data').then(d=>{data=d;render()})")[0];
vm.runInNewContext(code+`
data={examples:drafts,items:[],damaged:[],problems:[],approvals:{},renew:[],templates:catalog,pillars:['fitness'],windows:['24 h','72 h','7 días'],
  metrics:{Alcance:true,Guardados:true,'Promedio visto (s)':false},
  sources:{demo:{a:{words:[{i:1,f:2,t:'Texto'},{i:2,f:3.5,t:'final'}],note:'',stop:''}}}};
render();
for(const t of catalog){
  create(t.id);
  for(tab=0;tab<5;tab++)render();
  assert.equal(new Set(p.scenes.map(s=>s.id)).size,t.beats.length);
  p.source='demo';
  Object.assign(p.scenes[0],{clip:'a',start:'0',end:'1'});
  assert.equal(range(p.scenes[0]).fin,3.5);
  assert.equal(heard(p.scenes[0]),'Texto final');
  Object.assign(p.scenes[1],{kind:'ambiente',clip:'a',from:4,to:6});
  assert.equal(range(p.scenes[1]).fin,6);
  assert.equal(heard(p.scenes[1]),'');
  assert.ok(times().includes('4.5 s · falta elegir '+(t.beats.length-2)));
  assert.ok(montage().includes('Grabado · Texto final'));
  p.scenes[0].end='5';assert.equal(range(p.scenes[0]),null);montage();
}
create('discovery',drafts[1]);
assert.equal(p.example,'proceso');assert.equal(p.duration,38);assert.equal(p.scenes[3].shot,'WK03 eliminar flecha repetida');
// una plantilla que ya no existe no bloquea la ficha
p.template='otra';for(tab=0;tab<5;tab++)render();
// aprobar es asunto del servidor: la ficha no lleva ninguna marca, y un cambio editorial oculta los botones
assert.ok(!('approved' in p));
data.approvals[p.id]={huella:'x',when:''};checked={errors:[],notes:[],late:[]};edited=false;
assert.ok(verdict().includes('data-action="plan"'));
checked.late=['a: ya no está'];assert.ok(!verdict().includes('data-action="plan"'));
checked.late=[];changed(false);assert.ok(verdict().includes('data-action="plan"'));
changed();assert.ok(!verdict().includes('data-action="plan"'));
// números
assert.deepEqual(['4','4.5','1,250','1,250.5',' 7 ',''].map(v=>parse(v)),[4,4.5,1250,1250.5,7,'']);
assert.deepEqual(['-4','4e','12,5','1e3','0,500'].map(v=>parse(v)),['-4','4e','12,5','1e3','0,500']);
assert.deepEqual(['2.000','1,250','2000'].map(v=>parse(v,true)),['2.000',1250,2000]); // con punto no se adivina
assert.ok(wrong('2.000',true).includes('sin puntos'));
assert.deepEqual([wrong(0,true),wrong('',true),wrong(4.5,false)],['','','']);
assert.ok(wrong('-4',true)&&wrong(4.5,true)&&wrong('4e',false)&&wrong(2e9,true));
assert.equal(ratios({Alcance:100,Guardados:3})[0],3);
assert.equal(ratios({Alcance:0,Guardados:3})[0],null);
assert.equal(ratios({Alcance:100})[0],null);
assert.equal(ratios({Alcance:100,Guardados:0})[0],0);
assert.equal(ratios({Alcance:100,Guardados:'4e'})[0],null);
data.items=Array.from({length:5},(_,i)=>({...p,results:[{Alcance:100,Guardados:i},{},{}]}));
assert.ok(results().includes('5/6 comparables'));
data.items=Array.from({length:6},(_,i)=>({...p,results:[{Alcance:100,Guardados:i},{},{}]}));
assert.ok(results().includes('mediana 2.50%'));
`,context);
console.log('OK · cinco plantillas, cinco vistas, cortes, escenas sin voz, aprobación y métricas');
