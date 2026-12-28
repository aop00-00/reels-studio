// Panel derecho: ajustes de lo elegido, o del Reel si no hay nada elegido.
import {E, $, h, on, datosDe, reloj, NOMBRE} from './base.js';
import {hacer, cambiar, vivo, quitar, dividir} from './editar.js';

const fijo = n => v => v.toFixed(n);
const TITULOS = {ninguno: 'ninguno', sobrio: 'sobrio', archivo: 'blanco y negro', cine: 'cine', ajustar: 'foto completa', llenar: 'llenar el cuadro'};

/** Control deslizante: se ve al mover y se guarda al soltar. */
export function rango(campo, nombre, valor, min, max, paso, {pone = fijo(2), alMover, clave = campo, ayuda, sel} = {}) {
  const dice = h('output', {}, pone(valor)), puesto = clave in delPlan(sel);
  return h('label', {className: 'campo', title: ayuda}, h('span', {}, nombre, h('span', {className: 'hueco'}), dice,
    h('button', {className: 'plano-b', title: 'Volver a lo normal', 'aria-label': `Volver ${nombre} a lo normal`, style: {visibility: puesto ? '' : 'hidden'}, onclick: ev => { ev.preventDefault(); cambiar({[clave]: null}, null, sel); }}, '↺')),
    h('input', {type: 'range', min, max, step: paso, value: valor, 'data-campo': campo, oninput: ev => { dice.textContent = pone(+ev.target.value); alMover?.(+ev.target.value); },
      onchange: ev => cambiar({[clave]: +ev.target.value}, campo, sel)}));
}
const lista = (campo, nombre, valor, opciones, f) => h('label', {className: 'campo'}, h('span', {}, nombre),
  h('select', {'data-campo': campo, onchange: ev => f ? f(ev.target.value) : cambiar({[campo]: ev.target.value})}, ...opciones.map(o => { const [v, t] = Array.isArray(o) ? o : [o, TITULOS[o] || o]; return h('option', {value: v, selected: v === valor}, t); })));
export const casilla = (campo, nombre, valor, f) => h('label', {className: 'campo fila'}, h('input', {type: 'checkbox', checked: valor, 'data-campo': campo, onchange: ev => f(ev.target.checked)}), h('span', {}, nombre));

/** Texto: se guarda solo mientras se escribe. */
export function escrito(campo, nombre, valor, ayuda, sel = E.sel) {
  let espera;
  const guardar = v => { clearTimeout(espera); if (v.trim() && v !== valor) { valor = v; cambiar({[campo]: v}, `${sel.tipo}${sel.n}${campo}`, sel); } };
  return h('label', {className: 'campo'}, h('span', {}, nombre), h('textarea', {value: valor || '', 'data-campo': campo, placeholder: ayuda || '', rows: 2,
    oninput: ev => { clearTimeout(espera); const v = ev.target.value; espera = setTimeout(() => guardar(v), 600); }, onblur: ev => guardar(ev.target.value)}));
}

/** Lo que dice plan.json de lo elegido: sirve para saber qué se cambió a mano. */
function delPlan(s = E.sel) {
  const p = E.d.plan;
  if (!s) return p;
  return ({broll: p.broll, corte: p.cortes, texto: p.textos, efecto: p.efectos, capa: p.capas, faltante: p.faltantes}[s.tipo]?.[s.n]) || p[s.tipo] || {};
}

const encuadre = d => {
  const pon = k => v => vivo(() => { d[k] = v; });
  return [d.encuadre === 'ajustar' ? null : rango('zoom', 'Acercar', d.zoom, 1, 2.5, .01, {alMover: pon('zoom'), ayuda: 'También con la rueda sobre la imagen'}),
    rango('x', 'Izquierda o derecha', d.x, 0, 1, .01, {alMover: pon('x'), ayuda: 'También arrastrando la imagen'}), rango('y', 'Arriba o abajo', d.y, 0, 1, .01, {alMover: pon('y')})];
};

