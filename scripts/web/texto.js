// Editar leyendo: el texto del Reel, con lo quitado tachado, y las frases de todas las tomas para armarlo.
import {E, $, h, on, emitir, aviso, ir, elegir, reloj} from './base.js';
import {hacer, encolar} from './editar.js';
import {sonar, tocar} from './visor.js';

const SIGNOS = /^[.,;:!?¡¿…"()«»“”\s]+|[.,;:!?¡¿…"()«»“”\s]+$/g;
const abiertas = new Set();
let plano = [], marca = null, corrige = false;  // plano: las palabras visibles en orden; marca: [desde, hasta] dentro de él
const palabrasDe = clip => E.d.tomas.find(t => t.archivo === clip)?.palabras || [];

// ---------- texto del Reel ----------

function pintarTexto(cuerpo) {
  const L = E.d.linea;
  plano = [];
  if (!L) return cuerpo.replaceChildren(h('p', {className: 'suave'}, 'Cuando haya un plan, aquí se lee y se edita lo que se dice. Para empezar, elige frases en Tomas.'));
  const parrafos = [];
  let p = null;
  L.guion.forEach((b, n) => {
    const seguido = b.fuera ? b.sigue || parrafos.length && n === L.guion.length - 1 : L.guion[n - 1]?.sigue;
    if (!p || !seguido && !b.fuera) parrafos.push(p = h('p', {className: 'dicho'}, b.fuera ? '' : h('button', {className: 'plano-b', title: b.clip, onclick: () => { elegir({tipo: 'corte', n: b.corte}); }}, String(b.corte + 1))));
    const clave = `${b.clip}|${b.palabras[0]?.[0]}`;
    if (b.fuera && b.palabras.length > (b.sigue ? 30 : 8) && !abiertas.has(clave)) {
      p.append(h('button', {className: 'plano-b', title: b.palabras.slice(0, 60).map(w => w[2]).join(' '), onclick: () => { abiertas.add(clave); emitir('texto'); }}, `… ${b.palabras.length} palabras sin usar`), ' ');
      return;
    }
    for (const w of b.palabras) {
      const tapada = !b.fuera && L.broll.some(q => (w[3] + w[4]) / 2 >= q.inicio && (w[3] + w[4]) / 2 < q.fin);
      const e = h('span', {className: 'w' + (b.fuera ? ' fuera' : '') + (tapada ? ' tapada' : ''), 'data-k': plano.length, title: b.fuera ? 'Quitado. Clic para recuperarlo' : null}, w[2]);
      plano.push({b, w, e});
      p.append(e, ' ');
    }
  });
  cuerpo.replaceChildren(h('div', {id: 'barra-texto'}), ...parrafos, h('p', {className: 'suave'}, 'Subrayado en verde: ahí se ve B-roll. El número lleva al corte.'));
  barra();
  marcarAhora();
}

/** Lo elegido, como lo entiende el programa: trozos por corte y, si solo hay tachado, ese trozo. */
function rangos() {
  if (!marca) return {rangos: [], fuera: null};
  const [a, z] = [Math.min(...marca), Math.max(...marca)], out = [], fuera = [];
  for (const {b, w} of plano.slice(a, z + 1)) {
    const lista = b.fuera ? fuera : out, ult = lista.at(-1);
    if (ult?.b === b) ult.a = w[0] + w[1] - 1; else lista.push({b, corte: b.corte, de: w[0], a: w[0] + w[1] - 1});
  }
  const uno = !out.length && fuera.length === 1 ? fuera[0] : null;
  return {rangos: out.map(({corte, de, a}) => ({corte, de, a})), clip: out[0]?.b.clip, fuera: uno && {clip: uno.b.clip, lugar: uno.b.lugar, de: uno.de, a: uno.a}};
}

