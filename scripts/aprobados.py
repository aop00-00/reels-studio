"""Los cortes aprobados en el taller AOP: empezar con ellos un proyecto sin plan, o compararlos con el plan que ya hay.

Aquí solo se lee. El taller decide si algo sigue aprobado, y el editor es el único que escribe plan.json. El plan se identifica
siempre con la huella del editor; el taller no la conoce ni la necesita."""
import sqlite3, sys

import edicion, montaje
from comun import FPS, RAIZ, fallo, leer

TALLER = RAIZ / "creativo/aop"
CORTO = 0.1  # segundos que pueden faltar o sobrar en una escena sin voz para seguir siendo la misma
HOLGURA = 0.3  # silencio de más que no se nota en una frase
SALTO = 2 / FPS  # dos cuadros: ni un salto ni un sobrante así se notan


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


def quitar(rangos, tapan):
    """Lo que queda de esos rangos al quitarles los otros."""
    out = []
    for a, z in rangos:
        for i, f in sorted(tapan):
            if f > a and i < z:
                if i > a:
                    out.append((a, i))
                a = max(a, f)
        if a < z:
            out.append((a, z))
    return out


def cruzar(rangos, otros):
    """Lo que tienen en común."""
    return [(max(a, i), min(z, f)) for a, z in rangos for i, f in otros if min(z, f) > max(a, i)]


def largo(rangos):
    return sum(z - a for a, z in rangos)


