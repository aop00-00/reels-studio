"""Rutas y utilidades compartidas por todos los módulos de Reels Studio."""
import json, os, re, subprocess, sys, time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FFS = RAIZ / ".claude/skills/ffmpeg-skill/scripts"
AUTO_EDITOR = RAIZ / "bin" / ("auto-editor.exe" if os.name == "nt" else "auto-editor")
FPS, W, H, SR = 30, 1080, 1920, 48000
VIDEO = {".mp4", ".mov", ".mkv", ".m4v", ".webm", ".avi"}
IMAGEN = {".png", ".jpg", ".jpeg", ".webp"}


def fallo(msg):
    sys.exit(f"ERROR: {msg}")


def correr(cmd, cwd=None):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        fallo(f"{Path(str(cmd[0])).name} terminó con código {r.returncode}\n{(r.stderr or r.stdout)[-2500:]}")
    return r.stdout


def ff(*args, cwd=None):
    correr(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], cwd)


def sondear(f):
    d = json.loads(correr(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", f]))
    v = next((s for s in d["streams"] if s["codec_type"] == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    return {"video": v, "audio": any(s["codec_type"] == "audio" for s in d["streams"]),
            "dur": float(d["format"].get("duration", 0))}


def proyecto(nombre):
    if not re.fullmatch(r"[\w-]+", nombre):
        fallo("el nombre solo puede llevar letras, números, - y _")
    return RAIZ / "proyectos" / nombre


def existente(nombre):
    p = proyecto(nombre)
    if not p.is_dir():
        fallo(f"no existe el proyecto {nombre}")
    return p


def leer(f):
    f = Path(f)
    try:
        return json.loads(f.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        fallo(f"{f.name} no es JSON válido: línea {e.lineno}, columna {e.colno} ({e.msg}). Revisa comas y comillas")
    except UnicodeDecodeError:
        fallo(f"{f.name} no está en UTF-8: guárdalo con esa codificación")


def dentro(base, nombre, donde):
    """Un nombre escrito a mano no puede salir de su carpeta: ni rutas absolutas ni '..'."""
    f = Path(os.path.abspath(base / str(nombre)))
    if not f.is_relative_to(os.path.abspath(base)):
        fallo(f"{donde}: '{nombre}' está fuera de {base.name}/. Trae el archivo al proyecto y usa solo su nombre")
    return f


def en_json(datos):
    return json.dumps(datos, ensure_ascii=False, indent=1).encode()


def escribir(f, datos):
    """Guarda completo o no guarda: el editor y Claude pueden estar leyendo el mismo archivo."""
    f = Path(f)
    parcial = f.with_name(f".{f.name}.{os.getpid()}.parcial")
    parcial.write_bytes(en_json(datos))
    for intento in range(10):
        try:
            return os.replace(parcial, f)
        except PermissionError:  # Windows no deja reemplazar un archivo que otro programa está leyendo
            time.sleep(0.05 * (intento + 1))
    parcial.unlink(missing_ok=True)
    fallo(f"no pude guardar {f.name}: ciérralo en el otro programa")


def clips(p):
    return sorted(f for f in (p / "original").iterdir() if f.suffix.lower() in VIDEO)
