"""Fotos de las personas de una historia: buscar con licencia libre, elegir mirando la hoja, agregar propias y créditos."""
import html, io, json, re, time, unicodedata, urllib.error, urllib.parse, urllib.request
from pathlib import Path

import montaje
from comun import IMAGEN, RAIZ, escribir, existente, fallo, leer

AGENTE = "reels-studio/1.0"
WIKIDATA, COMMONS = "https://www.wikidata.org/w/api.php", "https://commons.wikimedia.org/w/api.php"
OPENVERSE = "https://api.openverse.org/v1/images/"
LADO_MAX, BYTES_MAX = 3840, 60 * 2**20
COPIAS = (960, 1280, 1920, LADO_MAX)  # anchos estándar de Commons: suele negar los originales a los programas (HTTP 429)
ESCALA_MAX = 1.6  # ampliar más que esto para llenar el cuadro se nota borroso
POR_HOJA = 20
NO_SON_ITEM = {"Q4167410", "Q202444", "Q101352", "Q12308941", "Q11879590", "Q3409032", "Q4167836", "Q13406463"}
RUIDO = re.compile(r"signature|autograph|logo|grave|statue|monument|memorial|mural|jersey|cosplay|wax|shoes|fans|video|estatua|tumba|muse[ou]|hotel|house", re.I)
EN_DUDA = re.compile(r"deletion requests|missing permission|copyright violation|possibly unfree|license review needed", re.I)


class Servicio(Exception):
    """El servicio falló: no es lo mismo que cero resultados."""


# ---------- red ----------
def bajar(url, intentos=4):
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    for n in range(intentos):
        espera = 2 ** (n + 1)
        try:
            with urllib.request.urlopen(pedido, timeout=30) as r:
                datos = r.read(BYTES_MAX + 1)
            if len(datos) > BYTES_MAX:
                raise Servicio(f"el archivo pesa más de {BYTES_MAX >> 20} MB")
            return datos
        except urllib.error.HTTPError as e:
            motivo = f"HTTP {e.code}"
            if e.code not in (408, 429) and e.code < 500:
                raise Servicio(motivo) from None
            pausa = e.headers.get("Retry-After", "")
            espera = int(pausa) if pausa.isdigit() else espera
            if espera > 65 or espera > 30 and n:  # Commons pide a veces un minuto: se espera una sola vez
                falta = f"{espera / 3600:.0f} h" if espera > 5400 else f"{-(-espera // 60)} min"
                raise Servicio(f"límite de uso alcanzado, disponible en {falta}") from None
        except (OSError, urllib.error.URLError) as e:
            motivo = str(getattr(e, "reason", e))
        if n + 1 < intentos:
            time.sleep(espera)
    raise Servicio(f"{motivo} tras {intentos} intentos")


def pedir(base, **par):
    """GET de JSON. MediaWiki informa muchos errores con HTTP 200: se detectan y se reintentan aquí."""
    if base != OPENVERSE:
        par = {"format": "json", "formatversion": 2, **par}
    url = base + "?" + urllib.parse.urlencode(par)
    for n in range(4):
        try:
            d = json.loads(bajar(url))
        except ValueError:
            d = {"error": {"code": "respuesta ilegible"}}
        if "error" not in d:
            return d
        codigo = d["error"].get("code", "error") if isinstance(d["error"], dict) else str(d["error"])
        if not re.search(r"busy|maxlag|ratelimit|timeout|timed|internal|readonly|ilegible", codigo):
            break
        if n < 3:
            time.sleep(2 ** (n + 1))
    raise Servicio(codigo)


