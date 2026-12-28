"""Montaje del Reel según plan.json (v2): voz, cámara, B-roll, textos, subtítulos y mezcla.

Los 'cortes' son la columna: su audio suena completo y su imagen se ve donde no hay B-roll. Cada pieza
visible se renderiza sola, con cuadros exactos, y al final se unen: nunca hay muchas entradas abiertas.

trabajo/linea.json describe el resultado. Tiempos en segundos del Reel final salvo 'desde' (toma original):
 version (2), proyecto, formato ("vertical"|"horizontal"), borrador, archivo (mp4 final; aún no existe con --simular), ancho, alto, fps, cuadros, duracion
 segmentos  [{tipo: "camara"|"broll", indice, archivo, desde, inicio, fin, cuadros}]  lo que se ve, en orden, sin
            huecos; indice apunta a plan.cortes o a broll (desde 0)
 voz        [{corte, clip, desde, inicio, fin, cuadros}]  tramos de audio (un corte da varios si se quitan pausas)
 pausas     [{en, duracion, antes, despues}]  silencios quitados: segundo del Reel, cuánto y entre qué palabras
 palabras   [{t, i, f, corte}]  ya corregidas
 broll      [{n (posición en plan.broll, desde 0), archivo, ruta, tipo: "video"|"foto", desde, inicio, fin, duracion, cuadros, movimiento, encuadre, zoom, color,
              motivo, razon, ampliacion (>1 = se estira más allá de su resolución), sonido, audio: null o
              {inicio, fin, adelanto, cola} (tramo real en que suena)}]  ordenado por inicio
 subtitulos [{texto, lineas, inicio, fin, caja}]      textos [{n, texto, estilo, inicio, fin, caja}]
 gancho     null o {texto, lineas, inicio, fin, caja}; mientras está no hay subtítulos
            caja = [x0, y0, x1, y1] en píxeles de lo que ocupa la letra; null si no se encontró la fuente
 faltantes  [{n, que, inicio, fin}]  tomas que aún no existen; mientras tanto se ve la cámara
 capas      [{archivo, inicio, fin}]            efectos [{tipo, en, volumen}]
 musica     null o {archivo, volumen}           avisos [texto]
"""
import difflib, functools, io, itertools, math, os, re, subprocess, sys, time, unicodedata

from pathlib import Path

from comun import (FFS, FPS, H, IMAGEN, RAIZ, SR, VIDEO, W, correr, dentro, escribir, existente, fallo, ff, leer, sondear)

BT709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
HDR = ("arib-std-b67", "smpte2084")
MOVIMIENTOS = ("ninguno", "acercar", "alejar", "izquierda", "derecha")
S = 1.5  # el movimiento se calcula a mayor resolución y luego se reduce
MUESTRAS = SR // FPS
FUNDO = "141414"
DESTELLO = 15  # cuadros: ver la cámara menos de medio segundo junto a un B-roll parece error
AHORRO = 0.25  # segundos: por menos no vale la pena un salto en la cara
COLORES = ("ninguno", "sobrio", "archivo", "cine")
EJEMPLOS = {"texto": "Escribe aquí", "gancho": "Escribe el gancho"}  # lo que pone el editor hasta que el usuario escribe
# Lienzo, color de partida y zona donde nada estorba. En horizontal el margen derecho libra los botones de Instagram.
FORMATOS = {"vertical": {"lienzo": (1080, 1920), "color": "ninguno", "segura": (90, 270, 890, 1480)},
            "horizontal": {"lienzo": (1920, 1080), "color": "cine", "segura": (160, 70, 1690, 1010)}}
FORMATO = "vertical"
DEBILES = set("""el la los las un una unos unas lo al del de a en con por para sin sobre entre hasta desde hacia según
tras ante bajo contra y e o u ni que si como pero porque cuando donde mi tu su mis tus sus nuestro nuestra me te se nos
le les ya casi solo sólo siempre nunca aún todavía también más menos este esta estos estas ese esa esos esas cada muy tan no es son fue era ser ha han he hay""".split())


# ---------- lectura del plan ----------

LISTAS = {
    "cortes": "clip inicio fin zoom x y color pausa_maxima",
    "broll": "archivo desde inicio duracion hasta movimiento encuadre zoom x y color sonido adelanto_sonido cola_sonido motivo razon",
    "textos": "texto estilo inicio duracion hasta y",
    "efectos": "tipo en volumen",
    "capas": "archivo inicio duracion",
    "faltantes": "que inicio duracion hasta",
}
SINGULAR = {"cortes": "corte", "faltantes": "faltante"}
OBJETOS = {"gancho": "texto hasta y", "musica": "archivo volumen", "portada": "en texto y zoom imagen_x imagen_y entera"}
OTRAS = ("formato", "tipografia", "subtitulos", "correcciones", "pausa_maxima", "aire")


def usar_formato(plan):
    """Fija el lienzo de todo el módulo (cada proceso arma un solo Reel) y devuelve la marca con los ajustes del formato."""
    global W, H, FORMATO
    FORMATO = opcion(plan, "formato", tuple(FORMATOS), "vertical", "plan.json") if isinstance(plan, dict) else "vertical"
    W, H = FORMATOS[FORMATO]["lienzo"]

    def unir(a, b):
        return {**a, **{k: unir(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v for k, v in b.items()}}
    marca = leer(RAIZ / "marca/marca.json")
    return con_tipografia(unir(marca, marca.get("formatos", {}).get(FORMATO, {})), plan if isinstance(plan, dict) else {})


def con_tipografia(marca, plan):
    """Pone la pareja de letras del plan o, si no dice, la del formato. «propia» deja las fuentes escritas en marca.json.

    Los tamaños de marca.json valen para cualquier letra: cada pareja trae su escala para que las mayúsculas midan lo mismo."""
    todas = marca.get("tipografias", {})
    marca["tipografia"] = opcion(plan, "tipografia", (*todas, "propia"), marca.get("tipografia", "propia"), "plan.json")
    if marca["tipografia"] == "propia":
        return marca
    if marca["tipografia"] not in todas:
        fallo(f"marca.json: la tipografía «{marca['tipografia']}» no está en 'tipografias'")
    t, d = todas[marca["tipografia"]], marca["textos"]

    def poner(x, *claves):
        for n, clave in claves:
            x[f"fuente{n}"], x[f"tamano{n}"] = t[clave], round(x.get(f"tamano{n}", x["tamano"]) * t[f"escala_{clave}"])
    poner(marca["subtitulos"], ("", "texto"))
    poner(marca["gancho"], ("", "titulo"))
    poner(d["fecha"], ("", "titulo"))
    poner(d["nombre"], ("2", "texto"), ("", "texto"))
    poner(d["dato"], ("2", "texto"), ("", "titulo"))
    return marca


def color_de(d, donde):
    return opcion(d, "color", COLORES, FORMATOS[FORMATO]["color"], donde)


def numero(d, clave, donde, defecto=None, minimo=-math.inf, maximo=math.inf):
    v = d.get(clave, defecto)
    if clave not in d and defecto is None:
        fallo(f"{donde}: falta '{clave}'")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        fallo(f"{donde}: '{clave}' debe ser un número con punto decimal, no {v!r}")
    if not minimo <= v <= maximo:
        fallo(f"{donde}: '{clave}' es {v:g} y va " + (f"de {minimo:g} a {maximo:g}" if maximo < math.inf else f"de {minimo:g} en adelante"))
    return float(v)


def validar(plan, p):
    """Estructura del plan. Devuelve avisos de las claves que no existen: se ignorarían en silencio."""
    if not isinstance(plan, dict):
        fallo("plan.json debe ser un objeto { ... } con 'cortes'")
    avisos = []

    def claves(d, conocidas, donde):
        for k in d:
            if k not in conocidas:
                cerca = difflib.get_close_matches(k, conocidas, 1)
                avisos.append(f"{donde}: '{k}' no existe y se ignora" + (f"; ¿querías '{cerca[0]}'?" if cerca else ""))

    def elemento(d, conocidas, donde):
        if not isinstance(d, dict):
            fallo(f"{donde} debe ser un objeto {{ ... }}, no {d!r}")
        claves(d, conocidas.split(), donde)
        for k, base in (("clip", "original"), ("archivo", "recursos")):
            if k in conocidas.split():
                if not isinstance(d.get(k), str) or not d[k]:
                    fallo(f"{donde}: falta '{k}'")
                dentro(p / base, d[k], donde)

    claves(plan, [*LISTAS, *OBJETOS, *OTRAS], "plan.json")
    for k, conocidas in LISTAS.items():
        if not isinstance(plan.get(k, []), list):
            fallo(f"plan.json: '{k}' debe ser una lista [ ... ]")
        for n, d in enumerate(plan.get(k, []), 1):
            elemento(d, conocidas, f"{SINGULAR.get(k) or k.removesuffix('s')} {n}")
    if not plan.get("cortes"):
        fallo("plan.json no tiene cortes")
    for n, c in enumerate(plan["cortes"], 1):
        for k in ("inicio", "fin"):
            numero(c, k, f"corte {n}")
    for k, conocidas in OBJETOS.items():
        if plan.get(k):
            elemento(plan[k], conocidas, k)
    c = plan.get("correcciones", {})
    if not isinstance(c, dict) or not all(isinstance(v, str) and k.split() and v.split() for k, v in c.items()):
        fallo("'correcciones' debe ser {\"mal oída\": \"correcta\"}")
    if not isinstance(plan.get("subtitulos", True), bool):
        fallo("'subtitulos' es true o false")
    return avisos


# ---------- voz: cortes, pausas y palabras ----------

@functools.cache
def info(f):
    return sondear(f)


@functools.cache
def dur_video(f):
    """Hasta dónde llega la imagen, que puede acabar antes que el audio."""
    v = info(f)["video"] or fallo(f"{f.name} no tiene imagen")
    if v.get("duration"):
        return min(info(f)["dur"], float(v["duration"]))
    for ini in (max(0, info(f)["dur"] - 10), 0):  # .mkv y .webm no la traen: se mira el último cuadro
        s = correr(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,duration_time",
                    "-read_intervals", f"{ini}%", "-of", "csv=p=0", f])
        ts = [[float(x) for x in r.split(",") if x not in ("", "N/A")] for r in s.splitlines()]
        if any(ts):
            return min(info(f)["dur"], max(sum(t) for t in ts if t))
    return info(f)["dur"]


