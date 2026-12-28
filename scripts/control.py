"""Control editorial: busca problemas medibles en un proyecto. Los umbrales son guías, no una calificación."""
import re, sys
from urllib.parse import urlparse

from comun import FPS, IMAGEN, RAIZ, existente, fallo, leer
import montaje, portada

MOTIVOS = ("mostrar", "probar", "contrastar", "respirar")
ALCANCE, LIMITE = 180, 1200  # segundos: lo que Instagram recomienda a quien no te sigue y lo que deja subir (dic 2026)
AJENAS = ("commons", "openverse", "usuario")  # "usuario": la entregó el usuario, no necesariamente la tomó él


class Informe:
    def __init__(self):
        self.filas, self.omitido = [], []

    def error(self, tema, msg):
        self.filas.append(("ERROR", tema, msg))

    def aviso(self, tema, msg):
        self.filas.append(("AVISO", tema, msg))

    def omitir(self, msg):
        if msg not in self.omitido:
            self.omitido.append(msg)


# ---------- lectura tolerante ----------

def cargar(f, tipo, inf, obligatorio=False):
    if not f.is_file():
        if obligatorio:
            fallo(f"falta {f.name} (ver CLAUDE.md)")
        return None
    try:
        d = leer(f)
        if isinstance(d, tipo):
            return d
        fallo(f"{f.name} no tiene la estructura esperada")
    except SystemExit as e:
        if obligatorio:
            raise
        inf.error("archivos", motivo(e))
    return None


def motivo(e):
    return str(e).removeprefix("ERROR: ")


def num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def primero(d, *claves):
    return next((num(d[k]) for k in claves if num(d.get(k)) is not None), None)


def fichas(d, *claves):
    """Primera lista de diccionarios que exista con alguno de esos nombres; None si no hay."""
    for k in claves:
        if isinstance(d.get(k), list):
            return [x for x in d[k] if isinstance(x, dict)]
    return None


def rango(d):
    """(inicio, fin) en segundos del Reel de un elemento de linea.json; None si no se entiende."""
    i = primero(d, "inicio", "i")
    f = primero(d, "fin", "f", "hasta")
    if f is None and i is not None:
        dur = primero(d, "duracion", "dur")
        f = None if dur is None else i + dur
    return None if i is None or f is None else (i, f)


def caja(d):
    """(x0, y0, x1, y1) en píxeles si el elemento la trae."""
    c = d.get("caja")
    if isinstance(c, list) and len(c) == 4 and all(num(v) is not None for v in c):
        return tuple(map(float, c))
    c = c if isinstance(c, dict) else d
    x, y = primero(c, "x0", "x"), primero(c, "y0", "y")
    x1, y1 = primero(c, "x1"), primero(c, "y1")
    an, al = primero(c, "ancho", "w"), primero(c, "alto", "h")
    if x is not None and y is not None:
        x1 = x1 if x1 is not None else None if an is None else x + an
        y1 = y1 if y1 is not None else None if al is None else y + al
        if x1 is not None and y1 is not None:
            return x, y, x1, y1
    return None


# ---------- línea de tiempo ----------

