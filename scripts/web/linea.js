// Línea del tiempo: todas las pistas del Reel sobre los tiempos que calculó el montaje.
import {E, $, h, on, emitir, ir, elegir, cuadro, limitar, onda, reloj, NOMBRE} from './base.js';

export const PISTAS = [['regla', 'Tiempo', 26], ['textos', 'Textos', 24], ['subs', 'Subtítulos', 20], ['broll', 'B-roll', 52], ['camara', 'Cámara', 46],
  ['voz', 'Voz', 38], ['efectos', 'Efectos', 18], ['musica', 'Música', 18]];
export const V = {pxs: 60, minimo: 10};
const rollo = $('#rollo'), ancho = $('#ancho'), pistas = {};
export {rollo};
export const x = t => t * V.pxs;
export const tiempoEn = clienteX => Math.max(0, (clienteX - ancho.getBoundingClientRect().left) / V.pxs);

$('#nombres').append(...PISTAS.map(([, n, alto]) => h('div', {style: {height: alto + 'px'}}, n)));
for (const [k, , alto] of PISTAS) ancho.append(pistas[k] = h('div', {className: 'pista', id: k === 'regla' ? 'regla' : 'p-' + k, style: {height: alto + 'px'}}));
const cabeza = h('div', {id: 'cabeza'});
ancho.append(cabeza);
const lienzoRegla = h('canvas', {className: 'fija'}), lienzoVoz = h('canvas', {className: 'fija'});

/** Una pieza de la línea. Los extremos se redondean al pixel para que no queden rendijas. */
export function pieza(clase, sel, a, z, texto, titulo, extra = {}) {
  const e = h('div', {className: 'pieza ' + clase, title: titulo, ...extra}, h('span', {}, texto));
  Object.assign(e.style, {left: Math.round(x(a)) + 'px', width: Math.max(3, Math.round(x(z)) - Math.round(x(a))) + 'px'});
  if (sel) {
    Object.assign(e.dataset, {tipo: sel.tipo, n: sel.n});
    if (E.sel && E.sel.tipo === sel.tipo && E.sel.n === sel.n) e.classList.add('sel');
  }
  return e;
}

const fondo = (tipo, archivo, t, alto) => ({backgroundImage: `url("${cuadro(tipo, archivo, t, alto)}")`});

