// Lo aprobado en el taller AOP: empezar con ello un proyecto sin plan, o ver en qué se distingue del plan que ya hay.
import {E, $, h, on, emitir, api, aviso} from './base.js';
import {encolar} from './editar.js';

let A = {propuestas: [], aviso: null}, pide = 0, ultimo, listo = false, ocupado = false, viendo;
const abierta = () => !!$('#dialogo[open] .aprobacion');

/** Vuelve a preguntar qué hay aprobado: al abrir, cuando el taller guarda algo y, sin plan, cuando cambian las tomas. */
export const pedir = () => ultimo = preguntar(++pide);
async function preguntar(yo) {
  try {
    const r = await api('aprobados');
    if (yo !== pide) return ultimo;  // ya se preguntó otra vez: vale esa respuesta
    A = r;
    listo = true;
  } catch (e) {
    if (yo !== pide) return ultimo;
    if (e.cerrado) return;  // se intentará en el siguiente cambio
    A = {propuestas: [], aviso: 'No pude leer lo que aprobaste en el taller: ' + e.message};
  }
  $('#aprobado').hidden = !A.propuestas.length && !A.aviso;
  if (!E.d.base) emitir('aprobados');
  if (abierta()) mostrar();
}
on('estado', () => { if (!E.d.base || !listo || abierta()) pedir(); });  // con plan, lo demás se pregunta al abrir la comparación

const seg = s => `${(+s).toFixed(1)} s`;
const cuando = iso => new Date(iso).toLocaleString('es-MX', {day: 'numeric', month: 'long', hour: 'numeric', minute: '2-digit'});

function tiempos(x) {
  const t = x.duracion, L = E.d.linea;
  if (!t) return [];
  return [h('dl', {}, ...[L && ['Tu Reel ahora', seg(L.duracion)], [E.d.base ? 'Lo aprobado, tal cual' : 'Duración final', seg(t.final)], ['Tu objetivo', seg(x.objetivo)], ['Tramos elegidos', seg(t.elegido)]]
    .filter(Boolean).flatMap(([a, b]) => [h('dt', {}, a), h('dd', {}, b)])),
  h('p', {className: 'suave'}, `El editor deja un poco de aire después de cada frase${t.pausas ? ` y acorta las pausas largas (aquí, ${seg(t.pausas)})` : ''}. Por eso la duración final no es la suma de los tramos.`)];
}

function problema(x) {
  if (x.cambios.length) return [h('p', {className: 'malo'}, 'La aprobación está en pausa porque las tomas cambiaron:'), ...x.cambios.map(c => h('p', {}, c)),
    h('p', {className: 'suave'}, 'Si devuelves la toma original, vuelve a servir. Si es otra, revísala en el taller y apruébala de nuevo.')];
  return x.error ? [h('p', {className: 'malo'}, x.error)] : [];
}

/** Solo sin plan: con uno, empezar de nuevo borraría lo ajustado a mano. */
function empezar(x) {
  if (E.d.base || x.cambios.length || x.error) return null;
  return h('button', {className: 'fuerte', disabled: ocupado, onclick: async () => {
    ocupado = true;
    $('#dialogo').close();
    emitir('aprobados');
    const r = await encolar({op: 'aprobado', datos: {ficha: x.ficha, huella: x.huella}}, 'nuevo', null, 'Comprobando las tomas completas…');
    ocupado = false;
    if (r) aviso('Listo: son los cortes que aprobaste. Con Ctrl+Z el proyecto vuelve a quedar sin plan', false, 6); else await pedir();
    emitir('aprobados');
    if (abierta()) mostrar();  // se abrió mientras se comprobaba
  }}, ocupado ? 'Comprobando las tomas…' : 'Empezar con lo aprobado');
}

/** Lo que se ve en Guion mientras el proyecto no tiene plan. */
export const tarjetas = () => [A.aviso ? h('p', {className: 'malo'}, A.aviso) : null, ...A.propuestas.map(x => h('div', {className: 'aprobado'},
  h('b', {}, x.titulo), h('p', {className: 'suave'}, `Aprobado en el taller el ${cuando(x.cuando)} · ${x.formato} · ${x.escenas.length} ${x.escenas.length === 1 ? 'escena' : 'escenas'}`),
  ...problema(x), ...tiempos(x), h('div', {className: 'pie-panel'}, empezar(x), h('button', {onclick: () => ver(x.ficha)}, 'Ver escenas'))))];

const ESTADO = {igual: ['Igual', 'bien'], cambio: ['Cambió', ''], fuera: ['No está', 'rojo']};
function escena(s, n, c) {
  const [nombre, color] = c ? ESTADO[c.estado] : [];
  return h('div', {}, h('span', {className: 'suave'}, String(n + 1)),
    h('div', {}, h('p', {}, s.voz ? `«${s.dice}»` : `Sin voz, ${seg(s.fin - s.inicio)}`), c?.falta ? h('p', {className: 'malo'}, c.falta) : null,
      h('p', {className: 'suave'}, `Se ve: ${s.ve} · Suena: ${s.suena}`), h('p', {className: 'suave'}, `${s.clip}, de ${s.inicio.toFixed(2)} a ${s.fin.toFixed(2)} s`)),
    c ? h('span', {className: `sello ${color}`}, nombre) : h('span'));
}

export async function ver(ficha) {
  viendo = ficha;
  await pedir();
  mostrar();
}
function mostrar() {
  const d = $('#dialogo'), x = A.propuestas.find(p => p.ficha === viendo) || A.propuestas[0], c = x?.compara, alto = d.open && viendo === d.dataset.ficha ? d.scrollTop : 0;
  const titulo = h('h3', {tabIndex: -1, className: 'aprobacion', style: {marginTop: 0}}, 'Aprobado en el taller');  // recibe el foco: si no, va al botón de abajo y la lista se abre por el final
  viendo = d.dataset.ficha = x?.ficha;
  const distinto = c ? [c.formato ? `Lo aprobaste en ${x.formato} y tu plan es ${E.d.formato}.` : null, c.orden ? 'Las escenas van en otro orden.' : null, ...c.mas.map(m => `En tu plan hay además: ${m}`)].filter(Boolean) : [];
  d.replaceChildren(...[titulo, ...(x ? [
    A.propuestas.length > 1 ? h('div', {className: 'modos varias'}, ...A.propuestas.map(p => h('button', {'aria-pressed': p === x, onclick: () => ver(p.ficha)}, p.titulo))) : null,
    h('p', {}, h('b', {}, x.titulo), h('span', {className: 'suave'}, ` · ${x.formato} · ${cuando(x.cuando)}`)), ...problema(x), ...tiempos(x),
    distinto.length ? h('div', {className: 'rev'}, ...distinto.map(t => h('p', {}, t))) : null,
    h('div', {className: 'escenas'}, ...x.escenas.map((s, n) => escena(s, n, c?.escenas[n]))),
    E.d.base ? h('p', {className: 'suave'}, 'Aquí solo se compara: tu plan no cambia. Se miran los cortes y la voz, no el B-roll, los textos ni la música. Si quieres empezar de nuevo con lo aprobado, primero elige «Dejar sin plan» en Versiones.') : null]
    : [h('p', {}, A.aviso || 'Ya no hay nada aprobado para este proyecto.')])].filter(Boolean),
  h('div', {className: 'pie'}, h('button', {onclick: () => d.close()}, 'Cerrar'), x ? empezar(x) : null));
  if (d.open) titulo.focus(); else d.showModal();
  d.scrollTop = alto;
}
$('#aprobado').onclick = () => ver();
