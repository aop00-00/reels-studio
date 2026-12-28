'use strict';
const $ = id => document.getElementById(id);
const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels = {tecnologia:'Tecnología e IA',fitness:'Fitness',habitos:'Hábitos',vida:'Vida y proyectos',wellness:'Bienestar',mejora_personal:'Mejora personal',vertical:'Talking Head · vertical',horizontal:'Cinemático · horizontal',voz:'Con voz',ambiente:'Sin voz · silencio o ambiente'};
const tabs=['Idea','Guion visual','Rodaje','Montaje','Resultados'];
const WPM=135; // palabras por minuto, para estimar lo hablado
let data,p,snapshot,tab=0,dirty=false,edited=false,busy=false;
let checked=null,turn=0,timer;          // última revisión de Montaje
let note='',clash=null,past=null,incoming=null,shelf=null; // lo que muestra la franja de avisos; shelf: copias que pidió ver
const options=(values,current,names=labels)=>[...new Set([...values,current||''])].filter(v=>v||values.includes('')).map(v=>'<option value="'+esc(v)+'" '+(v===current?'selected':'')+'>'+esc(Object.hasOwn(names,v)?names[v]:v||'Elegir…')+'</option>').join('');
const button=(action,title,idx='',cls='')=>'<button class="'+cls+'" data-action="'+action+'" data-i="'+idx+'">'+esc(title)+'</button>';
function field(key,name,type='text',obj=p,names=labels) {
  const value=obj[key]??'', attrs=' data-key="'+esc(key)+'"';
  let html;
  if(Array.isArray(type)) html='<select'+attrs+'>'+options(type,value,names)+'</select>';
  else if(type==='area') html='<textarea'+attrs+'>'+esc(value)+'</textarea>';
  else if(type==='number'||type==='count'){
    const bad=wrong(value,type==='count');
    html='<input'+attrs+' data-number="'+type+'" inputmode="decimal" autocomplete="off" aria-invalid="'+!!bad+'" value="'+esc(value)+'"><em>'+bad+'</em>';
  }
  else html='<input'+attrs+' type="'+type+'" value="'+esc(value)+'">';
  return '<label>'+esc(name)+html+'</label>';
}
// Un número mal escrito se queda tal cual en el campo, con su motivo. El servidor lo vuelve a comprobar al guardar.
function parse(text,whole){
  const v=text.trim();
  if(whole&&v.includes('.'))return v; // 2.000 puede ser dos mil o dos: que lo diga el usuario
  return /^\d+([.]\d+)?$/.test(v)?+v:/^[1-9]\d{0,2}(,\d{3})+([.]\d+)?$/.test(v)?+v.replaceAll(',',''):v;
}
function wrong(v,whole){
  if(v===''||v==null)return '';
  if(typeof v==='string')return whole&&v.includes('.')?'Es un conteo: va sin puntos ni decimales':v.startsWith('-')?'No puede ser negativo':'Escribe solo el número, por ejemplo '+(whole?'1250':'12.5');
  return v>1e9?'Es demasiado grande':whole&&v%1?'Es un conteo: va sin puntos ni decimales':'';
}
const known=v=>typeof v==='number'?v:null;
const template=(item=p)=>data.templates.find(t=>t.id===item.template)||{nombre:item.template||'Sin plantilla',missing:true,formatos:['vertical','horizontal'],requiere:[],beats:[],gancho:'',promesa:'',cta:'',evitar:''};
const scene=(s={})=>({id:crypto.randomUUID().slice(0,8),kind:'voz',text:s.text||'',shot:s.shot||'',reason:s.reason||'',sound:s.sound||'voz',ready:false,clip:'',start:'',end:'',from:'',to:'',said:''});
const approved=()=>!edited&&data.approvals[p.id];
const when=v=>v?new Date(v).toLocaleString('es-MX',{dateStyle:'medium',timeStyle:'short'}):'sin fecha';
const tell=text=>$('status').textContent=text;
const idle=text=>tell(dirty?'Sin guardar':text); // no tapa que hay algo sin guardar
function create(id,e={}){
  const t=data.templates.find(x=>x.id===id);
  open({title:'Nuevo reel',template:id,format:t.formatos[0],pillar:t.pilares[0],duration:t.duracion_s[1],distribution:'Trial',hypothesis:'',cover:'',coverShot:'',shoot:'',...e,
     example:e.id||'',id:crypto.randomUUID(),rev:0,version:2,source:'',results:[{},{},{}],scenes:(e.scenes||t.beats.map((b,i)=>i?{}:{shot:'Gancho a cámara'})).map(scene)});
}
function open(item,old){ // old: la guardada a la que reemplaza, por si se descarta
  snapshot=old&&JSON.stringify(old);
  data.items=old?data.items.map(x=>x===old?item:x):[item,...data.items];
  p=item;tab=0;past=incoming=shelf=null;changed();render();
}
function changed(content=true){
  if(content)edited=true;
  dirty=true;tell('Sin guardar');
}
function menu(){
  $('projects').innerHTML='<option value="">Elegir proyecto</option>'+data.items.map(x=>'<option value="'+esc(x.id)+'" '+(p===x?'selected':'')+'>'+esc(x.title||'Sin título')+'</option>').join('');
  $('projects').disabled=$('new').disabled=busy;
  $('save').disabled=busy||!p;
}
function home(){
  $('intro').innerHTML='<h1>¿Qué vas a contar?</h1>';
  $('tabs').innerHTML='';
  $('page').innerHTML=(data.damaged.length?'<h2>Fichas que no se pueden abrir</h2><p>Las demás están bien. No borré nada.</p>'+data.damaged.map((d,i)=>'<article><p>'+esc(d.id+' · '+d.why)+'</p>'+button('rescue','Versiones anteriores',i)+button('raw','Descargar como está',i)+'</article>').join(''):'')
    +(data.problems.length?'<p class="notice">'+esc(data.problems.join('\n'))+'</p>':'')
    +'<h2>Guiones de lanzamiento</h2><div class="cards">'+data.examples.map((e,i)=>'<article><small>'+esc(labels[e.format])+'</small><h3>'+esc(e.title)+'</h3><p>'+esc(e.hypothesis)+'</p>'+button('example','Usar borrador',i,'primary')+'</article>').join('')+'</div><h2>Crear desde una plantilla</h2><div class="cards">'+data.templates.map((t,i)=>'<article><small>'+t.duracion_s.join('–')+' s</small><h3>'+esc(t.nombre)+'</h3><p>'+esc(t.promesa)+'</p>'+button('template','Elegir plantilla',i)+'</article>').join('')+'</div><h2>Abrir una ficha descargada</h2><label>Archivo ficha-aop.json<input type="file" id="file" accept=".json,application/json"></label><h2>Copias de seguridad</h2><p>Si te falta una ficha o recuperaste la copia equivocada, aquí están las copias de los últimos días.</p>'+button('shelf','Ver las copias');
}
function brief(){
  const t=template();
  return (t.missing?'<p class="notice">La plantilla «'+esc(p.template)+'» ya no está. Tu ficha se conserva completa.</p>':'')+'<article class="grid">'+field('title','Título del proyecto')+field('pillar','Pilar principal',data.pillars)+field('format','Formato',t.formatos)+field('duration','Duración objetivo (s)','number')+field('distribution','Audiencia',['Trial','Normal'])+field('date','Fecha prevista','date')+field('idea','Idea central','area')+field('hypothesis','Qué quiero comprobar','area')+field('tension','Tensión o pregunta','area')+field('proof','Evidencia y permisos','area')+field('turn','Giro o aprendizaje','area')+field('close','Cierre','area')+'</article><h2>Variantes del gancho</h2><p>'+esc(t.gancho)+'</p><div class="cards">'+[0,1,2].map(i=>'<article>'+field('hook'+i,'Versión '+(i+1),'area')+button('hook','Usar como apertura',i)+'</article>').join('')+'</div><p>'+esc(t.requiere.join(' · '))+'</p><p>'+esc(t.evitar)+'</p>'+(p.rev?button('history','Versiones anteriores'):'')+button('backup','Descargar ficha JSON');
}
function script(){
  const t=template(),goal=known(p.duration);
  return '<p>'+esc(t.promesa)+' '+esc(t.cta)+'</p><p class="notice" id="times">'+esc(times())+'</p>'+p.scenes.map((s,i)=>{
    const b=t.beats[i],fits=b&&p.scenes.length===t.beats.length,time=fits&&goal?Math.round(b.desde_pct*goal/100)+'–'+Math.round(b.hasta_pct*goal/100)+' s estimados':'';
    return '<article data-scene="'+i+'"><h3>'+(i+1)+' · '+esc(fits?b.intencion:i?'Escena':'Gancho a cámara')+'</h3><small>'+time+'</small><div class="grid">'+field('kind','Voz',['voz','ambiente'],s)+field('text',s.kind==='voz'?'Lo que diré':'Lo que diré (no se oirá: es sin voz)','area',s)+field('shot','Lo que veremos','area',s)+field('reason','Motivo y razón del plano','area',s)+field('sound','Sonido','area',s)+'</div><div class="row">'+(i>1?button('up','Subir',i):'')+(i?button('remove','Quitar escena',i):'')+'</div></article>';
  }).join('')+button('add','Agregar escena')+button('doc','Descargar guion visual');
}
function shoot(){
  return '<h2>Lista de tomas</h2><p>'+p.scenes.filter(s=>s.ready).length+' de '+p.scenes.length+' listas · '+(p.format==='horizontal'?'Graba acostado, con espacio para el entorno.':'Graba vertical, cerca del rostro.')+'</p>'+p.scenes.map((s,i)=>'<article><label><span><input type="checkbox" data-ready="'+i+'" '+(s.ready?'checked':'')+'> '+(i+1)+' · '+esc(s.shot||'Definir plano')+'</span></label><p>'+esc(s.text)+'</p><small>'+esc(s.sound)+'</small></article>').join('')+'<article class="grid">'+field('shoot','Encargos, locación y equipo','area')+field('permissions','Permisos y créditos','area')+field('cover','Título de portada')+field('coverShot','Foto o cuadro a buscar')+'</article><p>Prueba el título a tamaño pequeño y reserva el centro para el recorte. '+(data.cover?'El editor local admite portada desde un cuadro del montaje.':'Conserva esta ficha para la portada separada.')+'</p>'+button('doc','Descargar lista y guion')+button('print','Imprimir');
}
const words=(s,item=p)=>data.sources[item.source]?.[s.clip]?.words||[];
function range(s,item=p){
  if(s.kind!=='voz')return known(s.from)!==null&&known(s.to)!==null&&s.to>s.from?{clip:s.clip,inicio:s.from,fin:s.to}:null;
  const w=words(s,item),a=Number(s.start),b=Number(s.end);
  return s.start===''||s.end===''||!w[a]||!w[b]||b<a||w[b].f<=w[a].i?null:{clip:s.clip,inicio:w[a].i,fin:w[b].f};
}
const heard=(s,item=p)=>s.kind==='voz'&&range(s,item)?words(s,item).slice(+s.start,+s.end+1).map(w=>w.t.trim()).join(' '):'';
function recorded(s,i){
  const said=heard(s);
  return (words(s).length?'<p>Grabado · '+esc(said||'Tramo pendiente')+'</p>':'')
    +(s.said&&s.said!==said?'<p class="notice">Antes decía · '+esc(s.said)+'</p>'+(said?button('accept','La frase de ahora es correcta',i):''):'');
}
function times(item=p){
  const spoken=item.scenes.reduce((n,s)=>n+(s.kind==='voz'?s.text.split(/\s+/).filter(Boolean).length:0),0)*60/WPM;
  const cuts=item.scenes.map(s=>range(s,item)),sum=cuts.reduce((n,r)=>n+(r?r.fin-r.inicio:0),0),left=cuts.filter(r=>!r).length,goal=known(item.duration),gap=sum-goal;
  return 'Objetivo: '+(goal?goal+' s':'sin definir')+'\nLo escrito, hablado: unos '+Math.round(spoken)+' s\nElegido en Montaje: '+sum.toFixed(1)+' s'+(left?' · falta elegir '+left+' de '+cuts.length+' escenas':goal?' · '+Math.abs(gap).toFixed(1)+' s '+(gap<0?'menos':'más')+' que el objetivo':'');
}
function montage(){
  const names=Object.keys(data.sources),takes=data.sources[p.source]||{};
  return '<h2>Vincular tomas reales</h2><p>Elige las palabras inicial y final de cada toma y compara lo grabado con el guion. En una escena sin voz escribe los segundos.</p>'+field('source','Proyecto con tus tomas',['',...names],p,{})+button('sources','Buscar tomas nuevas')+(names.length?'':'<p class="notice">Aún no hay proyectos con videos.</p>')+p.scenes.map((s,i)=>{
    const w=words(s),c=takes[s.clip];
    const pick=(key,label)=>'<label>'+label+'<select data-key="'+key+'"><option value="">Elegir…</option>'+w.map((v,k)=>'<option value="'+k+'" '+(String(k)===s[key]?'selected':'')+'>'+v.i.toFixed(2)+' s · '+esc(v.t)+'</option>').join('')+'</select></label>';
    const take='<label>Toma<select data-key="clip"><option value="">Elegir…</option>'+[...new Set([...Object.keys(takes),s.clip])].filter(Boolean).map(n=>'<option value="'+esc(n)+'" '+(n===s.clip?'selected':'')+(takes[n]&&!takes[n].stop?'':' disabled')+'>'+esc(n+(takes[n]?takes[n].stop&&' · '+takes[n].stop:' · ya no está'))+'</option>').join('')+'</select></label>';
    const part=s.kind!=='voz'?'<div class="grid">'+field('from','Desde (s)','number',s)+field('to','Hasta (s)','number',s)+'</div><small data-length="'+esc(s.clip)+'"></small>':
      (w.length?'<div class="grid">'+pick('start','Desde')+pick('end','Hasta')+'</div>':c?.note?'<p class="notice">'+esc(c.note)+'</p>':'')+'<div data-heard>'+recorded(s,i)+'</div>';
    return '<article data-scene="'+i+'"><h3>Escena '+(i+1)+'</h3><p>'+esc(s.text)+'</p><small>'+esc([s.shot,s.reason,s.sound].join(' · '))+'</small>'+field('kind','Voz',['voz','ambiente'],s)+take+part+'</article>';
  }).join('')+'<div id="checks"></div>'+button('doc','Descargar guion visual');
}
const box=lines=>lines.length?'<p class="notice">'+esc(lines.join('\n'))+'</p>':'';
function verdict(){
  if(!checked)return box(['Revisando las tomas…']);
  const {errors,notes,late}=checked,done=approved(),undo=button('revoke','Retirar aprobación');
  const advice=notes.map(n=>'Aviso · '+n),sum=box([times(),'El editor ajusta pausas y márgenes: la duración final puede variar un poco.']);
  if(done&&!late.length)return sum+box(advice)+'<p>Aprobada el '+esc(when(done.when))+' · Al descargar se comprueba otra vez.</p>'+'<p>Abre el editor de este proyecto: ahí puedes empezar con estos cortes o compararlos con el plan que ya tengas.</p>'+button('plan','Descargar cortes aprobados')+undo;
  return (data.renew.includes(p.id)&&!done?box(['Estaba aprobada con la versión anterior del taller. Comprueba las tomas y apruébala de nuevo.']):'')
    +(done?box(['La aprobación está en pausa. Cambió desde que aprobaste:',...late]):'')+sum
    +(errors.length?box(errors)+(done?undo:''):box([...advice,'Tramos completos. Confirma el gancho a cámara, el texto grabado, los permisos y la imagen de cada escena.'])+button('approve',done?'Aprobar otra vez':'Aprobar guion y tramos','','primary'));
}
// Pregunta al servidor qué falta. Si las tomas cambiaron en el disco, actualiza lo que se ve antes de opinar.
function check(){
  clearTimeout(timer);checked=null;$('checks').innerHTML=verdict();
  const mine=++turn,old=()=>mine!==turn||tab!==3||!p;
  timer=setTimeout(async()=>{
    try{
      const r=await ask('review',p);
      if(old())return;
      const here=Object.entries(data.sources[p.source]||{}).map(([n,c])=>[n,[c.voz,c.note,c.stop]]);
      if(JSON.stringify(here)!==JSON.stringify(Object.entries(r.clips))){
        const fresh=await ask('sources');
        if(old())return;
        data.sources=fresh;return redraw();
      }
      if(r.rev!==undefined&&!edited){ // otra ventana pudo guardar, aprobar o retirar
        if(r.rev!==p.rev){if(approved())r.late=['En otra ventana se guardó otra versión de esta ficha.']}
        else if(r.approval)data.approvals[p.id]=r.approval;
        else delete data.approvals[p.id];
      }
      checked=r;$('checks').innerHTML=verdict();
      document.querySelectorAll('[data-length]').forEach(e=>{const d=r.lengths[e.dataset.length];e.textContent=d?'La toma dura '+d.toFixed(2)+' s':''});
    }catch(e){if(!old())$('checks').innerHTML=box([e.message])+button('backup','Descargar ficha JSON')}
  },250);
}
function ratios(m){
  return ['Guardados','Compartidos'].map(k=>known(m.Alcance)>0&&known(m[k])!==null?100*m[k]/m.Alcance:null);
}
function results(){
  return field('real','Duración publicada (s)','number')+data.windows.map((name,i)=>{
    const m=p.results[i],similar=data.items.filter(x=>x!==p&&x.format===p.format&&x.distribution===p.distribution&&x.pillar===p.pillar);
    const stats=ratios(m).map((val,k)=>{
      const a=similar.map(x=>ratios(x.results[i])[k]).filter(v=>v!==null).sort((a,b)=>a-b);
      const n=a.length;
      return ['Guardados','Compartidos'][k]+' / alcance · '+(val===null?'—':val.toFixed(2)+'%')+(val>100?' (más que el alcance: revisa los números)':'')+' · '+(n>=6?'mediana '+((a[Math.floor((n-1)/2)]+a[Math.floor(n/2)])/2).toFixed(2)+'%':n+'/6 comparables');
    });
    return '<article data-window="'+i+'"><h3>'+esc(name)+'</h3><div class="grid">'+Object.entries(data.metrics).map(([k,whole])=>field(k,k,whole?'count':'number',m)).join('')+'</div><p>'+stats.join('\n')+'</p></article>';
  }).join('')+'<p>Comparación por pilar, formato, audiencia y ventana.</p>'+field('lesson','Aprendizaje y correcciones de estilo','area')+field('next','Qué probar la próxima vez','area')+button('refresh','Actualizar métricas')+button('backup','Descargar ficha JSON');
}
function render(){
  menu();notice();if(!p)return home();
  $('intro').innerHTML='<small>'+esc(template().nombre)+' / '+esc(labels[p.format])+'</small><h1>'+esc(p.title)+'</h1>';
  $('tabs').innerHTML=tabs.map((t,i)=>button('tab',t,i,i===tab?'active':'')).join('');
  $('page').innerHTML=[brief,script,shoot,montage,results][tab]();
  if(tab===3)check();
}
// Vuelve a dibujar sin quitarle el cursor a quien escribe o usa solo el teclado.
function redraw(i){
  const el=document.activeElement,d=el.dataset,at=el.selectionStart,box=el.closest('[data-scene],[data-window]');
  const pick=x=>['scene','window','key','action','i','ready'].filter(k=>x[k]!==undefined).map(k=>'[data-'+k+'="'+CSS.escape(x[k])+'"]').join('');
  render();
  const what=pick({...d,...(i===undefined?{}:{i})});
  if(!what)return;
  const same=document.querySelector((box&&box!==el&&!d.action?pick(box.dataset)+' ':'')+what) // un botón ya lleva su número
    ||(d.action==='up'?document.querySelector('[data-action=remove][data-i="'+i+'"]'):null); // llegó arriba: ya no hay «Subir»
  if(same&&d.number)same.value=el.value; // lo tecleado, no lo entendido: «1.0» todavía puede ser 1.05
  same?.focus({preventScroll:true});
  if(at!=null)same?.setSelectionRange?.(at,at);
}
function download(name,text,type='application/json'){
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));
  a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}
