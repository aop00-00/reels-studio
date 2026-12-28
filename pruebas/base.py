"""Proyectos sintéticos para las pruebas: tomas con una voz de tono puro y su transcripción exacta. No tocan nada del usuario."""
import json, os, shutil, subprocess, sys, unittest, wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from comun import RAIZ, escribir, ff  # noqa: E402

FRASES = "Nadie lo veía entrenar solo. Llegaba antes que todos al gimnasio. Y un día todo cambió. Eso fue lo que aprendí."


def palabras(texto=FRASES, inicio=0.3, dur=0.3, paso=0.36, pausa=1.1):
    """Palabras con tiempos regulares y una pausa larga después de cada punto."""
    out, t = [], inicio
    for w in texto.split():
        out.append({"t": w, "i": round(t, 3), "f": round(t + dur, 3)})
        t += paso + (pausa if w[-1] in ".?!" else 0)
    return out


def toma(destino, pals, ancho=1080, alto=1920, voz=True):
    import numpy as np
    dur = round(pals[-1]["f"] + 0.8, 2)
    t = np.arange(int(dur * 48000)) / 48000
    suena = np.zeros_like(t)
    for w in pals:
        suena[(t >= w["i"]) & (t < w["f"] + 0.03)] = 1
    x = np.stack([np.sin(2 * np.pi * 210 * t) * suena * 0.3 * voz] * 2, 1)
    wav = destino.with_suffix(".wav")
    with wave.open(str(wav), "wb") as f:
        f.setnchannels(2), f.setsampwidth(2), f.setframerate(48000)
        f.writeframes((x * 32767).astype("<i2").tobytes())
    ff("-f", "lavfi", "-i", f"testsrc2=s={ancho}x{alto}:r=30:d={dur}", "-i", wav, "-c:v", "libx264", "-preset", "ultrafast",
       "-crf", "35", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", destino)
    wav.unlink()


class Caso(unittest.TestCase):
    """Cada clase usa un proyecto propio, que se crea al empezar y se borra al terminar."""
    ANCHO, ALTO = 1080, 1920
    TOMAS = {"toma": FRASES}

    @classmethod
    def setUpClass(cls):
        cls.nombre = f"_prueba_{os.getpid()}_{cls.__name__}"
        cls.p = RAIZ / "proyectos" / cls.nombre
        cls.addClassCleanup(shutil.rmtree, cls.p, ignore_errors=True)
        for d in ("original", "trabajo", "salida", "recursos"):
            (cls.p / d).mkdir(parents=True)
        for n, texto in cls.TOMAS.items():
            pals = palabras(texto)
            toma(cls.p / "original" / f"{n}.mp4", pals, cls.ANCHO, cls.ALTO)
            escribir(cls.p / "trabajo" / f"{n}.palabras.json", pals)

    @classmethod
    def clip(cls, nombre="broll.mp4", dur=6, ancho=1080, alto=1920):
        """Un B-roll con sonido de ambiente."""
        ff("-f", "lavfi", "-i", f"smptebars=s={ancho}x{alto}:r=30:d={dur}", "-f", "lavfi", "-i", f"anoisesrc=d={dur}:a=0.05", "-c:v", "libx264",
           "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", cls.p / "recursos" / nombre)

    @classmethod
    def foto(cls, nombre="foto.jpg", ancho=1600, alto=1067):
        from PIL import Image
        Image.radial_gradient("L").resize((ancho, alto)).convert("RGB").save(cls.p / "recursos" / nombre)

    def fin(self, n="toma"):
        return json.loads((self.p / "trabajo" / f"{n}.palabras.json").read_text(encoding="utf-8"))[-1]["f"] + 0.1

    def plan(self, **extra):
        d = {"cortes": [{"clip": "toma.mp4", "inicio": 0.2, "fin": self.fin()}], **extra}
        escribir(self.p / "plan.json", d)
        return d

    def reel(self, *args):
        """Ejecuta un comando como lo haría el usuario. Devuelve (código, salida)."""
        r = subprocess.run([sys.executable, str(RAIZ / "scripts/reel.py"), *map(str, args)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return r.returncode, r.stdout + r.stderr
