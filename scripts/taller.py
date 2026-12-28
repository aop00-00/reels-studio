"""Archivos ligeros para el editor: copias de video, audio, ondas y miniaturas. Todo en trabajo/editor/, se puede borrar.

Un solo trabajo pesado a la vez: la PC del usuario tiene 8 GB de RAM."""
import hashlib, json, os, shutil, subprocess, threading, wave
from collections import OrderedDict

import montaje
from comun import FPS, IMAGEN, RAIZ, fallo, ff

LADO, FRECUENCIA, PASO = 960, 24000, 50  # lado mayor de la copia; audio de la vista previa; picos de onda por segundo
MARGEN = 2 * 1024**3  # espacio libre que no se toca


def firma(f):
    st = f.stat()
    return hashlib.sha1(f"{f.name}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:16]


def directo(f):
    """¿El navegador puede con el archivo tal cual? H.264 de 8 bits y hasta 1080p."""
    v = montaje.info(f)["video"]
    return (f.suffix.lower() in (".mp4", ".m4v", ".mov") and v["codec_name"] == "h264" and v.get("pix_fmt") in ("yuv420p", "yuvj420p")
            and v["width"] * v["height"] <= 1920 * 1088 and v.get("color_transfer") not in montaje.HDR)


class Taller:
    def __init__(self, carpeta):
        self.carpeta = carpeta
        for d in ("video", "audio", "cuadros"):
            (carpeta / d).mkdir(parents=True, exist_ok=True)
        self.pesado = threading.Lock()  # lo comparten las copias y el borrador
        self.cola, self.avance, self.errores = OrderedDict(), {}, {}
        self.aviso, self.cerrar = threading.Condition(), False
        self.por_archivo, self.pocos = {}, threading.Semaphore(2)
        for sobra in carpeta.rglob("*.parcial*"):
            sobra.unlink(missing_ok=True)
        threading.Thread(target=self._trabajar, daemon=True).start()

    def _candado(self, clave):
        with self.aviso:
            return self.por_archivo.setdefault(clave, threading.Lock())

    # ---------- copias de video ----------

    def video(self, f):
        """La ruta que debe reproducir el navegador, o None si la copia se está preparando."""
        if directo(f):
            return f
        destino = self.carpeta / "video" / f"{firma(f)}.mp4"
        if destino.is_file():
            return destino
        with self.aviso:
            if f not in self.cola and f.name not in self.avance and f.name not in self.errores:
                self.cola[f] = destino
                self.aviso.notify()
        return None

    def _trabajar(self):
        while True:
            with self.aviso:
                while not self.cola and not self.cerrar:
                    self.aviso.wait()
                if self.cerrar:
                    return
                f, destino = self.cola.popitem(last=False)
                self.avance[f.name] = 0
            try:
                with self.pesado:
                    self._copiar(f, destino)
            except (SystemExit, OSError) as e:
                self.errores[f.name] = str(e).removeprefix("ERROR: ")
            finally:
                self.avance.pop(f.name, None)

    def _copiar(self, f, destino):
        dur, parcial = montaje.dur_video(f), destino.with_suffix(".parcial.mp4")
        if shutil.disk_usage(self.carpeta).free < MARGEN + dur * 300_000:
            fallo("no hay espacio en el disco para la vista previa; borra algo y vuelve a abrir el editor")
        vf = [f"fps={FPS}:start_time=0", f"scale={LADO}:{LADO}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=bilinear", *montaje.a_sdr(f)]
        cmd = ["ffmpeg", "-v", "error", "-y", "-threads", "4", "-i", str(f), "-map", "0:v:0", "-an", "-vf", ",".join(vf), "-c:v", "libx264", "-preset",
               "veryfast", "-crf", "28", "-g", "15", "-threads", "4", "-pix_fmt", "yuv420p", *montaje.BT709, "-movflags", "+faststart",
               "-progress", "pipe:1", "-nostats", str(parcial)]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace") as r:
            self.proceso = r
            for linea in r.stdout:
                if linea.startswith("out_time_us=") and linea[12:].strip().isdigit():
                    self.avance[f.name] = min(0.99, int(linea[12:]) / 1e6 / max(dur, 0.1))
            error = r.stderr.read()
        self.proceso = None
        if r.returncode:
            parcial.unlink(missing_ok=True)
            fallo(f"no pude preparar la vista previa de {f.name}: {error[-300:]}")
        os.replace(parcial, destino)

    def terminar(self):
        with self.aviso:
            self.cerrar = True
            self.aviso.notify_all()
        if r := getattr(self, "proceso", None):
            r.terminate()

    # ---------- audio y ondas ----------

    def audio(self, f):
        """FLAC mono para reproducir y su onda. Devuelve (ruta, ruta de la onda), o (None, None) si no tiene audio."""
        import numpy as np
        if not montaje.info(f)["audio"]:
            return None, None
        flac = self.carpeta / "audio" / f"{firma(f)}.flac"
        onda = flac.with_suffix(".json")
        with self._candado(flac.name):
            if not onda.is_file():
                parcial, wav = flac.with_suffix(".parcial.flac"), flac.with_suffix(".parcial.wav")
                ff("-i", f, "-map", "0:a:0", "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", FRECUENCIA, "-c:a", "pcm_s16le", wav)
                with wave.open(str(wav)) as w:
                    x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
                n = FRECUENCIA // PASO
                x = np.pad(x, (0, -len(x) % n)).reshape(-1, n)
                picos, tope = np.abs(x).max(1), 0.01
                if len(picos):
                    tope = max(tope, float(np.percentile(picos, 99.5)))
                nivel = montaje.rms_activo(x.reshape(-1))
                ff("-i", wav, "-c:a", "flac", parcial)
                wav.unlink()
                os.replace(parcial, flac)
                onda.write_text(json.dumps({"paso": 1 / PASO, "ganancia": round(min(0.1 / nivel, 16), 3) if nivel else 1,
                                            "picos": np.minimum(99, picos / tope * 99).astype(int).tolist()}), encoding="utf-8")
        return flac, onda

    def efecto(self, tipo):
        """WAV del efecto sintetizado y cuánto antes del momento empieza."""
        f = self.carpeta / "audio" / f"efecto_{tipo}.wav"
        x, pico = montaje.efecto(tipo)
        if not f.is_file():
            with wave.open(str(f), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(montaje.SR)
                w.writeframes((x * 0.5 * 32767).astype("<i2").tobytes())
        return f, pico / montaje.SR

    # ---------- miniaturas ----------

    def cuadro(self, f, t, alto):
        """JPG de un instante. Los tiempos se redondean para reusar los que ya existen."""
        foto = f.suffix.lower() in IMAGEN
        t = 0 if foto else max(0, min(round(t * 2) / 2, montaje.dur_video(f) - 0.1))
        destino = self.carpeta / "cuadros" / f"{firma(f)}_{t:.1f}_{alto}.jpg"
        with self._candado(destino.name), self.pocos:
            if destino.is_file():
                return destino
            parcial = destino.with_suffix(".parcial.jpg")
            if foto:
                from PIL import Image, ImageOps
                with Image.open(f) as im:
                    im.draft("RGB", (alto * 3, alto * 3))
                    im = ImageOps.exif_transpose(im)
                    im.thumbnail((alto * 4, alto))
                    (Image.alpha_composite(Image.new("RGBA", im.size, f"#{montaje.FUNDO}"), im.convert("RGBA"))).convert("RGB").save(parcial, quality=82)
            else:
                copia = self.carpeta / "video" / f"{firma(f)}.mp4"
                de = copia if copia.is_file() else f
                ff("-ss", f"{t:.3f}", "-i", de, "-frames:v", "1", "-vf", ",".join([f"scale=-2:{alto}", *montaje.a_sdr(de)]), "-q:v", "5", parcial)
                if not parcial.is_file():
                    fallo(f"no pude leer un cuadro de {f.name} en {t:.1f} s")
            os.replace(parcial, destino)
        return destino


def fuentes():
    """{nombre como en marca.json: archivo} de marca/fuentes, para cargarlas en el navegador."""
    from PIL import ImageFont
    return {" ".join(ImageFont.truetype(f).getname()).removesuffix(" Regular"): f.name for f in sorted((RAIZ / "marca/fuentes").glob("*.[ot]tf"))}
