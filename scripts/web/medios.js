// Panel de medios: lo que ya está en el proyecto, la biblioteca de tomas y fotos con licencia libre.
import {E, $, h, emitir, api, aviso, cuadro, enlace, datosDe, cargar} from './base.js';
import {hacer, agregar, arrastraMedio} from './editar.js';

let donde = 'proyecto', ocupado = '';
const bib = {texto: '', resultados: null, avisos: []}, fot = {consulta: '', persona: '', grupos: null, avisos: []};
const pinta = () => emitir('medios');

function dialogo(titulo, ...hijos) {
  const d = $('#dialogo');
  d.replaceChildren(h('h3', {style: {marginTop: 0}}, titulo), ...hijos);
  if (!d.open) d.showModal();
  return d;
}
const cerrar = () => h('button', {onclick: () => $('#dialogo').close()}, 'Cerrar');

/** Espera un trabajo largo con un letrero; devuelve null si falla. */
async function espera(letrero, f) {
  if (ocupado) { aviso('Espera a que termine lo anterior'); return null; }
  ocupado = letrero; pinta();
  try { return await f(); } catch (e) { aviso(e.message, true); return null; } finally { ocupado = ''; pinta(); }
}

/** Pone o cambia lo que ya está en recursos/. */
async function usar(m, cambia) {
  const listo = m.preparar ? await m.preparar() : m;
  if (!listo) return;
  if (cambia) hacer('reemplazar', {...cambia, archivo: listo.archivo, desde: listo.desde}); else agregar('broll', {archivo: listo.archivo, desde: listo.desde || 0});
}

function ficha(m, imagen, renglon, mirar) {
  const sel = E.sel?.tipo === 'broll' ? {...E.sel} : null, elegido = sel && datosDe(sel);
  return h('div', {className: 'medio', draggable: !m.apagado, title: m.titulo || m.archivo, ondragstart: ev => { ev.dataTransfer.setData('text/plain', m.archivo); ev.dataTransfer.effectAllowed = 'copy'; arrastraMedio(m); }, ondragend: () => arrastraMedio(null)},
    h('img', {alt: '', loading: 'lazy', draggable: false, src: imagen, onclick: mirar}), h('span', {className: 'corto'}, m.titulo || m.archivo), h('span', {className: 'suave'}, renglon),
    h('div', {}, h('button', {title: 'Ponerla en el cursor', disabled: !E.d.linea || m.apagado, onclick: () => usar(m)}, 'Poner'),
      elegido && elegido.archivo !== m.archivo && !m.apagado ? h('button', {title: `Usarla en lugar de ${elegido.archivo}`, onclick: () => usar(m, sel)}, 'Cambiar') : null));
}

// ---------- del proyecto ----------

function mirarPropio(m) {
  const v = m.foto ? h('img', {src: enlace('archivo', 'medio', m.archivo), className: 'grande'}) : h('video', {controls: true, muted: true, src: enlace('video', 'medio', m.archivo)});
  v.onerror = () => aviso('Aún se prepara la copia ligera: inténtalo en unos segundos');
  dialogo(m.archivo, v, h('div', {className: 'pie'}, h('button', {className: 'fuerte', disabled: !E.d.linea, onclick: () => { const desde = m.foto ? 0 : v.currentTime; $('#dialogo').close(); agregar('broll', {archivo: m.archivo, desde}); }},
    m.foto ? 'Poner en el cursor' : 'Poner desde el segundo que ves'), cerrar()));
}

function delProyecto() {
  const usos = {};
  for (const b of E.d.linea?.broll || []) usos[b.archivo] = (usos[b.archivo] || 0) + 1;
  return [h('p', {className: 'suave'}, E.d.medios.length ? 'Arrastra a la pista B-roll. Sobre otra toma, la cambia.' : 'No hay videos ni fotos en recursos/. Búscalos en tu biblioteca, o cópialos en esa carpeta.'),
    h('div', {className: 'medios'}, ...E.d.medios.map(m => m.error ? h('div', {className: 'medio malo', title: m.error}, m.archivo)
      : ficha(m, cuadro('medio', m.archivo, (m.dur || 0) * .3, 160), (m.foto ? 'foto' : m.dur.toFixed(1) + ' s') + (usos[m.archivo] ? ` · en uso${usos[m.archivo] > 1 ? ' ×' + usos[m.archivo] : ''}` : ''), () => mirarPropio(m))))];
}

// ---------- biblioteca ----------

async function traer(r, descargar = false) {
  const x = await espera('Copiando el tramo…', () => api('traer', {...r, descargar}));
  if (!x) return null;
  if (x.pregunta) {
    return new Promise(listo => {
      let si = false;
      const d = dialogo('Esa toma está en Google Drive', h('p', {}, x.pregunta), h('div', {className: 'pie'}, h('button', {className: 'fuerte', onclick: () => { si = true; $('#dialogo').close(); }}, 'Descargarla'), h('button', {onclick: () => $('#dialogo').close()}, 'No')));
      d.addEventListener('close', () => listo(si ? traer(r, true) : null), {once: true});
    });
  }
  await cargar();
  return x;
}

