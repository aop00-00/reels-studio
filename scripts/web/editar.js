// Cambiar el Reel: cada gesto es una operación que resuelve y guarda el programa (scripts/edicion.py).
import {E, $, h, on, emitir, api, aviso, ir, elegir, cargar, datosDe, limitar, toma, reloj, NOMBRE} from './base.js';
import {rollo, x, tiempoEn, tomar, V} from './linea.js';
import {pintar, repintarLetras, actual, geometria, tocar} from './visor.js';

const atras = [], adelante = [];  // planes completos; null es «todavía sin plan»
let cola = Promise.resolve(), fusion = null;

// ---------- guardar, deshacer ----------

export function encolar(cuerpo, sentido, junta, espera = 'Guardando…') {
  E.editando = (E.editando || 0) + 1;
  marcar(espera);
  return cola = cola.then(async () => {
    const antes = E.d.plan, vale = antes || !E.d.error;  // un plan dañado no es «sin plan»: no entra a la pila
    try {
      if (typeof cuerpo === 'function' && !(cuerpo = cuerpo())) return marcar('');
      const r = await api('editar', {...cuerpo, base: E.d.base, proyecto: E.d.proyecto});
      if (sentido === 'nuevo') {
        const sigue = junta && fusion?.de === junta && Date.now() - fusion.en < 4000;  // escribir una palabra es un solo paso
        if (!sigue && vale) atras.push(antes);
        fusion = junta ? {de: junta, en: Date.now()} : null;
        adelante.length = 0;
      } else { (sentido === 'atras' ? atras : adelante).pop(); if (vale) (sentido === 'atras' ? adelante : atras).push(antes); fusion = null; }
      if (atras.length > 200) atras.shift();
      Object.assign(E.d, {plan: r.plan, linea: r.linea, base: r.base, formato: r.formato, notas: r.notas, error: null});
      if (r.elegido) E.sel = r.elegido.tipo ? r.elegido : null;
      if (!datosDe(E.sel)) E.sel = null;
      emitir('estado');
      emitir('seleccion');
      marcar('Guardado');
      for (const m of r.dice) aviso(m, false, 7);
      return r;
    } catch (e) {
      marcar('');
      if (!e.cerrado) await cargar().catch(() => {});  // quita lo que se veía a medias
      if (e.conflicto) cambioDeFuera(antes);
      aviso(e.message, true);
      return null;
    } finally { E.editando--; E.ediciones = (E.ediciones || 0) + 1; }
  });
}
const marcar = t => { $('#estado').textContent = t; };
export const hacer = (op, datos, junta) => encolar({op, datos}, 'nuevo', junta);
export const cambiar = (cambios, junta, sel = E.sel || {tipo: 'reel'}) => hacer('propiedades', {...sel, cambios}, junta);
// Qué poner se decide cuando le toca su turno: si se pulsa antes de que termine un cambio, lo que se deshace es ese cambio.
const poner = (pila, nada) => () => pila.length ? pila.at(-1) ? {plan: pila.at(-1)} : {op: 'sin_plan'} : aviso(nada);
export const deshacer = () => encolar(poner(atras, 'No hay nada que deshacer'), 'atras');
export const rehacer = () => encolar(poner(adelante, 'No hay nada que rehacer'), 'adelante');
export const volverA = version => encolar({version}, 'nuevo');
export const dejarSinPlan = () => encolar({op: 'sin_plan'}, 'nuevo');
/** Claude cambió el plan: su cambio también se puede deshacer. */
export function cambioDeFuera(plan) {
  if (plan && atras.at(-1) !== plan) atras.push(plan);  // el choque y el sondeo pueden avisar de lo mismo
  adelante.length = 0;
  fusion = null;
  marcar('');
  emitir('seleccion');  // enciende y apaga deshacer y rehacer
}

/** Muestra un cambio sin guardarlo todavía: mientras se mueve un control. */
export function vivo(f) { f(E.d.linea); E.d.linea.huella += '·'; repintarLetras(); pintar(); }

// ---------- operaciones sobre lo elegido o el cursor ----------

