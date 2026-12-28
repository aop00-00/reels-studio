"""Los cortes aprobados en el taller AOP: empezar con ellos un proyecto sin plan, o compararlos con el plan que ya hay.

Aquí solo se lee. El taller decide si algo sigue aprobado, y el editor es el único que escribe plan.json. El plan se identifica
siempre con la huella del editor; el taller no la conoce ni la necesita."""
import sqlite3, sys

import edicion, montaje
from comun import RAIZ, fallo

TALLER = RAIZ / "creativo/aop"
CORTO = 0.1  # segundos que pueden faltar en una escena sin voz para seguir siendo la misma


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
    except (OSError, TypeError):  # no hay taller, o se está reemplazando el archivo
        return ""


def leer(p):
    """(lo aprobado para este proyecto, por qué no se pudo leer)."""
    if not (t := taller()):
        return [], None
    fichas, material = t
    try:
        return material.offers(fichas.home(), p.parent, p.name), None
    except (sqlite3.Error, OSError, KeyError, TypeError, ValueError):
        return [], "No pude leer lo que aprobaste en el taller. Ábrelo: ahí te dice qué pasa con tus fichas."


def traer(p, ficha, huella):
    """El primer plan del proyecto: los cortes aprobados, si las tomas siguen siendo exactamente las mismas."""
    fichas, material = taller() or fallo("no encuentro las fichas del taller")
    try:
        return material.export(fichas.home(), p.parent, ficha, huella)
    except fichas.Rechazo as e:
        fallo(str(e))
    except (sqlite3.Error, OSError) as e:
        fallo(fichas.why(e))


def duracion(p, x):
    """Cuánto dura de verdad: el montaje suma aire tras cada frase, acorta pausas y cierra en cuadros completos."""
    plan = {"formato": x["formato"], "cortes": x["cortes"]}
    r = montaje.resolver(p, plan, montaje.usar_formato(plan))
    return {"final": round(r["total"], 2), "elegido": round(sum(c["fin"] - c["inicio"] for c in x["cortes"]), 2),
            "pausas": round(sum(t["quitada"]["duracion"] for t in r["ts"] if t["quitada"]), 2)}


def frase(ws, ks):
    """Las palabras de esos lugares; con … donde hay un salto."""
    ks = sorted(ks)
    return "".join(("" if not n else " " if k == ks[n - 1] + 1 else " … ") + ws[k]["t"].strip() for n, k in enumerate(ks))


def encima(a, b):
    """Segundos que comparten dos cortes de la misma toma."""
    return max(0.0, min(a["fin"], b["fin"]) - max(a["inicio"], b["inicio"]))


def comparar(p, plan, x):
    """Qué queda en el plan de lo aprobado. Se reconoce por la toma y lo que se oye, nunca por el número de corte."""
    ws = {c["clip"]: edicion._palabras(p, c["clip"]) for c in [*plan["cortes"], *x["cortes"]]}
    hay = [(c, edicion.dentro_de(p, c)) for c in plan["cortes"]]
    escenas, lugares, aprobadas = [], [], set()
    for s, c in zip(x["scenes"], x["cortes"]):
        clip, voz = c["clip"], s["kind"] == "voz"
        suyas = set(edicion.dentro_de(p, c))
        aprobadas |= {(clip, k) for k in suyas}
        toca = [(n, d, [k for k in ks if k in suyas]) for n, (d, ks) in enumerate(hay)
                if d["clip"] == clip and (suyas & set(ks) if voz else encima(c, d) > CORTO / 2)]
        d = {"estado": "igual", "falta": ""}
        if not toca:
            d["estado"] = "fuera"
        elif voz:
            oye = [k for _, _, ks in toca for k in ks]
            if quitadas := suyas - set(oye):
                d = {"estado": "cambio", "falta": f"le falta «{frase(ws[clip], quitadas)}»"}
            elif oye != sorted(suyas):
                d = {"estado": "cambio", "falta": "se oye en otro orden o más de una vez"}
        elif (queda := sum(encima(c, d) for _, d, _ in toca)) < c["fin"] - c["inicio"] - CORTO:
            d = {"estado": "cambio", "falta": f"dura {queda:.1f} s de {c['fin'] - c['inicio']:.1f}"}
        if toca:
            lugares.append((toca[0][0], max(toca[0][1]["inicio"], c["inicio"])))
        escenas.append(d)
    mas = [f"«{frase(ws[c['clip']], fuera)}» ({c['clip']})" for c, ks in hay if (fuera := [k for k in ks if (c["clip"], k) not in aprobadas])]
    mas += [f"{c['fin'] - c['inicio']:.1f} s sin voz ({c['clip']})" for c, ks in hay
            if not ks and not any(c["clip"] == a["clip"] and encima(c, a) > CORTO / 2 for a in x["cortes"])]
    return {"escenas": escenas, "mas": mas, "orden": lugares != sorted(lugares), "formato": plan.get("formato", "vertical") != x["formato"]}


def propuestas(p, plan):
    """Lo que se muestra en el editor. Sin plan, dice en qué quedaría; con plan, en qué se distingue."""
    vistas, aviso = leer(p)
    out = []
    for x in vistas:
        d = {"ficha": x["id"], "huella": x["huella"], "titulo": x["title"], "formato": x["formato"], "cuando": x["when"], "objetivo": x["duration"],
             "cambios": x["late"], "error": None, "duracion": None, "compara": None,
             "escenas": [{"voz": s["kind"] == "voz", "dice": s["said"] if s["kind"] == "voz" else "", "ve": s["shot"], "suena": s["sound"],
                          "clip": c["clip"], "inicio": c["inicio"], "fin": c["fin"]} for s, c in zip(x["scenes"], x["cortes"])]}
        if not x["late"]:  # con otra toma u otra transcripción, los tiempos aprobados ya no dicen nada
            try:
                d["duracion"] = duracion(p, x)
            except SystemExit as e:
                d["error"] = "El editor no puede armar estos cortes: " + str(e).removeprefix("ERROR: ")
            if plan is not None and not d["error"]:
                try:
                    montaje.validar(plan, p)
                    d["compara"] = comparar(p, plan, x)
                except SystemExit as e:
                    d["error"] = "No se puede comparar hasta que tu plan se pueda armar: " + str(e).removeprefix("ERROR: ")
        out.append(d)
    return {"propuestas": out, "aviso": aviso}
