"""Revisa que esta computadora tenga todo lo que el programa usa, y descarga lo que falte de modelos.

Funciona aunque falten paquetes: solo usa la biblioteca estándar hasta que comprueba cada cosa."""
import importlib, os, re, shutil, subprocess, sys, tempfile
from importlib import metadata
from pathlib import Path

import montaje, ojos
from comun import AUTO_EDITOR, FFS, RAIZ, fallo, leer

PYTHON = (3, 12), (3, 14)  # versiones con paquetes ya compilados para Windows
WHISPER, WHISPER_ORIGEN = RAIZ / "modelos/whisper-turbo", "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
WHISPER_ARCHIVOS = ("model.bin", "config.json", "tokenizer.json", "preprocessor_config.json")
FILTROS = "ass acompressor alimiter colorbalance curves eq hue loudnorm sidechaincompress tonemap zscale".split()
AUTO = "31.13.0"  # se toma de PyPI, que publica el programa ya compilado; la huella evita que cambie sin avisar
AUTO_HUELLAS = {"win32": "223b9cada2753362cedd6c4872234ad0141962bbd38c761d98406e8aff64eb46",
                "linux": "9c6cd57e6ba1da979672b42508b57252724da3708f73850fcfa2aa407417d257"}
INSTALAR = "ejecuta instalar.cmd (repetirlo no borra nada)"
COMPLETAR = "./reel diagnostico --completar"


def dice(*cmd, segundos=40):
    """Lo que responde un programa, o None si no está o falla."""
    try:
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=segundos)
        return r.stdout + r.stderr if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


# ---------- qué se revisa: cada función da (estado, detalle, arreglo) ----------

def r_python():
    v = sys.version_info[:2]
    bien = PYTHON[0] <= v <= PYTHON[1] and sys.maxsize > 2**32
    return "OK" if bien else "FALTA", f"{sys.version.split()[0]} de {'64' if sys.maxsize > 2**32 else '32'} bits", f"instala Python 3.13 de 64 bits, borra la carpeta .venv y {INSTALAR}"


def r_paquetes():
    faltan, otros = [], []
    for x in (RAIZ / "requirements.txt").read_text(encoding="utf-8").split():
        nombre, _, pide = x.partition("==")
        try:
            hay = metadata.version(nombre)
            if hay != pide:
                otros.append(f"{nombre} {hay} (se probó con {pide})")
        except metadata.PackageNotFoundError:
            faltan.append(nombre)
    if faltan:
        return "FALTA", "sin instalar: " + ", ".join(faltan), INSTALAR
    for m in ("numpy", "PIL.Image", "onnxruntime", "tokenizers", "faster_whisper", "amonhen"):
        try:
            importlib.import_module(m)
        except Exception as e:  # un DLL ausente llega como ImportError u OSError
            falta_vc = os.name == "nt" and ("DLL" in str(e) or isinstance(e, OSError))
            return "FALTA", f"{m} no abre: {e}", "instala Microsoft Visual C++: winget install Microsoft.VCRedist.2015+.x64" if falta_vc else INSTALAR
    return ("AVISO", "otra versión de " + ", ".join(otros), INSTALAR) if otros else ("OK", "todos, en la versión probada", "")


def r_ffmpeg():
    version, filtros, codecs = dice("ffmpeg", "-version"), dice("ffmpeg", "-hide_banner", "-filters"), dice("ffmpeg", "-hide_banner", "-encoders")
    if not version or not dice("ffprobe", "-version"):
        return "FALTA", "no está o no se encuentra", f"{INSTALAR}; si ya lo tienes, cierra y abre la terminal y Claude Code"
    hay = {x.split()[1] for x in f"{filtros}\n{codecs}".splitlines() if len(x.split()) > 1}
    faltan = [x for x in (*FILTROS, "libx264", "aac") if x not in hay]
    numero = (re.search(r"version (\S+)", version) or [0, "?"])[1]
    if faltan:
        return "FALTA", f"{numero}, sin {', '.join(faltan)}", "instala la versión completa: winget install Gyan.FFmpeg"
    return "OK", f"{numero} en {shutil.which('ffmpeg')}", ""


