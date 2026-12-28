"""Cambios al plan pedidos desde el editor. Cada operación recibe el plan y devuelve otro; nunca toca archivos.

La línea es magnética: al tocar los cortes no quedan huecos, y todo lo demás (B-roll, textos, efectos) sigue a la voz que
tenía debajo. Los tiempos se guardan como frase siempre que caen en una palabra, igual que los escribe Claude."""
import copy

import montaje
from comun import FPS, IMAGEN, clips, fallo, leer

LISTA = {"broll": "broll", "texto": "textos", "efecto": "efectos", "capa": "capas", "faltante": "faltantes", "corte": "cortes"}
JUNTO = 0.021  # segundos: menos de un cuadro es el mismo sitio
MINIMO = 0.2  # duración mínima de un elemento


class Vista:
    """El plan resuelto en tiempos del Reel."""

    def __init__(self, p, plan, guardar=None):
        self.p, self.plan = p, plan
        montaje.usar_formato(plan)
        if guardar is None:
            r = montaje.resolver(p, plan, montaje.usar_formato(plan))
            self.ts, self.pals, self.total, self.guardar = r["ts"], r["pals"], r["total"], r["guardar"]
            self.broll = {b["n"]: b for b in r["broll"]}
        else:  # solo la voz: para acomodar lo demás encima
            self.ts = montaje.tramos(plan, p, guardar)
            self.pals = montaje.palabras(self.ts, plan)
            self.total, self.guardar, self.broll = (self.ts[-1]["base"] + self.ts[-1]["cuadros"]) / FPS, guardar, {}
        self.voz = [{"corte": t["corte"], "clip": t["clip"], "desde": t["i"], "a": t["base"] / FPS, "z": (t["base"] + t["cuadros"]) / FPS} for t in self.ts]

    def toma(self, t):
        """(clip, segundo de la toma) que suena en t."""
        v = next((v for v in self.voz if t < v["z"] - 1e-6), self.voz[-1])
        return v["clip"], v["desde"] + t - v["a"]

    def reel(self, clip, s, cerca):
        """Segundo del Reel donde suena ese instante de la toma; si sale varias veces, el más próximo a 'cerca'."""
        hay = [min(max(v["a"], v["a"] + s - v["desde"]), v["z"]) for v in self.voz
               if v["clip"] == clip and v["desde"] - JUNTO <= s <= v["desde"] + v["z"] - v["a"] + JUNTO]
        return min(hay, key=lambda t: abs(t - cerca)) if hay else None

    def lapso(self, d, defecto=2):
        return montaje.lapso(d, self.pals, "elemento", defecto)


# ---------- tiempos como frase ----------

def _limpia(w):
    return w["t"].strip(".,;:!?¡¿…\"()«»“”")


def frase(k, pals, final, tras=0.0):
    """{"frase", "ocurrencia"} que apunta al inicio (o al final) de la palabra k, lo más corto que no se confunda."""
    w, respaldo = pals[k], None
    for m in (2, 3, 4, 1):
        g = pals[k - m + 1:k + 1] if final and k - m + 1 >= 0 else pals[k:k + m] if not final else []
        if len(g) != m or g[0]["corte"] != g[-1]["corte"] or g[0]["i"] < tras - 0.001 or not all(montaje.nucleo(x["t"]) for x in g):
            continue
        texto = " ".join(map(_limpia, g))
        for n in range(1, 40):
            try:
                hallado = montaje.buscar(texto, pals, "", n, tras)[final]
            except SystemExit:
                break
            if abs(hallado - w["f" if final else "i"]) < 0.002:
                d = {"frase": texto, **({"ocurrencia": n} if n > 1 else {})}
                if n == 1:
                    return d
                respaldo = respaldo or d
                break
    return respaldo


def ancla_inicio(t, v):
    """El momento que se escribe en el plan para que algo empiece en t."""
    k = min(range(len(v.pals)), key=lambda k: abs(v.pals[k]["i"] - t), default=None)
    if k is not None and abs(v.pals[k]["i"] - t) > JUNTO and any(abs(x["a"] - t) < JUNTO for x in v.voz):
        # en un corte: basta la primera palabra que sigue, el montaje pega el B-roll al cambio de imagen
        k = next((n for n, w in enumerate(v.pals) if 0 <= w["i"] - t < montaje.DESTELLO / FPS - JUNTO), None)
        return k is not None and frase(k, v.pals, 0) or round(t, 3)
    return k is not None and abs(v.pals[k]["i"] - t) <= JUNTO and frase(k, v.pals, 0) or round(t, 3)