class Linea:
    """Reúne plan.json, transcripción y la línea de tiempo del montaje en segundos del Reel final."""

    def __init__(self, p, plan, inf):
        self.p, self.plan, self.inf = p, plan, inf
        self.creditos = {**(cargar(RAIZ / "marca/musica/creditos.json", dict, inf) or {}),
                         **(cargar(p / "recursos/creditos.json", dict, inf) or {})}
        self.datos = cargar(p / "datos.json", list, inf)
        self.fuente, self.segmentos, self.palabras, self.no_arma = {}, [], [], None
        mont, ts = self._montaje()
        self.linea = mont
        self.avisos = mont.get("avisos", [])
        self._cortes(ts)
        self.dur = (primero(mont, "duracion", "dur", "total") or 0) or (self.segmentos[-1]["f"] if self.segmentos else 0)
        if not self.dur:
            fallo(self.no_arma or "no pude calcular la duración del Reel")
        self.broll = self._broll(mont)
        self.textos = self._textos(mont)
        self.subs = [{"i": r[0], "f": r[1], "texto": s.get("texto", ""), "caja": caja(s)}
                     for s in fichas(mont, "subtitulos") or [] if (r := rango(s))]
        self.tomas = self._tomas()

    def _cortes(self, ts):
        """Los tramos del render, para que los tiempos coincidan."""
        for c in self.plan["cortes"]:
            stem = str(c["clip"]).rsplit(".", 1)[0]
            if stem not in self.fuente:
                pal = cargar(self.p / "trabajo" / f"{stem}.palabras.json", list, self.inf)
                self.fuente[stem] = [w for w in pal or [] if isinstance(w, dict) and {"t", "i", "f"} <= w.keys()]
                if pal is None:
                    self.inf.omitir(f"palabras de {c['clip']}: falta transcribir; no revisé cortes de palabra ni silencios")
        try:
            ts = ts or montaje.tramos(self.plan, self.p)
            self.palabras = montaje.palabras(ts, self.plan)
        except SystemExit:
            return  # _montaje falló por lo mismo y lo explica
        base = 0.0
        for t in ts:
            dur = t["cuadros"] / FPS
            self.segmentos.append({"i": base, "f": base + dur, "clip": t["clip"], "ini": t["i"], "camara": True,
                                   "encuadre": (t.get("zoom", 1), t.get("x", 0.5), t.get("y", 0.5))})
            base += dur

    def _montaje(self):
        """La misma línea de tiempo que usa el render (formato de linea.json), recalculada: nunca está atrasada."""
        try:
            r = montaje.resolver(self.p, self.plan, montaje.usar_formato(self.plan))
            return montaje.linea(r, self.p.name, False, ""), r["ts"]
        except SystemExit as e:
            self.no_arma = motivo(e)
        self.inf.omitir("tiempos y cajas exactos del montaje: el plan aún no se puede armar; usé los del plan")
        return {}, None

    def tiempo(self, v, que, desde=0.0, final=False):
        """Segundos de un número o de {"frase": ..., "ocurrencia": n}."""
        if num(v) is not None:
            return float(v)
        if not isinstance(v, dict) or not v.get("frase"):
            self.inf.error("tiempos", f"{que}: falta un tiempo válido (segundos o frase)")
            return None
        if not self.palabras:
            self.inf.omitir(f"{que}: usa una frase y no hay palabras transcritas para ubicarla")
            return None
        try:
            return montaje.momento(v, self.palabras, que, int(final), desde)
        except SystemExit as e:
            self.inf.error("tiempos", motivo(e))
            return None

    def _rango_plan(self, b, que):
        i = self.tiempo(b.get("inicio"), que)
        if i is None:
            return None
        if num(b.get("duracion")) is not None:
            return i, i + float(b["duracion"])
        f = self.tiempo(b.get("hasta"), f"{que} (final)", i, True)
        return None if f is None else (i, f)

    def _mezclar(self, clave, mont, etiqueta):
        """Elementos del plan con sus tiempos; manda el montaje si se pudo calcular."""
        plan = fichas(self.plan, clave) or []
        real = fichas(mont, clave)
        campo = "archivo" if clave == "broll" else "texto"
        def nombre(d):
            return re.split(r"[\\/]", str(d.get(campo) or ""))[-1]
        def orden(d):
            return num(d.get("inicio")) or 0
        salida, usados = [], set()
        for n, b in enumerate(plan, 1):
            que, r, extra = f"{etiqueta} {n} ({nombre(b)})", None, {}
            for k, x in enumerate(real or []):
                if k not in usados and nombre(x) == nombre(b) and rango(x):
                    usados.add(k)
                    r, extra = rango(x), x
                    break
            r = r or self._rango_plan(b, que)
            if not r:
                continue
            if r[1] - r[0] <= 0:
                self.inf.error("tiempos", f"{que}: duración inválida ({r[0]:.2f}-{r[1]:.2f} s)")
                continue
            if r[0] >= self.dur or r[0] < 0:
                self.inf.error("tiempos", f"{que}: empieza en {r[0]:.2f} s y el Reel va de 0 a {self.dur:.2f} s")
                continue
            if r[1] > self.dur + 0.05:
                self.inf.aviso("tiempos", f"{que}: termina en {r[1]:.2f} s y el Reel dura {self.dur:.2f} s")
            salida.append({**b, **({"texto": " ".join(str(b["texto"]).split())} if "texto" in b else {}), "que": que, "nombre": nombre(b), "i": r[0], "f": min(r[1], self.dur), "caja": caja(extra)})
        return sorted(salida, key=lambda d: d["i"])

    def _broll(self, mont):
        out = self._mezclar("broll", mont, "B-roll")
        for b in out:
            b["ruta"] = next((d / b["archivo"] for d in (self.p / "recursos", RAIZ / "marca") if (d / b["archivo"]).is_file()), None)
            b["foto"] = any(b["nombre"].lower().endswith(e) for e in IMAGEN)
            if not b["ruta"]:
                self.inf.error("archivos", f"{b['que']}: el archivo no está en recursos/ ni en marca/")
        return out

    def _textos(self, mont):
        out = self._mezclar("textos", mont, "texto")
        g, real = self.plan.get("gancho"), mont.get("gancho") or {}
        if isinstance(g, dict) and g.get("texto"):
            out.insert(0, {"texto": g["texto"], "que": "texto del gancho", "i": 0.0, "caja": caja(real),
                           "f": min(self.dur, num(real.get("fin")) or num(g.get("hasta")) or 3), "gancho": True})
        return out

    def _tomas(self):
        """Lo que se ve, en orden. El B-roll posterior en la lista tapa al anterior."""
        def visible(t):
            b = next((b for b in reversed(self.broll) if b["i"] - 0.001 <= t < b["f"] - 0.001), None)
            return b or next((s for s in self.segmentos if s["i"] - 0.001 <= t < s["f"] - 0.001), None)
        marcas = sorted({0.0, self.dur, *(x[k] for x in self.broll + self.segmentos for k in ("i", "f"))})
        out = []
        for a, b in zip(marcas, marcas[1:]):
            if b - a < 0.5 / FPS or not (v := visible(a)):
                continue
            ant = out[-1] if out else None
            mismo = ant and ant["camara"] and v.get("camara") and (v["clip"], v["encuadre"]) == (ant["v"]["clip"], ant["v"]["encuadre"])
            salto = v["ini"] - ant["v"]["ini"] - (v["i"] - ant["v"]["i"]) if mismo else 0
            if ant and (ant["v"] is v or mismo and abs(salto) < 0.05):
                ant["f"] = b
            else:  # salto: segundos de toma que faltan entre dos planos con el mismo encuadre
                out.append({"i": a, "f": b, "v": v, "camara": bool(v.get("camara")), "salto": salto})
        return out


