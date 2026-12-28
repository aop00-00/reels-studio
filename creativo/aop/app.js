'use strict';
const $ = id => document.getElementById(id);
const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels = {tecnologia:'Tecnología e IA',fitness:'Fitness',habitos:'Hábitos',vida:'Vida y proyectos',wellness:'Bienestar',mejora_personal:'Mejora personal',vertical:'Talking Head · vertical',horizontal:'Cinemático · horizontal'};
const tabs=['Idea','Guion visual','Rodaje','Montaje','Resultados'];
const windows=['24 h','72 h','7 días'];
const metrics=['Alcance','Vistas','Promedio visto (s)','Guardados','Compartidos','Comentarios','Visitas','Seguidores nuevos'];
let data,p,snapshot,tab=0,dirty=false,busy=false;
const options=(values,current)=>values.map(v=>'<option value="'+esc(v)+'" '+(v===current?'selected':'')+'>'+esc(labels[v]||v||'Elegir…')+'</option>').join('');
const button=(action,title,idx='',cls='')=>'<button class="'+cls+'" data-action="'+action+'" data-i="'+idx+'">'+esc(title)+'</button>';
function field(key,name,type='text',obj=p) {
  const value=obj[key]??'', attrs=' data-key="'+esc(key)+'"';
  let html;
  if(Array.isArray(type)) html='<select'+attrs+'>'+options(type,value)+'</select>';
  else if(type==='area') html='<textarea'+attrs+'>'+esc(value)+'</textarea>';
  else html='<input'+attrs+' type="'+type+'" value="'+esc(value)+'" '+(type==='number'?'min="0" step="any"':'')+'>';
  return '<label>'+esc(name)+html+'</label>';
}
const template=()=>data.templates.find(t=>t.id===p.template);
const scene=(text='',shot='',reason='',sound='voz')=>({text,shot,reason,sound,ready:false,clip:'',start:'',end:''});
function create(id,example=-1){
  const t=data.templates.find(x=>x.id===id),e=data.examples[example];
  p={id:crypto.randomUUID(),rev:0,version:1,title:e?.title||'Nuevo reel',template:id,
     format:example===2?'horizontal':t.formatos[0],pillar:example===2?'fitness':example>=0?'tecnologia':t.pilares[0],
     duration:e?[43,38,46][example]:t.duracion_s[1],hypothesis:e?.hypothesis||'',cover:e?.cover||'',
     shoot:e?.shots||'',distribution:example===2?'Normal':'Trial',source:'',approved:false,results:[{},{},{}],
     scenes:e?e.rows.map((r,i)=>scene(e.script[i],r[2].replace(', FALTA',''),r[3],r[4])):t.beats.map((b,i)=>scene('',i?'':'Gancho a cámara'))};
  data.items.unshift(p); tab=0;changed();render();
}
function changed(content=true){
  if(content)p.approved=false;
  dirty=true;$('status').textContent='Sin guardar';
}
function menu(){
  $('projects').innerHTML='<option value="">Elegir proyecto</option>'+data.items.map(x=>'<option value="'+x.id+'" '+(p===x?'selected':'')+'>'+esc(x.title)+'</option>').join('');
}
function home(){
  $('intro').innerHTML='<h1>¿Qué vas a contar?</h1>';
  $('tabs').innerHTML='';
  $('page').innerHTML='<h2>Guiones de lanzamiento</h2><div class="cards">'+data.examples.map((e,i)=>'<article><small>'+esc(i===2?'Cinemático':'Talking Head')+'</small><h3>'+esc(e.title)+'</h3><p>'+esc(e.hypothesis)+'</p>'+button('example','Usar borrador',i,'primary')+'</article>').join('')+'</div><h2>Crear desde una plantilla</h2><div class="cards">'+data.templates.map((t,i)=>'<article><small>'+t.duracion_s.join('–')+' s</small><h3>'+esc(t.nombre)+'</h3><p>'+esc(t.promesa)+'</p>'+button('template','Elegir plantilla',i)+'</article>').join('')+'</div>';
}
function brief(){
  const t=template();
  return '<article class="grid">'+field('title','Título del proyecto')+field('pillar','Pilar principal',data.pillars)+field('format','Formato',t.formatos)+field('duration','Duración objetivo (s)','number')+field('distribution','Audiencia',['Trial','Normal'])+field('date','Fecha prevista','date')+field('idea','Idea central','area')+field('hypothesis','Qué quiero comprobar','area')+field('tension','Tensión o pregunta','area')+field('proof','Evidencia y permisos','area')+field('turn','Giro o aprendizaje','area')+field('close','Cierre','area')+'</article><h2>Variantes del gancho</h2><p>'+esc(t.gancho)+'</p><div class="cards">'+[0,1,2].map(i=>'<article>'+field('hook'+i,'Versión '+(i+1),'area')+button('hook','Usar como apertura',i)+'</article>').join('')+'</div><p>'+esc(t.requiere.join(' · '))+'</p><p>'+esc(t.evitar)+'</p>';
}
function script(){
  const t=template();
  return '<p>'+esc(t.promesa)+' '+esc(t.cta)+'</p>'+p.scenes.map((s,i)=>{
    const b=t.beats[i],time=b&&p.scenes.length===t.beats.length?Math.round(b.desde_pct*p.duration/100)+'–'+Math.round(b.hasta_pct*p.duration/100)+' s estimados':'';
    return '<article data-scene="'+i+'"><h3>'+(i+1)+' · '+esc(time?b.intencion:i?'Escena':'Gancho a cámara')+'</h3><small>'+time+'</small><div class="grid">'+field('text','Lo que diré','area',s)+field('shot','Lo que veremos','area',s)+field('reason','Motivo y razón del plano','area',s)+field('sound','Sonido','area',s)+'</div><div class="row">'+(i>1?button('up','Subir',i):'')+(i?button('remove','Quitar escena',i):'')+'</div></article>';
  }).join('')+button('add','Agregar escena')+button('doc','Descargar guion visual');
}
function shoot(){
  return '<h2>Lista de tomas</h2><p>'+p.scenes.filter(s=>s.ready).length+' de '+p.scenes.length+' listas · '+(p.format==='horizontal'?'Graba acostado, con espacio para el entorno.':'Graba vertical, cerca del rostro.')+'</p>'+p.scenes.map((s,i)=>'<article><label><span><input type="checkbox" data-ready="'+i+'" '+(s.ready?'checked':'')+'> '+(i+1)+' · '+esc(s.shot||'Definir plano')+'</span></label><p>'+esc(s.text)+'</p><small>'+esc(s.sound)+'</small></article>').join('')+'<article class="grid">'+field('shoot','Encargos, locación y equipo','area')+field('permissions','Permisos y créditos','area')+field('cover','Título de portada')+field('coverShot','Foto o cuadro a buscar')+'</article><p>Prueba el título a tamaño pequeño y reserva el centro para el recorte. '+(data.cover?'El editor local admite portada desde un cuadro del montaje.':'Conserva esta ficha para la portada separada.')+'</p>'+button('doc','Descargar lista y guion')+button('print','Imprimir');
}
function words(s){return data.sources[p.source]?.[s.clip]||[]}
function range(s){
  const w=words(s),a=Number(s.start),b=Number(s.end);
  if(s.start===''||s.end===''||!w[a]||!w[b]||b<a||w[b].f<=w[a].i)return null;
  return {clip:s.clip,inicio:w[a].i,fin:w[b].f};
}
function heard(s){return range(s)?words(s).slice(+s.start,+s.end+1).map(w=>w.t).join(' '):''}
function signature(){
  return JSON.stringify(p.scenes.map(s=>[range(s),heard(s)]));
}
function issues(){
  const errors=[];
  if(!p.title.trim()||!(p.duration>0))errors.push('Revisar título y duración');
  p.scenes.forEach((s,i)=>{
    const missing=[];
    if(!s.text.trim()||!s.shot.trim()||!s.reason.trim()||!s.sound.trim())missing.push('completar guion visual');
    if(!s.ready)missing.push('confirmar toma');
    if(!range(s))missing.push('elegir tramo de voz');
    if(missing.length)errors.push('Escena '+(i+1)+' · '+missing.join(', '));
  });
  return errors;
}
function montage(){
  if(p.approved&&p.signature!==signature())changed();
  const projects=Object.keys(data.sources),errors=issues();
  return '<h2>Vincular tomas reales</h2><p>Guarda y recarga tras ejecutar ./reel transcribir. Selecciona las palabras inicial y final de cada toma. Contrasta el texto grabado con el guion.</p>'+field('source','Proyecto transcrito',['',...projects])+(projects.length?'':'<p class="notice">Aún no hay transcripciones locales con originales.</p>')+p.scenes.map((s,i)=>{
    const w=words(s);
    const pick=(key,label)=>'<label>'+label+'<select data-key="'+key+'"><option value="">Elegir…</option>'+w.map((v,k)=>'<option value="'+k+'" '+(String(k)===s[key]?'selected':'')+'>'+v.i.toFixed(2)+' s · '+esc(v.t)+'</option>').join('')+'</select></label>';
    return '<article data-scene="'+i+'"><h3>Escena '+(i+1)+'</h3><p>'+esc(s.text)+'</p><small>'+esc(s.shot)+' · '+esc(s.reason)+' · '+esc(s.sound)+'</small>'+field('clip','Toma',['',...Object.keys(data.sources[p.source]||{})],s)+(w.length?'<div class="grid">'+pick('start','Desde')+pick('end','Hasta')+'</div><p>Grabado · '+esc(heard(s)||'Tramo pendiente')+'</p>':'')+'</article>';
  }).join('')+'<p class="notice">'+esc(errors.join('\n')||'Tramos completos. Verifica el gancho a cámara, el texto grabado, los permisos y la imagen de cada escena.')+'</p>'+button('doc','Descargar ficha')+(errors.length?'':p.approved?button('plan','Descargar cortes aprobados','','primary')+button('revoke','Retirar aprobación'):button('approve','Aprobar guion y tramos','','primary'));
}
function ratios(m){
  return ['Guardados','Compartidos'].map(k=>m.Alcance>0&&m[k]!=null&&m[k]!==''?100*m[k]/m.Alcance:null);
}
function results(){
  return field('real','Duración publicada (s)','number')+windows.map((name,i)=>{
    const m=p.results[i],similar=data.items.filter(x=>x!==p&&x.format===p.format&&x.distribution===p.distribution&&x.pillar===p.pillar);
    const stats=ratios(m).map((val,k)=>{
      const a=similar.map(x=>ratios(x.results[i])[k]).filter(v=>v!==null).sort((a,b)=>a-b);
      const n=a.length;
      return ['Guardados','Compartidos'][k]+' / alcance · '+(val===null?'—':val.toFixed(2)+'%')+' · '+(n>=6?'mediana '+((a[Math.floor((n-1)/2)]+a[Math.floor(n/2)])/2).toFixed(2)+'%':n+'/6 comparables');
    });
    return '<article data-window="'+i+'"><h3>'+name+'</h3><div class="grid">'+metrics.map(k=>field(k,k,'number',m)).join('')+'</div><p>'+stats.join('\n')+'</p></article>';
  }).join('')+'<p>Comparación por pilar, formato, audiencia y ventana.</p>'+field('lesson','Aprendizaje y correcciones de estilo','area')+field('next','Qué probar la próxima vez','area')+button('refresh','Actualizar métricas')+button('backup','Descargar ficha JSON');
}
function render(){
  menu();if(!p)return home();
  $('intro').innerHTML='<small>'+esc(template().nombre)+' / '+esc(labels[p.format])+'</small><h1>'+esc(p.title)+'</h1>';
  $('tabs').innerHTML=tabs.map((t,i)=>button('tab',t,i,i===tab?'active':'')).join('');
  $('page').innerHTML=[brief,script,shoot,montage,results][tab]();
}
function download(name,text,type='application/json'){
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));
  a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}