def ancla_fin(t, v, tras):
    """Momento final, o None si no cae en una palabra."""
    ks = [k for k, w in enumerate(v.pals) if w["i"] >= tras - 0.001]
    k = min(ks, key=lambda k: abs(v.pals[k]["f"] - t), default=None)
    if k is not None and abs(v.pals[k]["f"] - t) > JUNTO and (any(abs(x["z"] - t) < JUNTO for x in v.voz)):
        k = next((n for n in reversed(ks) if 0 <= t - v.pals[n]["f"] < montaje.DESTELLO / FPS - JUNTO), None)
        return frase(k, v.pals, 1, tras) if k is not None else None
    return frase(k, v.pals, 1, tras) if k is not None and abs(v.pals[k]["f"] - t) <= JUNTO else None


def poner_tiempo(d, v, a, z):
    """Escribe inicio y final en el elemento."""
    d["inicio"] = ancla_inicio(a, v)
    real = montaje.momento(d["inicio"], v.pals, "")
    poner_fin(d, v, real, z, a)


def poner_fin(d, v, real, z, a=None):
    for k in ("hasta", "duracion"):
        d.pop(k, None)
    if f := ancla_fin(z, v, real):
        d["hasta"] = f
    else:
        d["duracion"] = round(z - (real if a is None or isinstance(d["inicio"], dict) else a), 3)


# ---------- lo que está encima sigue a la voz ----------

def reanclar(antes, plan, mensajes, crece=0.4, equivale=None):
    """Acomoda en 'plan', con los cortes ya cambiados, cada elemento sobre la misma voz que tenía en 'antes'.

    crece: cuánta voz nueva puede aparecer en medio de un elemento sin partirlo; más que eso es que el resto se fue a otra parte.
    equivale: (clip, a, z, clip, a, z) si un trozo de toma se cambió por otro que dice lo mismo."""
    guardar = {(m, s) for n, s in antes.guardar for m, c in enumerate(plan["cortes"])
               if c["clip"] == antes.plan["cortes"][n]["clip"] and c["inicio"] <= s <= c["fin"]}
    v = Vista(antes.p, plan, guardar)

    def donde(t, cerca):
        clip, s = antes.toma(t)
        if equivale and clip == equivale[0] and equivale[1] <= s <= equivale[2]:
            _, a, z, otro, b, y = equivale
            clip, s = otro, b + (s - a) * (y - b) / (z - a)
        return v.reel(clip, s, cerca)

    def seguir(a, z):
        """(nuevo inicio, nuevo final, cuánto se perdió al principio) de lo que iba de a hasta z; None si ya no hay nada debajo."""
        n = max(1, round((z - a) / 0.1))
        puntos = [a + (z - a) * k / n for k in range(n + 1)]
        corrido, vivos = 0.0, []
        for t in puntos:
            x = donde(min(t, antes.total - 1e-4), t + corrido)
            if x is None:
                continue
            if vivos and not -JUNTO <= x - vivos[-1][1] <= t - vivos[-1][0] + crece:
                break  # el resto se fue a otra parte del Reel
            corrido = x - t
            vivos.append((t, x))
        return (vivos[0][1], vivos[-1][1], vivos[0][0] - a) if vivos else None

    for tipo in ("broll", "texto", "faltante", "capa", "efecto"):
        lista, quedan = plan.get(LISTA[tipo]), []
        for d in lista or []:
            nombre = d.get("archivo") or d.get("texto") or d.get("que") or d.get("tipo")
            if tipo == "efecto":
                t = montaje.momento(d["en"], antes.pals, "efecto")
                x = donde(t, t)
                if x is not None:
                    d["en"] = conservar(d["en"], x, v, 0) or ancla_inicio(x, v)
                    quedan.append(d)
                else:
                    mensajes.append(f"Quité también el efecto «{nombre}»: iba sobre lo que borraste")
                continue
            a, z = antes.lapso(d)
            r = seguir(a, min(z, antes.total))
            if not r or tipo in ("broll", "faltante") and r[1] - r[0] < MINIMO:
                mensajes.append(f"Quité también {'el B-roll' if tipo == 'broll' else 'el texto' if tipo == 'texto' else 'el aviso de FALTA' if tipo == 'faltante' else 'la animación'}"
                                f" «{nombre}»: iba sobre lo que borraste")
                continue
            na, nz, perdido = r
            if perdido > JUNTO and "desde" in d:
                d["desde"] = round(d["desde"] + perdido, 3)
            corto = False
            if tipo == "broll" and (ruta := montaje.recurso(antes.p, d["archivo"])).suffix.lower() not in IMAGEN:
                hay = montaje.dur_video(ruta) - d.get("desde", 0) - 0.04
                if corto := nz - na > max(hay, z - a + 0.05):
                    nz = na + hay
                    mensajes.append(f"«{nombre}» se queda corto: al clip no le queda más video")
            d["inicio"] = conservar(d.get("inicio", 0), na, v, 0) or ancla_inicio(na, v)
            real = montaje.momento(d["inicio"], v.pals, "")
            if "hasta" in d:
                if corto or not (h := conservar(d["hasta"], nz, v, 1, real)):
                    poner_fin(d, v, real, nz)
                else:
                    d["hasta"] = h
            elif tipo in ("broll", "faltante") and abs(nz - na - z + a) > 0.05:
                poner_fin(d, v, real, nz)
            quedan.append(d)
        if lista is not None:
            plan[LISTA[tipo]] = quedan
    if x := plan.get("portada"):
        t = montaje.momento(x["en"], antes.pals, "portada")
        n = donde(t, t)
        if n is None:
            mensajes.append("La portada usaba un cuadro que quitaste: elige otro")
            del plan["portada"]
        else:
            x["en"] = conservar(x["en"], n, v, 0) or round(min(n, v.total - 0.02), 3)
    if g := plan.get("gancho"):
        z = montaje.momento(g.get("hasta", 3), antes.pals, "gancho", 1)
        r = seguir(0, min(z, antes.total))
        if not r or r[1] < MINIMO:
            mensajes.append("Quité también el texto del gancho: iba sobre lo que borraste")
            del plan["gancho"]
        elif "hasta" in g:
            g["hasta"] = conservar(g["hasta"], r[1], v, 1) or ancla_fin(r[1], v, 0) or round(r[1], 3)
    return plan