function barra() {
  const b = $('#barra-texto');
  if (!b) return;
  for (const [k, q] of plano.entries()) q.e.classList.toggle('marcada', !!marca && k >= Math.min(...marca) && k <= Math.max(...marca));
  if (!marca) return b.replaceChildren(h('span', {className: 'suave'}, 'Elige palabras y quítalas con Supr. Lo tachado vuelve con un clic.'));
  const r = rangos(), n = Math.abs(marca[1] - marca[0]) + 1, uno = r.rangos.length === 1 && n <= 8 ? r.rangos[0] : null;
  if (corrige && uno) {
    const mal = palabrasDe(r.clip).slice(uno.de, uno.a + 1).map(w => w[0]).join(' ').replace(SIGNOS, ''), dice = plano.slice(Math.min(...marca), Math.max(...marca) + 1).map(q => q.w[2]).join(' ').replace(SIGNOS, '');
    const caja = h('input', {value: dice, 'aria-label': 'Cómo se escribe'});
    b.replaceChildren(h('form', {onsubmit: ev => { ev.preventDefault(); corrige = false; hacer('corregir', {mal, bien: caja.value}); }}, caja, h('button', {className: 'fuerte'}, 'Corregir'),
      h('button', {type: 'button', onclick: () => { corrige = false; barra(); }}, 'Cancelar')), h('span', {className: 'suave'}, `Cambia los subtítulos en todo el Reel, no la voz. Se oyó «${mal}».`));
    caja.focus(); caja.select();
    return;
  }
  b.replaceChildren(...[r.rangos.length ? h('button', {onclick: () => hacer('quitar_palabras', {rangos: r.rangos})}, `Quitar ${n === 1 ? 'la palabra' : n + ' palabras'}`) : null,
    r.fuera ? h('button', {onclick: () => hacer('recuperar', r.fuera)}, 'Recuperar') : null, uno ? h('button', {onclick: () => { corrige = true; barra(); }}, 'Corregir') : null,
    h('button', {onclick: () => { ponerMarca(null); }}, 'Soltar')].filter(Boolean));
}

function ponerMarca(m) {
  marca = m;
  corrige = false;
  const r = rangos();
  elegir(m ? {tipo: 'palabras', rangos: r.rangos, fuera: r.fuera} : null);
  barra();
}

document.addEventListener('pointerdown', ev => {
  const w = ev.target.closest?.('.w');
  if (!w || ev.button) return;
  ev.preventDefault();
  document.activeElement?.blur?.();
  if (E.tocando) tocar(false);
  const k = +w.dataset.k, desde = ev.shiftKey && marca ? marca[0] : k;
  let hasta = k;
  ponerMarca([desde, k]);
  const mover = e => { const q = document.elementFromPoint(e.clientX, e.clientY)?.closest('.w'); if (q && +q.dataset.k !== hasta) { hasta = +q.dataset.k; marca = [desde, hasta]; barra(); } };
  const fin = () => {
    document.removeEventListener('pointermove', mover);
    document.removeEventListener('pointerup', fin);
    const {b, w: palabra} = plano[k];
    if (desde === hasta && b.fuera) return hacer('recuperar', {clip: b.clip, lugar: b.lugar, de: b.palabras[0][0], a: b.palabras.at(-1)[0]});
    if (!b.fuera) ir(palabra[3] + .01);
    ponerMarca([desde, hasta]);
  };
  document.addEventListener('pointermove', mover);
  document.addEventListener('pointerup', fin);
});

let ahora = null;
function marcarAhora() {
  const q = plano.find(x => !x.b.fuera && E.t >= x.w[3] && E.t < x.w[4]);
  if (q?.e === ahora) return;
  ahora?.classList.remove('ahora');
  ahora = q?.e || null;
  ahora?.classList.add('ahora');
  if (E.tocando) ahora?.scrollIntoView({block: 'nearest'});
}
on('tiempo', marcarAhora);
on('estado', () => { marca = null; corrige = false; });
on('seleccion', () => { if (marca && E.sel?.tipo !== 'palabras') { marca = null; barra(); } });

// ---------- tomas ----------

let elegidas = [], filtro = '', suena = null;
const trozo = f => ({clip: f.clip, desde: Math.max(0, f.inicio - .05), hasta: f.fin + .12});
const pedazo = ({clip, de, a}) => ({clip, de, a});

async function escuchar(ks) {
  if (suena) { suena = null; sonar([]); return emitir('tomas'); }
  suena = ks[0];
  emitir('tomas');
  await sonar(ks.map(k => trozo(E.d.frases[k])), i => { suena = i < 0 ? null : ks[i]; emitir('tomas'); });
}

function enUso() {
  const usadas = new Set((E.d.linea?.guion || []).filter(b => !b.fuera).flatMap(b => b.palabras.flatMap(w => Array.from({length: w[1]}, (_, i) => `${b.clip}|${w[0] + i}`))));
  return E.d.frases.map(f => { let n = 0; for (let k = f.de; k <= f.a; k++) n += usadas.has(`${f.clip}|${k}`); return n / (f.a - f.de + 1) > .6; });
}

