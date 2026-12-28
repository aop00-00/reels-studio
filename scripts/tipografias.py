"""Muestra de las tipografías disponibles sobre un cuadro del Reel, dibujadas con el mismo motor que el montaje."""
import json, os

import montaje
from comun import RAIZ, existente, fallo, ff, leer

EJEMPLO = {"fecha": "Agosto, 2008", "nombre": "Nombre Apellido\nEntrenador", "subtitulo": "¿Quién llegaba antes que todos?"}


def dibujar(nombre, plan, fondo, tr, destino, frase):
    """Un cuadro con título, nombre y subtítulo en esa tipografía."""
    marca = montaje.usar_formato({**plan, "tipografia": nombre})
    e = marca["subtitulos"]
    pals = [{"t": t, "i": 0.1 * n, "f": 0.1 * n + 0.1, "corte": 0} for n, t in enumerate(frase.split())]
    sub = montaje.subtitulos(pals[:int(e["palabras"])], e, 5)[:1]
    textos = [{"texto": EJEMPLO[k], "estilo": k, "inicio": 0, "fin": 5} for k in ("fecha", "nombre")]
    if montaje.FORMATO == "horizontal":
        textos.pop()  # en horizontal el nombre va donde los subtítulos
    guion = tr / f"muestra_{nombre}.ass"
    guion.write_text(montaje.ass([{**sub[0], "inicio": 0, "fin": 5}], textos, None, marca), encoding="utf-8")
    fuentes = os.path.relpath(RAIZ / "marca/fuentes", tr).replace("\\", "/")  # relativa: el filtro ass no admite «C:»
    ff("-i", fondo, "-vf", f"ass={guion.name}:fontsdir={fuentes}", "-frames:v", "1", destino, cwd=tr)
    guion.unlink()


def muestra(a):
    from PIL import Image, ImageDraw
    plan, frase = {}, EJEMPLO["subtitulo"]
    if a.nombre:
        p = existente(a.nombre)
        tr, salida = p / "trabajo", p / "salida"
        if (p / "plan.json").is_file():
            plan = {k: v for k, v in leer(p / "plan.json").items() if k == "formato"}
    else:
        tr = salida = RAIZ / "revisiones"
        tr.mkdir(exist_ok=True)
    if a.formato:
        plan["formato"] = a.formato
    montaje.usar_formato(plan)
    W, H = montaje.W, montaje.H
    fondo = tr / "muestra_fondo.png"
    if a.nombre:
        tomas = sorted((p / "original").iterdir())
        if not tomas:
            fallo("el proyecto no tiene tomas")
        ff("-ss", a.segundo, "-i", tomas[0], "-frames:v", "1", "-vf",
           ",".join([*montaje.llenar(W, H, 0.5, 0.4), *montaje.a_sdr(tomas[0])]), fondo)
        pals = tr / f"{tomas[0].stem}.palabras.json"
        if pals.is_file() and (ws := json.loads(pals.read_text(encoding="utf-8"))):
            frase = " ".join(w["t"] for w in ws[:8])
    else:
        Image.linear_gradient("L").resize((W, H)).point(lambda v: 40 + v // 3).convert("RGB").save(fondo)
    marca = leer(RAIZ / "marca/marca.json")
    nombres = [*marca["tipografias"], *(["propia"] if montaje.fuente_pil(marca["subtitulos"]["fuente"]) else [])]
    actual = montaje.usar_formato(plan)["tipografia"]
    ancho, cols, pie, sep = (460, 3, 78, 20) if H > W else (760, 2, 78, 20)
    alto = round(ancho * H / W)
    filas = -(-len(nombres) // cols)
    hoja = Image.new("RGB", (cols * (ancho + sep) + sep, filas * (alto + pie + sep) + sep), "#111214")
    d = ImageDraw.Draw(hoja)
    letra = lambda n, t: montaje.fuente_pil(n)[0].font_variant(size=t)
    for k, n in enumerate(nombres):
        img = tr / f"muestra_{n}.png"
        dibujar(n, plan, fondo.name, tr, img.name, frase)
        x, y = sep + k % cols * (ancho + sep), sep + k // cols * (alto + pie + sep)
        with Image.open(img) as i:
            hoja.paste(i.convert("RGB").resize((ancho, alto), Image.LANCZOS), (x, y))
        img.unlink()
        t = marca["tipografias"].get(n) or {"titulo": marca["gancho"]["fuente"], "texto": marca["subtitulos"]["fuente"]}
        d.text((x, y + alto + 8), n + ("  (la actual)" if n == actual else ""), "white", letra("Inter SemiBold", 26))
        d.text((x, y + alto + 44), f"{t['titulo']} + {t['texto']}", "#a9adb5", letra("Inter SemiBold", 17))
    fondo.unlink()
    destino = salida / f"tipografias_{montaje.FORMATO}.png"
    hoja.save(destino)
    print(f"Muestra: {destino}\nPara usar una: \"tipografia\": \"nombre\" en plan.json. Para cambiar la de siempre: marca/marca.json.")


def registrar(s):
    x = s.add_parser("tipografias", help="hoja con las letras disponibles sobre un cuadro de tu toma")
    x.add_argument("nombre", nargs="?", help="proyecto; sin él, sobre un fondo liso")
    x.add_argument("--formato", choices=tuple(montaje.FORMATOS))
    x.add_argument("--segundo", type=float, default=1, help="segundo de la primera toma que sirve de fondo")
    x.set_defaults(f=muestra)