# ---------- revisiones ----------

def aviso_duracion(dur):
    if dur > ALCANCE:
        return f"dura {dur:.0f} s; Instagram no recomienda a gente nueva los Reels de más de {ALCANCE // 60} minutos"


def r_duracion(l, inf):
    if aviso := aviso_duracion(l.dur):
        inf.aviso("duración", aviso)


def lapso(d):
    return f"{d['i']:.1f}-{d['f']:.1f} s"


def r_gancho(l, inf):
    tapa = [b["que"] for b in l.broll if b["i"] < 0.1]
    for c in fichas(l.plan, "capas") or []:  # .webm y .png suelen ser transparentes
        if re.search(r"\.(jpe?g|webp|mp4|mov|mkv|m4v)$", str(c.get("archivo", "")).lower()) and (num(c.get("inicio")) or 0) < 0.1:
            tapa.append(f"capa {c['archivo']}")
    if tapa:
        inf.error("gancho", f"la primera imagen (0.0 s) es {tapa[0]}, no tú a cámara")
    elif l.broll and l.broll[0]["i"] < 1.5:
        inf.aviso("gancho", f"sales a cámara solo {l.broll[0]['i']:.1f} s antes del primer B-roll")
    inf.omitir("que la persona del primer cuadro seas tú: eso se comprueba mirando la hoja, no se mide")
    if l.palabras and l.palabras[0]["i"] > 0.6:
        inf.aviso("gancho", f"la primera palabra se oye en {l.palabras[0]['i']:.2f} s; recorta el arranque")
    elif not l.palabras:
        inf.omitir("en qué segundo empieza la voz: no hay palabras transcritas en los cortes")


