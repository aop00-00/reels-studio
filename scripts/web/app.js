// Arranque, atajos, sondeo de cambios y borrador.
import {E, $, h, on, api, aviso, ir, elegir, enlace, reloj, cargar, emitir} from './base.js';
import {tocar} from './visor.js';
import {escala, todo, V} from './linea.js';
import {P, pestanas} from './paneles.js';
import {inspector} from './inspector.js';
import {medios} from './medios.js';
import {portada} from './portada.js';
import {comparar} from './comparar.js';
import {pedir} from './aprobados.js';
import {texto, tomas} from './texto.js';
import {deshacer, rehacer, dividir, quitar, hastaElCursor, alternarIman, cambioDeFuera, volverA, dejarSinPlan} from './editar.js';

const abrirIzq = pestanas('izquierda', [P.guion, texto, tomas, medios, P.notas]);
pestanas('derecha', [inspector, portada, P.revision]);

on('estado', () => {
  document.title = `${E.d.proyecto} · Reels Studio`;
  $('#titulo').textContent = E.d.proyecto;
  $('#subtitulo').textContent = E.d.formato + (E.d.linea ? ` · ${E.d.linea.duracion.toFixed(1)} s · letra ${E.d.linea.tipografia}` : '');
  $('#ver-borrador').hidden = !E.d.borrador;
  $('#armar').disabled = !E.d.linea;
});

for (const e of ['tiempo', 'estado']) on(e, () => { $('#tiempo').textContent = `${reloj(E.d?.linea ? E.t : 0)} / ${reloj(E.d?.linea?.duracion ?? 0)}`; });
on('tocando', () => { $('#tocar').textContent = E.tocando ? '⏸' : '▶'; });
const escribirNota = () => { if (E.tocando) tocar(false); abrirIzq('notas'); $('#nota-nueva')?.focus(); };
on('escribir-nota', escribirNota);
on('ver-nota', id => { abrirIzq('notas'); document.querySelector(`.nota[data-id="${id}"]`)?.scrollIntoView({block: 'center'}); });

$('#tocar').onclick = () => tocar();
$('#inicio').onclick = () => ir(0);
$('#ver-segura').onchange = ev => { $('#segura').hidden = !ev.target.checked; };
$('#acercar').onclick = () => escala(V.pxs * 1.5);
$('#alejar').onclick = () => escala(V.pxs / 1.5);
$('#ajustar').onclick = todo;

// ---------- atajos ----------

export const ATAJOS = {
  ' ': () => tocar(), k: () => tocar(), n: escribirNota, '+': () => escala(V.pxs * 1.5), '-': () => escala(V.pxs / 1.5), 0: todo, Home: () => ir(0), End: () => ir(E.d.linea.duracion),
  ArrowLeft: ev => ir(E.t - (ev.shiftKey ? 1 : 1 / 30)), ArrowRight: ev => ir(E.t + (ev.shiftKey ? 1 : 1 / 30)), Escape: () => elegir(null),
  j: () => ir(E.t - 2), l: () => ir(E.t + 2), c: dividir, q: () => hastaElCursor('a'), w: () => hastaElCursor('z'), s: alternarIman, Delete: quitar, Backspace: quitar,
  'Ctrl+z': ev => ev.shiftKey ? rehacer() : deshacer(), 'Ctrl+y': rehacer, '?': ayuda,
};
function ayuda() {
  const filas = [['Espacio', 'reproducir o parar'], ['← →', 'un cuadro; con Mayús, un segundo'], ['J  L', 'dos segundos atrás o adelante'], ['C', 'partir en el cursor'], ['Q  W', 'recortar el inicio o el final hasta el cursor'],
    ['Supr', 'quitar lo elegido'], ['Ctrl+Z', 'deshacer; con Mayús, rehacer'], ['S', 'imán'], ['N', 'nota para Claude'], ['Supr en Texto', 'quitar las palabras elegidas; un clic en lo tachado las recupera'], ['+  −  0', 'acercar, alejar, ver todo'],
    ['Alt y arrastrar un B-roll', 'elegir otro trozo del mismo clip'], ['Arrastrar la imagen', 'encuadrar; la rueda acerca']];
  dialogo(h('h3', {style: {marginTop: 0}}, 'Atajos'), h('dl', {}, ...filas.flatMap(([a, b]) => [h('dt', {}, a), h('dd', {}, b)])));
}
$('#ayuda').onclick = ayuda;
let conTab = false;  // si se llegó al botón con el teclado, el espacio lo pulsa
document.addEventListener('pointerdown', () => { conTab = false; }, true);
document.addEventListener('keydown', ev => {
  if (ev.key === 'Tab') conTab = true;
  if ($('#dialogo').open || ev.target.closest('textarea,input:not([type=range]):not([type=checkbox]),select') || ev.altKey || !E.d || !E.d.linea && (E.d.base || !(ev.ctrlKey || ev.metaKey))) return;  // sin plan, solo deshacer y rehacer
  if (ev.target.type === 'range' && /^(Arrow|Home|End)/.test(ev.key)) return;
  const f = ATAJOS[(ev.ctrlKey || ev.metaKey ? 'Ctrl+' : '') + (ev.key.length === 1 ? ev.key.toLowerCase() : ev.key)];
  if (!f || ev.key === ' ' && conTab && ev.target.closest('button')) return;  // tras un clic, el espacio sigue siendo reproducir
  ev.preventDefault();
  f(ev);
});

// ---------- borrador ----------