export function dibujar() {
  const L = E.d?.linea;
  $('#pistas').hidden = !L;
  if (!L) return;
  ancho.style.width = Math.max(rollo.clientWidth, x(L.duracion) + 60) + 'px';
  const poner = (k, ...es) => pistas[k].replaceChildren(...es.flat());
  poner('regla', lienzoRegla, E.d.notas.filter(n => n.ahora !== null).map(n => h('button', {className: 'banderin ' + n.estado, title: n.texto, style: {left: x(n.ahora) + 'px'},
    onclick: ev => { ev.stopPropagation(); ir(n.ahora); emitir('ver-nota', n.id); }}, h('i', {}, String(n.id)))));
  poner('textos', L.gancho ? [pieza('gancho', {tipo: 'gancho', n: 0}, 0, L.gancho.fin, L.gancho.texto, 'Gancho: ' + L.gancho.texto)] : [],
    L.textos.map(t => pieza('texto', {tipo: 'texto', n: t.n}, t.inicio, t.fin, t.texto.replace(/\n/g, ' / '), `Texto (${t.estilo}): ${t.texto}`)));
  poner('subs', L.subtitulos.map((s, n) => pieza('sub', {tipo: 'sub', n}, s.inicio, s.fin, s.texto, s.texto)));
  poner('broll', L.faltantes.map(f => pieza('falta', {tipo: 'faltante', n: f.n}, f.inicio, f.fin, 'FALTA: ' + f.que, 'Falta esta toma: ' + f.que)),
    L.broll.map(b => { const e = pieza('broll', {tipo: 'broll', n: b.n}, b.inicio, b.fin, b.archivo, `${b.archivo}\n${b.motivo || 'sin motivo'}: ${b.razon || 'sin razón'}`); Object.assign(e.style, fondo('medio', b.archivo, b.desde, 80)); return e; }),
    L.capas.map((c, n) => { const e = pieza('capa', {tipo: 'capa', n}, c.inicio, c.fin, c.archivo, 'Animación: ' + c.archivo); e.style.top = '62%'; return e; }));
  const cortes = L.cortes.map((c, n) => { const vs = L.voz.filter(v => v.corte === n); return {c, n, a: vs[0].inicio, z: vs.at(-1).fin, desde: vs[0].desde}; });
  poner('camara', cortes.map(({c, n, a, z, desde}) => { const e = pieza('camara', {tipo: 'corte', n}, a, z, `${n + 1}. ${c.clip}`, `Corte ${n + 1}: ${c.clip} desde ${desde.toFixed(2)} s`); Object.assign(e.style, fondo('original', c.clip, desde, 80)); return e; }),
    L.pausas.map((p, n) => h('div', {className: 'pausa', style: {left: x(p.en) + 'px'}, title: `Pausa de ${p.duracion.toFixed(2)} s quitada entre «${p.antes}» y «${p.despues}»`, 'data-pausa': n})));
  poner('voz', lienzoVoz);
  poner('efectos', L.broll.filter(b => b.audio).map(b => pieza('ambiente', {tipo: 'broll', n: b.n}, b.audio.inicio, b.audio.fin, 'sonido', `Sonido de ${b.archivo}`)),
    L.efectos.map((e, n) => pieza('efecto', {tipo: 'efecto', n}, e.en, e.en + .35, e.tipo, 'Efecto: ' + e.tipo)));
  poner('musica', L.musica ? [pieza('musica', {tipo: 'musica', n: 0}, 0, L.duracion, L.musica.archivo, 'Música: ' + L.musica.archivo)] : []);
  dibujarFijos();
  mover();
  emitir('dibujada');
}

/** Regla y onda: lienzos del ancho visible que se redibujan al desplazar. */
export function dibujarFijos() {
  const L = E.d?.linea, w = rollo.clientWidth, dpr = window.devicePixelRatio || 1;
  if (!L || !w) return;
  const preparar = (c, alto) => {
    Object.assign(c, {width: w * dpr, height: alto * dpr});
    Object.assign(c.style, {width: w + 'px', height: alto + 'px'});
    const g = c.getContext('2d');
    g.scale(dpr, dpr);
    return g;
  };
  const de = rollo.scrollLeft, g = preparar(lienzoRegla, 25), paso = [.1, .2, .5, 1, 2, 5, 10, 15, 30, 60].find(p => p * V.pxs >= 56) || 120;
  Object.assign(g, {fillStyle: '#9aa3ad', strokeStyle: '#444b54', font: '11px system-ui'});
  for (let k = Math.floor(de / V.pxs / paso); k * paso * V.pxs < de + w; k++) {
    const px = Math.round(k * paso * V.pxs - de) + .5;
    g.beginPath(); g.moveTo(px, 15); g.lineTo(px, 25); g.stroke();
    g.fillText(reloj(k * paso, paso < 1 ? 1 : 0), px + 3, 12);
  }
  const o = preparar(lienzoVoz, 37);
  o.fillStyle = '#7f97ad';
  for (const v of L.voz) {
    const d = onda('original', v.clip), a = Math.max(0, x(v.inicio) - de), z = Math.min(w, x(v.fin) - de);
    if (!d || z < 0 || a > w) continue;
    for (let px = Math.floor(a); px < z; px += 2) {
      const s = v.desde + (px + de) / V.pxs - v.inicio, i = Math.floor(s / d.paso), n = Math.max(1, Math.round(2 / V.pxs / d.paso));
      let p = 0;
      for (let k = i; k < i + n; k++) p = Math.max(p, d.picos[k] || 0);
      const alto = Math.max(1, p / 99 * 34);
      o.fillRect(px, 18.5 - alto / 2, 1.4, alto);
    }
    o.fillStyle = '#e6a23c55'; o.fillRect(x(v.inicio) - de, 0, 1, 37); o.fillStyle = '#7f97ad';
  }
}