def r_gpu():
    if not shutil.which("ffmpeg"):
        return "OMITIDO", "falta FFmpeg", ""
    tarjeta = dice("nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader")
    if montaje.hay_nvenc():
        return "OK", f"arma con la tarjeta de video{f' ({tarjeta.strip()})' if tarjeta else ''}", ""
    if tarjeta:
        return "AVISO", f"{tarjeta.strip()}: FFmpeg no la puede usar y armará más lento", "actualiza el controlador de NVIDIA (FFmpeg 9 pide el 610 o más nuevo)"
    return "OK", "sin tarjeta NVIDIA: arma con el procesador, más lento", ""


def r_letras():
    """Dibuja con cada tipografía: libass pone Arial, sin avisar, si no encuentra la letra."""
    if not shutil.which("ffmpeg"):
        return "OMITIDO", "falta FFmpeg", ""
    marca, faltan = leer(RAIZ / "marca/marca.json"), {}
    (RAIZ / "revisiones").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RAIZ / "revisiones") as d:
        tr = Path(d) / "x"  # a la misma profundidad que proyectos/<proyecto>/trabajo
        tr.mkdir()
        for t in marca["tipografias"]:
            if x := montaje.fuentes_faltantes(montaje.usar_formato({"tipografia": t}), tr):
                faltan[t] = x
    usadas = {f.get("tipografia") for f in marca.get("formatos", {}).values()} | {marca.get("tipografia")}
    if graves := {t: x for t, x in faltan.items() if t in usadas}:
        return "FALTA", "; ".join(f"{t}: {', '.join(x)}" for t, x in graves.items()), "recupera marca/fuentes/ desde git: git checkout -- marca/fuentes"
    return "OK", f"{len(marca['tipografias']) - len(faltan)} listas" + (f"; no disponibles aquí: {', '.join(faltan)}" if faltan else ""), ""


def whisper_listo():
    """Con el tamaño se descarta un archivo cortado: el modelo pesa cerca de 1.6 GB."""
    return all((WHISPER / f).is_file() for f in WHISPER_ARCHIVOS) and any(WHISPER.glob("vocabulary.*")) and (WHISPER / "model.bin").stat().st_size > 5e8


def r_whisper():
    if whisper_listo():
        return "OK", f"{(WHISPER / 'model.bin').stat().st_size / 1e9:.1f} GB", ""
    return "FALTA", "sin él no se puede transcribir", f"{COMPLETAR} (descarga cerca de 1.6 GB)"


def r_buscador():
    faltan = [f for f in ojos.ARCHIVOS if not (ojos.CARPETA / f).is_file()]
    return ("AVISO", "falta para buscar en tu biblioteca de tomas", f"{COMPLETAR} (o se descarga solo al indexar)") if faltan else ("OK", "listo", "")


def r_silencios():
    v = dice(AUTO_EDITOR, "--version")
    return ("OK", f"auto-editor {v.split()[0]}", "") if v else ("AVISO", "auto-editor no está: no funcionará ./reel silencios", COMPLETAR)


def r_animaciones():
    v = dice("node", "--version")
    if not (RAIZ / "node_modules/hyperframes").is_dir():
        return "OPCIONAL", "HyperFrames no está instalado; solo hace falta para rótulos animados", "ejecuta instalar.cmd y responde sí a las animaciones"
    n = [int(x) for x in re.findall(r"\d+", v or "")[:2]]
    return ("OK", f"HyperFrames, con Node {v.strip()}", "") if n >= [22, 19] else ("AVISO", f"Node {v.strip() if v else 'no está'}: hace falta 22.19 o más nuevo", "winget install OpenJS.NodeJS.LTS")


def r_revision():
    return ("OK", "listas", "") if (FFS / "loudness.py").is_file() and (FFS / "look.py").is_file() else ("FALTA", "falta .claude/skills/ffmpeg-skill", "recupéralo con git: git checkout -- .claude")


def r_espacio():
    libre = shutil.disk_usage(RAIZ).free / 1e9
    return "OK" if libre > 15 else "AVISO", f"{libre:.0f} GB libres en el disco del programa", "" if libre > 15 else "libera espacio: un Reel con tomas en 4K puede ocupar varios GB"


def r_carpeta():
    nube = next((x for x in RAIZ.parts if re.match(r"OneDrive|Dropbox|Google Drive|Mi unidad|My Drive|iCloud", x, re.I)), None)
    return ("AVISO", f"está dentro de «{nube}», que subiría cada video y puede bloquear archivos", "muévela a una carpeta normal, por ejemplo C:\\reels-studio") if nube else ("OK", str(RAIZ), "")


