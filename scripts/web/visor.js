// Vista previa: imita el montaje con los videos ligeros. El reloj es el audio; los videos lo siguen.
import {E, $, h, on, emitir, ir, enlace, cuadro, limitar, toma, onda, aviso} from './base.js';

const FILTRO = {ninguno: '', sobrio: 'contrast(1.04) saturate(.88)', archivo: 'grayscale(1) contrast(.96)', cine: 'url(#cine)'};
const lienzo = $('#lienzo'), planos = $('#planos'), letras = $('#letras'), capas = $('#capas');

// ---------- imagen ----------

/** Medidas del cuadro en píxeles del Reel, con las mismas cuentas que montaje.py. */
export function geometria(s) {
  const L = E.d.linea, W = L.ancho, H = L.alto;
  if (s.tipo === 'camara') {
    const c = L.cortes[s.indice], m = toma(c.clip), k = Math.max(W / m.w, H / m.h) * c.zoom, w = m.w * k, a = m.h * k;
    return {W, H, aw: W, w, h: a, x: -(w - W) * c.x, y: -(a - H) * c.y, color: c.color};
  }
  const b = L.broll[s.indice], aw = W * b.lienzo, color = b.color;
  if (b.encuadre === 'ajustar') {
    const k = Math.min(aw / b.w, H / b.h) / b.z, w = b.w * k, a = b.h * k, y = (H - a) * b.y;
    return {W, H, aw, w, h: a, x: (aw - w) / 2, y, color, foco: [.5, (y + a / 2) / H], b};
  }
  const k = Math.max(aw / b.w, H / b.h) * b.zoom, w = b.w * k, a = b.h * k;
  return {W, H, aw, w, h: a, x: -(w - aw) * b.x, y: -(a - H) * b.y, color, foco: [b.x, b.y], b};
}

function movimiento(g, t, s) {
  const b = g.b;
  if (!b || b.movimiento === 'ninguno') return '';
  const u = limitar((t - s.inicio) / Math.max(.03, s.fin - s.inicio - 1 / 30), 0, 1);
  let p = .6 * u + .4 * u * u * (3 - 2 * u);
  if (b.movimiento === 'izquierda' || b.movimiento === 'alejar') p = 1 - p;
  if (b.movimiento === 'izquierda' || b.movimiento === 'derecha') return `translateX(${-(g.aw - g.W) * p}px)`;
  return `scale(${Math.exp(Math.log(b.z) * p)})`;
}

class Ranura {
  constructor() {
    this.video = h('video', {muted: true, playsInline: true, preload: 'auto'});
    this.previa = h('img', {alt: ''});
    this.marco = h('div', {className: 'marco'}, this.previa, this.video);
    this.caja = h('div', {className: 'plano'}, this.marco);
    this.video.addEventListener('error', () => { this.rota = true; });
    planos.append(this.caja);
  }

  poner(s, clave) {
    const L = E.d.linea, b = s.tipo === 'broll' ? L.broll[s.indice] : null, tipo = b ? 'medio' : 'original', g = this.g = geometria(s);
    this.s = s;
    if (this.clave !== clave) {
      this.clave = clave;
      this.foto = b?.tipo === 'foto';
      this.previa.src = this.foto ? enlace('archivo', tipo, s.archivo) : cuadro(tipo, s.archivo, s.desde, 480);
      this.video.hidden = this.foto;
      const fuente = tipo + '/' + s.archivo;
      if (!this.foto && (this.fuente !== fuente || this.rota)) this.cargar(fuente, tipo, s.archivo);
    }
    for (const e of [this.previa, this.video]) Object.assign(e.style, {width: g.w + 'px', height: g.h + 'px', left: g.x + 'px', top: g.y + 'px'});
    Object.assign(this.marco.style, {width: g.aw + 'px', filter: FILTRO[g.color], transformOrigin: g.foco ? `${g.foco[0] * g.W}px ${g.foco[1] * g.H}px` : ''});
  }