def conservar(momento, t, v, borde, tras=0.0):
    """El mismo momento si todavía cae en t; corrige la ocurrencia si cambió."""
    if not isinstance(momento, dict):
        return round(t, 3) if borde == 0 else None
    for n in range(1, 40):
        try:
            x = montaje.buscar(str(momento.get("frase", "")), v.pals, "", n, tras)[borde]
        except SystemExit:
            return None
        if abs(x - t) < 0.06:
            return {"frase": momento["frase"], **({"ocurrencia": n} if n > 1 else {})}
    return None


# ---------- operaciones ----------

def _elemento(plan, d):
    """(lista, posición, elemento) de lo elegido."""
    n = int(d.get("n", 0))
    lista = plan.get(LISTA.get(d["tipo"], ""), [])
    if not 0 <= n < len(lista):
        fallo("eso ya no está en el plan")
    return lista, n, lista[n]


def _palabras(p, clip):
    f = p / "trabajo" / f"{clip.rsplit('.', 1)[0]}.palabras.json"
    return leer(f) if f.is_file() else []


def hueco(p, clip, s):
    """(fin de una palabra, inicio de la siguiente) en el silencio más cercano a ese segundo de la toma."""
    ws = _palabras(p, clip)
    if not ws:
        return s, s
    huecos = [(max(0, ws[0]["i"] - 0.24), ws[0]["i"]), *((a["f"], b["i"]) for a, b in zip(ws, ws[1:])), (ws[-1]["f"], ws[-1]["f"] + 0.24)]
    return min(huecos, key=lambda h: max(h[0] - s, s - h[1], 0))


def orilla(p, clip, s, lado):
    """Dónde cortar para empezar ('a') o terminar ('z') pegado a una palabra, sin llevarse una pausa larga."""
    f, i = hueco(p, clip, s)
    aire = min((i - f) / 2, 0.12)
    return i - aire if lado == "a" else f + aire


def propiedades(p, plan, d, v, msj):
    """Cambia valores de un elemento, del gancho, de la música o del Reel entero; None borra la clave."""
    tipo = d["tipo"]
    if tipo in montaje.OBJETOS:
        x = plan.setdefault(tipo, {})
    else:
        x = plan if tipo == "reel" else _elemento(plan, d)[2]
    for k, valor in d["cambios"].items():
        if k == "desde" and tipo == "broll":  # elegir otro trozo del mismo clip, sin salirse de él
            b = v.broll[d["n"]]
            valor = max(0.0, min(float(valor), montaje.dur_video(b["ruta"]) - (b["e"] - b["a"]) / FPS - 0.01))
        if tipo == "reel" and k not in ("tipografia", "subtitulos", "pausa_maxima", "aire"):
            fallo(f"'{k}' no se cambia desde aquí")
        if valor is None:
            x.pop(k, None)
        else:
            x[k] = round(valor, 3) if isinstance(valor, float) else valor
    if tipo == "corte" and "pausa_maxima" in d["cambios"] or tipo == "reel" and {"pausa_maxima", "aire"} & d["cambios"].keys():
        reanclar(v, plan, msj, 1e9)