def pcm(f, ini, muestras):
    """Audio estéreo de un archivo con un número exacto de muestras; silencio donde no hay material."""
    import numpy as np
    out = np.zeros((muestras, 2), dtype=np.float32)
    salto = max(0, round(-ini * SR))  # antes del segundo 0 no hay nada
    if muestras <= salto or not info(f)["audio"]:
        return out
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, ini):.5f}", "-t", f"{(muestras - salto) / SR + 0.1:.4f}",
                        "-i", str(f), "-map", "0:a:0", "-af", f"aresample={SR}:async=1:first_pts=0", "-ac", "2",
                        "-f", "f32le", "-"], capture_output=True)
    if r.returncode:
        fallo(f"no pude leer el audio de {f.name}: {r.stderr.decode(errors='replace')[-500:]}")
    x = np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2)[:muestras - salto]
    out[salto:salto + len(x)] = x
    return out


@functools.cache
def cola_real(f, cierre, limite):
    """La transcripción suele cerrar la palabra antes de tiempo (cierre): busca dónde se apaga de verdad la voz."""
    import numpy as np
    paso = SR // 50
    ini = max(0, cierre - 0.25)
    x = pcm(f, ini, int((limite - ini) * SR))
    n = len(x) // paso
    if n < 2:
        return cierre
    e = np.sqrt((x[:n * paso].mean(1).reshape(n, paso) ** 2).mean(1))
    k0 = min(n - 1, round((cierre - ini) * 50))
    ref = e[:k0 + 1].max()
    for k in range(k0, n):
        if e[k] < ref * 0.08:
            return max(cierre, ini + k / 50)
    return cierre  # nunca baja: es ruido de fondo, no voz


def tramos(plan, p, guardar=()):
    """Convierte los cortes en tramos exactos por cuadro: respeta sílabas, deja aire y quita pausas internas.

    guardar: pausas {(corte, segundo en que sigue la voz)} que se conservan."""
    pausa, aire = numero(plan, "pausa_maxima", "plan.json", 0.45, 0), numero(plan, "aire", "plan.json", 0.25, 0, 2)
    antes, cortes, out = aire / 2, [], []
    for n, c in enumerate(plan["cortes"], 1):
        donde = f"corte {n}"
        for k, defecto, a, b in (("zoom", 1, 1, 4), ("x", 0.5, 0, 1), ("y", 0.5, 0, 1), ("pausa_maxima", pausa, 0, math.inf)):
            numero(c, k, donde, defecto, a, b)
        color_de(c, donde)
        pide_ini, pide_fin = c["inicio"], c["fin"]
        f = p / "original" / c["clip"]
        if not f.is_file():
            fallo(f"corte {n}: no existe {f}")
        dur = dur_video(f)
        ini, fin = max(0.0, pide_ini), min(pide_fin, dur)
        if fin - ini < 1 / FPS:
            fallo(f"corte {n}: rango inválido {pide_ini:g} - {pide_fin:g}; la toma dura {dur:.2f} s")
        pj = p / "trabajo" / f"{f.stem}.palabras.json"
        todas = leer(pj) if pj.exists() else []
        ks = [k for k, w in enumerate(todas) if ini <= (w["i"] + w["f"]) / 2 < fin]
        pal = [todas[k] for k in ks]
        if pal:
            previa = todas[ks[0] - 1]["f"] if ks[0] else 0
            sigue = todas[ks[-1] + 1]["i"] if ks[-1] + 1 < len(todas) else dur
            ini = min(pal[0]["i"], max(previa, min(ini, pal[0]["i"] - antes)))
            tope = max(pal[-1]["f"], min(sigue, dur))
            real = cola_real(f, pal[-1]["f"], min(tope, pal[-1]["f"] + 0.4))
            fin = min(tope, max(fin, real + aire))
        previo = cortes[-1] if cortes else None
        if previo and previo["f"] == f and previo["pide_fin"] <= pide_ini + 0.001 and ini < previo["fin"]:
            ini = previo["fin"] = max(previo["ultima"], min(ini, previo["fin"]))  # el aire no se repite entre cortes seguidos
        cortes.append({"c": c, "f": f, "ini": ini, "fin": fin, "pal": pal, "pide_fin": pide_fin,
                       "ultima": pal[-1]["f"] if pal else fin})
    for n, k in enumerate(cortes):
        rangos, tope = [[k["ini"], k["fin"], None]], k["c"].get("pausa_maxima", pausa)
        for x, y in zip(k["pal"], k["pal"][1:]) if tope else ():
            if y["i"] - x["f"] <= max(tope, aire + antes + AHORRO) or (n, y["i"]) in guardar:
                continue
            fin, sigue = cola_real(k["f"], x["f"], min(y["i"], x["f"] + 0.4)) + aire, y["i"] - antes
            if sigue - fin >= AHORRO:
                rangos[-1][1] = fin
                rangos.append([sigue, k["fin"], {"duracion": round(sigue - fin, 2), "antes": x["t"], "despues": y["t"], "id": (n, y["i"])}])
        for i, f2, quitada in rangos:
            suyas = [w for w in k["pal"] if i <= (w["i"] + w["f"]) / 2 < f2]  # antes de mover i: ese ajuste se comía una «y» al empezar
            if out and out[-1]["ruta"] == k["f"] and abs(out[-1]["f"] - i) < 1e-6:
                i = out[-1]["i"] + out[-1]["cuadros"] / FPS  # cortes seguidos: continúa justo donde quedó el anterior
            out.append({**k["c"], "ruta": k["f"], "i": i, "f": f2, "cuadros": max(1, math.ceil((f2 - i) * FPS - 0.01)), "corte": n, "quitada": quitada, "pal": suyas})
    b = 0
    for t in out:
        t["base"], b = b, b + t["cuadros"]
    return out


def nucleo(s):
    s = unicodedata.normalize("NFD", s.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(ch for ch in s if not unicodedata.combining(ch)))


def palabras(ts, plan, avisos=None):
    out = []
    for t in ts:
        base, dur = t["base"] / FPS, t["cuadros"] / FPS
        for w in t["pal"]:
            i = base + max(0, w["i"] - t["i"])
            out.append({"t": limpio(w["t"]), "o": w["t"], "i": round(i, 3), "f": round(max(i, base + min(dur, w["f"] - t["i"])), 3),
                        "corte": t["corte"]})
    return corregir(out, plan.get("correcciones", {}), [] if avisos is None else avisos)


def corregir(pals, correcciones, avisos):
    """Aplica las correcciones, de una o varias palabras, y conserva la puntuación de los extremos."""
    signos = ".,;:!?¡¿…\"()«»“”"
    hechas = set()  # posiciones ya corregidas: una corrección no se aplica sobre otra
    for mal, bien in sorted(correcciones.items(), key=lambda c: -len(c[0].split())):
        busca, nuevo, veces, k = [x.strip(signos).lower() for x in mal.split()], bien.split(), 0, 0
        while k + len(busca) <= len(pals):
            g = pals[k:k + len(busca)]
            if ([w["o"].strip(signos).lower() for w in g] != busca or g[0]["corte"] != g[-1]["corte"]
                    or any(id(w) in hechas for w in g)):
                k += 1
                continue
            a, z = g[0]["t"], g[-1]["t"]
            ts = list(nuevo)
            ts[0] = a[:len(a) - len(a.lstrip(signos))] + ts[0]
            ts[-1] += z[len(z.rstrip(signos)):]
            if len(ts) == len(g):
                g = [{**w, "t": limpio(t)} for w, t in zip(g, ts)]
            else:  # no hay un tiempo para cada palabra: quedan como una sola
                g = [{**g[0], "t": limpio(" ".join(ts)), "o": " ".join(w["o"] for w in g), "f": g[-1]["f"]}]
            pals[k:k + len(busca)] = g
            hechas |= {id(w) for w in g}
            k, veces = k + len(g), veces + 1
        if not veces:
            avisos.append(f"la corrección «{mal}» no se aplicó: copia las palabras tal como salen en transcripcion.md")
    return pals


