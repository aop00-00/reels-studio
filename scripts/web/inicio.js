// Pantalla de inicio: tus proyectos, uno nuevo y la puerta al editor.
import {$, h, api, aviso} from './base.js';

let D = null, visto = null, leido = null, cerrado = false, elegidos = [], pedido = null, pintado = '';

const peso = n => n > 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(n / 1e6))} MB`;
const reloj = s => `${Math.floor(Math.max(0, s) / 60)}:${String(Math.floor(Math.max(0, s) % 60)).padStart(2, '0')}`;
const cuantos = n => n === 1 ? '1 video' : `${n} videos`;
function cuando(s) {
  const d = new Date(s * 1000), dias = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5);
  return dias <= 0 ? 'hoy, ' + d.toLocaleTimeString('es', {hour: 'numeric', minute: '2-digit'}) : dias === 1 ? 'ayer' : d.toLocaleDateString('es', {day: 'numeric', month: 'long'});
}
// Con una ventana abierta el error va dentro de ella: afuera quedaría oscurecido.
const intentar = f => async (...x) => {
  $('#dialogo .error')?.remove();
  try { return await f(...x); } catch (e) {
    if ($('#dialogo').open) $('#dialogo .pie').before(h('p', {className: 'error', role: 'alert'}, e.message)); else aviso(e.message, true);
  }
};

// ---------- proyectos ----------

function mensaje(n) {
  return `En Reels Studio, trabaja en el proyecto «${n}»: lee su transcripción, mira las tomas, muéstrame el guion visual y espera mi visto bueno.`;
}

const copiar = async n => {
  try {
    await navigator.clipboard.writeText(mensaje(n));
    aviso('Copiado. Pégalo en Claude Code, en la carpeta de Reels Studio.', false, 7);
  } catch {
    dialogo(h('h2', {}, 'Mensaje para Claude'), h('p', {}, mensaje(n)));
  }
};

function tarjeta(p) {
  const ocupado = D.tarea.estado === 'corriendo';
  const abrir = fuerte => h('a', {className: 'boton' + (fuerte ? ' fuerte' : ''), href: `/editor/${encodeURIComponent(p.nombre)}`, target: '_blank'}, 'Abrir editor');
  const [texto, ...botones] = !p.clips.length ? ['No tiene videos en su carpeta original.']
    : ocupado && D.tarea.proyecto === p.nombre ? ['Trabajando en este proyecto…']
    : p.final ? ['El video final está listo.', abrir(true), h('a', {className: 'boton', href: `/final/${encodeURIComponent(p.nombre)}`, target: '_blank'}, 'Ver video'),
        h('button', {onclick: intentar(() => api('carpeta', {nombre: p.nombre})), title: 'Ahí están el video final, la portada y los borradores'}, 'Abrir carpeta')]
    : p.plan ? ['Ya tiene montaje. Ajústalo en el editor.', abrir(true)]
    : !p.transcrito ? ['Falta transcribir lo que dices.', h('button', {className: 'fuerte', disabled: ocupado, onclick: intentar(async () => { D.tarea = await api('transcribir', {nombre: p.nombre}); pintar(); })}, 'Transcribir')]
    : p.aprobado ? ['Aprobaste sus cortes en el taller. Empieza con ellos en el editor.', abrir(true)]
    : ['Ya está transcrito. Pídele a Claude el guion visual, o elige tus frases en la pestaña Tomas del editor.',
        h('button', {className: 'fuerte', onclick: () => copiar(p.nombre)}, 'Copiar mensaje para Claude'), abrir(false)];
  const img = h('img', {alt: '', src: `/mini/${encodeURIComponent(p.nombre)}?v=${Math.round(p.cambio)}`, loading: 'lazy'});
  img.addEventListener('error', () => img.removeAttribute('src'));
  return h('article', {className: 'proyecto'}, img, h('div', {}, h('h2', {}, p.nombre), h('p', {className: 'suave'}, `${cuantos(p.clips.length)} · ${cuando(p.cambio)}`),
    h('p', {}, texto), h('div', {className: 'botones'}, botones)));
}

function pintar() {
  const t = D.tarea, clave = JSON.stringify([D.proyectos, t.estado, t.proyecto]);
  $('#taller').hidden = !D.taller;
  $('#problema').hidden = !D.aviso;
  $('#problema').textContent = D.aviso;
  $('#nuevo').disabled = t.estado === 'corriendo';
  pintarTarea(t);
  if (clave === pintado) return;  // no se rehace lo que el usuario está por pulsar
  pintado = clave;
  $('#proyectos').replaceChildren(...D.proyectos.length ? D.proyectos.map(tarjeta) : t.estado === 'corriendo' ? [] : [h('div', {className: 'vacio'},
    h('h2', {}, 'Aún no tienes proyectos'), h('p', {}, 'Elige los videos que grabaste. Tus archivos se quedan donde están y no se modifican.'),
    h('button', {className: 'fuerte', onclick: nuevo}, 'Crear mi primer Reel'))]);
}

function pintarTarea(t) {
  const e = $('#tarea'), corre = t.estado === 'corriendo', pct = t.avance === null || t.avance === undefined ? null : Math.round(t.avance * 100);
  document.title = corre ? `${pct === null ? '' : pct + ' % · '}${t.proyecto}` : 'Reels Studio';
  e.hidden = !corre && (t.estado !== 'fallo' || t.id === leido);
  e.className = 'franja' + (t.estado === 'fallo' ? ' malo' : '');
  if (e.hidden) return;
  if (!corre) return e.replaceChildren(h('div', {className: 'fila'}, h('span', {style: {flex: 1, whiteSpace: 'pre-line'}}, h('b', {}, t.proyecto), `: no se pudo terminar.\n${t.texto}`), h('button', {onclick: () => { leido = t.id; pintar(); }}, 'Entendido')));
  e.replaceChildren(h('div', {className: 'fila'}, h('b', {}, t.proyecto), h('span', {}, t.paso), h('progress', {max: 100, ...(pct === null ? {} : {value: pct})}), h('output', {title: 'Tiempo que lleva'}, `${pct === null ? '' : pct + ' % · '}${reloj((D.ahora ?? t.desde) - t.desde)}`),
    t.paso.startsWith('Transcribiendo') ? h('button', {onclick: intentar(() => api('detener', {}))}, 'Detener') : null));
}

// ---------- nuevo ----------

function dialogo(...hijos) {
  const d = $('#dialogo');
  d.replaceChildren(...hijos, h('div', {className: 'pie'}, h('button', {onclick: () => d.close()}, 'Cerrar')));
  if (!d.open) d.showModal();
  return d;
}

function nuevo() {
  elegidos = [];
  const nombre = h('input', {placeholder: 'Mi primer Reel', maxLength: 60, autocomplete: 'off'}), lista = h('ul', {className: 'elegidos'});
  const ruta = h('input', {placeholder: 'C:\\Users\\TuNombre\\Videos', 'aria-label': 'Ruta de un video o de una carpeta'});
  const crear = h('button', {className: 'fuerte', onclick: () => { pedido = {nombre: nombre.value, rutas: elegidos.map(v => v.ruta)}; enviar(); }}, 'Crear y transcribir');
  const boton = h('button', {onclick: intentar(async () => {
    boton.disabled = true;
    boton.textContent = 'Elige en la ventana que se abrió…';
    try { sumar((await api('elegir', {})).videos); } finally { boton.disabled = false; boton.textContent = elegidos.length ? 'Agregar más videos…' : 'Elegir videos…'; }
  })}, 'Elegir videos…');
  const pegar = intentar(async () => { if (ruta.value.trim()) { sumar((await api('revisar', {rutas: [ruta.value]})).videos); ruta.value = ''; } });
  ruta.addEventListener('keydown', ev => { if (ev.key === 'Enter') pegar(); });
  const ver = () => {
    lista.replaceChildren(...elegidos.map(v => h('li', {}, h('span', {}, v.nombre), h('span', {className: 'suave'}, peso(v.peso)),
      h('button', {className: 'plano-b', 'aria-label': `Quitar ${v.nombre}`, onclick: () => { elegidos = elegidos.filter(x => x !== v); ver(); }}, 'Quitar'))));
    crear.disabled = !elegidos.length || !nombre.value.trim();
  };
  const sumar = vs => { elegidos.push(...vs.filter(v => !elegidos.some(x => x.ruta === v.ruta))); ver(); };
  nombre.addEventListener('input', ver);
  const d = dialogo(h('h2', {}, 'Nuevo Reel'), h('label', {className: 'campo'}, h('span', {}, 'Nombre'), nombre), boton, lista,
    h('details', {}, h('summary', {}, '¿No aparece la ventana? Pega la ruta'), h('div', {className: 'pegar'}, ruta, h('button', {onclick: pegar}, 'Agregar'))),
    h('p', {className: 'suave'}, 'Tus videos no se modifican. Transcribir puede tardar varios minutos; mientras, cierra lo que no uses.'));
  d.querySelector('.pie').append(crear);
  ver();
  nombre.focus();
}

const enviar = intentar(async () => {
  D.tarea = await api('nuevo', pedido);
  $('#dialogo').close();
  pintar();
});

function preguntarDrive(t) {
  leido = t.id;
  pintar();
  const d = dialogo(h('h2', {}, 'Esos videos están en la nube'), h('p', {}, t.texto.split(': leerlos')[0] + '. Para usarlos hay que descargarlos a esta computadora.'));
  d.querySelector('.pie').append(h('button', {className: 'fuerte', onclick: () => { pedido = {...pedido, descargar: true}; enviar(); }}, 'Descargar y seguir'));
}

function terminada(t) {
  if (t.estado === 'lista') aviso(`${t.proyecto}: ya está transcrito`, false, 8);
  if (t.estado === 'detenida') aviso(`${t.proyecto}: se detuvo la transcripción. Puedes repetirla cuando quieras`, false, 8);
  if (t.estado === 'fallo' && t.drive && pedido) preguntarDrive(t);
}

// ---------- al día ----------

async function vuelta() {
  try {
    D = await api('estado');
    if (cerrado) { cerrado = false; pintado = ''; }
    if (visto && visto.estado === 'corriendo' && D.tarea.id === visto.id && D.tarea.estado !== 'corriendo') terminada(D.tarea);
    visto = D.tarea;
    pintar();
  } catch (e) {
    if (!cerrado) { cerrado = true; $('#problema').hidden = false; $('#problema').textContent = e.cerrado ? 'Reels Studio se cerró por no usarse. Ábrelo otra vez con el icono del escritorio; tus proyectos están guardados.' : e.message; }
  }
}
(async function seguir() {
  await vuelta();
  setTimeout(seguir, D?.tarea.estado === 'corriendo' ? 1000 : document.hidden ? 60000 : 4000);
})();
addEventListener('focus', vuelta);
$('#nuevo').onclick = nuevo;