def quitar(p, plan, d, v, msj):
    if d["tipo"] in montaje.OBJETOS:
        plan.pop(d["tipo"], None)
        return
    lista, n, _ = _elemento(plan, d)
    if d["tipo"] == "corte" and len(lista) == 1:
        fallo("es el único corte: el Reel se quedaría vacío")
    del lista[n]
    if d["tipo"] == "corte":
        reanclar(v, plan, msj)
    return {}


def sonido(p, plan, d, v, msj):
    """El sonido de un B-roll entra antes que su imagen ('a') o se queda después ('z'): t es dónde empieza o termina."""
    _, n, x = _elemento(plan, d)
    b = v.broll[n]
    clave, sobra = ("adelanto_sonido", b["a"] / FPS - float(d["t"])) if d["lado"] == "a" else ("cola_sonido", float(d["t"]) - b["e"] / FPS)
    hay = min(b["desde"], b["a"] / FPS) if d["lado"] == "a" else min(montaje.dur_video(b["ruta"]) - b["desde"], v.total - b["a"] / FPS) - (b["e"] - b["a"]) / FPS
    if sobra > hay + 0.05:
        msj.append(f"El clip solo tiene {max(0, hay):.1f} s más de sonido {'antes' if d['lado'] == 'a' else 'después'}")
    x[clave] = round(max(0.0, min(sobra, hay)), 2)
    if x[clave] < 0.03:
        del x[clave]


def mover(p, plan, d, v, msj):
    """Lleva un elemento al segundo t; un corte, a otra posición de la fila."""
    lista, n, x = _elemento(plan, d)
    if d["tipo"] == "corte":
        lista.insert(a := max(0, min(int(d["a"]), len(lista) - 1)), lista.pop(n))
        reanclar(v, plan, msj)
        return {"tipo": "corte", "n": a}
    t = max(0.0, float(d["t"]))
    if d["tipo"] == "efecto":
        x["en"] = ancla_inicio(t, v)
        return
    a, z = (v.broll[n]["a"] / FPS, v.broll[n]["e"] / FPS) if d["tipo"] == "broll" else v.lapso(x)
    fin = tope = min(v.total, t + z - a)
    if d["tipo"] == "broll":
        otros = [b for k, b in v.broll.items() if k != n]
        if ya := next((b for b in otros if b["a"] / FPS - JUNTO <= t < b["e"] / FPS - JUNTO), None):
            fallo(f"ahí ya está {ya['b']['archivo']}")
        tope = min([b["a"] / FPS for b in otros if b["a"] / FPS > t] + [v.total])
        if fin > tope + JUNTO:
            fin = tope
            msj.append("Lo acorté para que cupiera antes del siguiente B-roll")
            if fin - t < MINIMO:
                fallo("ahí no cabe: el hueco es muy corto")
    if d["tipo"] == "capa":
        x["inicio"] = ancla_inicio(t, v)
    elif "hasta" in x and d.get("iman", True):  # si terminaba con una palabra, que siga terminando con una
        cerca = min((w["f"] for w in v.pals if w["f"] > t + MINIMO), key=lambda f: abs(f - fin), default=fin)
        cabe = d["tipo"] != "broll" or cerca <= tope + JUNTO and _alcanza(v.broll[n], cerca - t)
        poner_tiempo(x, v, t, cerca if abs(cerca - fin) < 0.4 and cabe else fin)
    else:
        poner_tiempo(x, v, t, fin)


def _alcanza(b, dur):
    return b["foto"] or montaje.dur_video(b["ruta"]) - b["desde"] >= dur