/** Segundo de la toma que corresponde a un segundo del Reel, dentro o más allá de las orillas del corte. */
function enToma(n, t) {
  const vs = E.d.linea.voz.filter(v => v.corte === n), v = t < vs[0].inicio ? vs[0] : vs.find(q => t < q.fin) || vs.at(-1);
  return v.desde + t - v.inicio;
}
const corteEn = t => (E.d.linea.voz.find(v => t < v.fin) || E.d.linea.voz.at(-1)).corte;

export function dividir() {
  const b = E.sel?.tipo === 'broll' && datosDe(E.sel);
  hacer('dividir', b && E.t > b.inicio && E.t < b.fin ? {...E.sel, t: E.t} : {t: E.t, iman: V.iman});
}
export function quitar() {
  if (E.sel?.tipo === 'palabras') return E.sel.rangos.length ? hacer('quitar_palabras', {rangos: E.sel.rangos}) : aviso('Eso ya está quitado');
  if (E.sel && E.sel.tipo !== 'sub') hacer('quitar', E.sel); else aviso('Elige primero qué quitar');
}
export function hastaElCursor(lado) {
  const sel = E.sel && !['sub', 'efecto', 'musica', 'palabras'].includes(E.sel.tipo) ? E.sel : {tipo: 'corte', n: corteEn(E.t)};
  hacer('borde', sel.tipo === 'corte' ? {...sel, lado, s: enToma(sel.n, E.t), iman: V.iman} : {...sel, lado, t: E.t});
}
export const agregar = (tipo, mas = {}) => hacer('agregar', {tipo, t: E.t, ...mas}).then(r => {
  if (r && ['texto', 'gancho', 'faltante'].includes(tipo)) emitir('escribir');
  return r;
});

// ---------- imán ----------

V.iman = true;
/** El borde más cercano a t entre las palabras, los cortes, el cursor y las demás piezas. */
function pegar(t, final, sel) {
  const L = E.d.linea, cerca = 9 / V.pxs, hay = [];
  if (V.iman) {
    for (const w of L.palabras) hay.push([final ? w.f : w.i, `${final ? 'termina en' : 'empieza en'} «${w.t}»`, 0]);
    for (const v of L.voz) hay.push([final ? v.fin : v.inicio, 'en el corte', .001]);
    for (const b of L.broll) if (!(sel.tipo === 'broll' && sel.n === b.n)) hay.push([final ? b.inicio : b.fin, `junto a ${b.archivo}`, .001]);
    hay.push([E.t, 'en el cursor', .002], [L.duracion, 'al final', .001], [0, 'al inicio', .001]);
  }
  const m = hay.map(q => [Math.abs(q[0] - t) + q[2], q]).sort((a, b) => a[0] - b[0])[0];
  return m && m[0] < cerca ? {t: m[1][0], que: m[1][1]} : {t, que: ''};
}

const guia = h('div', {id: 'guia', hidden: true}), globo = h('div', {id: 'globo', hidden: true});
$('#ancho').append(guia);
document.body.append(globo);
function decir(ev, t, texto) {
  guia.hidden = globo.hidden = false;
  guia.style.left = x(t) + 'px';
  globo.textContent = texto;
  Object.assign(globo.style, {left: limitar(ev.clientX + 12, 4, innerWidth - globo.offsetWidth - 4) + 'px', top: $('#tiempo-panel').getBoundingClientRect().top - 4 + 'px'});
}
const callar = () => { guia.hidden = globo.hidden = true; };

// ---------- arrastrar en la línea del tiempo ----------

const PUEDE = {broll: 'maz', texto: 'maz', faltante: 'maz', corte: 'maz', capa: 'mz', efecto: 'm', gancho: 'z'};