  cargar(fuente, tipo, archivo) {
    this.fuente = fuente;
    this.rota = false;
    this.video.src = enlace('video', tipo, archivo) + '?v=' + E.d.base;
  }

  /** Lleva el video al instante que toca. Oculto y a punto de entrar, arranca un poco antes para no perder el primer cuadro. */
  seguir(t, tocar) {
    this.marco.style.transform = movimiento(this.g, t, this.s);
    const v = this.video;
    if (this.foto || this.rota) return;
    const espera = limitar(this.s.desde + t - this.s.inicio, 0, (v.duration || 1e9) - .02), resta = v.currentTime - espera;
    if (tocar) {
      if (v.paused) { if (Math.abs(resta) > .06) v.currentTime = espera; v.play().catch(() => {}); }
      else if (Math.abs(resta) > .3) { if (!v.seeking) v.currentTime = espera + .05; }
      else v.playbackRate = limitar(1 - resta * 1.2, .85, 1.15);
    } else {
      if (!v.paused) v.pause();
      if (Math.abs(resta) > .017 && !v.seeking) v.currentTime = espera;
    }
  }

  soltar() {
    this.caja.classList.remove('visible');
    if (!this.video.paused) this.video.pause();
  }
}

const ranuras = [];
const claveDe = s => `${s.tipo}|${s.indice}|${s.inicio}|${s.desde}|${s.archivo}`;

function ranura(s, ocupadas) {
  const clave = claveDe(s);
  let r = ranuras.find(x => x.clave === clave);
  if (!r) {
    const libres = ranuras.filter(x => !ocupadas.includes(x)), tipo = s.tipo === 'broll' ? 'medio' : 'original';
    r = libres.find(x => x.fuente === tipo + '/' + s.archivo) || (ranuras.length < 4 ? null : libres[0]);
    if (!r) ranuras.push(r = new Ranura());
  }
  r.poner(s, clave);
  return r;
}

let video = {};
export function pintar() {
  const L = E.d?.linea;
  if (!L) return;
  const i = Math.max(0, L.segmentos.findIndex(s => E.t < s.fin - 1e-6)), ultimo = E.t >= L.duracion - 1e-6;
  const s = L.segmentos[ultimo ? L.segmentos.length - 1 : i], sig = ultimo ? null : L.segmentos[i + 1];
  const ahora = E.t >= s.fin ? s.fin - .02 : E.t, r = ranura(s, []), q = sig && ranura(sig, [r]);
  for (const x of ranuras) if (x !== r && x !== q) x.soltar();
  if (q) {
    q.caja.classList.remove('visible');
    const falta = sig.inicio - E.t;
    q.seguir(E.tocando && falta < .12 ? E.t : sig.inicio, E.tocando && falta < .12);
  }
  r.caja.classList.add('visible');
  r.seguir(ahora, E.tocando);
  video = {s, r};
  pintarCapas(L);
  pintarLetras(L);
}

function pintarCapas(L) {
  if (capas.dataset.de !== L.huella) {
    capas.dataset.de = L.huella;
    capas.replaceChildren(...L.capas.map(c => /\.(webm|mp4|mov|m4v|mkv|avi)$/i.test(c.archivo) ? h('video', {muted: true, preload: 'auto', src: enlace('archivo', 'medio', c.archivo)})
      : h('img', {alt: '', src: enlace('archivo', 'medio', c.archivo)})));
  }
  L.capas.forEach((c, k) => {
    const e = capas.children[k], dentro = E.t >= c.inicio && E.t < c.fin;
    const acabo = e.duration && E.t - c.inicio > e.duration;
    e.style.visibility = dentro && !acabo ? 'visible' : 'hidden';
    if (e.tagName === 'VIDEO') {
      const x = limitar(E.t - c.inicio, 0, e.duration || 0);
      if (dentro && E.tocando) { if (e.paused) { e.currentTime = x; e.play().catch(() => {}); } }
      else { if (!e.paused) e.pause(); if (dentro && Math.abs(e.currentTime - x) > .02 && !e.seeking) e.currentTime = x; }
    }
  });
}