function deBiblioteca() {
  if (!E.d.biblioteca) return [h('p', {className: 'suave'}, 'Tu biblioteca está vacía. Dile a Claude en qué carpeta están tus tomas y que las analice.')];
  const buscar = async () => { const r = await espera('Buscando en tu biblioteca…', () => api('buscar', {texto: bib.texto})); if (r) { Object.assign(bib, r); pinta(); } };
  return [h('form', {className: 'busca', onsubmit: ev => { ev.preventDefault(); if (bib.texto.trim()) buscar(); }}, h('input', {id: 'busca-bib', placeholder: 'a man tying his shoes', value: bib.texto, oninput: ev => { bib.texto = ev.target.value; }}), h('button', {className: 'fuerte', disabled: !!ocupado}, 'Buscar')),
    h('p', {className: 'suave'}, 'Describe lo que se ve. En inglés acierta más. Siempre enseña lo más parecido, aunque esa toma no exista.'), ...bib.avisos.map(a => h('p', {className: 'suave'}, a)),
    bib.resultados ? h('div', {className: 'medios'}, ...bib.resultados.map(r => {
      const nombre = r.video.split('/').at(-1), m = {archivo: nombre, titulo: nombre, apagado: !r.ruta || !!ocupado, preparar: () => traer(r)};
      const img = `/mini?v=${encodeURIComponent(r.video)}&t=${Math.round(r.mejor * 1000)}`;
      return ficha(m, img, r.ruta ? `${r.inicio.toFixed(0)} a ${r.fin.toFixed(0)} s` : 'disco desconectado', () => dialogo(nombre, h('img', {src: img, className: 'grande'}), h('div', {className: 'pie'}, cerrar())));
    })) : null, bib.resultados ? h('p', {className: 'suave'}, 'Se guardan como tomas tuyas. Si alguna no la grabaste tú, pídele a Claude que la traiga con su crédito.') : null];
}

// ---------- fotos ----------

function confirmar(f, persona) {
  return new Promise(listo => {
    let si = false;
    const d = dialogo(`¿Es ${persona}?`, h('img', {src: enlace('archivo', 'foto', f.mini), className: 'grande'}), h('p', {}, f.titulo), h('p', {className: 'suave'}, `${f.autor || 'Autor sin dato'} · ${f.fecha || 'sin fecha'} · ${f.licencia} · ${f.ancho}x${f.alto}`),
      f.via?.length === 1 && f.via[0] === 'texto' ? h('p', {className: 'malo'}, 'Solo coincide por texto: puede ser otra persona. Mírala bien.') : null,
      f.tipo_licencia === 'compartir-igual' ? h('p', {className: 'suave'}, 'Esta licencia pide compartir tu video con la misma licencia. Si hay otra parecida, mejor esa.') : null,
      h('div', {className: 'pie'}, h('button', {className: 'fuerte', onclick: () => { si = true; $('#dialogo').close(); }}, 'Sí, usarla'), h('button', {onclick: () => $('#dialogo').close()}, 'No')));
    d.addEventListener('close', () => listo(si), {once: true});
  });
}

async function bajarFoto(f, persona) {
  if (f.ya) return {archivo: f.ya};
  if (!await confirmar(f, persona)) return null;
  const x = await espera('Descargando la foto…', () => api('elegir', {numero: f.numero, confirmada: true}));
  if (!x) return null;
  for (const a of x.avisos) aviso(a, false, 9);
  f.ya = x.archivo;
  await cargar();
  return x;
}

function deInternet() {
  if (!fot.grupos) { fot.grupos = []; api('fotos').then(r => { Object.assign(fot, r); pinta(); }).catch(e => aviso(e.message, true)); }
  const buscar = async () => { const r = await espera('Buscando fotos libres. Puede tardar un par de minutos…', () => api('fotos', {consulta: fot.consulta, persona: fot.persona})); if (r) { Object.assign(fot, r); pinta(); } };
  const campo = (id, nombre, ayuda) => h('input', {id: 'busca-' + id, placeholder: ayuda, 'aria-label': nombre, value: fot[id], oninput: ev => { fot[id] = ev.target.value; }});
  return [h('form', {className: 'busca', onsubmit: ev => { ev.preventDefault(); if ((fot.persona + fot.consulta).trim()) buscar(); }}, campo('persona', 'Persona', 'Kobe Bryant'), campo('consulta', 'Detalle', '2008 olympics'), h('button', {className: 'fuerte', disabled: !!ocupado}, 'Buscar')),
    h('p', {className: 'suave'}, 'Primero la persona y luego el detalle, en inglés. Solo fotos con licencia libre, de Commons y Openverse; el crédito se guarda solo.'), ...fot.avisos.map(a => h('p', {className: 'suave'}, a)),
    ...fot.grupos.flatMap(g => [h('h3', {}, g.consulta), h('div', {className: 'medios'}, ...g.fotos.map(f => ficha({archivo: f.ya || f.titulo, titulo: f.titulo, apagado: !!ocupado, preparar: () => bajarFoto(f, g.consulta)}, enlace('archivo', 'foto', f.mini),
      f.ya ? 'ya en el proyecto' : f.licencia, () => bajarFoto(f, g.consulta))))])];
}

function pintar(cuerpo) {
  const foco = document.activeElement?.id;
  const modos = [['proyecto', 'Del proyecto'], ['biblioteca', 'Mi biblioteca'], ['fotos', 'Fotos libres']];
  cuerpo.replaceChildren(h('div', {className: 'modos'}, ...modos.map(([k, n]) => h('button', {'aria-pressed': donde === k, onclick: () => { donde = k; pinta(); }}, n))),
    ocupado ? h('p', {className: 'ocupado'}, ocupado) : '', ...({proyecto: delProyecto, biblioteca: deBiblioteca, fotos: deInternet}[donde]()).filter(Boolean));
  if (foco?.startsWith('busca-')) $('#' + foco)?.focus();
}
export const medios = {id: 'medios', nombre: 'Medios', pintar, cuando: ['estado', 'seleccion', 'medios']};