REVISIONES = [("Python", r_python), ("Paquetes", r_paquetes), ("FFmpeg", r_ffmpeg), ("Tarjeta de video", r_gpu), ("Tipografías", r_letras),
              ("Transcripción", r_whisper), ("Buscador de tomas", r_buscador), ("Quitar silencios", r_silencios), ("Revisión técnica", r_revision),
              ("Animaciones", r_animaciones), ("Espacio", r_espacio), ("Carpeta", r_carpeta)]


# ---------- descargar lo que falta ----------

def cabe(gb):
    libre = shutil.disk_usage(RAIZ).free / 1e9
    if libre < gb + 3:
        fallo(f"no hay espacio: la descarga ocupa {gb} GB y quedan {libre:.1f}. Libera espacio y repite")


def bajar_whisper():
    cabe(1.7)
    os.environ.update(HF_HUB_OFFLINE="0", HF_HUB_DISABLE_TELEMETRY="1")  # ./reel trabaja sin conexión; solo aquí se permite
    from huggingface_hub import snapshot_download
    print("Descargando el modelo de transcripción, cerca de 1.6 GB. Si se corta, repite: sigue donde iba.", flush=True)
    try:
        snapshot_download(WHISPER_ORIGEN, local_dir=WHISPER, allow_patterns=[*WHISPER_ARCHIVOS, "vocabulary.*"])
    except Exception as e:  # red, disco o servidor: el tipo depende de la biblioteca
        fallo(f"no pude descargar el modelo de transcripción: {type(e).__name__}: {str(e)[:300]}")
    if not whisper_listo():
        fallo("la descarga del modelo de transcripción quedó incompleta; repite el comando")


def bajar_auto_editor():
    huella = AUTO_HUELLAS.get(sys.platform) or fallo(f"auto-editor: no hay una versión comprobada para {sys.platform}")
    print("Descargando auto-editor...", flush=True)
    with tempfile.TemporaryDirectory() as d:
        pide = Path(d) / "pide.txt"
        pide.write_text(f"auto-editor=={AUTO} --hash=sha256:{huella}\n", encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--disable-pip-version-check", "--no-deps", "--only-binary=:all:", "--require-hashes", "-r", pide, "-d", d],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        rueda = next(Path(d).glob("*.whl"), None)
        if r.returncode or not rueda:
            fallo(f"no pude descargar auto-editor: {(r.stderr or r.stdout)[-400:]}")
        import zipfile
        with zipfile.ZipFile(rueda) as z:
            datos = z.read(next(n for n in z.namelist() if n.endswith(f"/scripts/{AUTO_EDITOR.name}")))
    AUTO_EDITOR.parent.mkdir(exist_ok=True)
    parcial = AUTO_EDITOR.with_suffix(".parcial")
    parcial.write_bytes(datos)
    parcial.chmod(0o755)
    os.replace(parcial, AUTO_EDITOR)


def completar():
    """Lo pequeño primero: si algo falla, lo demás queda hecho y se dice al final."""
    mal = []
    for falta, bajar in ((not AUTO_EDITOR.is_file(), bajar_auto_editor), (not all((ojos.CARPETA / f).is_file() for f in ojos.ARCHIVOS), ojos.preparar), (not whisper_listo(), bajar_whisper)):
        if falta:
            try:
                bajar()
            except SystemExit as e:
                mal.append(str(e))
    print("\n".join(mal) or "Todo descargado", flush=True)


def diagnostico(a):
    if a.completar:
        completar()
    graves = 0
    for nombre, revisar in REVISIONES:
        try:
            estado, detalle, arreglo = revisar()
        except (Exception, SystemExit) as e:  # una revisión que falla no debe esconder las demás
            estado, detalle, arreglo = "FALTA", f"no se pudo revisar: {type(e).__name__}: {str(e)[:300]}", INSTALAR
        graves += estado == "FALTA"
        print(f"{estado:<9} {nombre}: {detalle}" + (f"\n          -> {arreglo}" if arreglo and estado != "OK" else ""), flush=True)
    print(f"\nFalta arreglar {graves} cosa(s) para poder trabajar" if graves else "\nListo para trabajar")
    if graves:
        sys.exit(1)


def registrar(s):
    x = s.add_parser("diagnostico", help="revisar que todo esté instalado y decir cómo arreglar lo que falte")
    x.add_argument("--completar", action="store_true", help="antes, descargar los modelos y programas que falten (cerca de 2 GB)")
    x.set_defaults(f=diagnostico)