// ---------- letras: un lienzo con las mismas alturas que calcula montaje.trazos ----------

let pintadas = '';
export function repintarLetras() { pintadas = ''; }
function pintarLetras(L) {
  const van = L.dibujo.filter(d => E.t >= d.inicio && E.t < d.fin), clave = L.huella + van.map(d => d.tipo + d.n).join();
  if (clave === pintadas) return;
  pintadas = clave;
  const c = letras.getContext('2d'), e = L.letra;
  c.clearRect(0, 0, letras.width, letras.height);
  Object.assign(c, {textBaseline: 'alphabetic', lineJoin: 'round'});
  for (const d of van) for (const x of d.trazos) {
    const propia = x.fuente in E.d.fuentes, familia = propia ? x.fuente : x.fuente.replace(/ Bold$/, '');
    c.font = `${!propia && x.fuente !== familia ? '700 ' : ''}${x.px}px "${familia}"`;
    const izq = x.x ?? (L.ancho - c.measureText(x.t).width) / 2;
    Object.assign(c, {fillStyle: '#000', shadowColor: `rgba(0,0,0,${e.sombra * (x.px > 70 && d.tipo !== 'sub' ? .6 : 1)})`, shadowBlur: 38});
    c.fillText(x.t, izq, x.base);
    Object.assign(c, {shadowColor: 'transparent', strokeStyle: e.borde, globalAlpha: .7, lineWidth: e.grosor * 2});
    c.strokeText(x.t, izq, x.base);
    Object.assign(c, {globalAlpha: 1, fillStyle: e.color});
    c.fillText(x.t, izq, x.base);
  }
}

// ---------- sonido ----------

let ctx, salida, cama, fuentes = [], arranque = null;
const audios = new Map();

function audio(ruta) {
  if (!audios.has(ruta)) {
    const x = {datos: null, listo: null};
    x.listo = fetch(ruta).then(r => r.ok ? r.arrayBuffer() : null).then(b => b && ctx.decodeAudioData(b)).then(d => { x.datos = d; if (d) emitir('audio'); })
      .catch(() => audios.delete(ruta));
    audios.set(ruta, x);
  }
  return audios.get(ruta);
}

/** Todo lo que suena, con sus tiempos. Los niveles son aproximados: la mezcla exacta la hace el borrador. */
function partitura(L) {
  const out = [];
  for (const v of L.voz) if (toma(v.clip)?.audio) out.push({ruta: enlace('audio', 'original', v.clip), g: onda('original', v.clip)?.ganancia ?? 1, desde: v.desde, inicio: v.inicio, fin: v.fin, sube: .01, baja: .01});
  for (const b of L.broll) if (b.audio) {
    const g = Math.min((onda('medio', b.archivo)?.ganancia ?? 1) * .8, 4) * b.sonido;
    out.push({ruta: enlace('audio', 'medio', b.archivo), g, desde: b.desde - b.audio.adelanto, inicio: b.audio.inicio, fin: b.audio.fin, sube: Math.max(.04, b.audio.adelanto), baja: Math.max(.04, b.audio.cola), cama: true});
  }
  for (const e of L.efectos) out.push({ruta: `/efecto/${e.tipo}`, g: e.volumen, desde: 0, inicio: e.en - E.d.efectos[e.tipo], fin: e.en + .6, sube: 0, baja: 0});
  if (L.musica) out.push({ruta: enlace('audio', 'medio', L.musica.archivo), g: L.musica.volumen, desde: 0, inicio: 0, fin: L.duracion, sube: 0, baja: 1.2, cama: true, vuelta: true});
  return out;
}