def buscar(frase, pals, donde, ocurrencia=1, tras=0.0):
    """(inicio, fin) de una frase dicha en el Reel, sin importar acentos, mayúsculas ni puntuación."""
    busca = [n for n in map(nucleo, frase.split()) if n]
    if not busca:
        fallo(f"{donde}: la frase está vacía")
    mejor = (0, 0)
    for campo in ("t", "o"):  # corregida y tal como se transcribió
        toks = [(n, w) for w in pals for n in map(nucleo, w[campo].split()) if n]
        hay = [k for k in range(len(toks) - len(busca) + 1) if [n for n, _ in toks[k:k + len(busca)]] == busca]
        hay = [k for k in hay if toks[k][1]["i"] >= tras - 0.001]
        if len(hay) >= ocurrencia:
            k = hay[ocurrencia - 1]
            return toks[k][1]["i"], toks[k + len(busca) - 1][1]["f"]
        if hay:
            fallo(f"{donde}: {f'después de {tras:.2f} s, ' if tras else ''}«{frase}» aparece {len(hay)} vez/veces y pides la {ocurrencia}"
                  + ("; en 'hasta' se cuenta desde el inicio del elemento" if tras else ""))
        for k in range(len(toks)):
            r = difflib.SequenceMatcher(None, " ".join(busca), " ".join(n for n, _ in toks[k:k + len(busca)])).ratio()
            mejor = max(mejor, (r, toks[k][1]["i"]))
    if not pals:
        fallo(f"{donde}: no hay palabras transcritas; ejecuta 'reel transcribir' o usa segundos")
    cerca = sorted(sorted(pals, key=lambda w: abs(w["i"] - mejor[1]))[:10], key=lambda w: w["i"])
    fallo(f"{donde}: no encuentro «{frase}»{f' después de {tras:.2f} s' if tras else ''}. Lo más parecido: "
          + " ".join(f"{w['t']}({w['i']:.2f})" for w in cerca))


def momento(v, pals, donde, borde=0, tras=0.0):
    """Segundos, o {"frase", "ocurrencia"}: borde 0 = donde empieza la frase, 1 = donde termina."""
    if isinstance(v, dict):
        return buscar(str(v.get("frase", "")), pals, donde, int(numero(v, "ocurrencia", donde, 1, 1)), tras)[borde]
    if v is None or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        fallo(f"{donde}: pon segundos o {{\"frase\": \"...\"}}, no {v!r}")
    return float(v)


# ---------- resolver el plan ----------

def recurso(p, nombre, musica=False):
    for base in (p / "recursos", RAIZ / "marca", *([RAIZ / "marca/musica"] if musica else [])):
        if (base / nombre).is_file():
            return base / nombre
    fallo(f"no encuentro el recurso {nombre} en recursos/ ni en marca/")


def lapso(b, pals, donde, duracion=None):
    """(inicio, fin) en segundos de un elemento con 'inicio' y 'duracion' o 'hasta'."""
    ini = momento(b.get("inicio", 0), pals, donde)
    if "hasta" in b:
        if "duracion" in b:
            fallo(f"{donde}: pon 'duracion' o 'hasta', uno de los dos")
        return ini, momento(b["hasta"], pals, donde, 1, ini)
    return ini, ini + numero(b, "duracion", donde, duracion, 0)


def opcion(b, clave, valores, defecto, donde):
    v = b.get(clave, defecto)
    if v not in valores:
        fallo(f"{donde}: {clave} '{v}' no existe; usa {', '.join(valores)}")
    return v


def resolver_broll(plan, p, pals, total, saltos, avisos):
    out = []
    for n, b in enumerate(plan.get("broll", []), 1):
        donde = f"broll {n} ({b.get('archivo')})"
        r = recurso(p, b["archivo"])
        foto = r.suffix.lower() in IMAGEN
        if not foto and r.suffix.lower() not in VIDEO:
            fallo(f"{donde}: formato no admitido; convierte la foto a JPG o el video a MP4")
        ini, fin = lapso(b, pals, donde)
        a, e = round(ini * FPS), round(fin * FPS)
        if e > total and e - total <= 8:
            e = total
        if a < 0 or e > total or e - a < 2:
            fallo(f"{donde}: va de {ini:.2f} a {fin:.2f} s y el Reel dura {total / FPS:.2f} s")
        out.append({"n": n - 1, "b": b, "donde": donde, "ruta": r, "foto": foto, "a": a, "e": e,
                    "desde": 0.0 if foto else numero(b, "desde", donde, 0, 0),
                    "mov": opcion(b, "movimiento", MOVIMIENTOS, "ninguno", donde),
                    "enc": opcion(b, "encuadre", ("llenar", "ajustar"), "llenar", donde),
                    "zoom": numero(b, "zoom", donde, 1, 1, 4), "color": color_de(b, donde)})
        centro(out[-1])
        if out[-1]["enc"] == "ajustar" and out[-1]["mov"] in ("izquierda", "derecha"):
            fallo(f"{donde}: 'ajustar' muestra la imagen completa; solo admite acercar, alejar o ninguno")
        if out[-1]["enc"] == "ajustar" and out[-1]["zoom"] > 1:
            fallo(f"{donde}: 'zoom' cierra la toma y 'ajustar' la muestra completa; usa uno de los dos")
    out.sort(key=lambda b: b["a"])
    for n, x in enumerate(out):  # entra desde el corte de cámara anterior si está pegado a él
        ant = max((s for s in saltos if s <= x["a"] and (not n or s >= out[n - 1]["e"])), default=x["a"])
        if x["a"] - ant < DESTELLO and (x["foto"] or dur_video(x["ruta"]) - x["desde"] >= (x["e"] - ant) / FPS):
            x["a"] = ant
    for x, y in zip(out, [*out[1:], None]):
        sig = y["a"] if y else total
        if 0 < x["e"] - sig <= 6 and sig - x["a"] > 6:
            x["e"] = sig  # las palabras no caen en cuadros exactos: se empalma
        if sig < x["e"]:
            fallo(f"{x['donde']} y {y['donde']} se enciman entre {sig / FPS:.2f} y {x['e'] / FPS:.2f} s")
        libre = 1e9 if x["foto"] else math.floor((dur_video(x["ruta"]) - x["desde"]) * FPS + 0.01)
        junto = min([s for s in saltos if s >= x["e"]] + [sig])  # el siguiente cambio de imagen
        if 0 < junto - x["e"] < DESTELLO and libre >= junto - x["a"]:
            x["e"] = junto
        if libre < x["e"] - x["a"]:
            fallo(f"{x['donde']}: necesita {(x['e'] - x['a']) / FPS:.2f} s desde {x['desde']:.2f}, pero al clip le quedan "
                  f"{max(0, libre) / FPS:.2f} s. Acorta el hueco o usa otra toma")
    for b in out:
        resolver_sonido(b, total, avisos)
        b["amplia"] = ampliacion(b)
        if b["amplia"] > 1.8:
            avisos.append(f"{b['donde']}: baja resolución, se amplía {b['amplia']:.1f} veces"
                          + ("; prueba encuadre 'ajustar'" if b["enc"] == "llenar" else ""))
    return out


def resolver_sonido(b, total, avisos):
    d, b["audio"] = b["b"], None
    b["sonido"] = numero(d, "sonido", b["donde"], 0, 0, 1)
    pide = [numero(d, k, b["donde"], 0, 0) for k in ("adelanto_sonido", "cola_sonido")]
    if not b["sonido"]:
        return
    if b["foto"] or not info(b["ruta"])["audio"]:
        fallo(f"{b['donde']}: pide sonido y el archivo no tiene audio")
    hay = [min(b["desde"], b["a"] / FPS),
           min(info(b["ruta"])["dur"] - b["desde"] - (b["e"] - b["a"]) / FPS, (total - b["e"]) / FPS)]
    real = [max(0.0, min(x, y)) for x, y in zip(pide, hay)]
    for k, x, y in zip(("adelanto_sonido", "cola_sonido"), pide, real):
        if x - y > 0.02:
            avisos.append(f"{b['donde']}: {k} queda en {y:.2f} s, no hay más material")
    b["audio"] = {"inicio": round(b["a"] / FPS - real[0], 3), "fin": round(b["e"] / FPS + real[1], 3),
                  "adelanto": round(real[0], 3), "cola": round(real[1], 3)}