def r_repetidos(l, inf):
    for n, b in enumerate(l.broll):
        for a in l.broll[:n]:
            if a["nombre"] != b["nombre"]:
                continue
            if b["foto"]:
                inf.aviso("repetición", f"la foto {b['nombre']} sale en {lapso(a)} y otra vez en {lapso(b)}")
                continue
            x, y = num(a.get("desde")) or 0, num(b.get("desde")) or 0
            comun = min(x + a["f"] - a["i"], y + b["f"] - b["i"]) - max(x, y)
            inf.aviso("repetición", f"{b['nombre']} sale en {lapso(a)} y en {lapso(b)}, " + (
                f"con {comun:.1f} s de la misma acción" if comun > 0 else "con otro fragmento; que se note distinto"))
    for a, b in zip(l.broll, l.broll[1:]):
        if b["i"] < a["f"] - 0.05:
            inf.aviso("repetición", f"{a['que']} y {b['que']} se enciman {min(a['f'], b['f']) - b['i']:.1f} s desde {b['i']:.1f} s")


def r_motivos(l, inf):
    for b in l.broll:
        falta = [] if b.get("motivo") in MOTIVOS else ["motivo (" + "|".join(MOTIVOS) + ")"]
        falta += [] if str(b.get("razon") or "").strip() else ["razon"]
        if falta:
            inf.aviso("motivos", f"{b['que']} en {lapso(b)}: falta {' y '.join(falta)}")


def r_movimiento(l, inf):
    fotos = [b for b in l.broll if b["foto"]]
    mov = [b.get("movimiento") or "ninguno" for b in fotos]
    activos = [m for m in mov if m != "ninguno"]
    if len(fotos) >= 3 and len(activos) == len(fotos):
        inf.aviso("movimiento", f"las {len(fotos)} fotos se mueven; deja quietas las que ya cuentan algo solas")
    if len(activos) >= 3 and len(set(activos)) == 1:
        inf.aviso("movimiento", f"las {len(activos)} fotos con movimiento usan «{activos[0]}»")
    for b in l.broll:
        if not b["foto"] and (b.get("movimiento") or "ninguno") != "ninguno":
            inf.aviso("movimiento", f"{b['que']} en {lapso(b)}: movimiento añadido a un video que ya se mueve")


def r_ritmo(l, inf):
    for n, t in enumerate(l.tomas):
        d, v = t["f"] - t["i"], t["v"]
        if t["camara"]:
            junto = l.tomas[max(0, n - 1):n + 2]
            if d < 0.5 and not l.no_arma and any(not x["camara"] for x in junto):  # montaje.py cierra los huecos si hay material
                inf.aviso("ritmo", f"destello de cámara de {d:.2f} s en {lapso(t)}")
            elif d > 12:
                inf.aviso("ritmo", f"{d:.1f} s seguidos a cámara sin cambio de plano en {lapso(t)}")
        elif d < (1.2 if v["foto"] else 0.8):
            inf.aviso("ritmo", f"{v['que']} se ve solo {d:.2f} s en {lapso(t)}; cuesta leerla")
        elif d > (5 if v["foto"] else 7) and (not v["foto"] or (v.get("movimiento") or "ninguno") == "ninguno"):
            inf.aviso("ritmo", f"{v['que']} dura {d:.1f} s sin cambio en {lapso(t)}")
    n = 0
    while n + 5 <= len(l.tomas):  # tandas de 5 o más tomas casi iguales
        fin = n + 5
        def pareja(g):
            ds = [t["f"] - t["i"] for t in g]
            return max(ds) - min(ds) <= 0.15 * sum(ds) / len(ds)
        if pareja(l.tomas[n:fin]):
            while fin < len(l.tomas) and pareja(l.tomas[n:fin + 1]):
                fin += 1
            g = l.tomas[n:fin]
            inf.aviso("ritmo", f"{len(g)} tomas seguidas duran casi lo mismo (~{(g[-1]['f'] - g[0]['i']) / len(g):.1f} s) "
                               f"entre {g[0]['i']:.1f} y {g[-1]['f']:.1f} s; suena a metrónomo")
            n = fin
        else:
            n += 1


