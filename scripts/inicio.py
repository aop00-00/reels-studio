"""Pantalla de inicio: la que abre el icono del escritorio. Muestra los proyectos, crea uno nuevo, lo transcribe y abre su editor.

Es otro servidor en 127.0.0.1, con las mismas reglas que el editor. Cada editor y el taller AOP siguen siendo programas aparte."""
import base64, collections, json, os, re, secrets, shutil, subprocess, sys, threading, time, unicodedata, urllib.request, webbrowser
from pathlib import Path

import aprobados, diagnostico, editor
from comun import RAIZ, VIDEO, clips, escribir, existente, fallo, ff, proyecto

CARPETA = RAIZ / ".inicio"  # dirección abierta y registros; se puede borrar
AOP = RAIZ / "creativo/aop/estudio.py"
OCIO = 30 * 60
# Se ejecuta aparte: tkinter exige su propio hilo principal y así un fallo suyo no toca la pantalla de inicio.
VENTANA = """
import json, sys, tkinter
from tkinter import filedialog
try:
    import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass
raiz = tkinter.Tk(); raiz.withdraw(); raiz.attributes("-topmost", True); raiz.update()
print(json.dumps(filedialog.askopenfilenames(parent=raiz, title="Elige los videos de tu Reel", filetypes=[("Videos", sys.argv[1]), ("Todos", "*")])))
"""
# Las rutas van en variables: un apóstrofo o un acento en la carpeta no rompe la orden.
ATAJO = """$ErrorActionPreference = 'Stop'
$f = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Reels Studio.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($f)
$s.TargetPath = $env:REELS_PROGRAMA; $s.Arguments = '"' + $env:REELS_ABRIR + '"'; $s.WorkingDirectory = $env:REELS_RAIZ
$s.IconLocation = $env:REELS_ICONO; $s.Description = 'Reels Studio: tus proyectos y el editor'; $s.Save()
if (-not (Test-Path -LiteralPath $f)) { throw 'no se guardó' }"""


def nombre_de(texto):
    """«Mi primer Reel» -> mi-primer-reel."""
    s = unicodedata.normalize("NFC", str(texto)).strip().lower()
    return re.sub(r"[^\w-]+", "-", s).strip("-_")[:60]