@functools.cache
def medidas_foto(f):
    """Ancho y alto ya derecha. La lee completa: una foto dañada debe fallar aquí y no a medio render."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 200_000_000
    try:
        with Image.open(f) as im:
            w, h = im.size
            giro = im.getexif().get(0x0112, 1) >= 5
            im.draft("RGB", (W // 2, H // 2))
            im.load()
    except (OSError, SyntaxError, Image.DecompressionBombError):
        fallo(f"no se puede leer la foto {f.name}: está dañada o es de otro formato (las HEIC de iPhone, por ejemplo). "
              "Expórtala como JPG e impórtala con './reel fotos agregar'")
    return (h, w) if giro else (w, h)


def medidas(b):
    if b["foto"]:
        return medidas_foto(b["ruta"])
    v = info(b["ruta"])["video"]
    giro = next((abs(int(d["rotation"])) for d in v.get("side_data_list", []) if "rotation" in d), 0)
    return (v["height"], v["width"]) if giro % 180 == 90 else (v["width"], v["height"])


def ampliacion(b):
    w, h = medidas(b)
    lienzo_w, z = geometria(b)
    if b["enc"] == "ajustar":
        return round(min(W / w, H / h), 2)
    return round(max(lienzo_w / w, H / h) * z * b["zoom"], 2)


def geometria(b):
    """(ancho del lienzo en px finales, zoom máximo). Velocidad baja y constante: tomas largas no recorren más."""
    d = (b["e"] - b["a"]) / FPS
    if b["mov"] in ("izquierda", "derecha"):
        return W * (1 + min(0.10, 0.022 * d)), 1.0
    return W, 1 + min(0.08, 0.018 * d) if b["mov"] != "ninguno" else 1.0


# ---------- imagen ----------

@functools.cache
def hay_nvenc():
    """El FFmpeg puede traer NVENC y aun así fallar por un driver viejo: se prueba de verdad."""
    return subprocess.run(["ffmpeg", "-v", "quiet", "-f", "lavfi", "-i", "color=s=256x256:d=0.1", "-c:v", "h264_nvenc",
                           "-f", "null", "-"], capture_output=True).returncode == 0


def codec(rapido, q):
    if hay_nvenc():
        op = ["-preset", "p1", "-cq", "30"] if rapido else ["-preset", "p6", "-tune", "hq", "-cq", str(q)]
        return ["-c:v", "h264_nvenc", *op, "-b:v", "0", "-pix_fmt", "yuv420p"]
    if rapido:
        op = ["-preset", "ultrafast", "-crf", "27"]
    else:  # sin saltarse bloques casi quietos: así el movimiento lento sale parejo
        op = ["-preset", "veryfast" if q < 18 else "medium", "-crf", str(q), "-x264-params",
              "no-fast-pskip=1:no-dct-decimate=1:rc-lookahead=15"]
    return ["-c:v", "libx264", *op, "-threads", "4", "-pix_fmt", "yuv420p"]  # más hilos son cientos de MB más


def a_sdr(f):
    """Lleva cualquier toma a BT.709. El HDR de celular se convierte después de reducir, para no gastar memoria."""
    if info(f)["video"].get("color_transfer") in HDR:
        return ["zscale=t=linear:npl=203", "format=gbrpf32le", "zscale=p=bt709", "tonemap=mobius:param=0.5:desat=0:peak=5",
                "zscale=t=bt709:m=bt709:r=tv", "format=yuv420p"]
    return ["scale=out_color_matrix=bt709:out_range=tv", "format=yuv420p"]


def tono(color):
    return {"ninguno": [], "sobrio": ["eq=contrast=1.04:saturation=0.88"],
            "archivo": ["hue=s=0", "eq=contrast=0.96"],
            # Sombras hondas y algo frías, piel natural. La matriz va escrita: sin ella FFmpeg podría suponer otra.
            "cine": ["scale=in_color_matrix=bt709:in_range=tv:out_range=pc", "format=gbrp",
                     "colorbalance=rs=-0.035:bs=0.03:rh=0.02:bh=-0.015", "curves=all='0/0 0.25/0.215 0.5/0.49 0.8/0.81 1/0.985'",
                     "scale=out_color_matrix=bt709:in_range=pc:out_range=tv", "format=yuv420p", "eq=saturation=0.86"]}[color]


def llenar(w, h, x, y, zoom=1):
    return [f"scale={par(w * zoom)}:{par(h * zoom)}:force_original_aspect_ratio=increase:flags=lanczos", f"crop={w}:{h}:(iw-ow)*{x}:(ih-oh)*{y}"]


def par(v):
    return round(v / 2) * 2


def camara(t, salto, cuadros, destino, rapido):
    z = t.get("zoom", 1)
    vf = [f"fps={FPS}:start_time=0", f"scale={par(W * z)}:{par(H * z)}:force_original_aspect_ratio=increase:flags=lanczos",
          f"crop={W}:{H}:(iw-ow)*{t.get('x', 0.5)}:(ih-oh)*{t.get('y', 0.5)}", *a_sdr(t["ruta"]), *tono(color_de(t, "corte")),
          "setsar=1", "tpad=stop_mode=clone:stop_duration=0.2"]
    pieza(["-ss", f"{t['i'] + salto / FPS:.4f}", "-t", f"{cuadros / FPS + 0.2:.4f}", "-i", t["ruta"]], vf, cuadros, destino,
          rapido, f"corte {t['corte'] + 1}")


def pieza(entrada, vf, cuadros, destino, rapido, donde):
    ff("-filter_threads", "2", "-threads", "2", *entrada, "-map", "0:v:0", "-an", "-vf", ",".join(vf), "-frames:v", cuadros, *codec(rapido, 16), *BT709, destino)
    n = int(correr(["ffprobe", "-v", "error", "-select_streams", "v", "-count_packets", "-show_entries",
                    "stream=nb_read_packets", "-of", "csv=p=0", destino]).strip().strip(",") or 0)
    if n != cuadros:
        fallo(f"{donde}: salieron {n} cuadros de {cuadros}; la toma termina antes de lo que dice el archivo")


def preparar_foto(b, w, h, zmax, destino):
    """Orienta, pasa a sRGB, encuadra y deja la foto al tamaño del lienzo."""
    from PIL import Image, ImageCms, ImageOps
    im = Image.open(b["ruta"])
    perfil = im.info.get("icc_profile")
    im.draft("RGB", (w * 2, h * 2))  # JPG enormes: se leen ya reducidos
    im = ImageOps.exif_transpose(im)
    if "A" in im.getbands() or im.mode == "P":
        im = im.convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, f"#{FUNDO}"), im).convert("RGB")
    elif perfil and im.mode in ("RGB", "CMYK"):
        try:
            im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(perfil)), ImageCms.createProfile("sRGB"),
                                           outputMode="RGB")
        except ImageCms.PyCMSError:
            pass  # perfil dañado: se usa tal cual
    im = im.convert("RGB")
    x, y = centro(b)
    if b["color"] == "archivo":  # mismo negro, mismo blanco y sin tintes: así conviven fotos de épocas distintas
        gris = ImageOps.grayscale(im)
        im = Image.blend(gris, ImageOps.autocontrast(gris, cutoff=0.5), 0.7).point(lambda v: 9 + v * 0.93).convert("RGB")
    if b["enc"] == "ajustar":
        k = min(w / im.width, h / im.height) / zmax
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        lienzo = Image.new("RGB", (w, h), f"#{FUNDO}")
        lienzo.paste(im, ((w - im.width) // 2, round((h - im.height) * y)))
        im, b["foco"] = lienzo, (0.5, (round((h - im.height) * y) + im.height / 2) / h)
    else:
        k = max(w / im.width, h / im.height) * b["zoom"]
        aw, ah = w / k, h / k
        izq, arr = (im.width - aw) * x, (im.height - ah) * y
        im = im.resize((w, h), Image.LANCZOS, box=(izq, arr, izq + aw, arr + ah))
        b["foco"] = (x, y)
    im.save(destino, compress_level=1)


def centro(b):
    """En 'ajustar' la imagen va un poco arriba del centro (en vertical) para dejar sitio a los subtítulos."""
    return (numero(b["b"], "x", b["donde"], 0.5, 0, 1),
            numero(b["b"], "y", b["donde"], 0.37 if b["enc"] == "ajustar" and FORMATO == "vertical" else 0.5, 0, 1))


def mover(b, n, z):
    """Movimiento con precisión de 1/256 de píxel. Arranca y frena suave, pero nunca se detiene del todo."""
    if b["mov"] == "ninguno":
        return []
    t = f"(on/{max(1, n - 1)})"
    p = f"(0.6*{t}+0.4*{t}*{t}*(3-2*{t}))"
    if b["mov"] in ("izquierda", "derecha"):
        parte = f"{W / geometria(b)[0]:.6f}"
        p = p if b["mov"] == "derecha" else f"(1-{p})"
        x0, x1, y0, y1 = f"W*(1-{parte})*{p}", f"W*(1-{parte})*{p}+W*{parte}", "0", "H"
    else:
        p = p if b["mov"] == "acercar" else f"(1-{p})"
        k, (fx, fy) = f"exp(-{math.log(z):.6f}*{p})", b["foco"]
        x0, y0 = f"W*(1-{k})*{fx:.4f}", f"H*(1-{k})*{fy:.4f}"
        x1, y1 = f"{x0}+W*{k}", f"{y0}+H*{k}"
    return [f"perspective=x0='{x0}':y0='{y0}':x1='{x1}':y1='{y0}':x2='{x0}':y2='{y1}':x3='{x1}':y3='{y1}'"
            ":interpolation=cubic:sense=source:eval=frame", f"scale={W}:{H}:flags=lanczos"]


def broll(b, destino, rapido):
    n, (lienzo, z) = b["e"] - b["a"], geometria(b)
    s = S if b["mov"] != "ninguno" else 1
    w, h = par(lienzo * s), par(H * s)
    if b["foto"]:
        png = destino.with_suffix(".png")
        preparar_foto(b, w, h, z, png)
        vf = ["scale=out_color_matrix=bt709:out_range=tv", "format=yuv444p" if s > 1 else "format=yuv420p", *mover(b, n, z),
              *(tono(b["color"]) if b["color"] != "archivo" else []), "setsar=1"]
        pieza(["-loop", "1", "-framerate", FPS, "-i", png], vf, n, destino, rapido, b["donde"])
        png.unlink()
        return
    x, y = centro(b)
    b["foco"] = (x, y)
    if b["enc"] == "ajustar":
        mw, mh = medidas(b)
        k = min(w / mw, h / mh) / z
        fw, fh = par(mw * k), par(mh * k)
        encuadre = [f"scale={fw}:{fh}:flags=lanczos"]
        arr = par((h - fh) * y)
        fondo = [f"pad={w}:{h}:{par((w - fw) / 2)}:{arr}:color=0x{FUNDO}"]
        b["foco"] = (0.5, (arr + fh / 2) / h)
    else:
        encuadre, fondo = llenar(w, h, x, y, b["zoom"]), []
    vf = [f"fps={FPS}:start_time=0", *encuadre, *a_sdr(b["ruta"]), *tono(b["color"]), *fondo, "setsar=1", *mover(b, n, z)]
    pieza(["-ss", f"{b['desde']:.4f}", "-t", f"{n / FPS + 0.2:.4f}", "-i", b["ruta"]], vf, n, destino, rapido, b["donde"])


def segmentos(ts, brs):
    """Lo que se ve, en orden: B-roll donde lo hay y cámara en el resto."""
    out = [("broll", n, b["a"], b["e"], b) for n, b in enumerate(brs)]
    for t in ts:
        a, fin = t["base"], t["base"] + t["cuadros"]
        for b in brs:
            if b["a"] < fin and b["e"] > a:
                if b["a"] > a:
                    out.append(("camara", t["corte"], a, b["a"], t))
                a = b["e"]
        if a < fin:
            out.append(("camara", t["corte"], a, fin, t))
    return sorted(out, key=lambda s: s[2])


# ---------- textos ----------

def ass_color(h):
    h = h.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def ass_t(s):
    cs = max(0, round(s * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def limpio(s):
    return s.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def letra(fuente):
    """«Georgia Bold» es el estilo negrita de Georgia; «Segoe UI Semibold» sí es una familia."""
    familia = fuente.removesuffix(" Bold")
    return f"\\fn{familia}\\b{int(familia != fuente)}"


@functools.cache
def fuente_pil(nombre):
    """(letra a 1000 px, alto de su línea, altura hasta la base) para medir textos; None si no está en marca/fuentes ni en Windows."""
    from PIL import ImageFont
    rutas = {}
    for f in (RAIZ / "marca/fuentes").glob("*.[ot]tf"):
        rutas[nucleo(" ".join(ImageFont.truetype(f).getname()).removesuffix(" Regular"))] = str(f)
    if os.name == "nt":
        import winreg
        for raiz in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(raiz, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as k:
                    for n in range(winreg.QueryInfoKey(k)[1]):
                        clave, valor, _ = winreg.EnumValue(k, n)
                        rutas.setdefault(nucleo(clave.split(" (")[0]), valor)
            except OSError:
                pass
    try:
        f = ImageFont.truetype(rutas[nucleo(nombre)], 1000)
    except (KeyError, OSError):
        return None
    return f, *metricas(f.path)


def metricas(ruta):
    """Alto de línea y altura hasta la base, a 1000 px por eme. libass usa las medidas «win» de la fuente, no las de Pillow."""
    d = Path(ruta).read_bytes()
    i = int.from_bytes(d[12:16]) if d[:4] == b"ttcf" else 0
    tablas = {d[k:k + 4]: int.from_bytes(d[k + 8:k + 12]) for k in range(i + 12, i + 12 + 16 * int.from_bytes(d[i + 4:i + 6]), 16)}
    eme = int.from_bytes(d[tablas[b"head"] + 18:tablas[b"head"] + 20])
    sube, baja = (int.from_bytes(d[tablas[b"OS/2"] + k:tablas[b"OS/2"] + k + 2]) * 1000 / eme for k in (74, 76))
    return sube + baja, sube


def trazos(renglones, y, x=None):
    """Los mismos renglones que caja_texto, listos para dibujarlos fuera de libass: tamaño por eme y altura de la base."""
    out = []
    for txt, fuente, tam, salto in renglones:
        _, alto, sube = fuente_pil(fuente) or (None, 1250, 980)
        out.append({"t": txt, "fuente": fuente, "px": round(tam * 1000 / alto, 2), "x": x, "base": round(y + sube * tam / alto, 1)})
        y += salto
    return out


def dibujo(r, marca):
    """Todo el texto del Reel para la vista previa del editor: [{tipo, n, inicio, fin, trazos}]."""
    e, d, g = marca["subtitulos"], marca["textos"], marca["gancho"]
    izq = lambda rs, y: trazos([(limpio(a), b, c, c * d["interlinea"]) for a, b, c in rs], y, d["margen_izquierdo"])
    out = [{"tipo": "texto", "n": t["n"], "inicio": t["inicio"], "fin": t["fin"], "trazos": izq(*bloque_texto(t, marca))} for t in r["textos"]]
    if h := r["gancho"]:
        out.append({"tipo": "gancho", "n": 0, "inicio": 0, "fin": h["fin"], "trazos": izq([(x, g["fuente"], g["tamano"]) for x in h["lineas"]], h["y"])})
    for n, s in enumerate(r["subs"]):
        ls = [x.upper() if e.get("mayusculas") else x for x in s["lineas"]]
        out.append({"tipo": "sub", "n": n, "inicio": s["inicio"], "fin": s["fin"],
                    "trazos": trazos([(x, e["fuente"], e["tamano"], e["tamano"]) for x in ls], H - e["margen_inferior"] - e["tamano"] * len(ls))})
    return out


def caja_texto(renglones, y, x=None, borde=3):
    """Caja de renglones [(texto, fuente, tamaño, salto)]; sin x van centrados. libass escala por el alto de la línea."""
    cs = []
    for txt, fuente, tam, salto in renglones:
        if not (m := fuente_pil(fuente)):
            return None
        k = tam / m[1]
        a, b, c, d = (v * k + (m[2] * k if n % 2 else 0) for n, v in enumerate(m[0].getbbox(txt, anchor="ls")))
        izq = x if x is not None else W / 2 - (c - a) / 2 - a
        cs.append((izq + a - borde, y + b - borde, izq + c + borde, y + d + borde))
        y += salto
    return [round(f(c[n] for c in cs)) for n, f in enumerate((min, min, max, max))]


def bloque_texto(t, marca):
    """Renglones [(texto, fuente, tamaño)] y altura inicial de un elemento de 'textos'."""
    x = marca["textos"][t["estilo"]]
    rs = [(r, x["fuente" if not k else "fuente2"] if not k or "fuente2" in x else x["fuente"],
           x["tamano"] if not k else x.get("tamano2", x["tamano"])) for k, r in enumerate(t["texto"].split("\n"))]
    alto = sum(tam for _, _, tam in rs) * marca["textos"]["interlinea"]
    return rs, t.get("y", x["y"]) - (alto if t["estilo"] == "nombre" else 0)


def medir_textos(r, marca):
    e, d, g = marca["subtitulos"], marca["textos"], marca["gancho"]
    izquierda = lambda rs, y: caja_texto([(limpio(a), b, c, c * d["interlinea"]) for a, b, c in rs], y, d["margen_izquierdo"])
    for t in r["textos"]:
        t["caja"] = izquierda(*bloque_texto(t, marca))
    if r["gancho"]:
        r["gancho"]["caja"] = izquierda([(x, g["fuente"], g["tamano"]) for x in r["gancho"]["lineas"]], r["gancho"]["y"])
    for s in r["subs"]:
        ls = [x.upper() if e.get("mayusculas") else x for x in s["lineas"]]
        s["caja"] = caja_texto([(x, e["fuente"], e["tamano"], e["tamano"]) for x in ls],
                               H - e["margen_inferior"] - e["tamano"] * len(ls))


def fuentes_faltantes(marca, tr):
    """libass cambia por Arial, sin avisar, las fuentes que no encuentra."""
    d = marca["textos"]
    usadas = {marca["subtitulos"]["fuente"], marca["gancho"]["fuente"],
              *(v for k in ("fecha", "nombre", "dato") for q, v in d[k].items() if q.startswith("fuente"))}
    f = tr / "fuentes.ass"
    f.write_text("[Script Info]\nScriptType: v4.00+\n\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize\nStyle: A,Arial,20\n\n[Events]\n"
                 "Format: Layer,Start,End,Style,Text\n"
                 + "".join(f"Dialogue: 0,0:00:00.00,0:00:09.00,A,{{{letra(x)}}}a\n" for x in usadas), encoding="utf-8")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "verbose", "-f", "lavfi", "-i", "color=s=108x192:d=1", "-vf",
                        f"ass={f.name}:fontsdir=../../../marca/fuentes", "-frames:v", "1", "-f", "null", "-"],
                       cwd=tr, capture_output=True, text=True, encoding="utf-8", errors="replace")
    f.unlink()
    return sorted({pide for pide, da in re.findall(r"fontselect: \((.+?), \d+, \d+\) -> ([^,]+)", r.stderr)
                   if pide in {x.removesuffix(" Bold") for x in usadas} and not nucleo(da).startswith(nucleo(pide)[:6])})


def debil(a, b):
    """¿Queda mal separar la palabra 'a' de la 'b' que le sigue?"""
    if a[-1:] in ".,;:?!…":
        return False
    return (a.lower().strip("¿¡\"«“(") in DEBILES or a.strip("$").replace(",", "").isdigit() and b[:1].islower()
            or a[:1].isupper() and b[:1].isupper())


def lineas(pal, ancho, maximo, medir=len):
    """Reparte en líneas parejas sin dejar artículos ni preposiciones colgando. None si no cabe."""
    mejor = None
    for n in range(maximo):
        for cortes in itertools.combinations(range(1, len(pal)), n):
            ls = [pal[a:b] for a, b in zip((0, *cortes), (*cortes, len(pal)))]
            largos = [medir(" ".join(x)) for x in ls]
            if max(largos) > ancho and max(map(len, ls)) > 1:
                continue
            costo = (n * 14 + (max(largos) - min(largos)) + 14 * sum(debil(x[-1], y[0]) for x, y in zip(ls, ls[1:])))
            if mejor is None or costo < mejor[0]:
                mejor = (costo, [" ".join(x) for x in ls])
    return mejor and mejor[1]


def agrupar(pals, e):
    """Frases de 2 a 5 palabras que se leen de un vistazo; busca el mejor reparto de cada oración."""
    maxp, ancho, corridas = int(e["palabras"]), int(e["caracteres"]), []
    for x in pals:
        prev = corridas[-1][-1] if corridas else None
        if not prev or prev["t"].rstrip("\"»”)")[-1:] in tuple(".?!…") or x["i"] - prev["f"] > 0.5 or x["corte"] != prev["corte"]:
            corridas.append([])
        corridas[-1].append(x)
    out = []
    for r in corridas:
        mejor = [(0, None)] + [(1e9, None)] * len(r)
        for b in range(1, len(r) + 1):
            for a in range(max(0, b - maxp), b):
                g = [w["t"] for w in r[a:b]]
                if len(g) > 1 and not lineas(g, ancho, 2):
                    continue
                largo = len(" ".join(g))
                c = 2 + abs(largo - ancho) / 8 + 3 * sum(w[-1:] in ",;:" for w in g[:-1])
                c += 6 if len(g) == 1 and len(r) > 1 else 0
                c += 3 if r[b - 1]["f"] - r[a]["i"] < 0.6 else 0
                if b < len(r):
                    c += 9 if debil(g[-1], r[b]["t"]) else -1.5 if g[-1][-1:] in ",;:" else 0
                if mejor[a][0] + c < mejor[b][0]:
                    mejor[b] = (mejor[a][0] + c, a)
        b, gs = len(r), []
        while b:
            a = mejor[b][1]
            gs.append(r[a:b])
            b = a
        out += gs[::-1]
    return out


def subtitulos(pals, e, total, tras=0.0):
    gs, out = agrupar(pals, e), []
    for n, g in enumerate(gs):
        sig = gs[n + 1][0]["i"] if n + 1 < len(gs) else total
        fin = min(g[-1]["f"] + 0.35, sig, total)
        if 0 < sig - fin < 0.3:
            fin = sig  # sin parpadeo entre frases seguidas
        ini = max(g[0]["i"], tras)
        if fin - ini < (0.4 if tras > g[0]["i"] else 0.02):
            continue
        ts = [w["t"] for w in g]
        ts[-1] = re.sub(r"(?<!\.)[.,;:]$", "", ts[-1])  # el corte ya hace de punto y coma
        out.append({"texto": " ".join(ts), "lineas": lineas(ts, int(e["caracteres"]), 2) or [" ".join(ts)],
                    "inicio": round(ini, 3), "fin": round(fin, 3), "pal": g})
    return out


def lineas_gancho(texto, m):
    """Renglones medidos en píxeles, no en letras: ninguno pasa de la zona segura."""
    if "\n" in texto:
        return texto.split("\n")
    letra_media = m["tamano"] / 2

    def medir(s):
        c = caja_texto([(s, m["fuente"], m["tamano"], 0)], 0, borde=0)
        return (c[2] - c[0]) / letra_media if c else len(s)
    x0, _, x1, _ = FORMATOS[FORMATO]["segura"]
    return lineas(texto.split(), (x1 - x0) / letra_media, 3, medir) or fallo("el gancho es demasiado largo: debe caber en 3 renglones")


def resolver_textos(plan, pals, total, avisos):
    out = []
    for n, t in enumerate(plan.get("textos", []), 1):
        donde = f"texto {n} ({t.get('texto')})"
        estilo = opcion(t, "estilo", ("fecha", "nombre", "dato"), "dato", donde)
        ini, fin = lapso(t, pals, donde, 2)
        if not str(t.get("texto", "")).strip() or ini < 0 or ini >= total or fin <= ini:
            fallo(f"{donde}: texto vacío o tiempo fuera del Reel ({ini:.2f} - {fin:.2f} de {total:.2f} s)")
        out.append({"n": n - 1, "texto": str(t["texto"]), "estilo": estilo, "inicio": round(ini, 3), "fin": round(min(fin, total), 3),
                    **({"y": numero(t, "y", donde, None, 0, H)} if "y" in t else {})})
    out.sort(key=lambda t: t["inicio"])
    for a, b in zip(out, out[1:]):
        if b["inicio"] < a["fin"]:
            avisos.append(f"dos textos a la vez: «{a['texto']}» y «{b['texto']}»")
    return out


def ass(subs, textos, gancho, marca):
    e, d = marca["subtitulos"], marca["textos"]
    color, sombra = ass_color(e["color"]), float(e.get("sombra", 0.6))
    # Un borde fino y una sombra difusa: se lee sobre blanco sin contorno de caricatura.
    fuerte = f"\\bord{e['grosor_borde']}\\shad0\\blur0.8\\3a&H50&"
    halo = lambda k=1: f"\\1a&HFF&\\bord10\\shad0\\blur20\\3a&H{round(255 * (1 - sombra * k)):02X}&"
    L = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2",
         "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "", "[V4+ Styles]",
         "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,"
         "StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
         f"Style: Sub,{e['fuente'].removesuffix(' Bold')},{e['tamano']},{color},&H0,{ass_color(e['borde'])},&H0,"
         f"{-e['fuente'].endswith(' Bold')},0,0,0,100,100,0,0,1,2,0,2,90,90,{e['margen_inferior']},1",
         "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]

    def poner(ini, fin, txt, tags="", k=1):
        plano = re.sub(r"\{[^}]*\}", "", txt)
        L.append(f"Dialogue: 0,{ass_t(ini)},{ass_t(fin)},Sub,,0,0,0,,{{{tags}{halo(k)}}}{plano}")
        L.append(f"Dialogue: 1,{ass_t(ini)},{ass_t(fin)},Sub,,0,0,0,,{{{tags}{fuerte}}}{txt}")

    def bloque(ini, fin, renglones, y):
        """Renglones [(texto, fuente, tamaño)] alineados a la izquierda, con interlínea cerrada."""
        for txt, fuente, tam in renglones:
            poner(ini, fin, limpio(txt), f"\\an7\\pos({d['margen_izquierdo']},{y:.0f}){letra(fuente)}\\fs{tam}",
                  0.6 if tam > 85 else 1)  # la letra grande se sostiene con menos sombra
            y += tam * d["interlinea"]

    may = (lambda s: s.upper()) if e.get("mayusculas") else (lambda s: s)
    for s in subs:
        s_pal, texto = s["pal"], "\\N".join(may(x) for x in s["lineas"])
        if e.get("modo", "frase") == "frase":
            poner(s["inicio"], s["fin"], texto)
            continue
        trozos = re.split(r"( |\\N)", texto)  # palabra resaltada, opcional en marca.json
        cuenta = [len(w["t"].split()) for w in s_pal]
        for k, w in enumerate(s_pal):
            ini = max(s["inicio"], w["i"]) if k else s["inicio"]
            fin = s_pal[k + 1]["i"] if k + 1 < len(s_pal) else s["fin"]
            if fin - ini < 0.01:
                continue
            a = sum(cuenta[:k])
            poner(ini, fin, "".join(f"{{\\c{ass_color(e['resaltado'])}&}}{x}{{\\c{color}&}}"
                                    if not j % 2 and a <= j // 2 < a + cuenta[k] else x for j, x in enumerate(trozos)))
    if gancho:
        g = marca["gancho"]
        bloque(0, gancho["fin"], [(x, g["fuente"], g["tamano"]) for x in gancho["lineas"]], gancho["y"])
    for t in textos:
        bloque(t["inicio"], t["fin"], *bloque_texto(t, marca))
    return "\n".join(L) + "\n"


# ---------- sonido ----------

def rms_activo(x):
    """Nivel de las partes que suenan, sin contar los silencios."""
    import numpy as np
    n = len(x) // 2400
    if not n:
        return 0.0
    e = (x[:n * 2400].reshape(n, -1) ** 2).mean(1)
    return float(np.sqrt(e[e >= np.percentile(e, 95) * 0.05].mean())) if e.max() > 1e-9 else 0.0


def nivelar(x, objetivo_db, subida_db):
    r = rms_activo(x)
    return x * min(10 ** (objetivo_db / 20) / r, 10 ** (subida_db / 20)) if r else x


def centrar(xs):
    """La voz va igual en los dos oídos. Si el micrófono grabó en un solo canal, o los dos se cancelan, se usa el que suena."""
    import numpy as np
    nivel = lambda f: math.sqrt(sum(float((f(x) ** 2).sum()) for x in xs))
    izq, der, medio = nivel(lambda x: x[:, 0]), nivel(lambda x: x[:, 1]), nivel(lambda x: x.mean(1))
    fuerte = max(izq, der)
    if min(izq, der) < fuerte * 0.1 or medio < fuerte * 0.35:  # 20 dB abajo, o fases opuestas
        canal = int(der > izq)
        return [np.repeat(x[:, canal:canal + 1], 2, axis=1) for x in xs]
    return [np.repeat(x.mean(1, keepdims=True), 2, axis=1) for x in xs]


def pista_voz(ts, total, con_voz):
    """Une los tramos con cruces de 20 ms para que el sonido del cuarto no salte."""
    import numpy as np
    pistas = {}
    for f in dict.fromkeys(t["ruta"] for t in ts):  # por toma: cada una pudo grabarse con otro micrófono
        propios = [t for t in ts if t["ruta"] == f]
        audio = centrar([pcm(f, t["i"] - 0.01, t["cuadros"] * MUESTRAS + SR // 50) for t in propios])
        pistas |= {t["base"]: x for t, x in zip(propios, audio)}
    h = SR // 100
    out = np.zeros((total * MUESTRAS + 2 * h, 2), dtype=np.float32)
    sube = np.linspace(0, 1, 2 * h, dtype=np.float32)[:, None]
    for t in ts:
        n = t["cuadros"] * MUESTRAS + 2 * h
        x = pistas[t["base"]]
        x[:2 * h] *= sube
        x[-2 * h:] *= sube[::-1]
        out[t["base"] * MUESTRAS:][:n] += x
    out = out[h:-h]
    return nivelar(out, -20, 24) if con_voz else out


def pista_ambiente(brs, total):
    import numpy as np
    out = np.zeros((total * MUESTRAS, 2), dtype=np.float32)
    for b in (b for b in brs if b["audio"]):
        a = b["audio"]
        n = round((a["fin"] - a["inicio"]) * SR)
        x = nivelar(pcm(b["ruta"], b["desde"] - a["adelanto"], n), -22, 12) * b["sonido"]
        for lado, largo in ((1, a["adelanto"]), (-1, a["cola"])):
            m = min(n // 2, round(max(0.04, largo) * SR))
            x[::lado][:m] *= np.sin(np.linspace(0, np.pi / 2, m, dtype=np.float32))[:, None]
        s = round(a["inicio"] * SR)
        out[s:s + n] += x[:len(out) - s]
    return out


def efecto(tipo):
    """(onda, muestra que cae en el momento indicado). Sintetizados aquí: sin licencias ni librerías."""
    import numpy as np
    azar = np.random.default_rng(7)

    def ruido(n, bajo, alto):
        f = np.fft.rfftfreq(n, 1 / SR)
        esp = np.fft.rfft(azar.standard_normal(n)) * np.exp(-(np.log2(np.maximum(f, 1) / math.sqrt(bajo * alto))
                                                              / math.log2(alto / bajo) * 2) ** 2)
        x = np.fft.irfft(esp, n)
        return x / np.abs(x).max()
    if tipo == "golpe":
        t = np.arange(int(0.45 * SR)) / SR
        x = np.sin(2 * np.pi * (52 * t + 1.6 * (1 - np.exp(-t * 26)))) * np.exp(-t * 11)
        x += 0.18 * ruido(len(t), 150, 900) * np.exp(-t * 60)
        x *= np.minimum(1, t / 0.003)
        pico = 0
    elif tipo == "aire":
        t = np.arange(int(0.6 * SR)) / SR
        x = ruido(len(t), 350, 3000) * np.where(t < 0.36, np.sin(t / 0.36 * np.pi / 2) ** 3, np.cos((t - 0.36) / 0.24 * np.pi / 2) ** 2)
        pico = int(0.36 * SR)
    else:
        t = np.arange(int(0.05 * SR)) / SR
        x = (np.sin(2 * np.pi * 1900 * t) * 0.5 + ruido(len(t), 1200, 5000)) * np.exp(-t * 220) * np.minimum(1, t / 0.0005)
        pico = 0
    x[-240:] *= np.linspace(1, 0, 240)
    return (x / np.abs(x).max()).astype(np.float32), pico


def pista_efectos(efs, total):
    import numpy as np
    out = np.zeros((total * MUESTRAS, 2), dtype=np.float32)
    for e in efs:
        x, pico = efecto(e["tipo"])
        s = round(e["en"] * SR) - pico
        x = x[max(0, -s):]
        s = max(0, s)
        x = x[:len(out) - s] * e["volumen"] * 0.5
        out[s:s + len(x)] += x[:, None]
    return out


# ---------- montaje ----------

def resolver(p, plan, marca):
    """Todo lo que puede fallar por el plan falla aquí, antes de renderizar."""
    avisos, guardar = validar(plan, p), set()
    while True:  # una pausa cubierta por una toma para respirar se queda; al volver, los tiempos se recorren
        ts = tramos(plan, p, guardar)
        pals = palabras(ts, plan)
        respiros = [lapso(b, pals, f"broll {n}") for n, b in enumerate(plan.get("broll", []), 1) if b.get("motivo") == "respirar"]
        cubiertas = {t["quitada"]["id"] for t in ts if t["quitada"] and any(a < t["base"] / FPS < z for a, z in respiros)}
        if not cubiertas:
            break
        guardar |= cubiertas
    cuadros = ts[-1]["base"] + ts[-1]["cuadros"]
    total, pals = cuadros / FPS, palabras(ts, plan, avisos)
    # donde se quitó una pausa la cámara también salta: el B-roll vecino se pega ahí igual que en un corte
    brs = resolver_broll(plan, p, pals, cuadros, [t["base"] for t in ts[1:]], avisos)
    textos = resolver_textos(plan, pals, total, avisos)
    g, gancho = plan.get("gancho"), None
    if g:
        m = marca["gancho"]
        if not isinstance(g.get("texto"), str) or not g["texto"].strip():
            fallo("gancho: falta 'texto'")
        fin = min(total, momento(g.get("hasta", 3), pals, "gancho", 1))
        if fin <= 0:
            fallo("gancho: 'hasta' debe ser mayor que 0")
        gancho = {"texto": g["texto"], "lineas": lineas_gancho(g["texto"], m), "inicio": 0, "fin": round(fin, 3),
                  "y": numero(g, "y", "gancho", m["margen_superior"], 0, H)}
        for t in textos:
            if t["inicio"] < fin:
                avisos.append(f"el texto «{t['texto']}» coincide con el gancho")
    subs = (subtitulos(pals, marca["subtitulos"], total, gancho["fin"] if gancho else 0)
            if plan.get("subtitulos", True) else [])
    efs = []
    for n, e in enumerate(plan.get("efectos", []), 1):
        en = momento(e.get("en"), pals, f"efecto {n}")
        if not 0 <= en < total:
            fallo(f"efecto {n}: {en:.2f} s está fuera del Reel")
        efs.append({"tipo": opcion(e, "tipo", ("golpe", "aire", "clic"), None, f"efecto {n}"), "en": round(en, 3),
                    "volumen": numero(e, "volumen", f"efecto {n}", 0.3, 0, 1)})
    faltan = []
    for n, d in enumerate(plan.get("faltantes", []), 1):
        ini, fin = lapso(d, pals, f"faltante {n}", 2)
        faltan.append({"n": n - 1, "que": str(d.get("que") or "toma por definir"), "inicio": round(ini, 3), "fin": round(min(fin, total), 3)})
    capas = []
    for n, c in enumerate(plan.get("capas", []), 1):
        ini, ruta = momento(c.get("inicio"), pals, f"capa {n}"), recurso(p, c["archivo"])
        fin = ini + numero(c, "duracion", f"capa {n}")
        if not 0 <= ini < total or fin <= ini:
            fallo(f"capa {n}: va de {ini:.2f} a {fin:.2f} s y el Reel dura {total:.2f} s")
        if ruta.suffix.lower() in IMAGEN:
            medidas_foto(ruta)
        elif ruta.suffix.lower() not in VIDEO or not info(ruta)["video"]:
            fallo(f"capa {n}: {ruta.name} no es una imagen ni un video")
        capas.append({"ruta": ruta, "archivo": c["archivo"], "inicio": ini, "fin": fin})
    segs, musica = segmentos(ts, brs), None
    if m := plan.get("musica"):
        musica = {"ruta": recurso(p, m["archivo"], True), "archivo": m["archivo"], "volumen": numero(m, "volumen", "musica", 0.18, 0, 2)}
        if not info(musica["ruta"])["audio"]:
            fallo(f"musica: {m['archivo']} no tiene audio")
    portada = momento(plan["portada"].get("en"), pals, "portada") if plan.get("portada") else None
    if portada is not None and not 0 <= portada < total:
        fallo(f"portada: el segundo {portada:.2f} está fuera del Reel")
    avisos += [f"la cámara se ve solo {(e - a) / FPS:.2f} s en {a / FPS:.2f} s: parece un error, mueve o alarga el B-roll vecino"
               for tipo, _, a, e, _ in segs if brs and tipo == "camara" and e - a < 7]
    medir_textos({"textos": textos, "gancho": gancho, "subs": subs}, marca)
    return {"ts": ts, "guardar": guardar, "cuadros": cuadros, "total": total, "pals": pals, "broll": brs, "textos": textos, "gancho": gancho, "subs": subs,
            "faltantes": faltan, "efectos": efs, "capas": capas, "avisos": avisos, "segs": segs, "musica": musica, "portada": portada}


def linea(r, nombre, borrador, salida):
    s = lambda c: round(c / FPS, 3)
    sin = lambda d, *q: {k: v for k, v in d.items() if k not in q}
    return {
        "version": 2, "proyecto": nombre, "formato": FORMATO, "borrador": borrador, "archivo": str(salida), "ancho": W, "alto": H, "fps": FPS,
        "cuadros": r["cuadros"], "duracion": round(r["total"], 3),
        "segmentos": [{"tipo": tipo, "indice": n, "archivo": x["ruta"].name,
                       "desde": round(x["desde"] if tipo == "broll" else x["i"] + (a - x["base"]) / FPS, 3),
                       "inicio": s(a), "fin": s(e), "cuadros": e - a} for tipo, n, a, e, x in r["segs"]],
        "voz": [{"corte": t["corte"], "clip": t["clip"], "desde": round(t["i"], 3), "inicio": s(t["base"]),
                 "fin": s(t["base"] + t["cuadros"]), "cuadros": t["cuadros"]} for t in r["ts"]],
        "pausas": [{"en": s(t["base"]), **sin(t["quitada"], "id")} for t in r["ts"] if t["quitada"]],
        "palabras": [sin(w, "o") for w in r["pals"]],
        "broll": [{"n": b["n"], "archivo": b["b"]["archivo"], "ruta": str(b["ruta"]), "tipo": "foto" if b["foto"] else "video", "desde": b["desde"],
                   "inicio": s(b["a"]), "fin": s(b["e"]), "duracion": s(b["e"] - b["a"]), "cuadros": b["e"] - b["a"],
                   "movimiento": b["mov"], "encuadre": b["enc"], "zoom": b["zoom"], "color": b["color"], "motivo": b["b"].get("motivo"),
                   "razon": b["b"].get("razon"), "ampliacion": b["amplia"], "sonido": b["sonido"], "audio": b["audio"]}
                  for b in r["broll"]],
        "subtitulos": [sin(x, "pal") for x in r["subs"]], "textos": r["textos"], "gancho": r["gancho"] and sin(r["gancho"], "y"),
        "capas": [{**sin(c, "ruta"), "inicio": round(c["inicio"], 3), "fin": round(c["fin"], 3)} for c in r["capas"]],
        "faltantes": r["faltantes"], "efectos": r["efectos"], "musica": r["musica"] and sin(r["musica"], "ruta"), "portada": r["portada"], "avisos": r["avisos"]}


def poner_capas(capas, tr, rapido):
    """De cuatro en cuatro, para no abrir demasiadas entradas. Devuelve cómo leer la imagen resultante."""
    fuente = ["-f", "concat", "-safe", "0", "-i", "lista.txt"]
    for k in range(0, len(capas), 4):
        ent, fc, v = list(fuente), [f"[0:v]setpts=N/({FPS}*TB)[base]"], "base"
        for i, c in enumerate(capas[k:k + 4], 1):
            dur = c["fin"] - c["inicio"]
            if c["ruta"].suffix.lower() in IMAGEN:
                ent += ["-loop", "1", "-framerate", FPS]
            elif c["ruta"].suffix.lower() == ".webm":
                ent += ["-c:v", "libvpx-vp9"]  # el decodificador nativo pierde la transparencia
            ent += ["-threads", "2", "-t", dur, "-i", c["ruta"]]
            fc += [f"[{i}:v]fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},format=yuva420p,"
                   f"setpts=PTS-STARTPTS+{c['inicio']}/TB[c{i}]",
                   f"[{v}][c{i}]overlay=eof_action=pass:enable='between(t,{c['inicio']},{c['fin']})'[v{i}]"]
            v = f"v{i}"
        ff("-filter_complex_threads", "2", *ent, "-filter_complex", ";".join(fc), "-map", f"[{v}]", *codec(rapido, 14), *BT709, f"capas_{k}.mp4", cwd=tr)
        fuente = ["-i", f"capas_{k}.mp4"]
    return fuente


def mezclar(r, marca, tr):
    """Entradas y filtros de audio: la voz manda; ambiente y música bajan solos cuando habla."""
    hay_voz = any(info(t["ruta"])["audio"] for t in r["ts"])
    pistas = [("voz", pista_voz(r["ts"], r["cuadros"], bool(r["pals"])))]
    if any(b["audio"] for b in r["broll"]):
        pistas.append(("ambiente", pista_ambiente(r["broll"], r["cuadros"])))
    if r["efectos"]:
        pistas.append(("efectos", pista_efectos(r["efectos"], r["cuadros"])))
    ent = []
    for nombre, x in pistas:
        x.tofile(tr / f"{nombre}.f32")
        ent += ["-f", "f32le", "-ar", SR, "-ac", "2", "-i", f"{nombre}.f32"]
    nr, idx = marca["audio"]["reduccion_ruido"], {n: k for k, (n, _) in enumerate(pistas, 1)}
    fc = ["[1:a]highpass=f=80,"
          # afftdn entrega el audio 25 ms tarde (1200 muestras) y no lo compensa: sin esto se pierde la sincronía labial
          + (f"apad=pad_len=1200,afftdn=nr={nr}:nf=-40:tn=1,atrim=start_sample=1200,asetpts=N/SR/TB," if nr else "")
          + "acompressor=threshold=-20dB:ratio=3:attack=8:release=120[voz]"]
    cama = ["[2:a]anull[cama0]"] if "ambiente" in idx else []
    if r["musica"]:
        ent += ["-stream_loop", "-1", "-i", r["musica"]["ruta"]]
        cama.append(f"[{len(pistas) + 1}:a]aresample={SR},aformat=channel_layouts=stereo,volume={r['musica']['volumen']},"
                    f"afade=t=out:st={max(0, r['total'] - 1.2):.2f}:d=1.2[cama{len(cama)}]")
    v = "voz"
    if cama:
        fc += cama + ["".join(f"[cama{k}]" for k in range(len(cama))) + f"amix=inputs={len(cama)}:normalize=0[cama]",
                      "[voz]asplit[vz1][vz2]",
                      "[cama][vz2]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=350[baja]",
                      "[vz1][baja]amix=inputs=2:duration=first:normalize=0[mez]"]
        v = "mez"
    if "efectos" in idx:
        fc.append(f"[{v}][{idx['efectos']}:a]amix=inputs=2:duration=first:normalize=0[conef]")
        v = "conef"
    # Picos fuera de rango obligarían a loudnorm a bombear; se contienen antes.
    fc.append(f"[{v}]alimiter=limit=0.5:attack=3:release=60:level=0:latency=1[af]")
    return ent, fc, hay_voz or bool(cama) or "efectos" in idx


def con_franjas(f, destino, rapido):
    """El video horizontal, entero y centrado en un Reel de 1080x1920 con franjas negras. El audio pasa igual."""
    ff("-filter_threads", "2", "-i", f, "-vf", "scale=1080:608:flags=lanczos,pad=1080:1920:0:656:black,setsar=1", "-c:a", "copy",
       *codec(rapido, 19), *BT709, "-movflags", "+faststart", destino)


def guardar_anterior(f, cuantos=3):
    """Aparta el borrador que se va a reemplazar, para poder compararlos. Se quedan los últimos."""
    if not f.is_file():
        return
    d = f.parent.parent / "trabajo/borradores"
    d.mkdir(exist_ok=True)
    os.replace(f, d / f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(f.stat().st_mtime))}.mp4")
    for viejo in sorted(d.glob("*.mp4"))[:-cuantos]:
        viejo.unlink()


def armar(nombre, borrador=False, simular=False):
    """Renderiza el Reel y devuelve la ruta del mp4 (o None con simular). En horizontal deja además el 16:9 al lado."""
    p = existente(nombre)
    if not (p / "plan.json").is_file():
        fallo("falta plan.json (ver CLAUDE.md)")
    plan, tr = leer(p / "plan.json"), p / "trabajo"
    marca = usar_formato(plan)
    r = resolver(p, plan, marca)
    r["avisos"] += [f"la fuente «{x}» no está instalada y saldría otra; corrige marca.json" for x in fuentes_faltantes(marca, tr)]
    salida = p / "salida" / f"{nombre}{'_borrador' if borrador else ''}.mp4"
    entero = salida.with_name(f"{salida.stem}_16x9.mp4") if FORMATO == "horizontal" else salida  # lo que sale del montaje, a cuadro completo
    datos = linea(r, nombre, borrador, salida)
    escribir(tr / "linea.json", datos)
    print(f"Formato {FORMATO}: {r['total']:.1f} s, {len(r['ts'])} tramos de voz, {len(r['segs'])} planos, {len(r['broll'])} de B-roll")
    for x in datos["pausas"]:
        print(f"Pausa quitada en {x['en']:.2f} s: {x['duracion']:.2f} s entre «{x['antes']}» y «{x['despues']}»")
    for x in r["avisos"]:
        print(f"AVISO: {x}")
    if simular:
        return None
    for f in {salida, entero}:
        try:
            if f.exists():
                os.replace(f, f)
        except PermissionError:
            fallo(f"cierra {f.name}: está abierto en otro programa y no se puede reemplazar")
    temporales = ("pieza_*", "capas_*.mp4", "*.f32", "mezcla.mov")
    limpiar = lambda: [f.unlink() for patron in temporales for f in tr.glob(patron)]
    limpiar()
    for n, (tipo, _, a, e, x) in enumerate(r["segs"]):  # una a la vez: la PC tiene 8 GB de RAM
        destino = tr / f"pieza_{n:03}.mkv"
        if tipo == "broll":
            broll(x, destino, borrador)
        else:
            camara(x, a - x["base"], e - a, destino, borrador)
    (tr / "lista.txt").write_text("".join(f"file 'pieza_{n:03}.mkv'\n" for n in range(len(r["segs"]))), encoding="utf-8")
    (tr / "subs.ass").write_text(ass(r["subs"], r["textos"], r["gancho"], marca), encoding="utf-8")
    video = poner_capas(r["capas"], tr, borrador)
    ent, fc, suena = mezclar(r, marca, tr)
    # Cada pieza tiene cuadros exactos: al unirlas se renumeran.
    fc.append(f"[0:v]setpts=N/({FPS}*TB),ass=subs.ass:fontsdir=../../../marca/fuentes,format=yuv420p,"
              "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709[vf]")
    ff("-filter_complex_threads", "2", *video, *ent, "-filter_complex", ";".join(fc), "-map", "[vf]", "-map", "[af]", "-r", FPS, "-frames:v", r["cuadros"],
       "-t", f"{r['total']:.4f}", *codec(borrador, 20), *BT709, "-c:a", "pcm_s16le", "mezcla.mov", cwd=tr)
    if borrador:
        guardar_anterior(salida)
    if suena:
        correr([sys.executable, FFS / "loudness.py", tr / "mezcla.mov", "-I", "-14", "--tp", "-1.5", "--audio-bitrate",
                "192k", "-o", entero, "--overwrite"])
    else:  # todo mudo: no hay volumen que ajustar
        ff("-i", tr / "mezcla.mov", "-c:v", "copy", "-c:a", "aac", "-movflags", "+faststart", entero)
    if entero != salida:
        con_franjas(entero, salida, borrador)
    limpiar()
    return salida