function programar() {
  const L = E.d.linea, base = ctx.currentTime + .08, t0 = E.t;
  arranque = {base, t0};
  for (const p of partitura(L)) {
    const x = audio(p.ruta);
    if (!x.datos || p.fin <= t0) continue;
    const a = Math.max(p.inicio, t0), cuando = base + a - t0, dura = p.fin - a, f = ctx.createBufferSource(), g = ctx.createGain();
    Object.assign(f, {buffer: x.datos, loop: !!p.vuelta});
    const sube = a === p.inicio ? Math.min(p.sube, dura / 2) : .005, baja = Math.min(p.baja, dura / 2);
    g.gain.setValueAtTime(sube ? 0 : p.g, cuando);
    if (sube) g.gain.linearRampToValueAtTime(p.g, cuando + sube);
    if (baja) { g.gain.setValueAtTime(p.g, cuando + dura - baja); g.gain.linearRampToValueAtTime(0, cuando + dura); }
    f.connect(g).connect(p.cama ? cama : salida);
    f.start(cuando, Math.max(0, p.desde + a - p.inicio) % x.datos.duration, dura);
    fuentes.push(f);
  }
  // el ambiente y la música bajan mientras hay voz
  cama.gain.cancelScheduledValues(0);
  let hasta = -1;
  const nivel = (v, t) => t > t0 - .5 && cama.gain.setTargetAtTime(v, Math.max(ctx.currentTime, base + t - t0), v < 1 ? .03 : .15);
  cama.gain.setValueAtTime(1, ctx.currentTime);
  for (const w of [...L.palabras, {i: 1e9}]) {
    if (w.i - hasta > .4) { if (hasta >= 0) nivel(1, hasta); if (w.i < 1e8) nivel(.25, w.i); }
    hasta = Math.max(hasta, w.f ?? 0);
  }
}

function callar() {
  for (const f of fuentes) try { f.stop(); } catch { /* aún no empezaba */ }
  fuentes = [];
}

function prepararSonido() {
  if (!ctx) {
    ctx = new AudioContext({sampleRate: 24000, latencyHint: 'interactive'});
    salida = ctx.createDynamicsCompressor();
    cama = ctx.createGain();
    salida.connect(ctx.destination);
    cama.connect(salida);
  }
}

// Trozos sueltos de las tomas, uno detrás de otro: para comparar frases antes de ponerlas en el Reel.
let sueltos = null;
export async function sonar(trozos, alCambiar) {
  if (sueltos) { clearInterval(sueltos.reloj); for (const f of sueltos.fs) try { f.stop(); } catch { /* ya terminó */ } sueltos = null; }
  if (!trozos.length) return;
  if (E.tocando) tocar(false);
  prepararSonido();
  await ctx.resume();
  const xs = trozos.map(q => audio(enlace('audio', 'original', q.clip))), yo = sueltos = {fs: [], reloj: 0};
  await Promise.all(xs.map(x => x.listo));
  if (sueltos !== yo) return;
  let en = ctx.currentTime + .06;
  const cambios = [];
  trozos.forEach((q, i) => {
    if (!xs[i].datos) return;
    const f = ctx.createBufferSource(), g = ctx.createGain(), dura = q.hasta - q.desde;
    f.buffer = xs[i].datos;
    g.gain.setValueAtTime(0, en); g.gain.linearRampToValueAtTime(1, en + .01);
    g.gain.setValueAtTime(1, en + dura - .03); g.gain.linearRampToValueAtTime(0, en + dura);
    f.connect(g).connect(salida);
    f.start(en, q.desde, dura);
    yo.fs.push(f);
    cambios.push([en, i]);
    en += dura;
  });
  let ultimo = null;
  yo.reloj = setInterval(() => {
    const t = ctx.currentTime, i = t >= en ? -1 : cambios.findLast(c => t >= c[0])?.[1];
    if (i === undefined || i === ultimo) return;
    ultimo = i;
    if (i < 0) { clearInterval(yo.reloj); sueltos = null; }
    alCambiar?.(i);
  }, 60);
}