rollo.addEventListener('pointerdown', ev => {
  const p = ev.target.closest('.pieza[data-tipo]');
  if (ev.button || !p || p.dataset.tipo === 'sub') return;
  ev.preventDefault();  // linea.js ya no la toma
  document.activeElement?.blur?.();
  const sel = {tipo: p.dataset.tipo, n: +p.dataset.n}, d = datosDe(sel), caja = p.getBoundingClientRect(), suena = p.classList.contains('ambiente');
  const permite = suena ? 'az' : PUEDE[sel.tipo] || '', dentro = ev.clientX - caja.left, orilla = caja.width >= 20 ? 7 : 0;
  let lado = dentro < orilla ? 'a' : caja.width - dentro <= orilla ? 'z' : 'm';
  if (!permite.includes(lado)) lado = permite.includes('m') ? 'm' : null;
  const a0 = tiempoEn(caja.left), z0 = tiempoEn(caja.right), t0 = tiempoEn(ev.clientX), x0 = ev.clientX;
  let hecho = null, movio = false;
  elegir(sel);
  if (E.tocando) tocar(false);
  p.setPointerCapture(ev.pointerId);

  const estirar = (a, z) => Object.assign(p.style, {left: x(a) + 'px', width: Math.max(3, x(z) - x(a)) + 'px'});
  const mover = e => {
    if (!movio && Math.abs(e.clientX - x0) < 4 || !lado) return;
    movio = true;
    p.classList.add('arrastra');
    const r = rollo.getBoundingClientRect();
    if (e.clientX > r.right - 24) rollo.scrollLeft += 14; else if (e.clientX < r.left + 24) rollo.scrollLeft -= 14;
    const L = E.d.linea, corre = tiempoEn(e.clientX) - t0;
    if (suena) {
      const t = lado === 'a' ? Math.min(d.inicio, a0 + corre) : Math.max(d.fin, z0 + corre), s = lado === 'a' ? d.inicio - t : t - d.fin;
      estirar(lado === 'a' ? t : a0, lado === 'a' ? z0 : t);
      decir(e, t, lado === 'a' ? `el sonido entra ${s.toFixed(2)} s antes` : `el sonido se queda ${s.toFixed(2)} s más`);
      hecho = ['sonido', {...sel, lado, t}];
    } else if (sel.tipo === 'corte' && lado === 'm') {
      const orillas = L.cortes.map((_, n) => L.voz.find(v => v.corte === n).inicio).concat(L.duracion), t = tiempoEn(e.clientX);
      const k = orillas.map((o, i) => [Math.abs(o - t), i]).sort((a, b) => a[0] - b[0])[0][1];
      p.style.transform = `translateX(${e.clientX - x0}px)`;
      const a = k > sel.n ? k - 1 : k;
      decir(e, orillas[k], a === sel.n ? 'se queda donde está' : `pasa a ser el corte ${a + 1}`);
      hecho = a === sel.n ? null : ['mover', {...sel, a}];
    } else if (sel.tipo === 'corte') {
      const t = (lado === 'a' ? a0 : z0) + corre, m = toma(d.clip), s = limitar(enToma(sel.n, t), 0, m.dur), ws = m.palabras || [];
      const w = lado === 'a' ? ws.find(q => (q[1] + q[2]) / 2 > s) : ws.findLast(q => (q[1] + q[2]) / 2 < s);
      estirar(lado === 'a' ? t : a0, lado === 'a' ? z0 : t);
      decir(e, t, w ? `${lado === 'a' ? 'empieza en' : 'termina en'} «${w[0]}»` : `${s.toFixed(2)} s de la toma`);
      hecho = ['borde', {...sel, lado, s, iman: V.iman}];
    } else if (lado === 'm' && e.altKey && sel.tipo === 'broll' && d.total) {
      const desde = limitar(d.desde - corre, 0, d.total - d.duracion);
      decir(e, d.inicio, `empieza en el segundo ${desde.toFixed(1)} del clip`);
      vivo(l => { for (const s of l.segmentos) if (s.tipo === 'broll' && l.broll[s.indice].n === sel.n) s.desde = desde; });
      hecho = ['propiedades', {...sel, cambios: {desde}}];
    } else if (lado === 'm') {
      const largo = z0 - a0;
      let q = pegar(a0 + corre, false, sel);
      if (!q.que && sel.tipo !== 'efecto') { const f = pegar(z0 + corre, true, sel); if (f.que) q = {t: f.t - largo, que: f.que}; }
      const t = limitar(q.t, 0, L.duracion - .05);
      estirar(t, t + largo);
      decir(e, t, `${reloj(t, 2)}  ${q.que}`);
      hecho = ['mover', {...sel, t, iman: V.iman}];
    } else {
      const q = pegar((lado === 'a' ? a0 : z0) + corre, lado === 'z', sel);
      const t = lado === 'a' ? limitar(q.t, 0, z0 - .2) : limitar(q.t, a0 + .2, L.duracion);
      estirar(lado === 'a' ? t : a0, lado === 'a' ? z0 : t);
      decir(e, t, `${(lado === 'a' ? z0 - t : t - a0).toFixed(2)} s  ${q.que}`);
      hecho = ['borde', {...sel, lado, t}];
    }
  };
  const fin = e => {
    p.removeEventListener('pointermove', mover);
    p.removeEventListener('pointerup', fin);
    p.removeEventListener('pointercancel', fin);
    p.classList.remove('arrastra');
    callar();
    if (!movio) return tomar(sel);
    if (hecho && e.type === 'pointerup') hacer(...hecho); else emitir('estado');
  };
  p.addEventListener('pointermove', mover);
  p.addEventListener('pointerup', fin);
  p.addEventListener('pointercancel', fin);
}, true);

