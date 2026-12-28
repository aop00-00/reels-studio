"""Los cortes aprobados en el taller AOP: empezar con ellos un proyecto sin plan, o compararlos con el plan que ya hay.

Aquí solo se lee. El taller decide si algo sigue aprobado, y el editor es el único que escribe plan.json. El plan se identifica
siempre con la huella del editor; el taller no la conoce ni la necesita."""
import sqlite3, sys

import edicion, montaje
from comun import FPS, RAIZ, fallo, leer

TALLER = RAIZ / "creativo/aop"
CORTO = 0.1  # segundos que pueden faltar o sobrar en una escena sin voz para seguir siendo la misma
ROCE = 0.15  # un corte con voz lleva hasta 0.12 s de aire (edicion._limites): eso no es mostrar la escena de al lado
HOLGURA = 0.3  # silencio de más que no se nota en un corte con voz


def taller():
    """(fichas, material) del taller, o None si no está instalado o no se ha usado."""
    if not (TALLER / "material.py").is_file():
        return None
    if str(TALLER) not in sys.path:
        sys.path.append(str(TALLER))  # al final: nada de ahí tapa un módulo del editor
    import fichas, material
    return (fichas, material) if fichas.home().is_file() else None


def marca():
    """Cambia cada vez que el taller guarda algo."""
    try:
        st = taller()[0].home().stat()
        return f"{st.st_size}-{st.st_mtime_ns}"
    except Exception:  # sin taller, con uno a medio instalar o con el archivo a medio reemplazar, el editor sigue igual
        return ""


def leer_fichas(p):
    """(lo aprobado para este proyecto, por qué no se pudo leer)."""
    try:
        if not (t := taller()):
            return [], None
        fichas, material = t
        return material.offers(fichas.home(), p.parent, p.name), None
    except Exception:  # el taller es opcional: nada suyo puede detener al editor
        return [], NO_PUDE


NO_PUDE = "No pude leer lo que aprobaste. Abre el taller: ahí te dice qué pasa con tus fichas."


def traer(p, ficha, huella):
    """El primer plan del proyecto: los cortes aprobados, si las tomas siguen siendo exactamente las mismas."""
    fichas, material = taller() or fallo("no encuentro las fichas del taller")
    try:
        return material.export(fichas.home(), p.parent, ficha, huella, p.name)
    except fichas.Rechazo as e:
        fallo(str(e).replace("No se exportó", "No creé el plan"))
    except (sqlite3.Error, OSError):
        fallo("No creé el plan. " + NO_PUDE)


def montar(p, plan):
    """Los tramos como se ven en el Reel: con el aire, sin las pausas largas y en cuadros completos."""
    return montaje.resolver(p, plan, montaje.usar_formato(plan))["ts"]


def duracion(x, ts):
    return {"final": round(sum(t["cuadros"] for t in ts) / FPS, 2), "elegido": round(sum(c["fin"] - c["inicio"] for c in x["cortes"]), 2),
            "pausas": round(sum(t["quitada"]["duracion"] for t in ts if t["quitada"]), 2)}


def frase(ws, ks):
    """Las palabras de esos lugares; con … donde hay un salto."""
    ks = sorted(ks)
    return "".join(("" if not n else " " if k == ks[n - 1] + 1 else " … ") + ws[k]["t"].strip() for n, k in enumerate(ks))


def restar(a, z, tapan):
    """Lo que queda de a-z al quitarle esos rangos."""
    out = []
    for i, f in sorted(tapan):
        if f > a and i < z:
            if i > a:
                out.append((a, i))
            a = max(a, f)
    return out + [(a, z)] if a < z else out


