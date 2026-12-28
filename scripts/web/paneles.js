// Paneles laterales: guion en tarjetas, notas, detalle de lo elegido y revisión.
import {E, $, h, on, emitir, api, aviso, ir, elegir, cuadro, reloj, oido, NOMBRE} from './base.js';

/** Pestañas de un lado. Cada una: {id, nombre, pintar(cuerpo), cuando: [eventos]}. */
export function pestanas(lado, lista) {
  const nav = $(`#${lado} nav`), cuerpo = $(`#${lado} .cuerpo`);
  let actual = lista[0];
  const pintar = () => { if (E.d) { const y = cuerpo.scrollTop; actual.pintar(cuerpo); cuerpo.scrollTop = y; } };
  const abrir = id => {
    actual = lista.find(p => p.id === id) || actual;
    for (const b of nav.children) b.setAttribute('aria-selected', b.dataset.id === actual.id);
    cuerpo.scrollTop = 0;
    pintar();
  };
  const cuentas = () => { for (const [k, p] of lista.entries()) { const n = p.cuenta?.(); nav.children[k].replaceChildren(p.nombre, ...(n ? [' ', h('b', {}, String(n))] : [])); } };
  nav.append(...lista.map(p => h('button', {role: 'tab', 'data-id': p.id, onclick: () => abrir(p.id)}, p.nombre)));
  for (const ev of new Set(lista.flatMap(p => p.cuando))) on(ev, x => { if (E.d) cuentas(); if (actual.cuando.includes(ev)) pintar(x); });
  abrir(actual.id);
  return abrir;
}

// ---------- guion ----------

/** Un renglón por plano, como la tabla que se aprueba en el chat: lo que se dice, lo que se ve y por qué. */
function planos() {
  const L = E.d.linea, out = [];
  for (const s of L.segmentos) {
    const ult = out.at(-1);
    if (s.tipo === 'camara' && ult?.tipo === 'camara' && ult.indice === s.indice) ult.fin = s.fin;
    else out.push({...s});
  }
  for (const f of L.faltantes) out.push({tipo: 'falta', indice: f.n, inicio: f.inicio, fin: f.fin, que: f.que});
  return out.sort((a, b) => a.inicio - b.inicio || (a.tipo === 'falta') - (b.tipo === 'falta'));
}

function guion(cuerpo) {
  const L = E.d.linea;
  if (!L) return cuerpo.replaceChildren(h('p', {className: 'suave'}, E.d.error || 'Sin plan todavía.'));
  cuerpo.classList.toggle('ancha', L.ancho > L.alto);
  cuerpo.replaceChildren(h('p', {className: 'suave'}, `${L.duracion.toFixed(1)} s · ${L.segmentos.length} planos · ${L.broll.length} de B-roll` + (L.faltantes.length ? ` · faltan ${L.faltantes.length}` : '')),
    ...planos().map(s => {
      const b = s.tipo === 'broll' ? L.broll[s.indice] : null, dice = oido(s.inicio, s.fin), textos = L.textos.filter(t => t.inicio < s.fin && t.fin > s.inicio).map(t => t.texto.replace(/\n/g, ' / '));
      const sel = s.tipo === 'falta' ? {tipo: 'faltante', n: s.indice} : b ? {tipo: 'broll', n: b.n} : {tipo: 'corte', n: s.indice};
      return h('div', {className: 'tarjeta' + (s.tipo === 'falta' ? ' hueco-t' : ''), 'data-a': s.inicio, 'data-z': s.fin, onclick: () => { ir(s.inicio + .01); elegir(sel); }},
        h('img', {alt: '', loading: 'lazy', src: s.tipo === 'falta' ? 'data:,' : cuadro(b ? 'medio' : 'original', s.archivo, s.desde + (s.fin - s.inicio) * .4, 160)}),
        h('div', {},
          h('div', {className: 'fila'}, h('span', {className: 'suave'}, `${reloj(s.inicio)} a ${reloj(s.fin)}`),
            s.tipo === 'falta' ? h('span', {className: 'sello rojo'}, 'FALTA') : h('span', {className: 'sello'}, b ? b.motivo || 'sin motivo' : 'cámara'), h('span', {className: 'hueco'}),
            h('button', {className: 'plano-b', title: 'Dejar una nota aquí', onclick: ev => { ev.stopPropagation(); ir(s.inicio + .01); emitir('escribir-nota'); }}, '✎')),
          h('p', {}, dice ? `«${dice}»` : h('span', {className: 'suave'}, 'sin voz')),
          s.tipo === 'falta' ? h('p', {className: 'malo'}, s.que) : b ? h('p', {className: 'suave'}, b.archivo + (b.razon ? ': ' + b.razon : '')) : null,
          textos.length ? h('p', {className: 'suave'}, 'En pantalla: ' + textos.join('; ')) : null));
    }));
  marcarTarjeta();
}

