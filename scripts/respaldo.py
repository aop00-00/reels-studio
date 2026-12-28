"""Respaldo de lo que no se puede volver a generar: planes, transcripciones, créditos y marca. Sin videos ni fotos."""
import os, time, zipfile
from pathlib import Path

from comun import RAIZ, fallo

DE_PROYECTO = ("plan.json", "transcripcion.md", "datos.json", "notas.json", "recursos/creditos.json", "trabajo/*.palabras.json",
               "trabajo/versiones/*.json")
GENERALES = ("marca/marca.json", "marca/*.md", "marca/musica/creditos.json", "biblioteca/fuentes.json")


def archivos():
    out = [f for patron in GENERALES for f in sorted(RAIZ.glob(patron))]
    for p in sorted((RAIZ / "proyectos").iterdir()):
        if (p / "original").is_dir():
            out += [f for patron in DE_PROYECTO for f in sorted(p.glob(patron))]
    return [f for f in out if f.is_file()]


def respaldar(a):
    carpeta = Path(os.path.abspath(a.carpeta))
    if not carpeta.is_dir():
        fallo(f"no existe la carpeta {carpeta}")
    fs = archivos()
    proyectos = {f.relative_to(RAIZ).parts[1] for f in fs if f.is_relative_to(RAIZ / "proyectos")}
    destino = carpeta / f"reels-studio_{time.strftime('%Y-%m-%d_%H%M%S')}.zip"
    parcial = destino.with_suffix(".parcial")
    if destino.exists():
        fallo(f"ya existe {destino}; repite en un segundo")
    try:
        # las rutas de adentro son las del repositorio: para restaurar basta extraerlo en su raíz
        with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED) as z:
            for f in fs:
                z.write(f, f.relative_to(RAIZ).as_posix())
        with zipfile.ZipFile(parcial) as z:
            if z.testzip() or len(z.namelist()) != len(fs):
                fallo("el respaldo salió dañado; no se guardó")
        os.replace(parcial, destino)
    except OSError as e:
        fallo(f"no pude escribir el respaldo: {e}")
    finally:
        parcial.unlink(missing_ok=True)
    print(f"{destino}  ({destino.stat().st_size / 1024:.0f} KB)")
    print(f"{len(proyectos)} proyecto(s) y {len(fs)} archivos: planes, transcripciones, notas, créditos y marca. "
          "Los videos y las fotos no van: guárdalos aparte.")
    print("Para restaurar, extráelo en la carpeta de reels-studio.")


def registrar(s):
    x = s.add_parser("respaldar", help="guardar planes, transcripciones y créditos en un zip nuevo (sin videos)")
    x.add_argument("carpeta", help="dónde dejarlo; siempre crea un archivo nuevo y no toca lo que haya")
    x.set_defaults(f=respaldar)
