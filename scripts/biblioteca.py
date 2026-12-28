"""Biblioteca de B-roll: busca tomas del usuario describiéndolas. No toca los originales.

Mira con SigLIP 2 (ojos.py) y guarda con el muestreo y la base de datos de amon-hen, sin su modelo.

El índice guarda "<fuente>/<ruta relativa>", no la letra del disco, y una miniatura por cuadro: se puede buscar
y ver la hoja aunque el disco esté desconectado. Los cuadros los extrae este módulo, no amon-hen 0.1.21, porque
ese lee mal los videos con rotación (los verticales de celular) y carga cuadros 4K completos en memoria.
"""
import ctypes, hashlib, json, os, re, shutil, string, subprocess, sys, tempfile
from pathlib import Path

import ojos
from comun import RAIZ, VIDEO, correr, escribir, existente, fallo, ff, leer, sondear
from fotos import licencia

BIB = RAIZ / "biblioteca"
FUENTES, INDICE, MINIS = BIB / "fuentes.json", BIB / "index.db", BIB / "miniaturas"
LADO = ojos.LADO  # lado corto con el que trabaja el modelo
RESERVA = 5 * 1024**3  # espacio que nunca se ocupa en el disco del sistema
EN_LINEA = 0x1000 | 0x40000 | 0x400000  # OFFLINE, RECALL_ON_OPEN, RECALL_ON_DATA_ACCESS
ASA = 0.5  # segundos extra a cada lado al traer un tramo


# ---------- discos y fuentes ----------

def volumen(raiz):
    """Etiqueta y serie del disco, o None si no está conectado."""
    if os.name != "nt":  # solo para las pruebas y las sesiones en la nube: el programa se usa en Windows
        return {"etiqueta": "", "serie": f"{os.stat(raiz).st_dev:08X}", "drive": False}
    k = ctypes.WinDLL("kernel32")
    k.SetErrorMode(1)  # sin ventanas de "inserte un disco"
    nombre, serie = ctypes.create_unicode_buffer(261), ctypes.c_uint32()
    if not k.GetVolumeInformationW(str(raiz), nombre, 261, ctypes.byref(serie), None, None, None, 0):
        return None
    # Google Drive monta un disco virtual cuya etiqueta lleva el correo: no se guarda
    es_drive = "google drive" in nombre.value.lower()
    return {"etiqueta": "Google Drive" if es_drive else nombre.value, "serie": f"{serie.value:08X}", "drive": es_drive}


def unidades():
    if os.name != "nt":
        return ["/"]
    bits = ctypes.WinDLL("kernel32").GetLogicalDrives()
    return [f"{c}:\\" for n, c in enumerate(string.ascii_uppercase) if bits >> n & 1]


def fuentes():
    return leer(FUENTES) if FUENTES.is_file() else []


def ubicar(f):
    """Carpeta actual de la fuente aunque haya cambiado la letra, o None si el disco no está."""
    for raiz in dict.fromkeys([f["raiz"], *unidades()]):
        v = volumen(raiz)
        if v and v["serie"] == f["serie"] and v["etiqueta"] == f["etiqueta"]:
            carpeta = Path(raiz) / f["relativa"]
            if carpeta.is_dir():
                return carpeta
    return None


def desconectada(f):
    disco = f["etiqueta"] or f"serie {f['serie']}"
    if any((v := volumen(r)) and v["serie"] == f["serie"] for r in unidades()):
        return f"'{f['id']}': el disco {disco} está conectado, pero ya no existe la carpeta {f['relativa']}"
    return f"'{f['id']}': DISCO DESCONECTADO ({disco}, antes en {f['raiz']}). Conéctalo para leer sus videos"