function documentText(){
  return [p.title,template().nombre,labels[p.format],labels[p.pillar],p.duration+' s objetivo',p.approved?'Aprobado':'Borrador',
    p.idea,p.tension,p.proof,p.turn,p.close,p.hypothesis,'Portada · '+p.cover,p.coverShot,p.shoot,p.permissions,
    ...p.scenes.map((s,i)=>['Escena '+(i+1)+(s.ready?' · Lista':' · FALTA'),s.text,s.shot,s.reason,s.sound,
      range(s)?p.source+' / '+s.clip+' · '+range(s).inicio+'–'+range(s).fin+' s · '+heard(s):'Sin tramo de voz'].join('\n'))].filter(Boolean).join('\n\n');
}
async function save(){
  if(!p||busy)return;
  busy=true;document.body.inert=true;
  try{
    const res=await fetch('save',{method:'POST',body:JSON.stringify(p)});
    if(!res.ok)throw Error(res.status===409?'Otra sesión guardó cambios. Descarga tu ficha y recarga.':'No se pudo guardar');
    p.rev=await res.json();snapshot=JSON.stringify(p);dirty=false;$('status').textContent='Guardado';render();
  }catch(e){$('status').textContent=e.message}
  finally{busy=false;document.body.inert=false}
}
function switchTo(next){
  if(dirty&&!confirm('¿Descartar los cambios sin guardar?'))return menu();
  if(dirty){
    if(p.rev){const old=JSON.parse(snapshot);data.items[data.items.indexOf(p)]=old;if(next===p)next=old;}
    else data.items=data.items.filter(x=>x!==p);
    if(next===p&&!p.rev)next=null;
  }
  snapshot=JSON.stringify(next);
  p=next;dirty=false;tab=0;$('status').textContent='';if(p?.approved&&p.signature!==signature())changed();render();
}
$('projects').onchange=e=>switchTo(data.items.find(x=>x.id===e.target.value));
$('new').onclick=()=>switchTo(null);
$('save').onclick=save;
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=''}};
$('page').oninput=e=>{
  const input=e.target,k=input.dataset.key;
  if(!k)return;
  const s=input.closest('[data-scene]'),w=input.closest('[data-window]');
  const target=s?p.scenes[s.dataset.scene]:w?p.results[w.dataset.window]:p;
  target[k]=input.type==='number'&&input.value!==''?Math.max(0,+input.value):input.value;
  if(k==='format')p.scenes.forEach(x=>x.ready=false);
  if(k==='source')p.scenes.forEach(x=>{x.clip=x.start=x.end=''});
  if(k==='clip')target.start=target.end='';
  if(k==='shot')target.ready=false;
  changed(tab!==4);
  if(input.tagName==='SELECT')render();
};
$('page').onchange=e=>{
  if(e.target.dataset.ready!==undefined){p.scenes[e.target.dataset.ready].ready=e.target.checked;changed();render()}
};
document.addEventListener('click',e=>{
  const {action,i}=e.target.dataset,n=Number(i);
  if(!action)return;
  switch(action){
    case 'example':return create(['reflection','discovery','journey'][n],n);
    case 'template':return create(data.templates[n].id);
    case 'tab':tab=n;break;
    case 'hook':if(!p['hook'+n]?.trim())return;p.scenes[0].text=p['hook'+n];tab=1;changed();break;
    case 'remove':if(!confirm('¿Quitar esta escena?'))return;p.scenes.splice(n,1);changed();break;
    case 'add':p.scenes.push(scene());changed();break;
    case 'up':[p.scenes[n-1],p.scenes[n]]=[p.scenes[n],p.scenes[n-1]];changed();break;
    case 'print':return window.print();
    case 'doc':return download('guion-visual.txt',documentText(),'text/plain');
    case 'backup':return download('ficha-aop.json',JSON.stringify(p,null,2));
    case 'approve':if(issues().length||!confirm('¿Confirmas las frases grabadas, tomas, motivos y permisos?'))return;p.signature=signature();p.approved=true;changed(false);return save();
    case 'revoke':changed();break;
    case 'plan':if(!p.approved||p.signature!==signature()||issues().length||dirty)return alert('Guarda la ficha aprobada antes de exportar.');
      return download('cortes-propuestos.json',JSON.stringify({formato:p.format,cortes:p.scenes.map(range)},null,2));
  }
  render();
});
fetch('data').then(r=>r.json()).then(d=>{data=d;render()}).catch(()=>$('page').textContent='No se pudo abrir el catálogo local.');