def r_textos(l, inf):
    if len(l.textos) > max(2, l.dur / 7):
        inf.aviso("textos", f"{len(l.textos)} textos en {l.dur:.0f} s, además de los subtítulos")
    for n, b in enumerate(l.textos):
        for a in l.textos[:n]:
            if min(a["f"], b["f"]) - max(a["i"], b["i"]) > 0.05:
                inf.aviso("textos", f"«{a['texto']}» y «{b['texto']}» coinciden desde {max(a['i'], b['i']):.1f} s")
        minimo = max(0.8, len(str(b.get("texto", ""))) / 15)
        if b["f"] - b["i"] < minimo - 0.05:
            inf.aviso("textos", f"«{b.get('texto', '')}» dura {b['f'] - b['i']:.1f} s; leerlo pide unos {minimo:.1f} s")
    if l.textos:
        inf.omitir("si un texto tapa una cara o la acción: míralos en grande con look.py (" + ", ".join(
            f"«{' '.join(t['texto'].split())}» en {t['i'] + min(0.5, (t['f'] - t['i']) / 2):.1f} s" for t in l.textos) + ")")
    ef = fichas(l.plan, "efectos") or []
    for n, e in enumerate(ef, 1):
        l.tiempo(e.get("en"), f"efecto {n} ({e.get('tipo', '?')})")
    if len(ef) > max(2, l.dur / 10):
        inf.aviso("textos", f"{len(ef)} efectos de sonido en {l.dur:.0f} s; quita los que no marquen un giro")


def r_zona(l, inf):
    x0, y0, x1, y1 = montaje.FORMATOS[montaje.FORMATO]["segura"]
    def pasa(c):  # 8 px de margen: el borde y las colas de la letra
        return c[0] < x0 - 8 or c[1] < y0 - 8 or c[2] > x1 + 8 or c[3] > y1 + 8
    def fuera(que, c):
        if pasa(c):
            (inf.error if c[0] < 0 or c[2] > montaje.W else inf.aviso)("zona segura", f"{que}: ocupa x {c[0]:.0f}-{c[2]:.0f}, y {c[1]:.0f}-{c[3]:.0f}; "
                                     f"la zona es x {x0}-{x1}, y {y0}-{y1}; parte el renglón con \\n o acorta")
            return True
    sin_caja = False
    for t in l.textos:
        sin_caja |= not t["caja"]
        if t["caja"]:
            fuera(f"«{t['texto']}» en {lapso(t)}", t["caja"])
    malos = [s for s in l.subs if s["caja"] and pasa(s["caja"])]
    if malos:
        fuera(f"{len(malos)} subtítulo(s), el primero «{malos[0]['texto']}» en {lapso(malos[0])}", malos[0]["caja"])
    con_subs = l.plan.get("subtitulos", True)
    if con_subs and (not l.subs or any(not s["caja"] for s in l.subs)):
        sin_caja = True
        marca, H = montaje.usar_formato(l.plan), montaje.H
        m = num((marca.get("subtitulos") or {}).get("margen_inferior"))
        if m is not None and not y0 <= H - m <= y1:
            inf.aviso("zona segura", f"marca.json pone la base de los subtítulos en y={H - m:.0f}; límite {y0}-{y1}")
    if sin_caja:
        inf.omitir("ancho y alto exactos de algunos textos: no los pude medir; míralos en la hoja")