export async function tocar(si = !E.tocando) {
  if (si === E.tocando || si && !E.d?.linea) return;
  if (!si) {
    E.tocando = false;
    callar();
    emitir('tocando');
    return pintar();
  }
  if (sueltos) sonar([]);
  prepararSonido();
  await ctx.resume();
  if (E.t >= E.d.linea.duracion - .05) ir(0);
  const faltan = partitura(E.d.linea).map(p => audio(p.ruta)).filter(x => !x.datos);
  if (faltan.length) {
    $('#avance').textContent = 'Cargando el sonido…';
    await Promise.race([Promise.all(faltan.map(x => x.listo)), new Promise(r => setTimeout(r, 15000))]);
    $('#avance').textContent = '';
    if (!E.d.linea) return;  // se deshizo hasta quedar sin plan mientras cargaba
  }
  E.tocando = true;
  programar();
  emitir('tocando');
  requestAnimationFrame(marcar);
}

function marcar() {
  if (!E.tocando) return;
  const t = arranque.t0 + Math.max(0, ctx.currentTime - arranque.base - (ctx.outputLatency || 0));
  if (t >= E.d.linea.duracion) { E.t = E.d.linea.duracion; tocar(false); emitir('tiempo', true); return; }
  E.t = t;
  emitir('tiempo', true);
  requestAnimationFrame(marcar);
}

// ---------- acomodo ----------

function medir() {
  const d = E.d;
  if (!d) return;
  const [W, H] = d.formatos[d.formato].lienzo, {width, height} = $('#escena').getBoundingClientRect();
  const k = Math.min((width - 16) / W, (height - 16) / H);
  Object.assign(lienzo.style, {width: W + 'px', height: H + 'px', transform: `scale(${k}) translate(-50%,-50%)`});
  if (letras.width !== W || letras.height !== H) { letras.width = W; letras.height = H; repintarLetras(); }
  const [x0, y0, x1, y1] = d.formatos[d.formato].segura;
  Object.assign($('#segura').style, {left: x0 + 'px', top: y0 + 'px', width: x1 - x0 + 'px', height: y1 - y0 + 'px'});
  lienzo.dataset.escala = k;
}

let conLetras = null;
async function cargarLetras() {
  if (conLetras) return;
  conLetras = true;
  await Promise.all(Object.entries(E.d.fuentes).map(([n, f]) => new FontFace(n, `url(${enlace('archivo', 'fuente', f)})`).load().then(x => document.fonts.add(x)).catch(() => {})));
  repintarLetras();
  pintar();
}

on('estado', () => {
  const L = E.d.linea, v = $('#vacio');
  medir();
  lienzo.hidden = !L;
  v.hidden = !!L;
  if (!L) {
    v.textContent = E.d.error ? 'El plan todavía no se puede armar:\n\n' + E.d.error : E.d.plan ? '' : 'Todavía no hay montaje.\n\nElige tus frases en la pestaña Tomas y pulsa «Empezar», o pídele a Claude el guion visual.';
    if (E.tocando) tocar(false);
    return;
  }
  L.huella = Math.random().toString(36).slice(2);  // cambia en cada montaje: obliga a redibujar
  E.t = Math.min(E.t, L.duracion);
  for (const c of new Set(L.segmentos.map(s => enlace('video', s.tipo === 'broll' ? 'medio' : 'original', s.archivo)))) if (!/\.(png|jpe?g|webp)$/i.test(c)) fetch(c, {method: 'HEAD'}).catch(() => {});
  partitura(L);  // pide las ondas, que traen el nivel de cada toma
  cargarLetras();
  if (E.tocando) { callar(); programar(); }
  emitir('tiempo');
});
on('tiempo', seguir => {
  if (!seguir && E.tocando) { callar(); programar(); }
  pintar();
});
on('audio', () => { if (E.tocando) { callar(); programar(); } });
on('copias', () => { for (const r of ranuras) if (r.rota && r.fuente) r.cargar(r.fuente, ...r.fuente.split(/\/(.*)/s)); pintar(); });
new ResizeObserver(medir).observe($('#escena'));
document.addEventListener('seeked', pintar, true);
document.addEventListener('loadeddata', pintar, true);
export const actual = () => video;