def comparar(p, plan, x, suyos, hechos):
    """Qué queda en el plan de lo aprobado. Se mira lo que de verdad se ve y se oye en el Reel, no los segundos escritos en el plan:
    el montaje deja aire, quita pausas y no repite el aire entre cortes seguidos.

    suyos y hechos: los tramos ya montados del plan y de lo aprobado."""
    es, cs = x["scenes"], x["cortes"]
    ws = {c["clip"]: edicion._palabras(p, c["clip"]) for c in [*plan["cortes"], *cs]}
    dichas = [set(edicion.dentro_de(p, c)) for c in cs]
    voz = {(c["clip"], k): n for n, c in enumerate(cs) if es[n]["kind"] == "voz" for k in dichas[n]}
    otras = {(c["clip"], k) for n, c in enumerate(cs) for k in dichas[n]}  # también lo que se oye en una escena sin voz
    rango = lambda t: (t["i"], t["i"] + t["cuadros"] / FPS)
    visto = [[rango(t) for t in hechos if t["corte"] == s] for s in range(len(cs))]
    propio = [cruzar(visto[s], [(a["inicio"], a["fin"])]) for s, a in enumerate(cs)]  # sin el aire, que cae en lo de al lado
    listos = {}

    def natural(clip, ks):
        """Lo que el montaje enseña para que se oigan esas palabras, aunque nadie pida nada más."""
        out, ks = [], sorted(ks)
        while ks:
            n = next((n for n in range(1, len(ks)) if ks[n] != ks[n - 1] + 1), len(ks))
            grupo, ks = (clip, ks[0], ks[n - 1]), ks[n:]
            if grupo not in listos:
                a, z = ws[clip][grupo[1]]["i"], ws[clip][grupo[2]]["f"]
                listos[grupo] = [rango(t) for t in montaje.tramos({"cortes": [{"clip": clip, "inicio": a, "fin": max(z + 0.001, a + 2 / FPS)}]}, p)]
            out += listos[grupo]
        return out

    planos = []  # los cortes que siguen de corrido en la toma son una sola imagen
    for t in suyos:
        u = planos[-1] if planos else None
        if not (u and u["clip"] == t["clip"] and (t["corte"] in u["cortes"] or abs(u["ve"][-1][1] - t["i"]) <= SALTO)):
            planos.append(u := {"n": len(planos), "clip": t["clip"], "ve": [], "cortes": {}, "sin": {}})
        u["ve"].append(rango(t))
        u["cortes"].setdefault(t["corte"], []).append(rango(t))
    for u in planos:
        u["oye"] = {n: edicion.dentro_de(p, plan["cortes"][n]) for n in u["cortes"]}
        u["ks"] = [k for ks in u["oye"].values() for k in ks]

    # qué planos enseñan cada escena sin voz: no cuenta el aire que lleva la frase de al lado
    for s, a in enumerate(cs):
        if es[s]["kind"] == "voz":
            continue
        suyo = [(u, v) for u in planos if u["clip"] == a["clip"] and (v := cruzar(u["ve"], propio[s]))]
        for u, v in suyo:
            minimo = min(CORTO, largo(propio[s]) / 2, largo(u["ve"]) / 2)
            solo = any(largo(cruzar(ve, propio[s])) > minimo for n, ve in u["cortes"].items() if not set(u["oye"][n]) - dichas[s])
            if solo or largo(quitar(v, natural(a["clip"], set(u["ks"]) - dichas[s]))) > minimo:
                u["sin"][s] = v
        if not any(s in u["sin"] for u in planos):  # o está entera entre dos frases, aunque sea tan corta como su aire
            ajeno = [r for o, b in enumerate(cs) if o != s and b["clip"] == a["clip"] for r in visto[o]]
            for u, v in suyo:
                if largo(propio[s]) - largo(v) <= CORTO < largo(quitar(v, ajeno)):
                    u["sin"][s] = v
        # el aire de la frase que va justo antes o justo después también enseña un pedazo
        ya = {u["n"]: v for u, v in suyo if s in u["sin"]}
        for u, v in suyo:
            if u["n"] not in ya and {u["n"] - 1, u["n"] + 1} & set(ya) and not any(cruzar(v, o) for o in ya.values()):
                u["sin"][s] = v

    trozos = [[] for _ in cs]  # lo que hay de cada escena, en el orden del Reel: números de palabra, o (desde, hasta) si va sin voz
    sobra = [0.0] * len(cs)  # segundos sin voz que no se aprobaron, junto a cada escena
    pasa, mas = [], []  # pasa: [escena o None, cuánto], en orden y juntando lo seguido
    for u in planos:
        clip, aqui = u["clip"], [(i, s, z - i) for s, v in u["sin"].items() for i, z in v]
        for k in u["ks"]:
            if (clip, k) in voz:
                trozos[voz[clip, k]].append(k)
            if (clip, k) in voz or (clip, k) not in otras:
                aqui.append((ws[clip][k]["i"], voz.get((clip, k)), 1))
        for s, v in u["sin"].items():
            trozos[s] += v
        nuevas = [k for k in u["ks"] if (clip, k) not in otras]
        if nuevas:
            mas.append(f"«{frase(ws[clip], nuevas)}» ({clip})")
        dentro, voces = {s for _, s, _ in aqui if s is not None}, natural(clip, u["ks"])
        libres = []
        for a, z in quitar(u["ve"], voces + [r for s in dentro for r in visto[s]]):
            lejos, _, s = min(((max(0, min(max(i - z, a - f) for i, f in visto[s])), es[s]["kind"] != "voz", s) for s in dentro), default=(1, 0, 0))
            if lejos <= SALTO < z - a:
                sobra[s] += z - a
            elif z - a > SALTO:
                libres.append((a, z))
        if largo(libres) > (HOLGURA if voces else CORTO + 1 / FPS):
            media = largo(cruzar(libres, [(w["i"], w["f"]) for w in ws[clip]])) > SALTO
            mas.append(f"{largo(libres):.1f} s {'con una palabra cortada' if media else 'sin voz'} ({clip})")
            aqui.append((libres[0][0], None, largo(libres)))
        for _, s, cuanto in sorted(aqui, key=lambda y: y[0]):
            if pasa and pasa[-1][0] == s:
                pasa[-1][1] += cuanto
            else:
                pasa.append([s, cuanto])
    escenas = [estado(s["kind"] == "voz", propio[n], dichas[n], ws[cs[n]["clip"]], trozos[n], sobra[n], sum(q[0] == n for q in pasa)) for n, s in enumerate(es)]
    donde = [max(range(len(pasa)), key=lambda q: pasa[q][1] if pasa[q][0] == n else -1) for n in range(len(cs)) if trozos[n]]
    return {"escenas": escenas, "mas": mas, "orden": donde != sorted(donde), "formato": plan.get("formato", "vertical") != x["formato"]}


def estado(habla, propio, dichas, ws, trozos, sobra, veces):
    """Cómo quedó una escena: igual, cambio (y en qué) o fuera."""
    falta = ""
    if not trozos:
        return {"estado": "fuera", "falta": ""}
    if habla:
        if quitadas := dichas - set(trozos):
            falta = f"le falta «{frase(ws, quitadas)}»"
        elif trozos != sorted(dichas):
            falta = "se oye en otro orden o más de una vez"
        elif sobra > HOLGURA:
            falta = f"trae {sobra:.1f} s más sin voz"
    else:
        hueco = largo(quitar(propio, trozos))
        if hueco > CORTO:
            falta = f"le faltan {hueco:.1f} s"
        elif largo(trozos) - largo(propio) + hueco > CORTO:
            falta = "se ve más de una vez"
        elif trozos != sorted(trozos):
            falta = "se ve en otro orden"
        elif sobra > CORTO + 1 / FPS:
            falta = f"dura {sobra:.1f} s más"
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