def borde(p, plan, d, v, msj):
    """Recorta por un lado ('a' inicio, 'z' final). En un corte, 's' es el segundo de la toma; en lo demás, 't' es del Reel."""
    if d["tipo"] == "gancho":
        t = max(MINIMO, float(d["t"]))
        plan["gancho"]["hasta"] = ancla_fin(t, v, 0) or round(t, 3)
        return
    _, n, x = _elemento(plan, d)
    if d["tipo"] == "corte":
        s = float(d["s"])
        s = orilla(p, x["clip"], s, d["lado"]) if d.get("iman") else s
        dur = montaje.dur_video(p / "original" / x["clip"])
        x["inicio" if d["lado"] == "a" else "fin"] = round(max(0, min(s, dur)), 3)
        if x["fin"] - x["inicio"] < MINIMO:
            fallo("el corte quedaría demasiado corto; si no lo quieres, quítalo")
        reanclar(v, plan, msj)
        return
    t = float(d["t"])
    if d["tipo"] == "capa":
        a = montaje.momento(x["inicio"], v.pals, "")
        x["duracion"] = round(max(MINIMO, t - a), 3)
        return
    a, z = (v.broll[n]["a"] / FPS, v.broll[n]["e"] / FPS) if d["tipo"] == "broll" else v.lapso(x)
    if d["lado"] == "z":
        if t - a < MINIMO:
            fallo("quedaría demasiado corto")
        poner_fin(x, v, montaje.momento(x.get("inicio", 0), v.pals, ""), min(t, v.total))
        return
    if z - t < MINIMO:
        fallo("quedaría demasiado corto")
    if d["tipo"] == "broll" and not v.broll[n]["foto"]:
        x["desde"] = round(max(0, v.broll[n]["desde"] + t - a), 3)
    poner_tiempo(x, v, max(0, t), z)


def dividir(p, plan, d, v, msj):
    """Parte en dos lo elegido (o el corte de cámara) en el segundo t."""
    t = float(d["t"])
    if d.get("tipo") == "broll":
        lista, n, x = _elemento(plan, d)
        b = v.broll[n]
        a, z = b["a"] / FPS, b["e"] / FPS
        if not a + MINIMO <= t <= z - MINIMO:
            fallo("pon el cursor dentro del B-roll, no en su orilla")
        otro = copy.deepcopy(x)
        x.pop("cola_sonido", None), otro.pop("adelanto_sonido", None)
        poner_fin(x, v, montaje.momento(x.get("inicio", 0), v.pals, ""), t)
        if not b["foto"]:
            otro["desde"] = round(b["desde"] + t - a, 3)
        otro["inicio"] = round(t, 3)
        poner_fin(otro, v, t, z)
        lista.insert(n + 1, otro)
        return {"tipo": "broll", "n": n + 1}
    pieza = next((x for x in v.voz if x["a"] <= t < x["z"]), None) or fallo("el cursor está fuera del Reel")
    n, clip, s = pieza["corte"], pieza["clip"], pieza["desde"] + t - pieza["a"]
    c = plan["cortes"][n]
    antes, sigue = hueco(p, clip, s) if d.get("iman", True) else (s, s)
    if any(x["quitada"] and x["quitada"]["id"] == (n, sigue) for x in v.ts):  # ahí se quitó una pausa: que no regrese
        antes, sigue = antes + 0.05, sigue - 0.05
    else:
        antes = sigue = (antes + sigue) / 2
    if not c["inicio"] + 0.05 < antes <= sigue < c["fin"] - 0.05:
        fallo("ahí no hay dónde partir: pon el cursor entre dos palabras del corte")
    plan["cortes"][n:n + 1] = [{**c, "fin": round(antes, 3)}, {**copy.deepcopy(c), "inicio": round(sigue, 3)}]
    reanclar(v, plan, msj)
    return {"tipo": "corte", "n": n + 1}


