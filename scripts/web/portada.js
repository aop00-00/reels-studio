// Portada: un cuadro limpio del Reel con título, y cómo se ve en la cuadrícula del perfil.
import {E, h, emitir, aviso, ir} from './base.js';
import {agregar, cambiar, hacer} from './editar.js';
import {rango, casilla, escrito} from './inspector.js';

const SEL = {tipo: 'portada'};
const foto = h('img', {alt: 'Portada'}), chica = h('img', {alt: 'La portada en el perfil'});
let pedida = '', perfil = true;
foto.onerror = () => { if (E.d.plan?.portada) aviso('No se pudo hacer la portada: revisa el panel Revisión', true); };

function pintar(cuerpo) {
  const d = E.d.plan?.portada, L = E.d.linea, usar = h('button', {className: d ? '' : 'fuerte', disabled: !L, onclick: () => agregar('portada')}, 'Usar el cuadro del cursor');
  if (!d || !L) return cuerpo.replaceChildren(h('p', {className: 'suave'}, 'Pon el cursor en un cuadro donde se te vea bien, o que intrigue, y úsalo de portada. Sale sin subtítulos y con el título que escribas.'), usar);
  const foco = document.activeElement, campo = cuerpo.contains(foco) && foco.dataset.campo;
  if (pedida !== E.d.base) { pedida = E.d.base; foto.src = chica.src = `/portada?v=${E.d.base}`; }
  if (campo && foco.tagName === 'TEXTAREA') return;  // está escribiendo: solo cambia la imagen
  const horizontal = E.d.formato === 'horizontal', entera = d.entera ?? horizontal;
  const r = (k, nombre, valor, min, max, paso, mas = {}) => rango(k, nombre, d[k] ?? valor, min, max, paso, {sel: SEL, ...mas});
  cuerpo.replaceChildren(
    h('div', {className: 'modos'}, h('button', {'aria-pressed': perfil, onclick: () => { perfil = true; emitir('portada'); }}, 'En el perfil'), h('button', {'aria-pressed': !perfil, onclick: () => { perfil = false; emitir('portada'); }}, 'Completa')),
    perfil ? h('div', {className: 'cuadricula'}, ...Array.from({length: 6}, (_, k) => k === 1 ? h('div', {}, chica) : h('div', {}))) : h('div', {className: 'completa'}, foto, h('i', {title: 'Lo que se ve en el perfil'})),
    escrito('texto', 'Título', d.texto, 'Pocas palabras: en el perfil mide 3 cm', SEL), r('y', 'Altura del título', entera ? 1310 : 1230, 260, 1560, 5, {pone: v => Math.round(v) + ' px'}),
    casilla('entera', 'Toma completa, con franjas', entera, si => cambiar({entera: si === horizontal ? null : si}, null, SEL)),
    ...(entera ? [] : [r('zoom', 'Acercar', 1, 1, 2.5, .05), r('imagen_x', 'Izquierda o derecha', .5, 0, 1, .02), r('imagen_y', 'Arriba o abajo', .5, 0, 1, .02)]),
    h('div', {className: 'pie-panel'}, usar, h('button', {onclick: () => ir(L.portada)}, 'Ir al cuadro'), h('button', {onclick: () => hacer('quitar', SEL)}, 'Quitar')),
    h('p', {className: 'suave'}, `Se guarda en salida/${E.d.proyecto}_portada.jpg al armar el video.`));
  if (campo) cuerpo.querySelector(`[data-campo="${campo}"]`)?.focus();
}
export const portada = {id: 'portada', nombre: 'Portada', pintar, cuando: ['estado', 'portada']};