function mover(seguir) {
  const px = x(E.t);
  cabeza.style.left = px + 'px';
  if (seguir && (px < rollo.scrollLeft || px > rollo.scrollLeft + rollo.clientWidth - 40)) rollo.scrollLeft = px - 60;
}

export function escala(nueva, centro) {
  const L = E.d?.linea;
  if (!L) return;
  const t = centro === undefined ? E.t : centro, antes = x(t) - rollo.scrollLeft;
  V.pxs = limitar(nueva, Math.max(2, Math.min(V.minimo, (rollo.clientWidth - 40) / L.duracion)), 600);
  dibujar();
  rollo.scrollLeft = x(t) - antes;
  dibujarFijos();
}
export const todo = () => { if (E.d?.linea) { escala((rollo.clientWidth - 40) / E.d.linea.duracion); rollo.scrollLeft = 0; } };

rollo.addEventListener('scroll', dibujarFijos);
rollo.addEventListener('wheel', ev => {
  if (ev.ctrlKey || ev.metaKey) { ev.preventDefault(); escala(V.pxs * Math.exp(-ev.deltaY / 300), tiempoEn(ev.clientX)); }
  else if (!ev.shiftKey && Math.abs(ev.deltaY) > Math.abs(ev.deltaX)) { ev.preventDefault(); rollo.scrollLeft += ev.deltaY; }
}, {passive: false});

/** Elige una pieza y, si el cursor está fuera de ella, lo lleva a donde se ve. */
export function tomar(sel) {
  elegir(sel);
  const p = ancho.querySelector(`.pieza[data-tipo="${sel.tipo}"][data-n="${sel.n}"]`);
  if (!p || E.tocando || sel.tipo === 'sub') return;
  const a = parseFloat(p.style.left) / V.pxs, z = a + parseFloat(p.style.width) / V.pxs;
  if (E.t < a || E.t >= z) ir(a + Math.min(.05, (z - a) / 2));
}

/** Arrastrar sobre la regla o un hueco mueve el cursor. Las piezas las atiende editar.js. */
rollo.addEventListener('pointerdown', ev => {
  if (ev.button || ev.target.closest('.banderin') || ev.clientY > rollo.getBoundingClientRect().top + rollo.clientHeight) return;
  const p = ev.target.closest('.pieza');
  if (p && ev.defaultPrevented) return;
  if (p?.dataset.tipo) { tomar({tipo: p.dataset.tipo, n: +p.dataset.n}); if (p.dataset.tipo !== 'sub') return; }
  else elegir(null);
  ir(tiempoEn(ev.clientX));
  rollo.setPointerCapture(ev.pointerId);
  const m = e => ir(tiempoEn(e.clientX)), fin = () => { rollo.removeEventListener('pointermove', m); rollo.removeEventListener('pointerup', fin); rollo.removeEventListener('pointercancel', fin); };
  rollo.addEventListener('pointermove', m);
  rollo.addEventListener('pointerup', fin);
  rollo.addEventListener('pointercancel', fin);
});

on('estado', () => { if (!dibujar.hecho && E.d.linea) { dibujar.hecho = true; dibujar(); todo(); } else dibujar(); });
on('notas', dibujar);
on('tiempo', mover);
on('onda', dibujarFijos);
on('seleccion', () => { for (const e of ancho.querySelectorAll('.pieza')) e.classList.toggle('sel', !!E.sel && e.dataset.tipo === E.sel.tipo && +e.dataset.n === E.sel.n); });
new ResizeObserver(() => dibujar()).observe(rollo);
export {NOMBRE};