def agregar(p, plan, d, v, msj):
    tipo, t = d["tipo"], min(max(0.0, float(d.get("t", 0))), v.total - MINIMO)
    if tipo == "gancho":
        plan["gancho"] = {"texto": d.get("texto") or montaje.EJEMPLOS["gancho"], "hasta": ancla_fin(min(3, v.total), v, 0) or round(min(3, v.total), 3)}
        return {"tipo": tipo, "n": 0}
    if tipo == "portada":  # en segundos: importa el cuadro exacto, no la palabra
        plan["portada"] = {"texto": (plan.get("gancho") or {}).get("texto", ""), **plan.get("portada", {}), "en": round(t, 3)}
        return
    if tipo == "musica":
        plan["musica"] = {"archivo": d["archivo"], "volumen": 0.18}
        return {"tipo": tipo, "n": 0}
    if tipo == "efecto":
        plan.setdefault("efectos", []).append({"tipo": d.get("efecto", "golpe"), "en": ancla_inicio(t, v)})
        return {"tipo": tipo, "n": len(plan["efectos"]) - 1}
    lista = plan.setdefault(LISTA[tipo], [])
    if tipo == "texto":
        x = {"texto": d.get("texto") or montaje.EJEMPLOS["texto"], "estilo": d.get("estilo", "fecha")}
        poner_tiempo(x, v, t, min(t + 2, v.total))
    elif tipo == "faltante":
        x = {"que": d.get("texto") or "describe la toma que falta"}
        poner_tiempo(x, v, t, min(t + 2, v.total))
    elif tipo == "broll":
        ruta = montaje.recurso(p, d["archivo"])
        foto = ruta.suffix.lower() in IMAGEN
        for b in v.broll.values():
            if b["a"] / FPS - JUNTO <= t < b["e"] / FPS - JUNTO:
                fallo(f"ahí ya está {b['b']['archivo']}: mueve el cursor o cámbiale el archivo")
        tope = min([b["a"] / FPS for b in v.broll.values() if b["a"] / FPS > t] + [v.total])
        desde = 0.0 if foto else max(0.0, float(d.get("desde", 0)))
        dur = min(float(d.get("duracion", 2.5)), tope - t, 1e9 if foto else montaje.dur_video(ruta) - desde)
        if dur < MINIMO:
            fallo("ahí no cabe: el hueco o el clip es muy corto")
        z = t + dur
        caben = [w for w in v.pals if t + MINIMO < w["f"] <= z + 0.01]
        frases = [w["f"] for w in caben if w["t"][-1] in ".,;:?!…" and w["f"] - t >= 1]  # mejor si termina con la frase
        cerca = frases[-1] if frases else min((w["f"] for w in caben), key=lambda f: abs(f - z), default=z)
        x = {"archivo": d["archivo"], **({} if foto else {"desde": round(desde, 3)}), "motivo": "mostrar", "razon": ""}
        poner_tiempo(x, v, t, cerca if frases or z - cerca < 0.6 else z)
        tapados = [f for f in plan.get("faltantes", []) if (r := v.lapso(f)) and min(r[1], z) - max(r[0], t) > (r[1] - r[0]) * 0.6]
        if tapados:
            plan["faltantes"] = [f for f in plan["faltantes"] if f not in tapados]
            msj.append("Quité el aviso de FALTA: " + ", ".join(f"«{f.get('que')}»" for f in tapados))
    else:
        fallo(f"no sé agregar «{tipo}»")
    lista.append(x)
    return {"tipo": tipo, "n": len(lista) - 1}


def reemplazar(p, plan, d, v, msj):
    """Cambia el archivo de un B-roll y deja su lugar, motivo y razón."""
    _, n, x = _elemento(plan, d)
    ruta = montaje.recurso(p, d["archivo"])
    foto = ruta.suffix.lower() in IMAGEN
    for k in ("x", "y", "zoom", "desde", *(() if foto else ("movimiento",))):
        x.pop(k, None)
    x["archivo"] = d["archivo"]
    if foto or not montaje.info(ruta)["audio"]:
        for k in ("sonido", "adelanto_sonido", "cola_sonido"):
            x.pop(k, None)
    if not foto:
        x["desde"] = round(max(0.0, float(d.get("desde") or 0)), 3)


# ---------- desde la transcripción: las palabras se nombran por su lugar en la toma ----------

IGUALES = ("zoom", "x", "y", "color", "pausa_maxima")


def dentro_de(p, c):
    """Lugares de las palabras de la toma que entran en ese corte: la misma cuenta que montaje.tramos."""
    return [k for k, w in enumerate(_palabras(p, c["clip"])) if c["inicio"] <= (w["i"] + w["f"]) / 2 < c["fin"]]


def _limites(p, clip, de, a):
    """(inicio, fin) de un corte que lleva esas palabras, con un poco de aire si lo hay."""
    ws = _palabras(p, clip)
    if not 0 <= de <= a < len(ws):
        fallo("esas palabras no están en la transcripción de la toma")
    antes = ws[de]["i"] - (ws[de - 1]["f"] if de else 0)
    sigue = ws[a + 1]["i"] - ws[a]["f"] if a + 1 < len(ws) else 0.24
    return round(ws[de]["i"] - min(0.12, max(0, antes) / 2), 3), round(ws[a]["f"] + min(0.12, max(0, sigue) / 2), 3)


def _sacar(p, plan, clip, de, a, solo=None):
    """Quita esas palabras de los cortes donde salgan (o solo de uno) y devuelve dónde estaban en la fila."""
    lugar = None
    for n in reversed(range(len(plan["cortes"]))):
        c = plan["cortes"][n]
        if c["clip"] != clip or solo is not None and n != solo:
            continue
        ks = dentro_de(p, c)
        if not any(de <= k <= a for k in ks):
            continue
        izq, der = [k for k in ks if k < de], [k for k in ks if k > a]
        partes = [{**c, "fin": _limites(p, clip, izq[0], izq[-1])[1]}] if izq else []
        lugar = n + len(partes)
        if der:
            partes.append({**copy.deepcopy(c), "inicio": _limites(p, clip, der[0], der[-1])[0]})
        plan["cortes"][n:n + 1] = partes
    return lugar