# ---------- texto y licencias ----------
def plano(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def sin_html(s):
    s = re.sub(r"<(style|script)\b.*?</\1>|<(\w+)[^>]*display:\s*none[^>]*>.*?</\2>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()
    mitad = s[:len(s) // 2]
    return mitad if mitad and s == f"{mitad} {mitad}" else s  # "Unknown author Unknown author"


def licencia(nombre, url=""):
    """Nombre normalizado, enlace y tipo; None si no permite modificar y usar libremente (NC, ND, GFDL, otras)."""
    n = sin_html(nombre)
    url = (url or "").replace("http://", "https://")
    if re.match(r"cc0|cc[- ]zero", n, re.I):
        return "CC0", url or "https://creativecommons.org/publicdomain/zero/1.0/", "libre"
    if re.fullmatch(r"(public domain|pdm?|no restrictions|public domain mark.*)", n, re.I):
        return "Dominio público", url, "libre"
    m = re.fullmatch(r"cc[- ]by(-sa)?[- ]([\d.]+)([- ].*)?", n, re.I)
    if not m or re.search(r"\b(nc|nd)\b", n, re.I):
        return None
    sa = (m[1] or "").lower()
    return (f"CC BY{sa.upper()} {m[2]}{m[3] or ''}",
            url or f"https://creativecommons.org/licenses/by{sa}/{m[2]}/", "compartir-igual" if sa else "atribucion")


# ---------- Wikidata ----------
def entidades(nombre, solo_personas):
    ids = [x["id"] for x in pedir(WIKIDATA, action="wbsearchentities", search=nombre, language="es", uselang="es",
                                  type="item", limit=8)["search"]]
    # la búsqueda por alias encuentra a quien está registrado con su nombre completo
    ids += [x["title"] for x in pedir(WIKIDATA, action="query", list="search", srlimit=8, srprop="",
                                      srsearch=f'"{nombre}" haswbstatement:P31=Q5')["query"]["search"]]
    return fichas(list(dict.fromkeys(ids)), nombre, solo_personas)


def fichas(ids, nombre="", solo_personas=False):
    if not ids:
        return []
    d = pedir(WIKIDATA, action="wbgetentities", ids="|".join(ids), props="labels|aliases|descriptions|claims|sitelinks",
              languages="es|en|mul")["entities"]
    buscado, out = set(plano(nombre).split()), []
    for q, e in d.items():
        if "missing" in e:
            continue
        def valores(p):
            return [c["mainsnak"]["datavalue"]["value"] for c in e.get("claims", {}).get(p, [])
                    if c["mainsnak"].get("datavalue") and c.get("rank") != "deprecated"]
        tipos = {v["id"] for v in valores("P31")}
        nombres = [v["value"] for v in e.get("labels", {}).values()]
        nombres += [a["value"] for v in e.get("aliases", {}).values() for a in v]
        if tipos & NO_SON_ITEM or (buscado and not any(buscado <= set(plano(n).split()) for n in nombres)):
            continue
        desc, enlaces = e.get("descriptions", {}), len(e.get("sitelinks", {}))
        exacto = plano(nombre) in map(plano, nombres)
        out.append({"id": q, "nombre": nombres[0] if nombres else q, "persona": "Q5" in tipos, "enlaces": enlaces,
                    "descripcion": next((desc[k]["value"] for k in ("es", "en", "mul") if k in desc), "sin descripción"),
                    "p18": valores("P18"), "categorias": valores("P373"), "peso": (enlaces + 0.1) * (3 if exacto else 1)})
    out.sort(key=lambda x: -x["peso"])
    if any(x["persona"] for x in out) and (solo_personas or out[0]["persona"]):
        out = [x for x in out if x["persona"]]
    return out


# ---------- Commons ----------
def paginas(**par):
    """Archivos de Commons con sus metadatos; sigue la paginación de metadatos sin pedir más archivos."""
    base = dict(action="query", prop="imageinfo", iiprop="url|size|mime|sha1|extmetadata",
                iiextmetadatafilter="Artist|Attribution|LicenseShortName|LicenseUrl|ObjectName|DateTimeOriginal|Categories",
                **{"iiurlwidth": 500, **par})
    todo, sigue = {}, {}
    while True:
        d = pedir(COMMONS, **base, **sigue)
        for g in d.get("query", {}).get("pages", []):
            if g.get("pageid") and (g.get("imageinfo") or g["pageid"] not in todo):
                todo[g["pageid"]] = g
        if "iistart" not in d.get("continue", {}) and "iicontinue" not in d.get("continue", {}):
            return [g for g in todo.values() if g.get("imageinfo")]
        sigue = d["continue"]


def buscar_commons(texto):
    return paginas(generator="search", gsrsearch=texto, gsrnamespace=6, gsrlimit=50)


def subcategorias(cat):
    d = pedir(COMMONS, action="query", list="categorymembers", cmtitle=f"Category:{cat}", cmtype="subcat", cmlimit=200)
    return [x["title"].split(":", 1)[1] for x in d["query"]["categorymembers"]]


def de_categoria(cat):
    todas, cola = [cat], [cat]
    for _ in range(2):  # las personas muy fotografiadas están repartidas en «X by year» > «X in 2008»
        cola = [s for c in cola[:4] for s in subcategorias(c) if plano(cat) in plano(s) and not RUIDO.search(s)]
        todas += cola
    todas = [c for c in dict.fromkeys(todas) if "|" not in c and '"' not in c][:25]
    fotos = paginas(generator="categorymembers", gcmtitle=f"Category:{cat}", gcmtype="file", gcmlimit=50)
    if len(todas) > 1:
        fotos += buscar_commons(f'incategory:"{"|".join(todas[1:])}"')
    return fotos


def de_commons(g, via):
    i = g["imageinfo"][0]
    x = {k: str(v.get("value", "")) for k, v in i.get("extmetadata", {}).items()}
    return {"clave": f"commons:{g['pageid']}", "titulo": re.sub(r"^File:|\.\w+$", "", g["title"]), "via": [via],
            "autor": (sin_html(x.get("Attribution")) or sin_html(x.get("Artist")))[:150],
            "lic": licencia(x.get("LicenseShortName", ""), x.get("LicenseUrl", "")),
            "fecha": (re.search(r"\b(1[89]|20)\d\d(-\d\d(-\d\d)?)?", sin_html(x.get("DateTimeOriginal"))) or [""])[0],
            "ancho": i["width"], "alto": i["height"], "mime": i["mime"], "origen": "commons",
            "duda": bool(EN_DUDA.search(x.get("Categories", ""))), "url": i["url"], "mini": i.get("thumburl") or i["url"],
            "fuente_url": f"https://commons.wikimedia.org/?curid={g['pageid']}"}


# ---------- Openverse ----------
def de_openverse(texto):
    d = pedir(OPENVERSE, q=texto, license="cc0,pdm,by,by-sa", page_size=20)
    if "results" not in d:
        raise Servicio(str(d.get("detail", "respuesta inesperada")))
    wiki, otras = [], []
    for r in d["results"]:
        m = re.search(r"curid=(\d+)", r["foreign_landing_url"] or "")
        if r["source"] == "wikimedia" and m:
            wiki.append(m[1])  # se consulta en Commons: mismo identificador y licencia al día
            continue
        otras.append({"clave": f"openverse:{r['id']}", "titulo": r["title"] or "", "via": ["texto"],
                      "autor": sin_html(r["creator"]), "fecha": "", "ancho": r["width"] or 0, "alto": r["height"] or 0,
                      "lic": licencia({"cc0": "CC0", "pdm": "Public domain"}.get(r["license"])
                                      or f"CC {r['license']} {r['license_version']}", r["license_url"]),
                      "mime": "image/jpeg" if r.get("filetype") in (None, "jpg", "jpeg") else f"image/{r['filetype']}",
                      "origen": "openverse", "duda": False, "url": r["url"], "mini": r["thumbnail"],
                      "fuente_url": r["foreign_landing_url"]})
    if wiki:
        otras += [de_commons(g, "texto") for g in paginas(pageids="|".join(wiki))]
    return otras


# ---------- buscar ----------
def formatos(p, pedido=None):
    """Formatos para los que se mide una foto: el pedido, el del plan o, si aún no hay plan, los dos."""
    if pedido:
        return [pedido]
    f = p / "plan.json"
    plan = leer(f) if f.is_file() else None
    if isinstance(plan, dict):
        return [montaje.opcion(plan, "formato", tuple(montaje.FORMATOS), "vertical", "plan.json")]
    return list(montaje.FORMATOS)


def escala(c, formato):
    """Cuánto hay que ampliar la foto para llenar el cuadro de ese formato."""
    w, h = montaje.FORMATOS[formato]["lienzo"]
    return max(w / c["ancho"], h / c["alto"])


def encuadre(c, fs):
    """«llenar» o «ajustar»; si se mide para los dos formatos y no coinciden, dice cuál es de cada uno."""
    es = {f: "llenar" if escala(c, f) <= ESCALA_MAX else "ajustar" for f in fs}
    return es[fs[0]] if len(set(es.values())) == 1 else ", ".join(f"{e} en {f}" for f, e in es.items())


def ordenar(cs, nombre, extras, fs):
    def valor(c):
        t = plano(c["titulo"])
        fuerza = (5 if "P18" in c["via"] else 4 if "aparece" in c["via"] else 2 if "categoría" in c["via"] else 0
                  ) + (plano(nombre) in t) - 4 * bool(RUIDO.search(c["titulo"]))  # estatuas y museos, al final
        return (-sum(e in t or e in c["fecha"] for e in extras), -fuerza, min(escala(c, f) for f in fs) > ESCALA_MAX,
                c["lic"][2] == "compartir-igual", -min(c["ancho"] * c["alto"], 8e6))
    cs = sorted(cs, key=valor)
    veces, primero, resto = {}, [], []
    for c in cs:  # variedad: no más de 4 fotos de la misma sesión antes de ver las demás
        k = (c["autor"], c["fecha"][:10])
        veces[k] = veces.get(k, 0) + 1
        (primero if veces[k] <= 4 else resto).append(c)
    return primero + resto


def filtrar(hallados, nombre, chicas, fs):
    unicos = {}
    for c in hallados:
        previo = unicos.setdefault(c["clave"], c)
        previo["via"] = sorted({*previo["via"], *c["via"]})
    buenos, omitidas = [], {}
    confirmadas = sum(c["via"] != ["texto"] for c in unicos.values())
    for c in unicos.values():
        ancho, alto = c["ancho"], c["alto"]
        motivo = ("con licencia no apta o desconocida" if not c["lic"] else "con licencia en disputa" if c["duda"]
                  else "en formato no apto" if c["mime"] not in ("image/jpeg", "image/png", "image/webp")
                  else "muy pequeñas" if not ancho or not alto or not chicas and (
                      min(escala(c, f) for f in fs) > ESCALA_MAX and (ancho < 1000 or alto < 600))
                  else "que no nombran a la persona" if confirmadas >= 8 and c["via"] == ["texto"]
                  and not set(plano(nombre).split()) <= set(plano(c["titulo"]).split()) else None)
        if motivo:
            omitidas[motivo] = omitidas.get(motivo, 0) + 1
        else:
            buenos.append(c)
    return buenos, omitidas


def huella(im):
    p = list(im.convert("L").resize((9, 8)).tobytes())
    return sum((p[f * 9 + k] > p[f * 9 + k + 1]) << (f * 8 + k) for f in range(8) for k in range(8))


def buscar(a):
    from PIL import Image
    p = existente(a.nombre)
    nombre = (a.persona or a.consulta).strip().replace('"', "")
    if not nombre or not 1 <= a.max <= 60:
        fallo("hace falta una consulta, y --max debe estar entre 1 y 60")
    fallos, hallados, fs = [], [], formatos(p, a.formato)

    def intentar(que, f):
        try:
            return f()
        except Servicio as e:
            fallos.append(f"{que}: {e}")
            return []

    if a.entidad:
        if not re.fullmatch(r"Q\d+", a.entidad):
            fallo("--entidad es un identificador de Wikidata, por ejemplo Q25369")
        posibles = intentar("Wikidata", lambda: fichas([a.entidad]))
        if not posibles and not fallos:
            fallo(f"{a.entidad} no existe en Wikidata o no es una persona ni un tema")
    else:
        posibles = intentar("Wikidata", lambda: entidades(nombre, bool(a.persona)))
    ent = posibles[0] if posibles else None
    if len(posibles) > 1 and posibles[1]["peso"] > 0.4 * ent["peso"]:
        fallo(f"«{nombre}» puede ser más de uno; repite con --entidad:\n" + "\n".join(
            f"  {o['id']}: {o['nombre']}, {o['descripcion']}" for o in posibles[:5]))
    if ent:
        print(f"Identidad usada: {ent['nombre']} ({ent['id']}), {ent['descripcion']}")
        for o in posibles[1:5]:
            print(f"  otra posible: {o['nombre']} ({o['id']}), {o['descripcion']}. Para usarla: --entidad {o['id']}")
        if ent["p18"]:
            hallados += [de_commons(g, "P18") for g in intentar("foto principal de Commons", lambda: paginas(
                titles="|".join(f"File:{n}" for n in ent["p18"][:5])))]
        for cat in ent["categorias"][:2]:
            hallados += [de_commons(g, "categoría") for g in intentar("categoría de Commons", lambda: de_categoria(cat))]
        hallados += [de_commons(g, "aparece") for g in intentar("etiquetas de Commons", lambda: buscar_commons(
            f"haswbstatement:P180={ent['id']} filetype:bitmap"))]
    elif not fallos:
        print("Sin identidad en Wikidata: solo búsqueda por texto, revisa con cuidado quién aparece."
              + ("" if a.persona else " Si buscas a alguien, usa --persona \"Nombre\"."))
    extras = [e for e in plano(a.consulta).split() if len(e) > 2 and e not in plano(nombre).split()]
    textos = [f'"{nombre}" {" ".join(extras)}'.strip(), f'"{nombre}"'] if ent or a.persona else [a.consulta]
    for t in dict.fromkeys(textos):
        hallados += [de_commons(g, "texto") for g in intentar("texto en Commons",
                                                              lambda: buscar_commons(f"{t} filetype:bitmap"))]

    buenos, omitidas = filtrar(hallados, nombre, a.chicas, fs)
    if len(buenos) < a.max:  # sin cuenta, Openverse solo da 10 búsquedas al día: se usa cuando Commons no alcanza
        hallados += intentar("Openverse", lambda: de_openverse(textos[-1]))
        buenos, omitidas = filtrar(hallados, nombre, a.chicas, fs)

    carpeta = p / "trabajo" / "fotos"
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / "candidatos.json"
    reg = leer(archivo) if archivo.exists() else {"siguiente": 1, "busquedas": [], "candidatos": []}
    nuevos, huellas, sin_mini = [], [], 0
    for c in ordenar(buenos, nombre, extras, fs):
        if len(nuevos) == a.max:
            break
        try:
            im = Image.open(io.BytesIO(bajar(c["mini"], 3)))
            im.draft("RGB", (640, 640))
            im = im.convert("RGB")
        except (Servicio, OSError, Image.DecompressionBombError):
            sin_mini += 1
            continue
        h = huella(im)
        if any((h ^ o).bit_count() <= 5 for o in huellas):
            omitidas["repetidas"] = omitidas.get("repetidas", 0) + 1
            continue
        huellas.append(h)
        n = reg["siguiente"] + len(nuevos)
        im.thumbnail((640, 640))
        im.save(carpeta / f"{n:03}.jpg", quality=85)
        nom, url, tipo = c.pop("lic")
        del c["duda"], c["mini"]
        nuevos.append({"numero": n, **c, "licencia": nom, "licencia_url": url, "tipo_licencia": tipo,
                       "encuadre": encuadre(c, fs)})
    if sin_mini:
        fallos.append(f"{sin_mini} miniatura(s) no se pudieron bajar")
    if omitidas:
        print("Omitidas: " + ", ".join(f"{v} {k}" for k, v in omitidas.items()))
    for f in fallos:
        print(f"AVISO, búsqueda incompleta. {f}")
    if not nuevos:
        fallo("sin resultados con la búsqueda incompleta: no significa que no haya fotos; reintenta cuando el servicio responda" if fallos else
              "no hay fotos libres útiles" + (" (prueba --chicas)" if "muy pequeñas" in omitidas and not a.chicas else ""))
    hojas = [hoja(carpeta, nuevos[k:k + POR_HOJA], a.persona or a.consulta) for k in range(0, len(nuevos), POR_HOJA)]
    reg["siguiente"] += len(nuevos)  # los números no se repiten: elegir el 7 siempre es la misma foto
    reg["busquedas"].append({"consulta": a.consulta, "persona": a.persona, "entidad": ent and ent["id"], "fallos": fallos,
                             "numeros": [nuevos[0]["numero"], nuevos[-1]["numero"]], "hojas": [h.name for h in hojas]})
    reg["candidatos"] += nuevos
    escribir(archivo, reg)
    for c in nuevos:
        print(f"{c['numero']:>3}. {c['ancho']}x{c['alto']} {c['encuadre']} | {c['licencia']}"
              f"{' (compartir igual)' if c['tipo_licencia'] == 'compartir-igual' else ''} | {c['autor'] or 'autor sin dato'}"
              f" | {c['fecha'] or 's/f'} | {', '.join(c['via'])} | {c['titulo'][:90]}")
    print("Mira la hoja antes de elegir; las que solo dicen «texto» pueden ser de otra persona:")
    print("\n".join(str(h) for h in hojas))


def hoja(carpeta, cs, titulo):
    from PIL import Image, ImageDraw, ImageFont
    def letra(t):
        for f in ("arial.ttf", RAIZ / "marca/fuentes/Montserrat-ExtraBold.ttf"):
            try:
                return ImageFont.truetype(str(f), t)
            except OSError:
                pass
        return ImageFont.load_default(t)
    cw, ih, th, col = 320, 300, 92, 5
    filas = -(-len(cs) // col)
    im = Image.new("RGB", (cw * col, 44 + filas * (ih + th)), "#1b1b1b")
    d, f, g = ImageDraw.Draw(im), letra(16), letra(30)

    def linea(x, y, s, color="#dddddd"):
        while d.textlength(s, f) > cw - 16:
            s = s[:-2].rstrip("…") + "…"
        d.text((x + 8, y), s, color, f)
    d.text((8, 11), f"Fotos: {titulo}", "white", letra(20))
    for k, c in enumerate(cs):
        x, y = k % col * cw, 44 + k // col * (ih + th)
        with Image.open(carpeta / f"{c['numero']:03}.jpg") as m:
            m.thumbnail((cw - 8, ih - 8))
            im.paste(m, (x + (cw - m.width) // 2, y + (ih - m.height) // 2))
        n = str(c["numero"])
        d.rectangle((x + 4, y + 4, x + 18 + d.textlength(n, g), y + 42), "#ffd400")
        d.text((x + 11, y + 6), n, "black", g)
        sa = c["tipo_licencia"] == "compartir-igual"
        linea(x, y + ih, f"{c['ancho']}x{c['alto']}  {c['encuadre']}  {c['fecha']}")
        linea(x, y + ih + 21, c["licencia"] + ("  COMPARTIR IGUAL" if sa else ""), "#ffb066" if sa else "#8fdc9a")
        dudosa = c["via"] == ["texto"]
        linea(x, y + ih + 42, "solo texto: confirma quién es" if dudosa else "Commons: " + ", ".join(c["via"]),
              "#ff8a8a" if dudosa else "#dddddd")
        linea(x, y + ih + 63, c["titulo"], "#999999")
    s = carpeta / f"hoja_{cs[0]['numero']:03}-{cs[-1]['numero']:03}.png"
    im.save(s)
    return s


# ---------- guardar en recursos/ ----------
def libre(carpeta, base, ext):
    base = re.sub(r"\s+", "-", plano(base))[:50].strip("-") or "foto"
    n, f = 1, carpeta / f"{base}{ext}"
    while f.exists():
        n += 1
        f = carpeta / f"{base}_{n}{ext}"
    return f


def guardar(datos, base, carpeta):
    """Deja la foto lista para FFmpeg: derecha, en sRGB y de tamaño razonable. Si ya lo está, copia los bytes."""
    from PIL import Image, ImageCms, ImageOps
    if datos[4:8] == b"ftyp" and datos[8:12] in (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1"):
        raise ValueError("es HEIC y no se puede leer aquí; expórtala como JPG (en Fotos de Windows: Guardar como) o en el "
                         "iPhone usa Ajustes > Cámara > Formatos > Más compatible")
    try:
        im = Image.open(io.BytesIO(datos))
        ext = {"JPEG": ".jpg", "MPO": ".jpg", "PNG": ".png", "WEBP": ".webp"}.get(im.format)
        icc = im.info.get("icc_profile")
        perfil = ImageCms.ImageCmsProfile(io.BytesIO(icc)) if icc else None
        srgb = not perfil or "srgb" in ImageCms.getProfileDescription(perfil).lower()
        directo = (ext and srgb and im.getexif().get(274, 1) == 1 and max(im.size) <= LADO_MAX
                   and im.mode in ("RGB", "RGBA", "L", "P") and getattr(im, "n_frames", 1) == 1)
        if directo:
            im.load()
        else:
            im.draft(None, (LADO_MAX, LADO_MAX))
            im = ImageOps.exif_transpose(im)
            im.thumbnail((LADO_MAX, LADO_MAX), Image.LANCZOS)
            alfa = im.convert("RGBA").getchannel("A") if im.has_transparency_data else None
            if im.mode not in ("RGB", "CMYK", "L"):
                im = im.convert("RGB")
            if not srgb:
                try:
                    im = ImageCms.profileToProfile(im, perfil, ImageCms.createProfile("sRGB"), outputMode="RGB")
                except ImageCms.PyCMSError:
                    pass  # perfil que no corresponde al modo: se usa la conversión simple
            im = im.convert("RGB")
            if alfa:
                im.putalpha(alfa)
            ext = ".png" if alfa else ".jpg"
    except Image.DecompressionBombError:
        raise ValueError("tiene demasiados pixeles para abrirla aquí") from None
    except (OSError, SyntaxError, ImageCms.PyCMSError):
        raise ValueError("no se puede leer como foto: está dañada o su formato no es compatible") from None
    destino = libre(carpeta, base, ext)
    if directo:
        destino.write_bytes(datos)
    else:
        im.info.clear()
        im.save(destino, **({} if alfa else {"quality": 95, "subsampling": 0}))
    return destino, im.size


def leer_creditos(p):
    f = p / "recursos" / "creditos.json"
    return leer(f) if f.exists() else {}


def anotar(p, archivo, **dato):
    cr = leer_creditos(p)
    cr[archivo] = dato
    escribir(p / "recursos" / "creditos.json", cr)


def copia(ancho, alto):
    """Qué copia de Commons bajar y si basta. Si no basta, se intenta el original y la copia queda de reserva."""
    ideal = 1.3 * max(1920, 1920 * ancho / alto)  # llena el cuadro vertical y el horizontal con 30 % de margen
    if x := next((x for x in COPIAS if ideal <= x < ancho), None):
        return x, True
    x = max((x for x in COPIAS if x < ancho), default=None)
    return x, bool(x) and x >= 0.85 * ancho  # casi del tamaño del original


def elegir(a):
    p = existente(a.nombre)
    archivo = p / "trabajo" / "fotos" / "candidatos.json"
    if not archivo.exists():
        fallo(f"primero usa: fotos buscar {a.nombre} \"consulta\"")
    reg, fs = leer(archivo), formatos(p, a.formato)
    por_n = {c["numero"]: c for c in reg["candidatos"]}
    faltan = [str(n) for n in a.numeros if n not in por_n]
    if faltan:
        fallo(f"no hay candidatos con número {', '.join(faltan)}")
    (p / "recursos").mkdir(exist_ok=True)
    mal, igual, dudas = 0, False, []
    for n in dict.fromkeys(a.numeros):
        c = por_n[n]
        persona = next((b["persona"] or b["consulta"] for b in reg["busquedas"] if b["numeros"][0] <= n <= b["numeros"][1]), "")
        segura = a.verificada or c["via"] != ["texto"]  # si solo coincide el texto, elegirla no prueba quién es
        ya = next((k for k, v in leer_creditos(p).items() if v.get("fuente_url") == c["fuente_url"]
                   and (p / "recursos" / k).is_file()), None)
        if ya:
            if a.verificada:
                anotar(p, ya, **{**leer_creditos(p)[ya], "verificada": True})
            print(f"{n}. ya estaba: {ya}" + ("; queda verificada" if a.verificada else ""))
            continue
        try:
            url = c["url"]
            if c["origen"] == "commons":
                ancho, basta = copia(c["ancho"], c["alto"])
                hoy = paginas(pageids=c["clave"].split(":")[1], iiurlwidth=ancho or 500)
                if not hoy:
                    raise Servicio("ya no está en Commons")
                x = de_commons(hoy[0], "")
                if not x["lic"] or x["duda"]:
                    raise Servicio("su licencia cambió o está en disputa")
                url = x["mini"] if basta else x["url"]
                hoy = {"autor": x["autor"], **dict(zip(("licencia", "licencia_url", "tipo_licencia"), x["lic"]))}
                if cambios := [f"{k}: {c[k] or 'sin dato'} -> {hoy[k] or 'sin dato'}" for k in ("autor", "licencia") if hoy[k] != c[k]]:
                    print(f"{n}. AVISO: Commons cambió desde la búsqueda ({'; '.join(cambios)}). Se guarda lo actual")
                c = {**c, **hoy}
            try:
                datos = bajar(url)
            except Servicio:
                if c["origen"] != "commons" or basta or not ancho:
                    raise
                datos = bajar(x["mini"])
                print(f"{n}. Commons no entregó el original: se usa su copia de {ancho} px de ancho")
            f, medida = guardar(datos, c["titulo"], p / "recursos")
        except (Servicio, ValueError) as e:
            print(f"{n}. NO se guardó: {e}")
            mal += 1
            continue
        anotar(p, f.name, autor=c["autor"], licencia=c["licencia"], licencia_url=c["licencia_url"],
               fuente_url=c["fuente_url"], titulo=c["titulo"], origen=c["origen"], verificada=segura, modificada=False,
               persona=persona, via=c["via"])
        if not segura:
            dudas.append(str(n))
        igual |= c["tipo_licencia"] == "compartir-igual"
        print(f"{n}. recursos/{f.name} {medida[0]}x{medida[1]} | {c['licencia']} | {c['autor'] or 'FALTA el autor'}")
        if "ajustar" in (e := encuadre({"ancho": medida[0], "alto": medida[1]}, fs)):
            print(f"   chica para llenar el cuadro: encuadre {e}")
    print("Elegir por número afirma que se miró la hoja y es la persona correcta.")
    if dudas:
        print(f"SIN VERIFICAR: {', '.join(dudas)}. Solo coincide el texto. Mira la foto, pide el visto bueno del usuario y repite: "
              f"fotos elegir {a.nombre} {' '.join(dudas)} --verificada")
    if igual:
        print("Aviso: CC BY-SA pide compartir la obra derivada con la misma licencia. Si hay otra opción, prefiere CC BY o CC0.")
    if mal:
        fallo(f"{mal} foto(s) sin guardar")


def agregar(a):
    p = existente(a.nombre)
    if a.propia and (a.autor or a.fuente or a.licencia):
        fallo("--propia es para fotos que tomó el usuario: no lleva autor, fuente ni licencia")
    lic = licencia(a.licencia) if a.licencia else None
    if a.licencia and re.search(r"\b(nc|nd)\b", a.licencia, re.I):
        print("Aviso: NC limita el uso comercial y ND no permite recortar ni modificar la foto.")
    for f in map(Path, a.archivos):
        if not f.is_file():
            fallo(f"no existe {f}")
    (p / "recursos").mkdir(exist_ok=True)
    mal = 0
    for f in map(Path, a.archivos):
        try:
            g, medida = guardar(f.read_bytes(), f.stem, p / "recursos")
        except (OSError, ValueError) as e:
            print(f"{f.name}: NO se agregó, {e}")
            mal += 1
            continue
        anotar(p, g.name, autor=a.autor, licencia="propio" if a.propia else lic[0] if lic else a.licencia,
               licencia_url=lic[1] if lic else "", fuente_url=a.fuente, titulo="",
               origen="propio" if a.propia else "usuario", verificada=a.verificada or a.propia, modificada=False)
        print(f"{f.name} -> recursos/{g.name} {medida[0]}x{medida[1]}")
    if mal:
        fallo(f"{mal} archivo(s) sin agregar")


# ---------- créditos ----------
def creditos(a):
    p = existente(a.nombre)
    if not (p / "plan.json").is_file():
        fallo("falta plan.json: los créditos cubren solo lo que se usa")
    plan, cr, fm = leer(p / "plan.json"), leer_creditos(p), RAIZ / "marca/musica/creditos.json"
    montaje.validar(plan, p)
    cr = {**(leer(fm) if fm.is_file() else {}), **cr}
    usados = dict.fromkeys(x["archivo"] for k in ("broll", "capas") for x in plan.get(k, []))
    musica = (plan.get("musica") or {}).get("archivo")
    if musica:
        usados[musica] = None
    grupos, urls, faltan = {}, {}, []
    for f in usados:
        d = cr.get(f)
        if not d:
            if f == musica:
                faltan.append(f"{f}: música sin licencia registrada en marca/musica/creditos.json")
            elif Path(f).suffix.lower() in IMAGEN and (p / "recursos" / f).is_file():
                faltan.append(f"{f}: sin registro en creditos.json")
            elif not any((b / f).is_file() for b in (p / "recursos", RAIZ / "marca")):
                faltan.append(f"{f}: no existe en recursos/ ni en marca/")
            continue
        if d.get("origen") == "propio":
            continue
        libre_ = d.get("licencia") in ("CC0", "Dominio público")
        vacios = [k for k in ("autor", "licencia", "fuente_url") if not d.get(k) and not (k == "autor" and libre_)]
        if f != musica and not d.get("verificada"):
            vacios.append("verificar quién aparece")
        if vacios:
            faltan.append(f"{f}: falta {', '.join(vacios)}")
        if d.get("autor") or d.get("licencia") and d.get("fuente_url"):
            clave = f == musica, d.get("autor") or "Autor desconocido", d.get("licencia") or ""
            grupos.setdefault(clave, []).append(d.get("fuente_url") or "")
            if d.get("licencia", "").startswith("CC BY") and d.get("licencia_url"):
                urls[d["licencia"]] = d["licencia_url"]
    corto = lambda u: re.sub(r"^https?://(www\.)?", "", u).rstrip("/")
    if grupos:
        L = []
        for de_musica, titulo in ((False, "Imágenes (recortadas para el video):"), (True, "Música:")):
            gs = [(au, li, us) for (m, au, li), us in grupos.items() if m == de_musica]
            L += [titulo] * bool(gs) + [f"{au}{f', {li}' if li else ''}{': ' if any(us) else ''}{' '.join(corto(u) for u in us if u)}"
                                        for au, li, us in gs]
        if urls:
            L.append("Licencias: " + " ".join(corto(u) for u in dict.fromkeys(urls.values())))
        print("\n".join(L))
        if len("\n".join(L)) > 1500:
            print("\nAviso: es largo; la descripción de Instagram admite 2200 caracteres en total.")
    else:
        print("Nada del plan necesita crédito." if not faltan else "Aún no hay créditos completos.")
    if faltan:
        print("\nFALTAN DATOS (no pegar en la descripción):\n" + "\n".join(f"- {x}" for x in faltan))


def registrar(s):
    s = s.add_parser("fotos", help="fotos de personas: buscar, elegir, agregar y créditos").add_subparsers(required=True)
    x = s.add_parser("buscar", help="fotos con licencia libre en Commons y Openverse"); x.add_argument("nombre"); x.add_argument("consulta")
    x.add_argument("--persona", help="nombre de la persona, si la consulta lleva más palabras")
    x.add_argument("--entidad", help="identificador de Wikidata si hay homónimos (Q...)")
    x.add_argument("--max", type=int, default=20, help="cuántas mostrar (20)")
    x.add_argument("--formato", choices=tuple(montaje.FORMATOS), help="para qué formato medirlas (el de plan.json; sin plan, los dos)")
    x.add_argument("--chicas", action="store_true", help="incluir fotos de baja resolución"); x.set_defaults(f=buscar)
    x = s.add_parser("elegir", help="descargar las elegidas tras mirar la hoja"); x.add_argument("nombre"); x.add_argument("numeros", type=int, nargs="+")
    x.add_argument("--formato", choices=tuple(montaje.FORMATOS), help="para qué formato medirlas (el de plan.json; sin plan, los dos)")
    x.add_argument("--verificada", action="store_true", help="ya se miró cada foto, es la persona correcta y el usuario dio el visto bueno"); x.set_defaults(f=elegir)
    x = s.add_parser("agregar", help="importar fotos del usuario"); x.add_argument("nombre"); x.add_argument("archivos", nargs="+")
    for o in ("--autor", "--fuente", "--licencia"):
        x.add_argument(o, default="")
    x.add_argument("--propia", action="store_true", help="la tomó el usuario: no necesita crédito ni permiso del fotógrafo")
    x.add_argument("--verificada", action="store_true", help="ya se miró y es la persona correcta"); x.set_defaults(f=agregar)
    x = s.add_parser("creditos", help="texto de créditos para la descripción"); x.add_argument("nombre"); x.set_defaults(f=creditos)