function marcarTarjeta() {
  for (const e of document.querySelectorAll('.tarjeta[data-a]')) e.classList.toggle('ahora', E.t >= +e.dataset.a && E.t < +e.dataset.z);
}
on('tiempo', marcarTarjeta);

// ---------- notas ----------

let borradorNota = '';
async function mandarNota(d) {
  try {
    E.d.notas = (await api('nota', d)).notas;
    emitir('notas');
  } catch (e) { aviso(e.message, true); }
}

function notas(cuerpo) {
  const foco = document.activeElement?.id === 'nota-nueva', caja = h('textarea', {id: 'nota-nueva', placeholder: 'Escribe qué cambiarías en este segundo', value: borradorNota, oninput: ev => { borradorNota = ev.target.value; },
    onkeydown: ev => { if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) mandar(); }});
  const mandar = () => { if (borradorNota.trim()) { const t = borradorNota; borradorNota = ''; mandarNota({en: E.t, texto: t}); } };
  const orden = [...E.d.notas].sort((a, b) => (a.estado === 'resuelta') - (b.estado === 'resuelta') || (a.ahora ?? 1e9) - (b.ahora ?? 1e9));
  cuerpo.replaceChildren(
    h('div', {className: 'fila'}, h('span', {className: 'suave', id: 'nota-en'}, `En ${reloj(E.t)}`)), caja,
    h('div', {className: 'fila', style: {display: 'flex', gap: '8px', margin: '6px 0 14px', alignItems: 'center'}}, h('button', {className: 'fuerte', onclick: mandar, title: 'Ctrl+Enter'}, 'Dejar nota'),
      h('span', {className: 'suave'}, 'Luego dile a Claude: «ya dejé notas».')),
    ...orden.map(n => h('div', {className: 'nota ' + n.estado, 'data-id': n.id},
      h('div', {style: {display: 'flex', gap: '6px', alignItems: 'center'}}, h('b', {}, String(n.id)),
        n.ahora === null ? h('span', {className: 'suave'}, 'ese trozo ya no está') : h('button', {className: 'plano-b', onclick: () => ir(n.ahora)}, reloj(n.ahora)), h('span', {className: 'hueco'}),
        h('button', {className: 'plano-b', onclick: () => mandarNota({id: n.id, estado: n.estado === 'resuelta' ? 'pendiente' : 'resuelta'})}, n.estado === 'resuelta' ? 'Reabrir' : 'Lista'),
        h('button', {className: 'plano-b', title: 'Borrar la nota', 'aria-label': 'Borrar la nota', onclick: () => mandarNota({id: n.id, borrar: true})}, '✕')),
      h('p', {}, n.texto), n.respuesta ? h('p', {className: 'suave'}, 'Claude: ' + n.respuesta) : null)));
  if (foco) caja.focus();
}
on('tiempo', () => { const e = $('#nota-en'); if (e) e.textContent = `En ${reloj(E.t)}`; });

