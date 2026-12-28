"""Las tomas partidas en frases, y cuáles son la misma idea dicha otra vez."""
import difflib
from collections import Counter

from comun import clips, existente, fallo, leer
from montaje import nucleo

PARECIDO, MINIMAS = 0.65, 4  # qué tan iguales y de cuántas palabras, para sospechar que es la misma frase
SILENCIO = 0.9  # segundos: sin puntuación, una pausa así también separa frases


def partir(ws):
    """[(primera palabra, última)] de cada frase."""
    out, de = [], 0
    for k, w in enumerate(ws):
        ultima = k + 1 == len(ws)
        if ultima or w["t"].rstrip("\"»”)")[-1:] in ".?!…" or ws[k + 1]["i"] - w["f"] > SILENCIO:
            out.append((de, k))
            de = k + 1
    return out


def parecido(a, b):
    """0 a 1. Cuenta tanto el orden de las palabras como cuáles son: al repetir, uno las cambia de lugar."""
    sa, sb = set(a), set(b)
    comun = 2 * len(sa & sb) / (len(sa) + len(sb))
    if comun >= PARECIDO:
        return comun
    tope = 2 * sum((Counter(a) & Counter(b)).values()) / (len(a) + len(b))  # el orden nunca puede dar más que esto
    return difflib.SequenceMatcher(None, a, b, False).ratio() if tope >= PARECIDO else 0.0


def repetidas(frases):
    """Grupos de posiciones de 'frases' (listas de palabras) que dicen lo mismo."""
    nuc = [[n for n in map(nucleo, f) if n] for f in frases]
    grupo = list(range(len(nuc)))
    for j, b in enumerate(nuc):
        for i, a in enumerate(nuc[:j]):
            if min(len(a), len(b)) >= MINIMAS and parecido(a, b) >= PARECIDO:
                viejo, nuevo = grupo[j], grupo[i]
                grupo = [nuevo if g == viejo else g for g in grupo]
    juntas = {}
    for k, g in enumerate(grupo):
        juntas.setdefault(g, []).append(k)
    return [ks for ks in juntas.values() if len(ks) > 1]


def de_tomas(tomas):
    """tomas: {archivo: palabras}. Devuelve las frases de todas y los grupos repetidos, como posiciones de esa lista."""
    fs = [{"clip": c, "de": a, "a": z, "inicio": ws[a]["i"], "fin": ws[z]["f"], "texto": " ".join(w["t"] for w in ws[a:z + 1])}
          for c, ws in tomas.items() for a, z in partir(ws)]
    return fs, repetidas([f["texto"].split() for f in fs])


def leer_tomas(p):
    out = {}
    for f in clips(p):
        pj = p / "trabajo" / f"{f.stem}.palabras.json"
        if pj.is_file():
            out[f.name] = leer(pj)
    return out


def mostrar(a):
    fs, grupos = de_tomas(leer_tomas(existente(a.nombre)))
    if not fs:
        fallo(f"no hay transcripción; ejecuta ./reel transcribir {a.nombre}")
    for n, g in enumerate(grupos, 1):
        print(f"\nIdea {n}, dicha {len(g)} veces:")
        for k in g:
            print(f"  {fs[k]['clip']} {fs[k]['inicio']:.2f}-{fs[k]['fin']:.2f} s  «{fs[k]['texto']}»")
    print(f"\n{len(fs)} frases, {len(grupos)} idea(s) repetida(s). Es una sospecha: escucha antes de elegir.")


def registrar(s):
    x = s.add_parser("repetidas", help="frases dichas más de una vez, para elegir la mejor toma")
    x.add_argument("nombre")
    x.set_defaults(f=mostrar)
