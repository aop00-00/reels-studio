// Estado compartido y utilidades. E.d es lo que manda /api/estado; E.d.linea es el montaje ya resuelto.
export const E = {d: null, t: 0, sel: null, tocando: false, copias: new Set()};

const oyentes = {};
export const on = (n, f) => (oyentes[n] ??= []).push(f);
export const emitir = (n, x) => (oyentes[n] || []).forEach(f => f(x));

export const $ = s => document.querySelector(s);

export function h(etiqueta, atributos = {}, ...hijos) {
  const e = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(atributos)) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') Object.assign(e.style, v);
    else if (k in e && k !== 'list') e[k] = v;
    else e.setAttribute(k, v);
  }
  e.append(...hijos.flat().filter(x => x !== null && x !== undefined && x !== false));
  return e;
}

export async function api(ruta, cuerpo) {
  let r;
  try {
    r = await fetch('/api/' + ruta, cuerpo === undefined ? {} : {method: 'POST', headers: {'X-Reels': '1', 'Content-Type': 'application/json'}, body: JSON.stringify(cuerpo)});
  } catch {
    throw Object.assign(new Error('Se cerró el programa. Ábrelo otra vez con el icono de Reels Studio'), {cerrado: true});
  }
  const d = await r.json().catch(() => ({error: `respuesta ${r.status}`}));
  if (!r.ok) throw Object.assign(new Error(d.error), d);
  return d;
}

export function aviso(texto, malo = false, segundos = malo ? 9 : 4) {
  const e = h('div', {className: 'aviso' + (malo ? ' malo' : '')}, texto);
  $('#avisos').append(e);
  setTimeout(() => e.remove(), segundos * 1000);
}

export const reloj = (t, decimales = 1) => {
  const p = 10 ** decimales, x = Math.max(0, Math.floor(t * p + 1e-6) / p);
  return `${Math.floor(x / 60)}:${(x % 60).toFixed(decimales).padStart(decimales ? 3 + decimales : 2, '0')}`;
};

export const enlace = (que, tipo, archivo) => `/${que}/${tipo}/${encodeURIComponent(archivo)}`;
export const cuadro = (tipo, archivo, t, alto) => `${enlace('cuadro', tipo, archivo)}?t=${t.toFixed(1)}&h=${alto}`;
export const limitar = (v, a, b) => Math.min(b, Math.max(a, v));
export const toma = clip => E.d.tomas.find(x => x.archivo === clip);

export function ir(t, seguir = false) {
  E.t = limitar(t, 0, E.d?.linea?.duracion ?? 0);
  emitir('tiempo', seguir);
}

export async function cargar() {
  const d = await api('estado');
  // En esta dirección ya se abrió otro proyecto: la página se recarga y nada de lo pendiente llega a tocarlo.
  if (E.d && d.proyecto !== E.d.proyecto) { location.reload(); return new Promise(() => {}); }
  E.d = d;
  if (!datosDe(E.sel)) E.sel = null;
  emitir('estado');
}

/** Lo resuelto por el montaje para una pieza elegida: {tipo, n}. */
export function datosDe(sel) {
  const L = E.d?.linea;
  if (!sel || !L) return null;
  return {broll: () => L.broll.find(b => b.n === sel.n), corte: () => L.cortes[sel.n], texto: () => L.textos.find(t => t.n === sel.n), gancho: () => L.gancho, efecto: () => L.efectos[sel.n],
    musica: () => L.musica, capa: () => L.capas[sel.n], faltante: () => L.faltantes.find(f => f.n === sel.n), sub: () => L.subtitulos[sel.n]}[sel.tipo]?.() || null;
}

export function elegir(sel) {
  E.sel = sel;
  emitir('seleccion');
}

export const oido = (a, b) => E.d.linea.palabras.filter(w => (w.i + w.f) / 2 >= a && (w.i + w.f) / 2 < b).map(w => w.t).join(' ');
export const NOMBRE = {broll: 'B-roll', corte: 'Cámara', texto: 'Texto', gancho: 'Gancho', efecto: 'Efecto', musica: 'Música', capa: 'Animación', faltante: 'Falta', sub: 'Subtítulo'};

// Ondas de audio, una vez por archivo.
const ondas = {};
export function onda(tipo, archivo) {
  const k = tipo + '/' + archivo;
  if (!(k in ondas)) {
    ondas[k] = null;
    fetch(enlace('onda', tipo, archivo)).then(r => r.ok ? r.json() : null).then(d => { ondas[k] = d; if (d) emitir('onda'); }).catch(() => delete ondas[k]);
  }
  return ondas[k];
}
