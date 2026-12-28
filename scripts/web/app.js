// Arranque, atajos, sondeo de cambios y borrador.
import {E, $, h, on, emitir, api, aviso, ir, elegir, enlace, reloj} from './base.js';
import {tocar} from './visor.js';
import {escala, todo, V} from './linea.js';
import {P, pestanas} from './paneles.js';

const abrirIzq = pestanas('izquierda', [P.guion, P.notas]);
pestanas('derecha', [P.detalle, P.revision]);

export async function cargar() {
  E.d = await api('estado');
  document.title = `${E.d.proyecto} · Reels Studio`;
  $('#titulo').textContent = E.d.proyecto;
  $('#subtitulo').textContent = E.d.formato + (E.d.linea ? ` · ${E.d.linea.duracion.toFixed(1)} s · letra ${E.d.linea.tipografia}` : '');
  $('#ver-borrador').hidden = !E.d.borrador;
  $('#armar').disabled = !E.d.linea;
  emitir('estado');
}

on('tiempo', () => { $('#tiempo').textContent = `${reloj(E.t)} / ${reloj(E.d?.linea?.duracion ?? 0)}`; });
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
};
document.addEventListener('keydown', ev => {
  if (ev.target.closest('textarea,input:not([type=range]):not([type=checkbox]),select,dialog') || ev.altKey || !E.d?.linea) return;
  const f = ATAJOS[(ev.ctrlKey || ev.metaKey ? 'Ctrl+' : '') + (ev.key.length === 1 ? ev.key.toLowerCase() : ev.key)];
  if (!f || ev.target.closest('button') && ev.key === ' ') return;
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
}
$('#ver-borrador').onclick = () => verBorrador();
$('#armar').onclick = async () => {
  try { render = await api('armar', {}); pintarAvance({avance: {}, cola: []}); } catch (e) { aviso(e.message, true); }
};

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
    const c = await api('cambio');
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
    if (visto && c.base !== E.d.base) { await cargar(); aviso('El plan cambió fuera del editor: ya ves la versión nueva'); }
    else if (visto && c.notas !== visto.notas) { E.d.notas = (await api('nota', {})).notas; emitir('notas'); }
    visto = c;
  } catch (e) {
    if (!cerrado) { cerrado = true; $('#avance').textContent = ''; aviso(e.message, true); }
  }
  setTimeout(sondear, render.estado === 'armando' || E.copias.size ? 1000 : 2000);
}

cargar().then(sondear).catch(e => { $('#vacio').hidden = false; $('#vacio').textContent = e.message; });