function dialogo(...hijos) {
  const d = $('#dialogo');
  d.replaceChildren(...hijos, h('div', {className: 'pie'}, h('button', {onclick: () => d.close()}, 'Cerrar')));
  if (!d.open) d.showModal();
}
$('#dialogo').addEventListener('close', ev => ev.target.replaceChildren());

function verBorrador(texto) {
  const b = E.d.borrador;
  if (E.tocando) tocar(false);
  dialogo(h('h3', {style: {marginTop: 0}}, `Borrador de las ${b.hecho}`), h('video', {controls: true, src: `${enlace('archivo', 'salida', b.archivo)}?v=${b.version}`}), texto ? h('pre', {}, texto) : null);
  $('#dialogo .pie').prepend(h('button', {onclick: comparar}, 'Comparar con otro'));
}
$('#ver-borrador').onclick = () => verBorrador();
$('#armar').onclick = async () => {
  try { render = await api('armar', {}); pintarAvance({avance: {}, cola: []}); } catch (e) { aviso(e.message, true); }
};

// ---------- versiones ----------

async function versiones(guardar) {
  let vs;
  try { vs = (await api('versiones', guardar)).versiones; } catch (e) { return aviso(e.message, true); }
  const nombre = h('input', {placeholder: 'Ponle nombre a la versión actual', maxLength: 40, style: {flex: 1}});
  dialogo(h('h3', {style: {marginTop: 0}}, 'Versiones del plan'),
    h('form', {style: {display: 'flex', gap: '8px', marginBottom: '10px'}, onsubmit: ev => { ev.preventDefault(); versiones({nombre: nombre.value}); }}, nombre, h('button', {className: 'fuerte'}, 'Guardar')),
    vs.length ? h('div', {className: 'versiones'}, ...vs.map(v => h('div', {}, h('div', {}, v.nombre ? h('b', {}, v.nombre + ' ') : null, h('span', {className: 'suave'}, v.rota ? `${v.hecho} · No se puede abrir. Está en trabajo/versiones/${v.archivo}` : `${v.hecho} · ${v.cortes} cortes, ${v.broll} de B-roll, ${v.textos} textos`)),
      v.rota ? null : h('button', {onclick: async () => { if (await volverA(v.archivo)) { $('#dialogo').close(); aviso('Listo. La versión que tenías también quedó guardada'); } }}, 'Volver a esta'))))
      : h('p', {className: 'suave'}, 'Todavía no hay. El editor guarda una sola cada pocos minutos y antes de pisar un cambio de Claude.'));
  if (E.d.base) $('#dialogo .pie').prepend(h('button', {title: 'Para empezar de nuevo, con las tomas enteras o con lo que aprobaste en el taller',
    onclick: async ev => {
      ev.target.disabled = true;
      if (await dejarSinPlan()) { $('#dialogo').close(); aviso('El proyecto quedó sin plan. El que tenías está en Versiones'); } else ev.target.disabled = false;
    }}, 'Dejar sin plan'));
}
$('#versiones').onclick = () => versiones();

// ---------- sondeo ----------

let render = {estado: 'nada'}, visto = null, cerrado = false;
function pintarAvance(c) {
  const v = Object.entries(c.avance)[0];
  $('#armar').disabled = render.estado === 'armando' || !E.d?.linea;
  $('#avance').textContent = render.estado === 'armando' ? `Armando el borrador… ${reloj((Date.now() / 1000 - render.desde), 0)}`
    : v ? `Preparando la vista previa: ${v[0]} ${Math.round(v[1] * 100)} %` + (c.cola.length ? ` y ${c.cola.length} más` : '') : c.cola.length ? 'Preparando la vista previa…' : '';
}
async function sondear() {
  try {
    const antes = E.ediciones, c = await api('cambio'), propio = E.editando || E.ediciones !== antes;  // el cambio pudo hacerlo esta misma página
    if (c.proyecto !== E.d.proyecto) return location.reload();  // en esta dirección ya se abrió otro proyecto
    if (cerrado) { cerrado = false; aviso('El editor volvió'); }
    if (render.estado === 'armando' && c.render.estado !== 'armando') {
      render = c.render;
      if (render.estado === 'listo') { E.d.borrador = render.borrador; $('#ver-borrador').hidden = false; verBorrador(render.texto); }
      else dialogo(h('h3', {style: {marginTop: 0}}, 'No se pudo armar el borrador'), h('pre', {}, render.texto));
    }
    render = c.render;
    pintarAvance(c);
    const faltan = new Set([...c.cola, ...Object.keys(c.avance)]);
    if ([...E.copias].some(f => !faltan.has(f))) emitir('copias');
    E.copias = faltan;
    for (const [f, e] of Object.entries(c.errores)) if (!E['error ' + f]) { E['error ' + f] = true; aviso(e, true); }
    if (visto && c.base !== E.d.base && !propio) { const plan = E.d.plan; await cargar(); cambioDeFuera(plan); aviso('El plan cambió fuera del editor: ya ves la versión nueva'); }
    else if (visto && c.archivos !== visto.archivos && !propio) await cargar();
    else if (visto && c.notas !== visto.notas) { E.d.notas = (await api('nota', {})).notas; emitir('notas'); }
    if (visto && c.aprobados !== visto.aprobados) pedir();
    visto = propio && visto ? {...c, archivos: visto.archivos} : c;  // lo que llegó durante un cambio propio se carga en la siguiente vuelta
  } catch (e) {
    if (!cerrado) { cerrado = true; $('#avance').textContent = ''; aviso(e.message, true); }
  }
  setTimeout(sondear, render.estado === 'armando' || E.copias.size ? 1000 : 2000);
}

cargar().then(sondear).catch(e => { $('#vacio').hidden = false; $('#vacio').textContent = e.message; });