// ---------- soltar un archivo de Medios ----------

let trae = null;
export const arrastraMedio = m => { trae = m; };
rollo.addEventListener('dragover', ev => {
  if (!trae || !E.d.linea) return;
  ev.preventDefault();
  const sobre = ev.target.closest('.pieza.broll');
  for (const e of rollo.querySelectorAll('.recibe')) e.classList.remove('recibe');
  if (sobre) { sobre.classList.add('recibe'); decir(ev, tiempoEn(sobre.getBoundingClientRect().left), `cambia ${datosDe({tipo: 'broll', n: +sobre.dataset.n}).archivo} por ${trae.archivo}`); }
  else { const q = pegar(tiempoEn(ev.clientX), false, {}); decir(ev, q.t, `${trae.archivo}  ${q.que}`); }
});
rollo.addEventListener('dragleave', callar);
rollo.addEventListener('drop', async ev => {
  if (!trae) return;
  ev.preventDefault();
  callar();
  const sobre = ev.target.closest('.pieza.broll'), n = sobre && +sobre.dataset.n, t = pegar(tiempoEn(ev.clientX), false, {}).t, m = trae;
  trae = null;
  const listo = m.preparar ? await m.preparar() : m;  // lo de la biblioteca primero se copia al proyecto
  if (!listo) return;
  if (sobre) hacer('reemplazar', {tipo: 'broll', n, archivo: listo.archivo, desde: listo.desde});
  else hacer('agregar', {tipo: 'broll', archivo: listo.archivo, desde: listo.desde, t});
});

// ---------- encuadrar sobre la imagen ----------