// ---------- detalle y revisión ----------

export function datosDe(sel) {
  const L = E.d.linea;
  if (!sel || !L) return null;
  return {broll: () => L.broll.find(b => b.n === sel.n), corte: () => L.cortes[sel.n], texto: () => L.textos.find(t => t.n === sel.n), gancho: () => L.gancho, efecto: () => L.efectos[sel.n],
    musica: () => L.musica, capa: () => L.capas[sel.n], faltante: () => L.faltantes.find(f => f.n === sel.n), sub: () => L.subtitulos[sel.n]}[sel.tipo]?.() || null;
}

function detalle(cuerpo) {
  const d = datosDe(E.sel);
  if (!d) return cuerpo.replaceChildren(h('p', {className: 'suave'}, 'Elige algo en la línea del tiempo o en el guion para ver sus datos.'));
  const pares = {archivo: 'Archivo', clip: 'Toma', texto: 'Texto', que: 'Qué falta', estilo: 'Estilo', tipo: 'Tipo', motivo: 'Motivo', razon: 'Razón', movimiento: 'Movimiento', encuadre: 'Encuadre', zoom: 'Zoom', color: 'Color', sonido: 'Sonido', volumen: 'Volumen'};
  cuerpo.replaceChildren(h('h3', {}, NOMBRE[E.sel.tipo] + (E.sel.tipo === 'corte' ? ' ' + (E.sel.n + 1) : '')),
    h('dl', {}, ...(d.inicio !== undefined ? [h('dt', {}, 'Tiempo'), h('dd', {}, `${d.inicio.toFixed(2)} a ${d.fin.toFixed(2)} s`)] : []),
      ...Object.entries(pares).filter(([k]) => d[k] !== undefined && d[k] !== null && d[k] !== '').flatMap(([k, n]) => [h('dt', {}, n), h('dd', {}, String(d[k]))])));
}

let rev = {filas: [], omitido: []}, pide = 0;
async function revisar() {
  const yo = ++pide;
  try { const r = await api('revision'); if (yo === pide) { rev = r; emitir('revision'); } } catch { /* se intentará en el siguiente cambio */ }
}
on('estado', () => { if (E.d.plan) revisar(); });

function revision(cuerpo) {
  cuerpo.replaceChildren(rev.filas.length ? '' : h('p', {className: 'suave'}, 'Sin avisos.'), ...rev.filas.map(([nivel, tema, msg]) => {
    const p = h('p', {style: {margin: 0}});
    let ultimo = 0;
    for (const m of msg.matchAll(/(\d+\.\d+)(?= ?(?:s\b|-))/g)) if (+m[1] <= E.d.linea?.duracion) { p.append(msg.slice(ultimo, m.index), h('a', {onclick: () => ir(+m[1])}, m[1])); ultimo = m.index + m[1].length; }
    p.append(msg.slice(ultimo));
    return h('div', {className: 'rev ' + nivel}, h('span', {className: 'suave'}, `${nivel === 'ERROR' ? 'Error' : 'Aviso'} · ${tema}`), p);
  }), ...(rev.omitido.length ? [h('h3', {}, 'No revisado'), ...rev.omitido.map(m => h('p', {className: 'suave'}, m))] : []));
}

export const P = {
  guion: {id: 'guion', nombre: 'Guion', pintar: guion, cuando: ['estado']},
  notas: {id: 'notas', nombre: 'Notas', pintar: notas, cuando: ['estado', 'notas'], cuenta: () => E.d.notas.filter(n => n.estado !== 'resuelta').length},
  detalle: {id: 'detalle', nombre: 'Detalle', pintar: detalle, cuando: ['estado', 'seleccion']},
  revision: {id: 'revision', nombre: 'Revisión', pintar: revision, cuando: ['estado', 'revision'], cuenta: () => rev.filas.length},
};