def _meter(p, plan, clip, de, a, lugar):
    """Pone esas palabras en la fila; si continúan el corte vecino, lo alarga en vez de crear otro. Devuelve el corte donde quedaron."""
    cs = plan["cortes"]
    izq, der = (cs[lugar - 1] if lugar else None), (cs[lugar] if lugar < len(cs) else None)
    ini, fin = _limites(p, clip, de, a)
    sigue_izq = izq and izq["clip"] == clip and dentro_de(p, izq)[-1:] == [de - 1]
    sigue_der = der and der["clip"] == clip and dentro_de(p, der)[:1] == [a + 1]
    if sigue_izq:
        izq["fin"] = fin
        if sigue_der and all(izq.get(k) == der.get(k) for k in IGUALES):
            izq["fin"] = der["fin"]
            del cs[lugar]
        return lugar - 1
    if sigue_der:
        der["inicio"] = ini
        return lugar
    vecino = next((c for c in (izq, der) if c and c["clip"] == clip), {})
    cs.insert(lugar, {"clip": clip, "inicio": ini, "fin": fin, **{k: vecino[k] for k in IGUALES if k in vecino}})
    return lugar


def quitar_palabras(p, plan, d, v, msj):
    """rangos: [{corte, de, a}] tal como se ven en el texto del Reel."""
    for r in sorted(d["rangos"], key=lambda r: (-r["corte"], -r["de"])):
        if not 0 <= r["corte"] < len(plan["cortes"]):
            fallo("ese texto ya cambió")
        _sacar(p, plan, plan["cortes"][r["corte"]]["clip"], r["de"], r["a"], r["corte"])
    if not plan["cortes"]:
        fallo("no puedes quitar todo lo que se dice")
    reanclar(v, plan, msj)
    return {}


def recuperar(p, plan, d, v, msj):
    n = _meter(p, plan, d["clip"], int(d["de"]), int(d["a"]), max(0, min(int(d["lugar"]), len(plan["cortes"]))))
    ini, fin = _limites(p, d["clip"], int(d["de"]), int(d["a"]))
    reanclar(v, plan, msj, fin - ini + 1)
    return {"tipo": "corte", "n": n}


def corregir(p, plan, d, v, msj):
    """Cambia cómo se escribe algo en todo el Reel. 'mal' es lo que salió en la transcripción."""
    signos = ".,;:!?¡¿…\"()«»“” "
    mal, bien = d["mal"].strip(signos), d["bien"].strip()
    todas = plan.setdefault("correcciones", {})
    for k in [k for k in todas if k.lower() == mal.lower()]:
        del todas[k]
    if bien and bien != mal:
        todas[mal] = bien
        avisos = []
        montaje.palabras(v.ts, plan, avisos)
        if any(f"«{mal}»" in x for x in avisos):
            otra = next((k for k in todas if k != mal and f" {mal.lower()} " in f" {k.lower()} "), None)
            fallo(f"esas palabras ya las cambia la corrección de «{otra}»: elígelas completas" if otra else f"no encuentro «{mal}» en lo que se oye")
    if not todas:
        del plan["correcciones"]


def montar(p, plan, d, v, msj):
    """Arma los cortes con frases elegidas en orden: [{clip, de, a}]. Con 'final', las agrega a lo que ya hay."""
    if not d.get("final"):
        plan["cortes"] = []
    antes = len(plan["cortes"])
    for f in d["frases"]:
        _meter(p, plan, f["clip"], int(f["de"]), int(f["a"]), len(plan["cortes"]))
    if not plan["cortes"]:
        fallo("elige al menos una frase")
    if v:
        reanclar(v, plan, msj)
    return {"tipo": "corte", "n": min(antes, len(plan["cortes"]) - 1)}


def cambiar_frase(p, plan, d, v, msj):
    """Pone otra toma de la misma frase en su lugar; lo que iba encima se queda sobre la nueva."""
    x, y = d["vieja"], d["nueva"]
    lugar = _sacar(p, plan, x["clip"], x["de"], x["a"])
    if lugar is None:
        fallo("esa frase ya no está en el Reel")
    n = _meter(p, plan, y["clip"], y["de"], y["a"], lugar)
    a, b = _palabras(p, x["clip"]), _palabras(p, y["clip"])
    reanclar(v, plan, msj, 1.5, (x["clip"], a[x["de"]]["i"], a[x["a"]]["f"], y["clip"], b[y["de"]]["i"], b[y["a"]]["f"]))
    return {"tipo": "corte", "n": n}