function pintarTomas(cuerpo) {
  const fs = E.d.frases, uso = enUso(), sin = E.d.tomas.filter(t => !t.palabras);
  elegidas = elegidas.filter(k => k < fs.length);
  if (!E.d.tomas.length) return cuerpo.replaceChildren(h('p', {className: 'suave'}, 'El proyecto no tiene tomas en original/.'));
  const fila = (k, grupo) => {
    const f = fs[k], n = elegidas.indexOf(k), vieja = grupo && !uso[k] && grupo.find(q => uso[q]);
    return h('div', {className: 'frase' + (uso[k] ? ' usada' : '') + (suena === k ? ' suena' : '')},
      h('button', {className: 'orden' + (n >= 0 ? ' si' : ''), title: n >= 0 ? 'Quitar de la lista' : 'Agregar a la lista', 'aria-label': 'Elegir la frase', onclick: () => { if (n >= 0) elegidas.splice(n, 1); else elegidas.push(k); emitir('tomas'); }}, n >= 0 ? String(n + 1) : '+'),
      h('div', {}, h('p', {}, f.texto), h('span', {className: 'suave'}, `${f.clip} ${reloj(f.inicio)} · ${(f.fin - f.inicio).toFixed(1)} s${uso[k] ? ' · en el Reel' : ''}`),
        vieja !== undefined && vieja !== null && vieja !== false ? h('button', {title: 'Pone esta en lugar de la que está en el Reel', onclick: () => hacer('cambiar_frase', {vieja: pedazo(fs[vieja]), nueva: pedazo(f)})}, 'Usar esta') : null),
      h('button', {className: 'plano-b', title: 'Escuchar', 'aria-label': 'Escuchar', onclick: () => escuchar([k])}, suena === k ? '■' : '▶'));
  };
  const pasa = k => !filtro || fs[k].texto.toLowerCase().includes(filtro.toLowerCase()), grupos = E.d.repetidas.filter(g => g.some(pasa));
  const foco = document.activeElement?.id === 'filtro', dura = elegidas.reduce((s, k) => s + fs[k].fin - fs[k].inicio, 0), lista = () => elegidas.map(k => pedazo(fs[k]));
  const poner = async (op, datos) => { if (await (op === 'empezar' ? encolar({op, datos}, 'nuevo') : hacer(op, datos))) { elegidas = []; emitir('tomas'); } };
  cuerpo.replaceChildren(
    h('input', {id: 'filtro', placeholder: 'Buscar en lo que dijiste', value: filtro, style: {width: '100%', marginBottom: '8px'}, oninput: ev => { filtro = ev.target.value; emitir('tomas'); }}),
    sin.length ? h('p', {className: 'malo'}, `Sin transcribir: ${sin.map(t => t.archivo).join(', ')}. Pídele a Claude que las transcriba.`) : '',
    ...(grupos.length ? [h('h3', {}, 'Dichas más de una vez'), ...grupos.map(g => h('div', {className: 'grupo'}, ...g.map(k => fila(k, g))))] : []),
    ...E.d.tomas.filter(t => t.palabras).flatMap(t => { const ks = fs.map((f, k) => k).filter(k => fs[k].clip === t.archivo && pasa(k)); return ks.length ? [h('h3', {}, t.archivo), ...ks.map(k => fila(k))] : []; }),
    elegidas.length ? h('div', {id: 'elegidas'}, h('div', {className: 'suave'}, `${elegidas.length} frase${elegidas.length > 1 ? 's' : ''} en orden · ${dura.toFixed(1)} s`),
      h('div', {}, h('button', {onclick: () => escuchar(elegidas)}, suena !== null ? '■ Parar' : '▶ En orden'), h('button', {onclick: () => { elegidas = []; emitir('tomas'); }}, 'Limpiar')),
      h('div', {}, ...(E.d.linea ? [h('button', {className: 'fuerte', onclick: () => poner('montar', {frases: lista(), final: true})}, 'Agregar al final'), h('button', {title: 'Los cortes pasan a ser solo estas frases', onclick: () => poner('montar', {frases: lista()})}, 'Rehacer con estas')]
        : ['vertical', 'horizontal'].map(formato => h('button', {className: 'fuerte', onclick: () => poner('empezar', {formato, frases: lista()})}, `Empezar ${formato}`))))) : '');
  if (foco) { const e = $('#filtro'); e.focus(); e.setSelectionRange(filtro.length, filtro.length); }
}

export const texto = {id: 'texto', nombre: 'Texto', pintar: pintarTexto, cuando: ['estado', 'texto']};
export const tomas = {id: 'tomas', nombre: 'Tomas', pintar: pintarTomas, cuando: ['estado', 'tomas'], cuenta: () => E.d.repetidas.length};
export {aviso};