const CAMPOS = {
  corte: d => [...encuadre(d), lista('color', 'Color', d.color, E.d.opciones.color),
    casilla('pausa_maxima', 'Conservar las pausas de este corte', delPlan().pausa_maxima === 0, si => cambiar({pausa_maxima: si ? 0 : null}))],
  broll: d => [
    lista('archivo', 'Archivo', d.archivo, E.d.medios.filter(m => !m.error).map(m => [m.archivo, m.archivo]), v => hacer('reemplazar', {...E.sel, archivo: v})),
    d.total ? rango('desde', 'Trozo del clip: empieza en', d.desde, 0, Math.max(.1, d.total - d.duracion), .05, {pone: v => v.toFixed(1) + ' s', ayuda: 'También con Alt y arrastrar la pieza',
      alMover: v => vivo(L => { for (const s of L.segmentos) if (s.tipo === 'broll' && L.broll[s.indice].n === E.sel.n) s.desde = v; })}) : null,
    ...(d.tipo === 'foto' ? [lista('movimiento', 'Movimiento', d.movimiento, E.d.opciones.movimiento.filter(m => d.encuadre !== 'ajustar' || !['izquierda', 'derecha'].includes(m))),
      lista('encuadre', 'Encuadre', d.encuadre, E.d.opciones.encuadre, v => cambiar(v === 'ajustar' ? {encuadre: v, zoom: null, ...(['izquierda', 'derecha'].includes(d.movimiento) ? {movimiento: null} : {})} : {encuadre: null}))] : []),
    ...encuadre(d), lista('color', 'Color', d.color, E.d.opciones.color),
    E.d.medios.find(m => m.archivo === d.archivo)?.audio ? rango('sonido', 'Sonido propio', d.sonido, 0, 1, .05, {pone: v => v ? Math.round(v * 100) + ' %' : 'sin sonido', ayuda: 'Para que entre antes o se quede después, arrastra las orillas de su pieza en la pista Efectos'}) : null,
    lista('motivo', 'Motivo', d.motivo, [...(d.motivo ? [] : [['', 'elige uno']]), ...E.d.opciones.motivo]), escrito('razon', 'Por qué está aquí', d.razon, 'Qué se ve que la voz no dice')],
  texto: d => [escrito('texto', 'Texto', d.texto), lista('estilo', 'Estilo', d.estilo, E.d.opciones.estilo), altura(d)],
  gancho: d => [escrito('texto', 'Texto', d.texto, 'Lo que haría parar a alguien'), altura(d), h('p', {className: 'suave'}, 'Mientras está, no hay subtítulos.')],
  efecto: d => [lista('tipo', 'Tipo', d.tipo, E.d.opciones.efecto), rango('volumen', 'Volumen', d.volumen, 0, 1, .05)],
  musica: d => [musica(d.archivo), rango('volumen', 'Volumen', d.volumen, 0, 1, .01)],
  capa: d => [h('p', {className: 'suave'}, d.archivo)],
  faltante: d => [escrito('que', 'Qué toma falta', d.que), h('p', {className: 'suave'}, 'Al poner una toma encima, el aviso se quita solo.')],
  sub: d => [h('p', {}, d.texto)],
};
const altura = d => rango('y', 'Altura', d.y, 0, E.d.linea.alto - 100, 5, {pone: v => Math.round(v) + ' px', ayuda: 'También arrastrando el texto sobre la imagen',
  alMover: v => { const t = E.d.linea.dibujo.find(q => q.tipo === E.sel.tipo && q.n === E.sel.n); vivo(() => { for (const z of t.trazos) z.base += v - d.y; d.y = v; }); }});
const musica = actual => lista('musica', 'Música', actual || '', [['', E.d.musicas.length ? 'sin música' : 'no hay archivos en marca/musica'], ...E.d.musicas], v => v ? hacer(E.d.linea.musica ? 'propiedades' : 'agregar',
  E.d.linea.musica ? {tipo: 'musica', cambios: {archivo: v}} : {tipo: 'musica', archivo: v}) : hacer('quitar', {tipo: 'musica'}));

function delReel() {
  const p = E.d.plan, L = E.d.linea;
  return [h('h3', {}, 'Reel'), lista('tipografia', 'Letra', L.tipografia, E.d.tipografias, v => cambiar({tipografia: v})),
    casilla('subtitulos', 'Subtítulos', p.subtitulos !== false, si => cambiar({subtitulos: si ? null : false})),
    rango('pausa_maxima', 'Acortar pausas de más de', p.pausa_maxima ?? .45, 0, 1.5, .05, {pone: v => v ? v.toFixed(2) + ' s' : 'no acortar'}),
    rango('aire', 'Aire después de cada frase', p.aire ?? .25, 0, 1, .05, {pone: v => v.toFixed(2) + ' s'}), musica(L.musica?.archivo),
    h('p', {className: 'suave'}, 'Elige una pieza en la línea del tiempo, o haz clic en la imagen, para cambiarla.')];
}

let pintado = '';
function pintar(cuerpo) {
  const d = datosDe(E.sel), clave = d ? E.sel.tipo + E.sel.n : 'reel', foco = document.activeElement, campo = cuerpo.contains(foco) && foco.dataset.campo;
  if (campo && foco.tagName === 'TEXTAREA' && clave === pintado) return;  // está escribiendo
  pintado = clave;
  if (!E.d.linea) return cuerpo.replaceChildren(h('p', {className: 'suave'}, 'Sin plan que ajustar.'));
  if (!d) cuerpo.replaceChildren(...delReel());
  else {
    const t = E.sel.tipo, dura = d.inicio !== undefined ? `${reloj(d.inicio, 2)} a ${reloj(d.fin, 2)} · ${(d.fin - d.inicio).toFixed(2)} s` : d.en !== undefined ? reloj(d.en, 2) : '';
    cuerpo.replaceChildren(h('h3', {}, NOMBRE[t] + (t === 'corte' ? ` ${E.sel.n + 1}: ${d.clip}` : '')), dura ? h('p', {className: 'suave'}, dura) : '', ...CAMPOS[t](d).filter(Boolean),
      ...(t === 'sub' ? [] : [h('div', {className: 'pie-panel'}, t === 'corte' || t === 'broll' ? h('button', {onclick: dividir}, 'Dividir en el cursor') : null, h('button', {onclick: quitar}, 'Quitar'))]));
  }
  if (campo) cuerpo.querySelector(`[data-campo="${campo}"]`)?.focus();
}
on('escribir', () => { const e = $('#derecha textarea'); if (e) { e.focus(); e.select(); } });
export const inspector = {id: 'detalle', nombre: 'Ajustes', pintar, cuando: ['estado', 'seleccion']};