class Inicio:
    def __init__(self):
        self.visto, self.candado, self.ventana, self.apertura = time.monotonic(), threading.Lock(), threading.Lock(), threading.Lock()
        self.tarea, self.proceso = {"estado": "nada"}, None

    # ---------- lo que se ve ----------

    def uno(self, p):
        fs = {"transcrito": p / "transcripcion.md", "plan": p / "plan.json", "final": p / "salida" / f"{p.name}.mp4"}
        hecho = {k: f.is_file() for k, f in fs.items()}
        fichas, _ = ([], None) if hecho["plan"] else aprobados.leer_fichas(p)
        return {"nombre": p.name, "clips": [f.name for f in clips(p)], **hecho, "aprobado": any(not x["late"] for x in fichas),
                "cambio": max([p.stat().st_mtime, *(f.stat().st_mtime for k, f in fs.items() if hecho[k])])}

    def estado(self):
        self.visto = time.monotonic()
        raiz = RAIZ / "proyectos"
        ps = [self.uno(p) for p in (raiz.iterdir() if raiz.is_dir() else ()) if re.fullmatch(r"[\w-]+", p.name) and (p / "original").is_dir()]
        falta = [n for n in ("ffmpeg", "ffprobe") if not shutil.which(n)]
        return {"proyectos": sorted(ps, key=lambda x: -x["cambio"]), "tarea": self.tarea, "ahora": time.time(), "taller": AOP.is_file(), "carpeta": str(raiz),
                "aviso": "No encuentro FFmpeg. Reinicia la computadora y abre otra vez el icono; si sigue igual, haz doble clic en instalar.cmd" if falta else ""}

    def miniatura(self, nombre):
        p = existente(nombre)
        portada = p / "salida" / f"{nombre}_portada.jpg"
        if portada.is_file():
            return portada
        f = next(iter(clips(p)), None) or fallo("no hay videos")
        d = p / "trabajo/editor/inicio.jpg"
        if not d.is_file():
            d.parent.mkdir(parents=True, exist_ok=True)
            parcial = d.with_name(f"inicio.{secrets.token_hex(4)}.jpg")
            for t in ("1", "0"):  # una toma de menos de un segundo no tiene cuadro en el 1
                ff("-ss", t, "-i", f, "-frames:v", "1", "-vf", "scale=-2:360", "-q:v", "5", parcial)
                if parcial.is_file():
                    break
            else:
                fallo(f"no pude leer {f.name}")
            os.replace(parcial, d)
        return d

    # ---------- elegir los videos ----------

    def elegir(self, _=None):
        """La página no puede saber la ruta de un archivo: la pide este programa, con la ventana de Windows."""
        if not self.ventana.acquire(blocking=False):
            fallo("la ventana para elegir videos ya está abierta; quizá quedó detrás del navegador")
        try:
            r = subprocess.run([sys.executable, "-c", VENTANA, " ".join(f"*{x}" for x in sorted(VIDEO))], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"})
        finally:
            self.ventana.release()
        if r.returncode:
            fallo("no pude abrir la ventana para elegir videos. Pega la ruta abajo")
        return self.revisar({"rutas": json.loads(r.stdout.strip().splitlines()[-1])})

    def revisar(self, d):
        """Convierte lo elegido o pegado en una lista de videos. Una carpeta vale por los videos que contiene."""
        out = []
        for r in d["rutas"]:
            f = Path(str(r).strip().strip('"').strip())
            if not str(r).strip() or not f.is_absolute() or not f.exists():
                fallo(f"no encuentro {r}. Copia la ruta completa, como C:\\Users\\TuNombre\\Videos\\toma.mp4")
            fs = sorted(x for x in f.iterdir() if x.suffix.lower() in VIDEO and not x.name.startswith(".")) if f.is_dir() else [f]
            if not fs:
                fallo(f"no hay videos en {f}")
            if fs[0].suffix.lower() not in VIDEO:
                fallo(f"{f.name} no es un video")
            out += [{"ruta": str(x), "nombre": x.name, "peso": x.stat().st_size} for x in fs]
        return {"videos": out}

    # ---------- trabajos: uno a la vez, por la memoria ----------

    def nuevo(self, d):
        nombre = nombre_de(d["nombre"]) or fallo("ponle un nombre al Reel")
        if proyecto(nombre).exists():
            fallo(f"ya tienes un proyecto llamado {nombre}. Usa otro nombre")
        videos = [v["ruta"] for v in self.revisar(d)["videos"]] or fallo("elige al menos un video")
        crear = ["nuevo", nombre, *videos, *(["--descargar"] if d.get("descargar") else [])]
        return self.lanzar(nombre, [("Preparando los videos", crear), *self.pasos_voz(nombre)])

    def transcribir(self, d):
        existente(d["nombre"])
        return self.lanzar(d["nombre"], self.pasos_voz(d["nombre"]))

    def pasos_voz(self, nombre):
        if not diagnostico.whisper_listo():
            fallo("falta el modelo que transcribe tu voz. Haz doble clic en instalar.cmd para descargarlo")
        return [("Transcribiendo tu voz", ["transcribir", nombre, "--avance"])]

    def lanzar(self, nombre, pasos):
        with self.candado:
            if self.tarea["estado"] == "corriendo":
                fallo(f"espera a que termine {self.tarea['proyecto']}: los trabajos van de uno en uno para no llenar la memoria")
            self.tarea = {"estado": "corriendo", "proyecto": nombre, "paso": pasos[0][0], "avance": None, "id": secrets.token_hex(4), "desde": time.time()}
        threading.Thread(target=self.trabajar, args=(self.tarea, pasos), daemon=True).start()
        return self.tarea

    def trabajar(self, tarea, pasos):
        try:
            for paso, args in pasos:
                tarea |= {"paso": paso, "avance": None}
                cola = collections.deque(maxlen=30)
                self.proceso = subprocess.Popen([sys.executable, str(RAIZ / "scripts/reel.py"), *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                                text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"})
                for r in self.proceso.stdout:
                    if m := re.fullmatch(r"AVANCE ([\d.]+)\s*", r):
                        tarea["avance"] = float(m[1])
                    elif r.strip():
                        cola.append(r.rstrip())
                if self.proceso.wait() and not tarea.get("detenida"):
                    texto = "\n".join(cola)
                    tarea |= {"estado": "fallo", "texto": texto.rpartition("ERROR: ")[2][-1500:] or "el programa se cerró sin decir por qué",
                              "drive": "--descargar" in texto and args[0] == "nuevo"}
                    return
                if tarea.get("detenida"):
                    tarea["estado"] = "detenida"
                    return
            tarea["estado"] = "lista"
        except OSError as e:
            tarea |= {"estado": "fallo", "texto": str(e)}

    def detener(self, _=None):
        if self.tarea["estado"] == "corriendo" and self.proceso and self.tarea["paso"].startswith("Transcribiendo"):
            self.tarea["detenida"] = True  # la transcripción se puede repetir; una copia a medias no
            self.proceso.terminate()
        return self.tarea

    # ---------- abrir ----------

    def arrancar(self, orden, registro, listo):
        """Abre otro programa en segundo plano y espera a que diga su dirección. Dos clics seguidos no abren dos."""
        with self.apertura:
            return listo() or self._arrancar(orden, registro, listo)

    def _arrancar(self, orden, registro, listo):
        CARPETA.mkdir(exist_ok=True)
        with open(CARPETA / registro, "wb") as f:
            x = subprocess.Popen([sys.executable, *map(str, orden)], cwd=RAIZ, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                                 env={**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"})
        fin = time.monotonic() + 40
        while time.monotonic() < fin:
            if url := listo():
                return url
            if x.poll() is not None:
                break
            time.sleep(0.15)
        texto = (CARPETA / registro).read_text(encoding="utf-8", errors="replace").strip()
        fallo("no se pudo abrir: " + (texto.rpartition("ERROR: ")[2][-600:] or "el programa no respondió"))

    def editar(self, nombre):
        f = existente(nombre) / "trabajo/editor/abierto.json"
        return self.arrancar(["scripts/reel.py", "editor", nombre, "--sin-abrir"], "editor.txt", lambda: editor.abierto(f))

    def taller(self):
        def listo():
            """El taller solo dice su dirección al arrancar: queda en su registro."""
            try:
                url = re.search(r"http://127\.0\.0\.1:\d+/[\w-]+/", (CARPETA / "taller.txt").read_text(encoding="utf-8", errors="replace"))[0]
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=2):
                    return url
            except (OSError, TypeError):
                return None
        if not AOP.is_file():
            fallo("esta copia del programa no trae el taller")
        return self.arrancar([AOP, "--sin-abrir"], "taller.txt", listo)

    def carpeta(self, d):
        p = existente(d["nombre"]) / "salida"
        p.mkdir(exist_ok=True)
        if os.name == "nt":
            os.startfile(p)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(p)])
        return {}


def hacer_peticion(ini, llave):
    class Peticion(editor.hacer_peticion(None, llave)):
        CERRADO = "Abre Reels Studio con el icono del escritorio"

        def obtener(self, partes, q):
            que = partes[0]
            if que == "":
                return self.archivo(editor.WEB / "inicio.html")
            if que == "web":
                return super().obtener(partes, q)
            if que == "api" and partes[1] == "estado":
                return self.json(ini.estado())
            if que == "mini":
                return self.archivo(ini.miniatura(partes[1]))
            if que == "final" and (f := existente(partes[1]) / "salida" / f"{partes[1]}.mp4").is_file():
                return self.archivo(f)
            if que in ("editor", "taller"):  # la pestaña espera aquí hasta que el programa responde
                try:
                    return self.responder(302, Location=ini.editar(partes[1]) if que == "editor" else ini.taller())
                except SystemExit as e:
                    return self.responder(500, f"{e}\n\nVuelve a la pantalla de inicio e inténtalo otra vez.".encode(), "text/plain; charset=utf-8")
            self.responder(404)

        def acciones(self):
            return {"/api/elegir": ini.elegir, "/api/revisar": ini.revisar, "/api/nuevo": ini.nuevo, "/api/transcribir": ini.transcribir,
                    "/api/detener": ini.detener, "/api/carpeta": ini.carpeta}
    return Peticion


def inicio(a):
    CARPETA.mkdir(exist_ok=True)
    registro = CARPETA / "abierto.json"
    ini, llave, servidor = Inicio(), secrets.token_urlsafe(24), None
    for _ in range(12):  # con dos doble clics seguidos, el segundo espera a que el primero termine de abrir
        if url := editor.abierto(registro, "estado"):
            print(f"Reels Studio ya estaba abierto: {url}", flush=True)
            if not a.sin_abrir:
                webbrowser.open(url)
            return
        try:
            servidor = editor.Servidor(("127.0.0.1", a.puerto), hacer_peticion(ini, llave))
            break
        except OSError:
            time.sleep(0.25)
    servidor = servidor or editor.servir(hacer_peticion(ini, llave), a.puerto + 1)
    escribir(registro, {"puerto": servidor.server_port, "llave": llave, "pid": os.getpid()})
    url = f"http://127.0.0.1:{servidor.server_port}/entrar?k={llave}"
    print(f"Reels Studio: {url}\nSe cierra solo tras {OCIO // 60} minutos sin la página abierta.", flush=True)
    if not a.sin_abrir:
        webbrowser.open(url)
    editor.cerrar_solo(servidor, lambda: time.monotonic() - ini.visto < OCIO or ini.tarea["estado"] == "corriendo")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        registro.unlink(missing_ok=True)


def icono(_):
    """Crea el acceso directo en el escritorio. Repetirlo lo reemplaza."""
    if os.name != "nt":
        fallo("el icono del escritorio es para Windows; aquí usa ./reel inicio")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-OutputFormat", "Text",
                        "-EncodedCommand", base64.b64encode(ATAJO.encode("utf-16-le")).decode()], capture_output=True, text=True, errors="replace",
                       env={**os.environ, "REELS_PROGRAMA": str(RAIZ / ".venv/Scripts/pythonw.exe"), "REELS_ABRIR": str(RAIZ / "scripts/abrir.pyw"),
                            "REELS_RAIZ": str(RAIZ), "REELS_ICONO": str(RAIZ / "scripts/web/icono.ico")})
    if r.returncode:
        fallo(f"no pude crear el icono: {r.stderr.strip()[-400:]}")
    print("Listo: el icono «Reels Studio» está en tu escritorio. Ábrelo con doble clic.")


def registrar(s):
    x = s.add_parser("inicio", help="pantalla de inicio en el navegador: tus proyectos, uno nuevo y el editor")
    x.add_argument("--sin-abrir", action="store_true", help="solo imprime la dirección")
    x.add_argument("--puerto", type=int, default=8750)
    x.set_defaults(f=inicio)
    x = s.add_parser("icono", help="poner el icono de Reels Studio en el escritorio de Windows")
    x.set_defaults(f=icono)