const lienzo = $('#lienzo');
function bajoElPuntero(ev) {
  const L = E.d.linea, r = lienzo.getBoundingClientRect(), k = L.ancho / r.width, px = (ev.clientX - r.left) * k, py = (ev.clientY - r.top) * k;
  const en = (c, m = 14) => c && px > c[0] - m && px < c[2] + m && py > c[1] - m && py < c[3] + m;
  const t = L.textos.find(q => E.t >= q.inicio && E.t < q.fin && en(q.caja));
  if (t) return [{tipo: 'texto', n: t.n}, k];
  if (L.gancho && E.t < L.gancho.fin && en(L.gancho.caja)) return [{tipo: 'gancho', n: 0}, k];
  const s = actual().s;
  return [s && (s.tipo === 'broll' ? {tipo: 'broll', n: L.broll[s.indice].n} : {tipo: 'corte', n: s.indice}), k];
}
lienzo.addEventListener('pointerdown', ev => {
  if (ev.button || !E.d?.linea) return;
  if (E.tocando) return tocar(false);
  const [sel, k] = bajoElPuntero(ev);
  if (!sel) return;
  elegir(sel);
  lienzo.setPointerCapture(ev.pointerId);
  const d = datosDe(sel), g = actual().s && geometria(actual().s), de = {x: d.x, y: d.y}, letra = sel.tipo === 'texto' || sel.tipo === 'gancho';
  const trazos = letra && E.d.linea.dibujo.find(q => q.tipo === sel.tipo && q.n === sel.n).trazos, bases = letra && trazos.map(t => t.base);
  let cambios = null;
  const mover = e => {
    const dx = (e.clientX - ev.clientX) * k, dy = (e.clientY - ev.clientY) * k;
    if (!cambios && Math.hypot(dx, dy) < 5 * k) return;
    if (letra) {
      cambios = {y: Math.round(limitar(de.y + dy, 0, E.d.linea.alto - 60))};
      vivo(() => trazos.forEach((t, i) => { t.base = bases[i] + cambios.y - de.y; }));
    } else {
      cambios = {};
      if (g.w - g.aw > 2) cambios.x = +limitar(de.x - dx / (g.w - g.aw), 0, 1).toFixed(3);
      if (Math.abs(g.h - g.H) > 2) cambios.y = +limitar(de.y - dy / (g.h - g.H), 0, 1).toFixed(3);
      vivo(() => Object.assign(d, cambios));
    }
  };
  const fin = () => {
    lienzo.removeEventListener('pointermove', mover);
    lienzo.removeEventListener('pointerup', fin);
    lienzo.removeEventListener('pointercancel', fin);
    if (cambios && Object.keys(cambios).length) cambiar(cambios, null, sel);
    else if (cambios) aviso('La imagen ya cabe exacta: acércala con la rueda para poder moverla');
  };
  lienzo.addEventListener('pointermove', mover);
  lienzo.addEventListener('pointerup', fin);
  lienzo.addEventListener('pointercancel', fin);
});
let rueda;
lienzo.addEventListener('wheel', ev => {
  const s = actual().s;
  if (!E.d?.linea || !s || E.tocando) return;
  ev.preventDefault();
  const sel = s.tipo === 'broll' ? {tipo: 'broll', n: E.d.linea.broll[s.indice].n} : {tipo: 'corte', n: s.indice}, d = datosDe(sel);
  if (d.encuadre === 'ajustar') return;
  vivo(() => { d.zoom = +limitar(d.zoom * Math.exp(-ev.deltaY / 900), 1, 3).toFixed(3); });
  clearTimeout(rueda);
  rueda = setTimeout(() => { elegir(sel); cambiar({zoom: d.zoom}, `zoom${sel.tipo}${sel.n}`, sel); }, 350);
}, {passive: false});

// ---------- barra de herramientas ----------

const boton = (texto, titulo, f, id) => h('button', {title: titulo, onclick: f, id}, texto);
const conIman = boton('Imán', 'Pegar a palabras, cortes y piezas (S)', () => alternarIman(), 'iman');
export function alternarIman() { V.iman = !V.iman; conIman.setAttribute('aria-pressed', V.iman); }
conIman.setAttribute('aria-pressed', 'true');
const separa = () => h('i', {className: 'separa'});
$('#herramientas').append(
  boton('↶', 'Deshacer (Ctrl+Z)', deshacer, 'deshacer'), boton('↷', 'Rehacer (Ctrl+Mayús+Z)', rehacer, 'rehacer'), separa(),
  boton('Dividir', 'Partir en el cursor (C)', dividir), boton('Quitar', 'Quitar lo elegido (Supr)', quitar, 'quitar'), conIman, separa(),
  boton('+ Texto', 'Texto en pantalla desde el cursor', () => agregar('texto')), boton('+ Gancho', 'Texto grande de los primeros segundos', () => E.d.linea?.gancho ? elegir({tipo: 'gancho', n: 0}) : agregar('gancho')),
  boton('+ Efecto', 'Golpe, aire o clic en el cursor', () => agregar('efecto')), boton('+ Falta', 'Marcar aquí una toma que aún no grabas', () => agregar('faltante')));
const alDia = () => {
  for (const b of $('#herramientas').children) b.disabled = !E.d?.linea;
  $('#deshacer').disabled = !atras.length;
  $('#rehacer').disabled = !adelante.length;
  $('#quitar').disabled = !E.sel || E.sel.tipo === 'sub';
};
on('estado', alDia);
on('seleccion', alDia);
export {NOMBRE, ir};
on('empezar', formato => encolar({op: 'empezar', datos: {formato}}, 'nuevo'));