def agregar(a):
    carpeta = Path(os.path.abspath(a.carpeta))
    if not carpeta.is_dir():
        fallo(f"no existe la carpeta {carpeta}")
    v = volumen(carpeta.anchor)
    if not v:
        fallo(f"no pude identificar el disco de {carpeta}")
    fs = fuentes()
    for f in fs:
        otra = ubicar(f)
        if otra and (carpeta == otra or carpeta.is_relative_to(otra) or otra.is_relative_to(carpeta)):
            fallo(f"{carpeta} ya está cubierta o contiene a la fuente '{f['id']}' ({otra})")
    base = re.sub(r"[^\w-]+", "-", a.id or carpeta.name or v["etiqueta"]).strip("-").lower() or "fuente"
    ident, n = base, 2
    while any(f["id"] == ident for f in fs):
        ident, n = f"{base}-{n}", n + 1
    fs.append({"id": ident, "relativa": carpeta.relative_to(carpeta.anchor).as_posix(), "raiz": carpeta.anchor, **v})
    BIB.mkdir(exist_ok=True)
    escribir(FUENTES, fs)
    print(f"Fuente '{ident}': {carpeta} (disco {v['etiqueta'] or 'sin etiqueta'}, serie {v['serie']})")
    if v["drive"]:
        print("Es Google Drive: leer un video lo descarga. 'biblioteca indexar' avisa cuánto pesa antes de tocar nada.")


def en_linea(st, f):
    """¿Leer el archivo podría descargarlo? El disco virtual de Google Drive no marca sus archivos: se asume que sí."""
    return f["drive"] or bool(getattr(st, "st_file_attributes", 0) & EN_LINEA)


def videos(carpeta, ilegibles):
    """(ruta relativa, stat) de cada video. Solo consulta el directorio: no abre ni descarga archivos.

    Agrega a ilegibles las carpetas que no respondieron: que falten sus videos no significa que se borraron."""
    pila = [carpeta]
    while pila:
        d = pila.pop()
        try:
            entradas = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError as e:
            print(f"AVISO: no pude leer una carpeta: {e}")
            ilegibles.append(Path(d))
            continue
        for e in entradas:
            if e.name.startswith((".", "$")):
                continue
            if e.is_dir(follow_symlinks=False):
                pila.append(e.path)
            elif Path(e.name).suffix.lower() in VIDEO:
                yield Path(e.path).relative_to(carpeta).as_posix(), e.stat()


def gb(n):
    return f"{n / 1e9:.2f} GB"


def libre():
    """Espacio del disco del sistema: ahí guarda Google Drive lo que descarga."""
    return shutil.disk_usage(Path.home().anchor).free


# ---------- indexar ----------

def abrir():
    from amonhen import store
    BIB.mkdir(exist_ok=True)
    return store.Store(INDICE, ojos.DIM)


def carpeta_mini(clave):
    return MINIS / hashlib.sha1(clave.encode()).hexdigest()[:16]


def claves_cuadro(f):
    """Tiempos (s) de los primeros cuadros clave y duración de la muestra, para saber si basta con decodificar esos."""
    s = correr(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags",
                "-read_intervals", "%+12", "-of", "csv=p=0", f])
    ts = [(float(p[0]), "K" in p[1]) for x in s.splitlines() if (p := x.split(","))[0] not in ("", "N/A") and len(p) > 1]
    return sorted(t for t, k in ts if k), max((t for t, _ in ts), default=0)