def r_palabras(l, inf):
    cortes = l.plan["cortes"]
    for n, c in enumerate(cortes, 1):
        pal = l.fuente[str(c["clip"]).rsplit(".", 1)[0]]
        for lado in ("inicio", "fin"):
            t = float(c[lado])
            w = next((w for w in pal if w["i"] + 0.04 < t < w["f"] - 0.04), None)
            if w:
                dentro = min(t - w["i"], w["f"] - t)  # Whisper se equivoca en décimas: solo es ERROR a media palabra
                (inf.error if dentro > 0.12 else inf.aviso)(
                    "cortes", f"corte {n}: el {lado} ({t:.2f} s de {c['clip']}) cae dentro de «{w['t']}» ({w['i']:.2f}-{w['f']:.2f})")
        usadas = [k for k, w in enumerate(pal) if float(c["inicio"]) <= (w["i"] + w["f"]) / 2 < float(c["fin"])]
        if not usadas or usadas[-1] + 1 >= len(pal):
            continue
        ult, sig = pal[usadas[-1]], pal[usadas[-1] + 1]
        sigue = n < len(cortes) and cortes[n]["clip"] == c["clip"] and float(cortes[n]["inicio"]) <= (sig["i"] + sig["f"]) / 2 < float(cortes[n]["fin"])
        if not sigue and str(ult["t"])[-1:] not in ".?!…" and sig["i"] - ult["f"] < 0.35:
            inf.aviso("cortes", f"corte {n}: termina en «{ult['t']}» y la toma sigue con «{sig['t']}»; ¿la frase quedó completa?")
    if saltos := [t for t in l.tomas if t["salto"]]:
        inf.aviso("cortes", f"{len(saltos)} salto(s) a cámara con el mismo encuadre: "
                  + ", ".join(f"{t['i']:.1f} s" + (f" (faltan {t['salto']:.1f} s)" if t["salto"] > 0 else "") for t in saltos)
                  + "; cúbrelo con B-roll, cambia el encuadre entre cortes o conserva la pausa con 'pausa_maxima'")
    pal = l.palabras
    if not pal:
        return
    for a, b in zip(pal, pal[1:]):
        g = b["i"] - a["f"]
        if g > 1.2 and not any(x.get("motivo") == "respirar" and x["i"] < b["i"] and x["f"] > a["f"] for x in l.broll):
            inf.aviso("cortes", f"{g:.1f} s sin voz entre «{a['t']}» y «{b['t']}» desde {a['f']:.1f} s, sin una toma para respirar")
    if l.dur - pal[-1]["f"] < 0.2:
        inf.aviso("cortes", f"el Reel acaba {max(0, l.dur - pal[-1]['f']):.2f} s después de «{pal[-1]['t']}»; deja aire al final")


def r_creditos(l, inf):
    usados = {}
    for b in l.broll:
        usados.setdefault(b["nombre"], b)
    for c in fichas(l.plan, "capas") or []:
        nombre = str(c.get("archivo", ""))
        if nombre in l.creditos or re.search(r"\.(jpe?g|webp)$", nombre.lower()):
            usados.setdefault(nombre, {"foto": True, "que": f"capa {nombre}", "archivo": nombre})
    if m := l.plan.get("musica"):
        usados[m["archivo"]] = {"musica": True, "archivo": m["archivo"]}
    sin = 0
    for nombre, b in usados.items():
        c = l.creditos.get(b.get("archivo")) or l.creditos.get(nombre)
        musica = b.get("musica")
        if not isinstance(c, dict):
            if musica:
                inf.error("créditos", f"{nombre}: la música no tiene licencia registrada; anótala en marca/musica/creditos.json (ver CLAUDE.md)")
            elif b["foto"]:
                inf.error("créditos", f"{nombre}: no está en creditos.json (si es tuya, regístrala con origen «propio»)")
            else:
                sin += 1
            continue
        origen, lic = c.get("origen"), str(c.get("licencia") or "").strip()
        if origen == "propio":
            continue
        if origen not in AJENAS:
            inf.error("créditos", f"{nombre}: origen desconocido «{origen}»")
        if not musica and c.get("verificada") is not True:
            inf.error("créditos", f"{nombre}: nadie confirmó que muestra a la persona o el lugar correctos")
        codigos = set(re.split(r"[^a-z0-9]+", lic.lower()))
        libre = bool({"cc0", "pdm", "pd"} & codigos) or "public domain" in lic.lower() or "dominio público" in lic.lower()
        if musica or origen in ("commons", "openverse"):
            falta = [k for k in ("licencia", "fuente_url") + (() if libre else ("autor",)) if not str(c.get(k) or "").strip()]
            if falta:
                inf.error("créditos", f"{nombre}: falta {', '.join(falta)}")
        elif not lic:
            inf.aviso("créditos", f"{nombre}: la entregaste tú y no consta el permiso; confirma que puedes usarla")
        if "nd" in codigos or "noderiv" in lic.lower().replace("-", ""):
            inf.error("créditos", f"{nombre}: licencia {lic} (sin obras derivadas); recortarla o animarla no está permitido")
        if "nc" in codigos or "noncommercial" in lic.lower().replace("-", ""):
            inf.error("créditos", f"{nombre}: licencia {lic} (no comercial); una marca personal puede contar como uso comercial")
        if "sa" in codigos or "sharealike" in lic.lower().replace("-", ""):
            inf.aviso("créditos", f"{nombre}: licencia {lic}; si la adaptas, tu versión debe llevar la misma licencia")
    if sin:
        inf.omitir(f"origen de {sin} video(s) de B-roll sin registro: supuse que son tomas tuyas")