const backup=()=>download('ficha-aop.json',JSON.stringify(p,null,2));
function documentText(item=p){
  return [item.title,template(item).nombre,labels[item.format],labels[item.pillar],times(item),
    item.idea,item.tension,item.proof,item.turn,item.close,item.hypothesis,'Portada · '+item.cover,item.coverShot,item.shoot,item.permissions,
    ...item.scenes.map((s,i)=>{const r=range(s,item);return ['Escena '+(i+1)+(s.ready?' · Lista':' · FALTA'),s.text,s.shot,s.reason,s.sound,
      r?item.source+' / '+s.clip+' · '+r.inicio+'–'+r.fin+' s · '+(s.kind==='voz'?heard(s,item):'sin voz'):'Sin tramo elegido'].join('\n')})].filter(Boolean).join('\n\n');
}
async function ask(route,value){
  const fail=(text,body={})=>Object.assign(Error(text),{body});
  const body=value===undefined||typeof value==='string'?value:JSON.stringify(value);
  if(body!==undefined&&new Blob([body]).size>2e6)throw fail('La ficha es demasiado grande para guardarse. Descárgala y quita texto.');
  let res;
  try{res=await fetch(route,body===undefined?{}:{method:'POST',body})}
  catch{throw fail('El taller no responde. Lo que escribiste sigue aquí. Si cerraste el taller, descarga tu ficha con el botón de abajo antes de cerrar esta página, ábrelo otra vez y usa «Abrir una ficha descargada».')}
  const answer=await res.json();
  if(!res.ok)throw fail(answer.error,answer);
  return answer;
}
// Una operación a la vez. Si falla, lo escrito se queda en pantalla y la franja explica qué pasó.
async function work(text,job,long){
  if(busy)return;
  busy=true;
  try{$('main').inert=true;note=long?text:'';tell(text);menu();notice();const r=await job();note='';return r}
  catch(e){
    note=e.message;idle('');
    if(e.body?.store){data.store=e.body.store;note=''} // la base se dañó con la página abierta: ofrece las copias
    if('current' in (e.body||{}))clash=e.body;
    else if(tab===3&&p)check();
  }finally{busy=false;$('main').inert=false;menu();notice()}
}
function adopt(item,approval){
  const at=data.items.findIndex(x=>x===p||x.id===item.id);
  if(at<0)data.items.unshift(item);else data.items[at]=item;
  p=item;snapshot=JSON.stringify(p);dirty=edited=false;clash=past=shelf=null;
  data.damaged=data.damaged.filter(d=>d.id!==p.id);
  if(approval)data.approvals[p.id]=approval;else delete data.approvals[p.id];
}
const save=()=>p&&work('Guardando…',async()=>{const r=await ask('save',p);adopt(r.item,r.approval);data.store=r.store;tell('Guardado');render();return true});
async function approve(){
  const notes=checked?.notes||[];
  p.scenes.forEach(s=>{if(s.kind==='voz'&&!s.said&&heard(s)){s.said=heard(s);changed()}});
  if(dirty&&!await save())return;
  if(!confirm([times(),...notes,'¿Confirmas las frases grabadas, las tomas, los motivos y los permisos?'].join('\n\n')))return;
  await work('Comprobando los videos completos. Con tomas pesadas puede tardar…',async()=>{data.approvals[p.id]=await ask('approve',{id:p.id,rev:p.rev,notes});tell('Aprobada');render()},true);
}
const plan=()=>work('Comprobando que nada haya cambiado…',async()=>{
  const r=await ask('export',{id:p.id,huella:approved().huella});
  download('cortes-propuestos.json',JSON.stringify(r,null,2));idle('Cortes descargados');
},true);
function notice(){
  const s=data.store,part=(title,text,buttons)=>'<section><strong>'+esc(title)+'</strong><p>'+esc(text)+'</p>'+buttons+'</section>';
  const list=copies=>copies.map(c=>button('recover','Usar la '+(c.aside?'que se apartó el ':'copia del ')+c.when.replace(/(....)(..)(..)-(..)(..)(..)/,'$3/$2/$1 $4:$5')+' · '+c.count+(c.count===1?' ficha':' fichas'),c.file)).join('');
  let html=note&&!clash?part('',note,busy?'':button('dismiss','Entendido')+(p&&dirty?button('backup','Descargar la mía'):'')):'';
  if(s)html+=part('',s.text,list(s.copies||[])+(s.kind==='danada'||s.kind==='falta'?button('recover','Empezar sin fichas'):s.kind==='menos'?button('fine','Así está bien'):''));
  if(shelf)html+=part('Copias de seguridad',shelf.length?'Cada una trae todas tus fichas como estaban en ese momento. Las de ahora se apartan y también aparecerán en esta lista.':'Todavía no hay copias. Se hace una al día cuando guardas.',list(shelf)+button('dismiss','Cerrar'));
  if(clash&&p)html+=part(dirty?'Esta ficha cambió en otra ventana':'La ficha guardada cambió',note+(dirty?' Si guardas la tuya encima, la otra queda en Versiones anteriores.':''),
    (dirty?button('apart','Guardar la mía como copia','','primary')+button('mine','Guardar la mía encima')+button('backup','Descargar la mía'):'')
    +(clash.current?button('theirs','Abrir la guardada','',dirty?'':'primary')+'<details><summary>Ver la guardada</summary><p>'+esc(documentText(clash.current))+'</p></details>':''));
  if(incoming)html+=part('Ya tienes esta ficha','Puedes abrir el archivo como una versión nueva de la que tienes, o como una ficha aparte. Nada se guarda hasta que pulses Guardar.',button('asnew','Abrir como versión nueva','','primary')+button('ascopy','Abrir como copia')+button('dismiss','Cancelar'));
  if(past)html+=part('Versiones anteriores',past.list.length?'Se conservan las últimas 40, las 10 aprobadas más recientes y las que marques.':'Todavía no hay. Cada vez que guardas, la versión que reemplazas queda aquí.',
    past.list.map((v,i)=>'<p>'+esc('Reemplazada el '+when(v.when)+(v.pin&2?' · estuvo aprobada':'')+(v.item?' · '+(v.item.title||'Sin título'):' · '+v.why))+'</p>'+(v.item?button('restore','Abrir esta versión',i):button('rawold','Descargar como está',i))+button('keep',v.pin&1?'Dejar de conservar':'Conservar siempre',i)).join('')+button('dismiss','Cerrar'));
  $('notice').innerHTML=html;
}
const history=(id,rev)=>work('',async()=>{past={id,rev,list:await ask('history/'+id)};shelf=null;idle('')});
async function switchTo(id){
  if(dirty&&!confirm('¿Descartar los cambios sin guardar?'))return menu();
  if(dirty)data.items=snapshot?data.items.map(x=>x===p?JSON.parse(snapshot):x):data.items.filter(x=>x!==p);
  const focus=document.activeElement===$('projects');
  p=null;note='';clash=past=incoming=shelf=null;dirty=edited=false;tab=0;tell('');
  const next=data.items.find(x=>x.id===id);
  if(next){
    p=next;snapshot=JSON.stringify(p);
    await work('',async()=>{const r=await ask('item/'+id);adopt(r.item,r.approval);tell('')}); // la vigente, no la que se cargó al abrir la página
  }
  render();
  if(focus)$('projects').focus();
}
const bring=file=>work('Abriendo…',async()=>{
  const r=await ask('import',await file.text());
  if(r.rev===null){open(r.item);tell('Abierta sin guardar')}else{incoming=r;tell('')}
});
$('projects').onchange=e=>switchTo(e.target.value);
$('new').onclick=()=>switchTo('');
$('save').onclick=save;
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=''}};
$('page').oninput=e=>{
  const input=e.target,k=input.dataset.key;
  if(!k)return;
  const s=input.closest('[data-scene]'),w=input.closest('[data-window]');
  const target=s?p.scenes[s.dataset.scene]:w?p.results[w.dataset.window]:p;
  if(k==='source'&&p.scenes.some(x=>x.clip)&&!confirm('Al cambiar de proyecto se quitan las tomas elegidas. ¿Continuar?'))return render();
  const whole=input.dataset.number==='count',before=target[k];
  target[k]=input.dataset.number?parse(input.value,whole):input.value;
  if(input.dataset.number){const bad=wrong(target[k],whole);input.setAttribute('aria-invalid',!!bad);input.nextElementSibling.textContent=bad}
  if(k==='format')p.scenes.forEach(x=>x.ready=false);
  if(k==='source')p.scenes.forEach(x=>{if(x.clip)x.clip=x.start=x.end=x.from=x.to=x.said=''});
  if(k==='clip'&&before)target.start=target.end=target.from=target.to=target.said='';
  if(k==='start'||k==='end')target.said=heard(target);
  if(k==='shot')target.ready=false;
  changed(tab!==4&&k!=='date'&&k!=='distribution');
  if($('times'))$('times').textContent=times();
  if(k==='start'||k==='end'){s.querySelector('[data-heard]').innerHTML=recorded(target,s.dataset.scene);check()} // sin redibujar la lista: se puede teclear en ella
  else if(input.tagName==='SELECT')redraw();
  else if(tab===3)check();
};
$('page').onchange=e=>{
  if(e.target.id==='file'&&e.target.files[0]){const f=e.target.files[0];e.target.value='';return bring(f)} // vacío, para poder elegir el mismo otra vez
  if(e.target.dataset.ready!==undefined){p.scenes[e.target.dataset.ready].ready=e.target.checked;changed();redraw()}
};
document.addEventListener('click',e=>{
  const {action,i}=e.target.dataset||{},n=Number(i);
  if(!action||busy||e.detail>1)return; // el segundo clic de un doble clic desharía el primero
  switch(action){
    case 'example':return create(data.examples[n].template,data.examples[n]);
    case 'template':return create(data.templates[n].id);
    case 'tab':tab=n;break;
    case 'hook':{
      const text=p['hook'+n]||'',first=p.scenes[0];
      if(!first||!text.trim()||first.text.trim()&&first.text!==text&&!confirm('¿Reemplazar lo que dice la primera escena?'))return;
      first.text=text;tab=1;changed();break;
    }
    case 'remove':if(!confirm('¿Quitar esta escena?'))return;p.scenes.splice(n,1);changed();break;
    case 'add':p.scenes.push(scene());changed();break;
    case 'up':[p.scenes[n-1],p.scenes[n]]=[p.scenes[n],p.scenes[n-1]];changed();return redraw(n-1);
    case 'accept':p.scenes[n].said=heard(p.scenes[n]);changed();break;
    case 'print':return window.print();
    case 'doc':return download('guion-visual.txt',documentText(),'text/plain');
    case 'backup':return backup();
    case 'raw':return download('ficha-danada.txt',data.damaged[n].raw,'text/plain');
    case 'rawold':return download('version-danada.txt',past.list[n].raw,'text/plain');
    case 'approve':return approve();
    case 'plan':return plan();
    case 'revoke':return work('',async()=>{await ask('revoke',{id:p.id,huella:data.approvals[p.id].huella});delete data.approvals[p.id];idle('Aprobación retirada');render()});
    case 'sources':return work('Buscando…',async()=>{data.sources=await ask('sources');idle('');render()});
    case 'history':return history(p.id);
    case 'rescue':return history(data.damaged[n].id,data.damaged[n].rev);
    case 'keep':return work('',async()=>{await ask('keep',{id:past.id,n:past.list[n].n,keep:!(past.list[n].pin&1)});past.list=await ask('history/'+past.id);idle('')});
    case 'restore':{
      if(dirty&&!confirm('¿Descartar los cambios sin guardar?'))return;
      const old=p&&snapshot?JSON.parse(snapshot):null; // null si esta ficha aún no se guarda
      if(p)data.items=old?data.items.map(x=>x===p?old:x):data.items.filter(x=>x!==p);
      open({...past.list[n].item,rev:p?p.rev:past.rev},old);
      return tell('Versión anterior abierta. Guarda para recuperarla.');
    }
    case 'dismiss':note='';past=incoming=shelf=null;return notice();
    case 'shelf':return work('Buscando copias…',async()=>{shelf=await ask('copies');idle('')});
    case 'fine':return work('',async()=>{await ask('recover',{copy:null,kind:data.store.kind});data.store=(await ask('data')).store;idle('')});
    case 'mine':p.rev=clash.rev;clash=null;return save();
    case 'apart':{
      const theirs=clash.current;
      if(theirs){data.items.push(theirs);if(clash.approval)data.approvals[theirs.id]=clash.approval}
      p.id=crypto.randomUUID();p.rev=0;p.title+=' (copia)';clash=null;snapshot=null;return save();
    }
    case 'theirs':
      if(dirty&&!confirm('Se descartará lo que escribiste aquí. ¿Continuar?'))return;
      note='';adopt(clash.current,clash.approval);tell('');break;
    case 'asnew':{
      const r=incoming,old=data.items.find(x=>x.id===r.item.id);
      open({...r.item,rev:r.rev},old);return tell('Abierta sin guardar');
    }
    case 'ascopy':open({...incoming.item,id:crypto.randomUUID(),title:incoming.item.title+' (copia)'});return tell('Abierta sin guardar');
    case 'recover':{
      const kind=data.store?.kind,stays=p&&(dirty||kind==='danada'||kind==='falta'); // la de la pantalla puede ser la única que queda
      if(!confirm((!i?'Empezarás sin fichas.':kind==='danada'?'Se usará esa copia. Las fichas que todavía se pueden abrir y son más nuevas se conservan. Habrá que volver a aprobar los montajes.':'Se usará esa copia en lugar de todas tus fichas de ahora.')
        +(kind==='falta'?'':' Las de ahora se apartan en la carpeta copias, no se borran.')+(stays?' La ficha abierta se queda en pantalla, sin guardar.':'')+' ¿Continuar?'))return;
      return work('Recuperando…',async()=>{
        await ask('recover',{copy:i,kind:kind||null});
        data=await ask('data');clash=past=incoming=shelf=null;
        if(stays){ // al guardar se compara con lo recuperado
          const saved=data.items.find(x=>x.id===p.id);
          snapshot=saved&&JSON.stringify(saved);dirty=edited=true;
          data.items=saved?data.items.map(x=>x===saved?p:x):[p,...data.items];
        }else{p=null;tab=0}
        idle('Listo');render();
      });
    }
  }
  redraw();
});
// el aviso no tapa el campo al que se llega con el teclado, aunque crezca
globalThis.ResizeObserver&&new ResizeObserver(()=>document.documentElement.style.setProperty('scroll-padding-top',$('notice').offsetHeight+'px')).observe($('notice'));
ask('data').then(d=>{data=d;render()}).catch(e=>$('page').textContent=e.message); // arranque
