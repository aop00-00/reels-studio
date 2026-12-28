// Dos videos lado a lado, con un solo control: para decidir entre borradores.
import {$, h, api, aviso, enlace, reloj} from './base.js';

export async function comparar() {
  let vs;
  try { vs = (await api('borradores')).videos; } catch (e) { return aviso(e.message, true); }
  if (vs.length < 2) return aviso('Solo hay un video. Cuando armes otro borrador, el anterior se guarda para compararlos');
  const d = $('#dialogo'), ruta = v => `${enlace('archivo', v.tipo, v.archivo)}?v=${v.version}`;
  const lados = [1, 0].map((n, k) => {  // el anterior a la izquierda y el nuevo a la derecha
    const video = h('video', {src: ruta(vs[n]), preload: 'auto', muted: k === 0});
    const oir = h('button', {title: 'Oír este', onclick: () => { lados.forEach(l => { l.video.muted = l.video !== video; l.oir.setAttribute('aria-pressed', !l.video.muted); }); }}, 'Oír');
    const cual = h('select', {'aria-label': 'Qué video', onchange: ev => { const t = lados[0].video.currentTime; parar(); video.src = ruta(vs[+ev.target.value]); video.onloadedmetadata = () => { video.currentTime = Math.min(t, video.duration); medir(); }; }}, ...vs.map((v, i) => h('option', {value: i, selected: i === n}, v.nombre)));
    oir.setAttribute('aria-pressed', k === 1);
    return {video, oir, caja: h('div', {}, h('div', {className: 'pie-panel'}, cual, oir), video)};
  });
  const [a, b] = lados.map(l => l.video), barra = h('input', {type: 'range', min: 0, max: 1, step: .01, value: 0, 'aria-label': 'Tiempo'}), dice = h('output', {}), boton = h('button', {className: 'fuerte', onclick: () => a.paused && b.paused ? seguir() : parar()}, '▶');
  const largo = () => Math.max(a.duration || 0, b.duration || 0), guia = () => (a.duration || 0) >= (b.duration || 0) ? a : b;
  const medir = () => { barra.max = largo(); pintar(); };
  const pintar = () => { const t = guia().currentTime; barra.value = t; dice.textContent = `${reloj(t)} / ${reloj(largo())}`; };
  const parar = () => { a.pause(); b.pause(); boton.textContent = '▶'; };
  const ir = t => { for (const v of [a, b]) v.currentTime = Math.min(t, v.duration || 0); pintar(); };
  const seguir = () => { if (guia().ended) ir(0); for (const v of [a, b]) if (!v.ended) v.play().catch(() => {}); boton.textContent = '⏸'; requestAnimationFrame(cuidar); };
  function cuidar() {
    if (!d.open || a.paused && b.paused) { boton.textContent = '▶'; return pintar(); }
    const g = guia(), o = g === a ? b : a;
    if (!o.paused && !o.ended && Math.abs(o.currentTime - g.currentTime) > .1) o.currentTime = g.currentTime;
    pintar();
    requestAnimationFrame(cuidar);
  }
  barra.oninput = () => { parar(); ir(+barra.value); };
  a.addEventListener('loadedmetadata', medir);
  b.addEventListener('loadedmetadata', medir);
  d.replaceChildren(h('h3', {style: {marginTop: 0}}, 'Comparar'), h('div', {className: 'comparar'}, ...lados.map(l => l.caja)), h('div', {className: 'mando'}, boton, barra, dice), h('div', {className: 'pie'}, h('button', {onclick: () => d.close()}, 'Cerrar')));
  if (!d.open) d.showModal();
}
