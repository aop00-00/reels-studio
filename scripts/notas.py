"""Notas del usuario sobre el Reel, escritas en el editor y leídas por Claude. Viven en notas.json del proyecto.

[{id, clip, seg, en, texto, estado: "pendiente"|"resuelta", respuesta, creada}]
La nota se ata a la toma (clip y segundo), no al Reel: si se corta algo antes, sigue junto a lo que se estaba diciendo.
'en' es el segundo del Reel cuando se escribió; solo se usa si ese trozo ya no está.
"""
import time

import montaje
from comun import escribir, existente, fallo, leer


def cargar(p):
    f = p / "notas.json"
    ns = leer(f) if f.is_file() else []
    return [n for n in ns if isinstance(n, dict) and n.get("texto")] if isinstance(ns, list) else []


def guardar(p, ns):
    escribir(p / "notas.json", ns)


def a_toma(voz, t):
    """(clip, segundo de la toma) que se oye en el segundo t del Reel."""
    for v in voz:
        if v["inicio"] - 1e-6 <= t < v["fin"]:
            return v["clip"], round(v["desde"] + t - v["inicio"], 3)
    if voz and t >= voz[-1]["fin"]:
        return voz[-1]["clip"], round(voz[-1]["desde"] + voz[-1]["fin"] - voz[-1]["inicio"], 3)
    return None, None


def a_reel(voz, clip, seg, holgura=0.0):
    """Segundo del Reel donde suena ese instante de la toma, o None si no está."""
    for v in voz:
        if v["clip"] == clip and v["desde"] - holgura <= seg < v["desde"] + v["fin"] - v["inicio"] + holgura:
            return round(min(max(v["inicio"], v["inicio"] + seg - v["desde"]), v["fin"]), 3)
    return None


def ubicar(ns, voz):
    """Agrega a cada nota dónde está hoy ('ahora', None si ese trozo se quitó)."""
    return [{**n, "ahora": a_reel(voz, n["clip"], n["seg"], 0.3) if n.get("clip") else n.get("en")} for n in ns]


def agregar(p, voz, en, texto):
    ns, (clip, seg) = cargar(p), a_toma(voz, en)
    ns.append({"id": max((n.get("id", 0) for n in ns), default=0) + 1, "clip": clip, "seg": seg, "en": round(en, 2), "texto": texto.strip(),
               "estado": "pendiente", "respuesta": "", "creada": time.strftime("%Y-%m-%d %H:%M")})
    guardar(p, ns)
    return ns


def cambiar(p, ident, **datos):
    ns = cargar(p)
    n = next((n for n in ns if n.get("id") == ident), None) or fallo(f"no hay una nota {ident}")
    n.update(datos)
    guardar(p, ns)
    return ns


def notas(a):
    p = existente(a.nombre)
    if a.lista:
        cambiar(p, a.lista, estado="resuelta", respuesta=a.respuesta or "")
        print(f"Nota {a.lista} resuelta")
        return
    ns = cargar(p)
    l = {}
    if (p / "plan.json").is_file():
        plan = leer(p / "plan.json")
        l = montaje.linea(montaje.resolver(p, plan, montaje.usar_formato(plan)), a.nombre, True, "")
        ns = ubicar(ns, l["voz"])
    pendientes = [n for n in ns if n.get("estado") != "resuelta"]
    print(f"{len(pendientes)} nota(s) pendiente(s) de {len(ns)}")
    for n in sorted(ns if a.todas else pendientes, key=lambda n: (n.get("ahora") is None, n.get("ahora") or 0)):
        t = n.get("ahora")
        print(f"\nNota {n['id']} ({n.get('estado')}): {n['texto']}")
        if n.get("respuesta"):
            print(f"  respuesta: {n['respuesta']}")
        if t is None:
            print(f"  ese trozo ya no está en el Reel (era el segundo {n.get('en')}; {n.get('clip')} en {n.get('seg')} s)")
            continue
        s = next((s for s in l.get("segmentos", []) if s["inicio"] <= t < s["fin"]), None)
        b = next((b for b in l.get("broll", []) if b["inicio"] <= t < b["fin"]), None)
        ve = f"broll {b['n'] + 1} ({b['archivo']})" if b else f"cámara, corte {s['indice'] + 1}" if s else "final"
        oye = " ".join(w["t"] for w in l.get("palabras", []) if w["f"] > t - 1.2 and w["i"] < t + 1.2)
        print(f"  segundo {t:.2f}; se ve {ve}; se oye «{oye}»")


def registrar(s):
    x = s.add_parser("notas", help="comentarios que el usuario dejó en el editor")
    x.add_argument("nombre")
    x.add_argument("--todas", action="store_true", help="también las resueltas")
    x.add_argument("--lista", type=int, metavar="N", help="marca la nota N como resuelta")
    x.add_argument("--respuesta", help="qué se hizo; el usuario lo ve en el editor")
    x.set_defaults(f=notas)