def comparar(p, plan, x, suyos, hechos):
    """Qué queda en el plan de lo aprobado. Se reconoce por la toma y lo que se oye o se ve, nunca por el número de corte.

    suyos y hechos: los tramos ya montados del plan y de lo aprobado."""
    es, cs = x["scenes"], x["cortes"]
    ws = {c["clip"]: edicion._palabras(p, c["clip"]) for c in [*plan["cortes"], *cs]}
    dichas = [set(edicion.dentro_de(p, c)) for c in cs]
    voz = {(c["clip"], k): n for n, c in enumerate(cs) if es[n]["kind"] == "voz" for k in dichas[n]}
    otras = {(c["clip"], k) for n, c in enumerate(cs) for k in dichas[n]}  # también lo que se oye en una escena sin voz
    trozos = [[] for _ in cs]  # lo que hay de cada escena, en el orden del Reel: números de palabra, o (desde, hasta) si va sin voz
    sobra = [0.0] * len(cs)  # segundos sin voz que no se aprobaron, junto a cada escena
    pasa, mas = [], []  # pasa: [escena o None, cuánto], en orden y juntando lo seguido
    for n, c in enumerate(plan["cortes"]):
        clip, ks, aqui = c["clip"], edicion.dentro_de(p, c), []
        for k in ks:
            if (clip, k) in voz:
                trozos[voz[clip, k]].append(k)
            if (clip, k) in voz or (clip, k) not in otras:
                aqui.append((ws[clip][k]["i"], voz.get((clip, k)), 1))
        for s, a in enumerate(cs):
            i, f = max(a["inicio"], c["inicio"]), min(a["fin"], c["fin"])
            roce = ROCE if set(ks) - dichas[s] else min(CORTO, (a["fin"] - a["inicio"]) / 2, (c["fin"] - c["inicio"]) / 2)
            if es[s]["kind"] != "voz" and a["clip"] == clip and f - i > roce:
                trozos[s].append((i, f))
                aqui.append((i, s, f - i))
        aqui.sort(key=lambda y: y[0])
        for _, s, cuanto in aqui:
            if pasa and pasa[-1][0] == s:
                pasa[-1][1] += cuanto
            else:
                pasa.append([s, cuanto])
        nuevas = [k for k in ks if (clip, k) not in otras]
        if nuevas:
            mas.append(f"«{frase(ws[clip], nuevas)}» ({clip})")
        tapan = [(t["i"], t["i"] + t["cuadros"] / FPS) for t in hechos if t["clip"] == clip] + [(ws[clip][k]["i"] - HOLGURA, ws[clip][k]["f"] + HOLGURA * 2) for k in nuevas]
        libres = [(a, z) for t in suyos if t["corte"] == n for a, z in restar(t["i"], t["i"] + t["cuadros"] / FPS, tapan) if z - a > (HOLGURA if ks else CORTO + 1 / FPS)]
        dentro = {s for _, s, _ in aqui if s is not None}
        for a, z in libres:
            if dentro:
                sobra[min(dentro, key=lambda s: max(cs[s]["inicio"] - z, a - cs[s]["fin"]))] += z - a
            else:
                mas.append(f"{z - a:.1f} s sin voz ({clip})")
    escenas = [estado(s, a, dichas[n], ws[a["clip"]], trozos[n], sobra[n], sum(q[0] == n for q in pasa)) for n, (s, a) in enumerate(zip(es, cs))]
    donde = [max(range(len(pasa)), key=lambda q: pasa[q][1] if pasa[q][0] == n else -1) for n in range(len(cs)) if trozos[n]]
    return {"escenas": escenas, "mas": mas, "orden": donde != sorted(donde), "formato": plan.get("formato", "vertical") != x["formato"]}


def estado(s, a, dichas, ws, trozos, sobra, veces):
    """Cómo quedó una escena: igual, cambio (y en qué) o fuera."""
    dura, falta = a["fin"] - a["inicio"], ""
    if not trozos:
        return {"estado": "fuera", "falta": ""}
    if s["kind"] == "voz":
        if quitadas := dichas - set(trozos):
            falta = f"le falta «{frase(ws, quitadas)}»"
        elif trozos != sorted(dichas):
            falta = "se oye en otro orden o más de una vez"
        elif sobra:
            falta = f"trae {sobra:.1f} s más sin voz"
    else:
        hueco = sum(z - i for i, z in restar(a["inicio"], a["fin"], trozos))
        if hueco > CORTO:
            falta = f"quedan {dura - hueco:.1f} de {dura:.1f} s"
        elif sum(z - i for i, z in trozos) - dura > CORTO:
            falta = "se ve más de una vez"
        elif trozos != sorted(trozos):
            falta = "se ve en otro orden"
        elif sobra:
            falta = f"dura {dura + sobra:.1f} s en vez de {dura:.1f}"
    if not falta and veces > 1:
        falta = "va partida, con otra parte en medio"
    return {"estado": "cambio" if falta else "igual", "falta": falta}


def propuestas(p, plan_f):
    """Lo que se muestra en el editor. Sin plan, dice en qué quedaría; con plan, en qué se distingue."""
    vistas, aviso = leer_fichas(p)
    out, plan, suyos, mal = [], None, None, None
    if plan_f and any(not x["late"] for x in vistas):
        try:
            plan = leer(plan_f)
            montaje.validar(plan, p)
            suyos = montar(p, plan)
        except SystemExit as e:
            mal = "No se puede comparar hasta que tu plan se pueda armar: " + str(e).removeprefix("ERROR: ")
    for x in vistas:
        d = {"ficha": x["id"], "huella": x["huella"], "titulo": x["title"], "formato": x["formato"], "cuando": x["when"], "objetivo": x["duration"],
             "cambios": x["late"], "error": mal, "duracion": None, "compara": None,
             "escenas": [{"voz": s["kind"] == "voz", "dice": s["said"] if s["kind"] == "voz" else "", "ve": s["shot"], "suena": s["sound"],
                          "clip": c["clip"], "inicio": c["inicio"], "fin": c["fin"]} for s, c in zip(x["scenes"], x["cortes"])]}
        if not x["late"]:  # con otra toma u otra transcripción, los tiempos aprobados ya no dicen nada
            try:
                hechos = montar(p, {"formato": x["formato"], "cortes": x["cortes"]})
                d["duracion"] = duracion(x, hechos)
                d["compara"] = comparar(p, plan, x, suyos, hechos) if suyos else None
            except SystemExit as e:
                d["error"] = "El editor no puede armar estos cortes: " + str(e).removeprefix("ERROR: ")
        out.append(d)
    return {"propuestas": out, "aviso": aviso}