def r_datos(l, inf):
    ajenas = any(isinstance(c := l.creditos.get(b["nombre"]), dict) and c.get("origen") in AJENAS for b in l.broll)
    if l.datos is None:
        if ajenas or any(t.get("estilo") in ("fecha", "dato") for t in l.textos):
            inf.aviso("datos", "hay fotos ajenas, fechas o cifras y no existe datos.json con sus fuentes")
        else:
            inf.omitir("datos.json no existe; es normal si no cuentas hechos de otra persona")
        return
    for d in l.datos:
        if not isinstance(d, dict):
            inf.error("datos", "datos.json tiene un elemento que no es una ficha")
            continue
        a = d.get("afirmacion", "(sin texto)")
        if d.get("estado") != "confirmado":
            inf.error("datos", f"«{a}» está como {d.get('estado') or 'sin estado'}: confírmalo o quítalo")
            continue
        f = d.get("fuentes") if isinstance(d.get("fuentes"), list) else []
        sitios = {(urlparse(str(u)).hostname or "").removeprefix("www.") for u in f} - {""}
        if len(sitios) < 2:
            inf.aviso("datos", f"«{a}»: {len(sitios)} sitio(s) distinto(s) como fuente; se piden dos")


def r_resolucion(l, inf):
    uso, paradas = {}, []
    for b in l.broll:
        if b["ruta"]:
            k, z = (b["ruta"], b.get("encuadre") == "ajustar"), max(1.0, num(b.get("zoom")) or 1)
            if z > uso.get(k, ("", 0))[1]:
                uso[k] = (b["que"], z)
    for c in l.plan["cortes"]:
        f, z = l.p / "original" / c["clip"], max(1.0, num(c.get("zoom")) or 1)
        if f.is_file() and z > uso.get((f, False), ("", 0))[1]:
            uso[f, False] = (f"toma {f.name}", z)
    for (f, ajustar), (que, z) in uso.items():
        try:
            w, h = montaje.medidas({"ruta": f, "foto": f.suffix.lower() in IMAGEN})
        except SystemExit as e:
            inf.error("resolución", f"{que}: {motivo(e)}")
            continue
        W, H = montaje.W, montaje.H
        e = (min if ajustar else max)(W / w, H / h) * z
        if montaje.FORMATO == "horizontal" and h > w and not ajustar:
            paradas.append(f"{que} ({100 * (w / h) / (W / H):.0f} %)")
        if e > 2:  # 1080p horizontal recortado a vertical da 1.78: aceptable
            inf.aviso("resolución", f"{que}: mide {w}x{h} y se amplía {e:.1f} veces; se verá blanda")
    if paradas:
        inf.aviso("resolución", f"{len(paradas)} toma(s) grabadas en vertical; en horizontal se ve solo una parte de su alto: {', '.join(paradas)}. "
                                "Graba con el celular acostado o úsalas en un Reel vertical")


def r_originalidad(l, inf):
    ajeno = sum(t["f"] - t["i"] for t in l.tomas if not t["camara"]
                and isinstance(c := l.creditos.get(t["v"]["nombre"]), dict) and c.get("origen") in AJENAS)
    if ajeno > l.dur / 2:
        inf.aviso("originalidad", f"{ajeno:.1f} de {l.dur:.1f} s son material ajeno; Instagram pide aporte propio: suma tus tomas")