def guion(p, r):
    """El texto del Reel para leerlo y editarlo: por corte, sus palabras; entre ellos, lo que se quitó de la misma toma.

    Cada palabra: [lugar en la toma, cuántas de la toma junta, texto, inicio, fin]; las quitadas no llevan tiempos."""
    cortes = []
    for t in r["ts"]:  # una pausa quitada parte el corte en varios tramos
        if not cortes or cortes[-1]["corte"] != t["corte"]:
            cortes.append({"corte": t["corte"], "clip": t["clip"], "ks": []})
    todas = {c["clip"]: _palabras(p, c["clip"]) for c in cortes}
    lugares = {}
    for c in cortes:
        ws, salen, j = todas[c["clip"]], [], 0
        suenan = {x["i"] for t in r["ts"] if t["corte"] == c["corte"] for x in t["pal"]}
        usados = [k for k, w in enumerate(ws) if w["i"] in suenan]
        for w in (w for w in r["pals"] if w["corte"] == c["corte"]):
            m = next((m for m in range(1, len(usados) - j + 1) if " ".join(ws[k]["t"] for k in usados[j:j + m]) == w["o"]), 1)  # una corrección junta varias
            salen.append([usados[j], m, w["t"], w["i"], w["f"]])
            j += m
        c["palabras"], c["ks"] = salen, usados
        lugares.setdefault(c["clip"], []).append(c)
    fuera = {}  # corte (o -1 - corte si va antes) -> palabras quitadas de la toma
    for clip, cs in lugares.items():
        ws, orden = todas[clip], sorted((c for c in cs if c["ks"]), key=lambda c: c["ks"][0])
        if not orden:
            continue
        if antes := [k for k in range(orden[0]["ks"][0])]:
            fuera[-1 - orden[0]["corte"]] = antes
        for c, s in zip(orden, [*orden[1:], None]):
            if faltan := list(range(c["ks"][-1] + 1, s["ks"][0] if s else len(ws))):
                fuera[c["corte"]] = faltan
    out = []
    for n, c in enumerate(cortes):
        def suelto(ks, lugar, sigue):
            return {"fuera": True, "clip": c["clip"], "lugar": lugar, "sigue": sigue, "palabras": [[k, 1, todas[c["clip"]][k]["t"]] for k in ks]}
        if ks := fuera.get(-1 - c["corte"]):
            out.append(suelto(ks, c["corte"], False))
        out.append({"corte": c["corte"], "clip": c["clip"], "palabras": c["palabras"]})
        if ks := fuera.get(c["corte"]):
            s = cortes[n + 1] if n + 1 < len(cortes) else None
            out.append(suelto(ks, c["corte"] + 1, bool(s and s["clip"] == c["clip"] and s["ks"] and s["ks"][0] == ks[-1] + 1)))
    return out


OPERACIONES = {f.__name__: f for f in (propiedades, quitar, mover, borde, sonido, dividir, agregar, reemplazar, quitar_palabras, recuperar, corregir, montar, cambiar_frase)}


def aplicar(p, plan, op, datos):
    """(plan nuevo, mensajes para el usuario, qué queda elegido: None si no cambia y {} si nada)."""
    f = OPERACIONES.get(op) or fallo(f"no existe la operación «{op}»")
    nuevo, mensajes = copy.deepcopy(plan), []
    elegido = f(p, nuevo, datos, Vista(p, plan), mensajes)
    for k in ("broll", "textos", "efectos", "capas", "faltantes"):
        if nuevo.get(k) == []:
            del nuevo[k]
    return nuevo, mensajes, elegido


def empezar(p, formato="vertical", frases=None):
    """Primer plan de un proyecto: con las frases elegidas o con todas las tomas enteras, una detrás de otra."""
    if formato not in montaje.FORMATOS:
        fallo("el formato es vertical u horizontal")
    if frases:
        plan = {"formato": formato, "cortes": []}
        montar(p, plan, {"frases": frases}, None, [])
        return plan
    cortes = []
    for f in clips(p):
        ws = _palabras(p, f.name)
        cortes.append({"clip": f.name, "inicio": round(max(0, ws[0]["i"] - 0.1), 3) if ws else 0,
                       "fin": round(ws[-1]["f"] + 0.1, 3) if ws else round(montaje.dur_video(f), 3)})
    return {"formato": formato, "cortes": cortes} if cortes else fallo("el proyecto no tiene tomas en original/")