def cuadros(ruta, info, fps):
    """Cuadros pequeños (RGB) ya girados y, si es HDR, pasados a color normal."""
    import numpy as np
    v = info["video"]
    giro = next((abs(int(float(d["rotation"]))) for d in v.get("side_data_list", []) if "rotation" in d), 0)
    w, h = (v["height"], v["width"]) if giro % 180 == 90 else (v["width"], v["height"])
    e = LADO / min(w, h)
    w, h = max(LADO, round(w * e / 2) * 2), max(LADO, round(h * e / 2) * 2)
    ks, fin = claves_cuadro(ruta)
    corto = len(ks) > 1 and max(b - a for a, b in zip(ks, [*ks[1:], fin])) <= 1.1 / fps
    vf = f"fps={fps},scale={w}:{h}:flags=area"
    if v.get("color_transfer") in ("arib-std-b67", "smpte2084"):
        vf += (",zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:param=0.5:desat=0:peak=5,"
               "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", *(["-skip_frame", "nokey"] if corto else []),
                              "-i", str(ruta), "-map", "0:v:0", "-vf", vf, "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                             stdout=subprocess.PIPE, stderr=err)
        try:
            n = 0
            while len(b := p.stdout.read(w * h * 3)) == w * h * 3:
                yield round(n * 1000 / fps), np.frombuffer(b, np.uint8).reshape(h, w, 3)
                n += 1
            if p.wait() or not n:
                err.seek(0)
                raise ValueError(err.read().decode(errors="replace").strip()[-300:] or "sin cuadros legibles")
        finally:
            p.stdout.close()
            if p.poll() is None:
                p.kill()
            p.wait()


def recortes(img):
    """El modelo solo mira un cuadrado. En vertical u horizontal se miran los dos extremos para no perder nada."""
    h, w = img.shape[:2]
    if max(h, w) < LADO * 1.15:
        return [img]
    return [img[:LADO], img[-LADO:]] if h > w else [img[:, :LADO], img[:, -LADO:]]


def indexar_uno(ruta, clave, st, cfg, almacen, codificador, muestreo, FrameRecord, fps):
    from PIL import Image
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(ruta)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or "video" not in r.stdout:
        raise ValueError((r.stderr.strip().splitlines() or ["no tiene video"])[-1][-300:])
    info = sondear(ruta)
    viejo = almacen.video_id_for_path(clave)
    if viejo is not None:
        almacen.remove_video(viejo)
    minis = carpeta_mini(clave)
    shutil.rmtree(minis, ignore_errors=True)
    minis.mkdir(parents=True)
    vid = almacen.add_video(path=clave, duration_ms=round(info["dur"] * 1000), fps=fps, size_bytes=st.st_size,
                            mtime=st.st_mtime, sampler_config_hash=cfg, model_id=ojos.MODELO)
    lote, n = [], 0

    def vaciar():
        if lote:
            vs = codificador.embed([img for _, img in lote])
            almacen.add_frames(vid, [FrameRecord(ts_ms=t, embedding=x, kept_reason="adaptive")
                                     for (t, _), x in zip(lote, vs)])
            lote.clear()

    for t, img in cuadros(ruta, info, fps):
        if not muestreo.keep(img):
            continue
        n += 1
        Image.fromarray(img).save(minis / f"{t}.jpg", quality=75)
        lote += [(t, c) for c in recortes(img)]
        if len(lote) >= 8:
            vaciar()
    vaciar()
    almacen.mark_complete(vid)
    return n, info["dur"]


def indexar(a):
    fs = fuentes()
    if not fs:
        fallo("no hay fuentes: reel biblioteca agregar <carpeta>")
    if a.fuente:
        fs = [f for f in fs if f["id"] == a.fuente] or fallo(f"no existe la fuente '{a.fuente}'")
    from amonhen import sample, store
    ojos.preparar()
    almacen = abrir()
    cfg = f"reels-3:{a.fps:g}"
    locales, remotos, presentes, leidas, al_dia, mudas = [], [], set(), [], 0, []
    for f in fs:
        carpeta = ubicar(f)
        if not carpeta:
            print(desconectada(f))
            continue
        leidas.append(f["id"])
        ilegibles = []
        for rel, st in videos(carpeta, ilegibles):
            clave = f"{f['id']}/{rel}"
            presentes.add(clave)
            if not a.rehacer and not almacen.needs_reindex(clave, st.st_size, st.st_mtime, cfg, ojos.MODELO):
                al_dia += 1
            else:
                (remotos if en_linea(st, f) else locales).append((carpeta / rel, clave, st))
        mudas += [f"{f['id']}/" + (f"{r}/" if (r := d.relative_to(carpeta).as_posix()) != "." else "") for d in ilegibles]
    if not leidas:
        fallo("ninguna fuente está conectada")
    print(f"Al día: {al_dia}. Por indexar: {len(locales)} en disco ({gb(sum(x[2].st_size for x in locales))}), "
          f"{len(remotos)} que quizá haya que descargar ({gb(sum(x[2].st_size for x in remotos))}). "
          f"Libres en el disco del sistema: {gb(libre())}")
    borrados = [v for v in almacen.list_videos() if v.path.split("/")[0] in leidas and v.path not in presentes
                and not v.path.startswith(tuple(mudas))]
    if borrados and a.limpiar:
        for v in borrados:
            almacen.remove_video(v.id)
            shutil.rmtree(carpeta_mini(v.path), ignore_errors=True)
        print(f"Quitados del índice {len(borrados)} que ya no están en su carpeta")
    elif borrados:
        print(f"{len(borrados)} videos del índice ya no están en su carpeta; --limpiar los quita del índice")
    if remotos and not a.descargar:
        print("Los de Google Drive o solo en línea NO se tocaron: leerlos los descarga completos. "
              "Pide permiso al usuario y usa --descargar (con --limite N para ir por partes)")
    cola = locales + (remotos if a.descargar else [])
    pendientes = len(cola)
    cola = cola[:a.limite] if a.limite else cola
    codificador, remotas, malos, hechos = ojos.Imagenes(), {x[1] for x in remotos}, 0, 0
    for n, (ruta, clave, st) in enumerate(cola, 1):
        necesita = RESERVA + st.st_size if clave in remotas else 500 * 1024**2
        if libre() < necesita:
            almacen.close()
            fallo(f"me detuve antes de {clave}: quedan {gb(libre())} y hacen falta {gb(necesita)}. "
                  "Libera espacio y repite; lo ya indexado se conserva")
        try:
            nc, dur = indexar_uno(ruta, clave, st, cfg, almacen, codificador,
                                  sample.build_sampler("adaptive", a.fps), store.FrameRecord, a.fps)
            hechos += 1
            print(f"[{n}/{len(cola)}] {clave}: {dur:.0f} s, {nc} cuadros", flush=True)
        except (ValueError, OSError) as e:
            malos += 1
            print(f"[{n}/{len(cola)}] {clave}: NO SE PUDO LEER ({e})", flush=True)
    almacen.close()
    print(f"Indexados {hechos}, con error {malos}, pendientes {pendientes - len(cola)}")


# ---------- buscar ----------

ESPANOL = re.compile(r"[áéíóúñ¿¡]|\b(el|la|los|las|un|una|unos|unas|de|del|en|con|por|para|y|al|persona|hombre|mujer|"
                     r"corriendo|caminando|cocinando|leyendo|calle|playa|noche|gente|manos|perro|gato|comida)\b", re.I)


def ruta_actual(clave, donde):
    ident, rel = clave.split("/", 1)
    return donde[ident] / rel if donde.get(ident) else None


def buscar(a):
    if not INDICE.is_file():
        fallo("la biblioteca está vacía: reel biblioteca agregar <carpeta> y luego indexar")
    ojos.preparar()
    fs = {f["id"]: f for f in fuentes()}
    donde = {i: ubicar(f) for i, f in fs.items()}
    almacen = abrir()
    total = almacen.stats()["frames"]
    hits = almacen.search_vector(ojos.texto(a.texto), min(total, 2000)) if total else []
    duracion = {v.path: v.duration_ms / 1000 for v in almacen.list_videos()}
    filas = almacen._conn.execute("SELECT DISTINCT v.path, f.ts_ms FROM frame f JOIN video v ON v.id = f.video_id "
                                  "ORDER BY v.path, f.ts_ms").fetchall() if hits else []
    almacen.close()
    tiempos = {}
    for clave, t in filas:
        tiempos.setdefault(clave, []).append(t)
    puntos = {}  # mejor puntaje de cada cuadro (hay dos recortes por cuadro)
    for h in hits:
        puntos.setdefault(h.video_path, {}).setdefault(h.ts_ms, h.score)
    res, perdidos = [], 0
    for clave, ps in puntos.items():
        ruta = ruta_actual(clave, donde)
        if clave.split("/")[0] not in fs or ruta and not ruta.is_file():
            perdidos += 1
            continue
        ts = tiempos[clave]
        corte = max(ps.values()) - 0.03  # solo los cuadros casi tan buenos como el mejor de ese video
        tramos = []
        for k, t in enumerate(ts):
            if ps.get(t, -1) < corte:
                continue
            fin = ts[k + 1] / 1000 if k + 1 < len(ts) else duracion[clave]  # la toma dura hasta el siguiente cuadro distinto
            if tramos and tramos[-1]["k"] == k - 1:
                tramos[-1].update(k=k, fin=fin)
            else:
                tramos.append({"k": k, "inicio": t / 1000, "fin": fin, "puntaje": -1})
            if ps[t] > tramos[-1]["puntaje"]:
                tramos[-1].update(puntaje=ps[t], mejor=t)
        tramos.sort(key=lambda x: -x["puntaje"])
        res += [{"video": clave, "ruta": str(ruta) if ruta else None, "inicio": round(x["inicio"], 2),
                 "fin": round(x["fin"], 2), "mejor": x["mejor"] / 1000, "puntaje": round(x["puntaje"], 3)}
                for x in tramos[:a.por_video]]
    res = sorted(res, key=lambda r: -r["puntaje"])[:a.max]
    avisos = []
    if ESPANOL.search(a.texto):
        avisos.append("la búsqueda parece estar en español y el modelo distingue mucho mejor las tomas en inglés. "
                      "Repite con una descripción en inglés, p. ej. \"a man running on a street\"")
    if perdidos:
        avisos.append(f"omití {perdidos} videos que ya no están en su carpeta (indexar --limpiar)")
    sin_disco = sorted({r["video"].split("/")[0] for r in res if not r["ruta"]})
    avisos += [desconectada(fs[i]) for i in sin_disco]
    hoja = hacer_hoja(res, a.hoja) if a.hoja and res else None
    if a.json:
        print(json.dumps({"busqueda": a.texto, "resultados": res, "hoja": str(hoja) if hoja else None, "avisos": avisos},
                         ensure_ascii=False, indent=1))
        return
    for n, r in enumerate(res, 1):
        print(f"{n:>2}. {r['puntaje']:.3f}  {r['inicio']:.1f}-{r['fin']:.1f} s (mejor {r['mejor']:.1f})  {r['video']}"
              f"{'' if r['ruta'] else '  [disco desconectado]'}")
    print(f"Hoja: {hoja}" if hoja else "" if res else "Sin resultados")
    for x in avisos:
        print(f"AVISO: {x}")
    if res:
        print("Siempre hay un 'mejor' aunque no exista esa toma: mira la hoja (--hoja) antes de elegir.")


def hacer_hoja(res, destino):
    from PIL import Image, ImageDraw, ImageFont
    destino = Path(destino).resolve()
    if destino.suffix.lower() != ".png":
        fallo("--hoja debe terminar en .png")
    if destino.exists() and not re.fullmatch(r"proyectos/[^/]+/trabajo/.+", destino.relative_to(RAIZ).as_posix() if destino.is_relative_to(RAIZ) else ""):
        fallo(f"ya existe {destino}; usa otro nombre o guárdala en proyectos/<proyecto>/trabajo/")
    cols, aw, ah, pie = 4, 300, 400, 44
    filas = -(-len(res) // cols)
    hoja = Image.new("RGB", (cols * aw, filas * (ah + pie)), "#181818")
    d = ImageDraw.Draw(hoja)
    try:
        letra = ImageFont.truetype("arial.ttf", 16)
    except OSError:
        letra = ImageFont.load_default(16)
    for n, r in enumerate(res):
        x, y = n % cols * aw, n // cols * (ah + pie)
        mini = carpeta_mini(r["video"]) / f"{round(r['mejor'] * 1000)}.jpg"
        if mini.is_file():
            with Image.open(mini) as im:
                im.thumbnail((aw - 8, ah - 8))
                hoja.paste(im, (x + (aw - im.width) // 2, y + (ah - im.height) // 2))
        nombre = Path(r["video"]).name
        d.text((x + 6, y + ah), f"{n + 1}. {r['inicio']:.1f}-{r['fin']:.1f} s  ({r['puntaje']:.3f})", "white", letra)
        d.text((x + 6, y + ah + 20), nombre if len(nombre) < 34 else f"{nombre[:15]}...{nombre[-15:]}", "#b0b0b0", letra)
    destino.parent.mkdir(parents=True, exist_ok=True)
    hoja.save(destino)
    return destino


# ---------- traer ----------

def localizar(texto):
    """Acepta la ruta real o la clave '<fuente>/<ruta>' que da buscar. Devuelve ruta y si leerla puede descargar."""
    ruta = Path(os.path.abspath(texto))
    ident, _, rel = texto.replace("\\", "/").partition("/")
    f = next((f for f in fuentes() if f["id"] == ident), None)
    if not ruta.is_file() and f and rel:
        carpeta = ubicar(f) or fallo(desconectada(f))
        ruta = carpeta / rel
    if not ruta.is_file():
        fallo(f"no encuentro {texto} (¿disco desconectado o archivo movido?)")
    if ruta.suffix.lower() not in VIDEO:
        fallo(f"no es un video: {ruta}")
    st = ruta.stat()
    return ruta, st, en_linea(st, volumen(ruta.anchor) or {"drive": False})


def traer(a):
    p = existente(a.proyecto)
    ajena = a.ajena or bool(a.autor or a.licencia or a.fuente)
    if a.desde < 0 or a.hasta <= a.desde:
        fallo("--hasta debe ser mayor que --desde")
    ruta, st, remoto = localizar(a.video)
    if remoto and not a.descargar:
        fallo(f"{ruta.name} está en Google Drive o solo en línea y pesa {gb(st.st_size)}: leerlo lo descarga. "
              "Si el usuario está de acuerdo, repite con --descargar")
    if remoto and libre() < st.st_size + RESERVA:
        fallo(f"no hay espacio para descargarlo: pesa {gb(st.st_size)} y quedan {gb(libre())}")
    nombre = re.sub(r"\.\w{3,4}$", "", a.nombre) if Path(a.nombre).suffix.lower() in VIDEO else a.nombre
    if not re.fullmatch(r"[\w-]+", nombre):
        fallo("--nombre solo puede llevar letras, números, - y _")
    destino = p / "recursos" / (nombre + ruta.suffix.lower())
    if destino.exists():
        fallo(f"ya existe {destino}; usa otro --nombre")
    info = sondear(ruta)
    if not info["video"]:
        fallo(f"{ruta.name} no tiene video")
    if a.desde >= info["dur"]:
        fallo(f"--desde está fuera del video, que dura {info['dur']:.1f} s")
    hasta = min(a.hasta, info["dur"])
    # Se copia sin recomprimir (calidad, rotación y HDR intactos), y una copia solo puede empezar en un cuadro clave.
    cero = float(json.loads(correr(["ffprobe", "-v", "error", "-show_entries", "format=start_time", "-of", "json", ruta]))
                 ["format"].get("start_time", 0))
    meta = max(0, a.desde - ASA)
    ks = []
    for atras in (12, 60, 100000):
        ini = max(0, meta - atras)
        s = correr(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_data_hash", "md5",
                    "-show_entries", "packet=pts_time,flags,data_hash", "-read_intervals",
                    f"{ini + cero:.3f}%{meta + cero + 0.05:.3f}", "-of", "csv=p=0", ruta])
        partes = [x.split(",") for x in s.splitlines() if ",K" in x and not x.startswith("N/A")]
        ks = {x[2]: float(x[0]) - cero for x in partes if float(x[0]) - cero <= meta + 0.05}
        if ks or not ini:
            break
    clave = max(ks.values(), default=0)
    destino.parent.mkdir(exist_ok=True)
    try:
        ff("-ss", f"{clave + 1e-6 if clave else 0:.6f}", "-i", ruta, "-t", f"{hasta + ASA - clave:.3f}",
           "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-map_metadata", "-1", "-map_chapters", "-1", destino)
        nuevo = sondear(destino)
        # en .mkv FFmpeg arranca a veces en un cuadro clave anterior: se identifica cuál quedó por su contenido
        primero = correr(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_data_hash", "md5", "-show_entries",
                          "packet=data_hash", "-read_intervals", "%+#1", "-of", "csv=p=0", destino]).strip().strip(",")
        if primero not in ks:
            fallo("no pude comprobar dónde empieza el tramo copiado; no se guardó")
        clave = ks[primero]
    except SystemExit:
        destino.unlink(missing_ok=True)
        raise
    fc = p / "recursos/creditos.json"
    creditos = leer(fc) if fc.is_file() else {}
    lic = licencia(a.licencia) if a.licencia else None
    creditos[destino.name] = {"autor": a.autor, "licencia": "propio" if not ajena else lic[0] if lic else a.licencia,
                              "licencia_url": lic[1] if lic else "", "fuente_url": a.fuente, "titulo": ruta.name,
                              "origen": "usuario" if ajena else "propio", "verificada": a.verificada or not ajena, "modificada": False}
    escribir(fc, creditos)
    print(f"{destino}  ({nuevo['dur']:.1f} s, {gb(destino.stat().st_size)}, sin recomprimir)")
    print(f"El tramo pedido va de {a.desde - clave:.2f} a {hasta - clave:.2f} s dentro del archivo nuevo: "
          f"en plan.json usa \"archivo\": \"{destino.name}\", \"desde\": {a.desde - clave:.2f}")
    print("Registrado como material ajeno." if ajena else "Registrado como toma propia del usuario. Si no la grabó él, borra "
          f"{destino.name} y repite con --ajena, --autor, --licencia y --fuente.")


def lista_fuentes(_):
    for f in fuentes():
        c = ubicar(f)
        print(f"'{f['id']}': {c}" if c else desconectada(f))


def registrar(s):
    b = s.add_parser("biblioteca", help="buscar en el B-roll del usuario").add_subparsers(required=True)
    x = b.add_parser("agregar", help="registrar una carpeta de tomas (disco local, externo o Google Drive)")
    x.add_argument("carpeta"); x.add_argument("--id", help="nombre corto de la fuente"); x.set_defaults(f=agregar)
    x = b.add_parser("fuentes", help="carpetas registradas y si su disco está conectado"); x.set_defaults(f=lista_fuentes)
    x = b.add_parser("indexar", help="analizar solo los videos nuevos o cambiados; se puede interrumpir y repetir")
    x.add_argument("--fuente", help="solo esta fuente")
    x.add_argument("--descargar", action="store_true", help="permite leer videos de Google Drive, lo que los descarga")
    x.add_argument("--limite", type=int, help="máximo de videos en esta pasada")
    x.add_argument("--fps", type=float, default=1.0, help="cuadros por segundo que se revisan (1)")
    x.add_argument("--limpiar", action="store_true", help="quita del índice los videos que ya no están en su carpeta")
    x.add_argument("--rehacer", action="store_true", help="vuelve a analizar todo"); x.set_defaults(f=indexar)
    x = b.add_parser("buscar", help="encontrar tomas; describe la imagen EN INGLÉS",
                     description="Describe lo que se ve EN INGLÉS y de forma concreta: \"a man running on a street\". "
                                 "En español también responde, pero distingue la mitad de bien y falla en matices.")
    x.add_argument("texto", help="descripción en inglés de lo que se ve")
    x.add_argument("--max", type=int, default=12); x.add_argument("--por-video", type=int, default=2, help="tramos por video")
    x.add_argument("--hoja", help="PNG con los cuadros candidatos para elegir mirando")
    x.add_argument("--json", action="store_true"); x.set_defaults(f=buscar)
    x = b.add_parser("traer", help="copiar solo un tramo a recursos/ del proyecto, sin recomprimir")
    x.add_argument("proyecto"); x.add_argument("video", help="ruta, o <fuente>/<ruta> como la da buscar")
    x.add_argument("--desde", type=float, required=True); x.add_argument("--hasta", type=float, required=True)
    x.add_argument("--nombre", required=True, help="nombre del archivo nuevo, sin extensión")
    x.add_argument("--ajena", action="store_true", help="no la grabó el usuario; se registra con su autor, licencia y fuente")
    for o in ("--autor", "--licencia", "--fuente"):
        x.add_argument(o, default="")
    x.add_argument("--verificada", action="store_true", help="si es ajena: ya se miró y muestra lo que dice")
    x.add_argument("--descargar", action="store_true", help="permite leer un video de Google Drive"); x.set_defaults(f=traer)


if __name__ == "__main__":
    import argparse
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="reel")
    registrar(ap.add_subparsers(required=True))
    a = ap.parse_args()
    a.f(a)