def r_portada(l, inf):
    if not l.plan.get("portada"):
        return inf.omitir("la portada: el plan no tiene 'portada'; Instagram pondrá un cuadro cualquiera")
    try:
        c = portada.medir(l.plan)
    except SystemExit as e:
        return inf.error("portada", motivo(e))
    _, y0, _, y1 = portada.PERFIL
    if c and (c[1] < y0 + 24 or c[3] > y1 - 24):
        inf.aviso("portada", f"en el perfil se ve de {y0} a {y1} px de alto y el título va de {c[1]} a {c[3]}: muévelo con 'y'")
    if l.plan["portada"].get("texto") in montaje.EJEMPLOS.values():
        inf.error("portada", f"«{l.plan['portada']['texto']}» es el texto de ejemplo del editor: escribe el tuyo o quítalo")


def r_faltantes(l, inf):
    for d in [*(l.linea.get("textos") or []), l.linea.get("gancho") or {}]:
        if d.get("texto") in montaje.EJEMPLOS.values():
            inf.error("textos", f"«{d['texto']}» es el texto de ejemplo del editor: escribe el tuyo o quítalo")
    for d in fichas(l.linea, "faltantes") or []:
        inf.aviso("faltantes", f"FALTA «{d['que']}» entre {d['inicio']:.2f} y {d['fin']:.2f} s: por ahora se ve la cámara")


REVISIONES = [("faltantes", r_faltantes), ("gancho", r_gancho), ("duración", r_duracion), ("tiempos", None), ("archivos", None), ("montaje", None), ("repetición", r_repetidos),
              ("motivos", r_motivos), ("movimiento", r_movimiento), ("ritmo", r_ritmo), ("textos", r_textos),
              ("zona segura", r_zona), ("cortes", r_palabras), ("créditos", r_creditos), ("datos", r_datos),
              ("resolución", r_resolucion), ("originalidad", r_originalidad), ("portada", r_portada)]


def analizar(nombre):
    """Devuelve (Informe, Linea) sin imprimir."""
    p, inf = existente(nombre), Informe()
    plan = cargar(p / "plan.json", dict, inf, obligatorio=True)
    montaje.usar_formato(plan)
    montaje.validar(plan, p)
    l = Linea(p, plan, inf)
    for _, f in REVISIONES:
        if f:
            f(l, inf)
    if l.no_arma and not any(f[0] == "ERROR" and f[1] in ("tiempos", "archivos", "resolución") for f in inf.filas):
        inf.error("montaje", l.no_arma)
    return inf, l


def informar(nombre, del_montaje=False):
    """Imprime el control y devuelve cuántos errores hay. del_montaje: repite los avisos que 'armar' ya mostró."""
    inf, l = analizar(nombre)
    n_b = sum(t["f"] - t["i"] for t in l.tomas if not t["camara"])
    print(f"Control de {nombre}: {l.dur:.1f} s, {len(l.tomas)} toma(s), {n_b:.1f} s de B-roll\n")
    for nivel in ("ERROR", "AVISO"):
        for _, tema, msg in (f for f in inf.filas if f[0] == nivel):
            print(f"{nivel}  {tema}: {msg}")
    con = {tema for _, tema, _ in inf.filas}
    if bien := [t for t, _ in REVISIONES if t not in con]:
        print(f"OK     sin problemas medibles en: {', '.join(bien)}")
    if del_montaje and l.avisos:
        print("\nAvisos del montaje:\n" + "\n".join(f"- {x}" for x in l.avisos))
    if inf.omitido:
        print("\nNo revisado o supuesto:")
        print("\n".join(f"- {m}" for m in inf.omitido))
    errores = sum(f[0] == "ERROR" for f in inf.filas)
    print(f"\n{errores} error(es), {len(inf.filas) - errores} aviso(s). Los avisos son guías: corrige o explica por qué se quedan.")
    return errores


def control(a):
    if informar(a.nombre, True):
        sys.exit(1)


def registrar(s):
    x = s.add_parser("control", help="problemas medibles del plan antes de entregar")
    x.add_argument("nombre")
    x.set_defaults(f=control)
