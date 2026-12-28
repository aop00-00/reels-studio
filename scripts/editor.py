"""Editor en el navegador: ve el Reel, la línea del tiempo y el guion, y deja notas para Claude.

Un servidor en 127.0.0.1, sin internet ni librerías: solo responde al navegador que abrió este programa. Trabaja sobre el
mismo plan.json que Claude, y cada tiempo sale de montaje.resolver, así que lo que se ve es lo que se va a renderizar."""
import hashlib, json, os, re, secrets, subprocess, sys, threading, time, traceback, urllib.parse, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import control, montaje, notas
from comun import IMAGEN, RAIZ, VIDEO, clips, dentro, escribir, existente, fallo, leer
from taller import Taller, fuentes

WEB = RAIZ / "scripts/web"
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json",
         ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".webm": "video/webm", ".flac": "audio/flac", ".wav": "audio/wav",
         ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".ttf": "font/ttf", ".otf": "font/otf"}
MUSICA = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"}
OCIO = 30 * 60  # segundos sin una página abierta para cerrarse solo


class Conflicto(Exception):
    """plan.json cambió fuera del editor."""


def huella(f):
    return hashlib.sha1(f.read_bytes()).hexdigest()[:16] if f.is_file() else ""


class Editor:
    def __init__(self, nombre):
        self.nombre, self.p = nombre, existente(nombre)
        self.plan_f = self.p / "plan.json"
        self.taller = Taller(self.p / "trabajo/editor")
        self.candado = threading.RLock()  # montaje guarda el formato en variables del módulo: un cálculo a la vez
        self.archivos, self.render, self.visto = None, {"estado": "nada"}, time.monotonic()

    # ---------- lectura ----------

    def refrescar(self):
        """Si cambió algún archivo del proyecto, olvida lo que montaje recordaba de él."""
        fs = [f for d in ("original", "recursos", "trabajo") for f in (self.p / d).iterdir() if f.is_file()]
        fs += [f for f in (RAIZ / "marca").rglob("*") if f.is_file()]
        ahora = {str(f): (st.st_size, st.st_mtime_ns) for f in fs if not f.name.startswith(".") and (st := f.stat())}
        if ahora != self.archivos:
            for x in (montaje.info, montaje.dur_video, montaje.medidas_foto, montaje.cola_real, montaje.fuente_pil):
                x.cache_clear()
            self.archivos = ahora

    def vista(self, plan):
        """La línea de tiempo del montaje más lo que el navegador necesita para imitarlo."""
        marca = montaje.usar_formato(plan)
        r = montaje.resolver(self.p, plan, marca)
        d = montaje.linea(r, self.nombre, True, "")
        for b, x in zip(r["broll"], d["broll"]):
            ancho, z = montaje.geometria(b)
            w, h = montaje.medidas(b)
            cx, cy = montaje.centro(b)
            x |= {"x": cx, "y": cy, "lienzo": ancho / montaje.W, "z": z, "w": w, "h": h, "total": None if b["foto"] else round(montaje.dur_video(b["ruta"]), 3)}
            del x["ruta"]
        d["cortes"] = [{"x": c.get("x", 0.5), "y": c.get("y", 0.5), "zoom": c.get("zoom", 1), "color": montaje.color_de(c, "corte"), "clip": c["clip"]}
                       for c in plan["cortes"]]
        e = marca["subtitulos"]
        d |= {"dibujo": montaje.dibujo(r, marca), "tipografia": marca["tipografia"],
              "letra": {"color": e["color"], "borde": e["borde"], "grosor": e["grosor_borde"], "sombra": e.get("sombra", 0.6)}}
        return d

    def tomas(self):
        out = []
        for f in clips(self.p):
            w, h = montaje.medidas({"foto": False, "ruta": f})
            pj = self.p / "trabajo" / f"{f.stem}.palabras.json"
            out.append({"archivo": f.name, "dur": round(montaje.dur_video(f), 3), "w": w, "h": h, "audio": montaje.info(f)["audio"],
                        "palabras": [[w["t"], w["i"], w["f"]] for w in leer(pj)] if pj.is_file() else None})
        return out

    def medios(self):
        """Lo que se puede poner encima de la voz: recursos/ y marca/."""
        out = []
        for base in (self.p / "recursos", RAIZ / "marca"):
            for f in sorted(base.iterdir()):
                ext = f.suffix.lower()
                if ext not in IMAGEN | VIDEO or any(m["archivo"] == f.name for m in out):
                    continue
                try:
                    w, h = montaje.medidas({"foto": ext in IMAGEN, "ruta": f})
                    out.append({"archivo": f.name, "foto": ext in IMAGEN, "w": w, "h": h, "propio": base.name == "recursos",
                                "dur": None if ext in IMAGEN else round(montaje.dur_video(f), 3), "audio": ext not in IMAGEN and montaje.info(f)["audio"]})
                except SystemExit as e:
                    out.append({"archivo": f.name, "foto": ext in IMAGEN, "error": control.motivo(e)})
        return out

    def estado(self):
        with self.candado:
            self.refrescar()
            d = {"proyecto": self.nombre, "base": huella(self.plan_f), "plan": None, "linea": None, "error": None}
            try:
                if self.plan_f.is_file():
                    d["plan"] = leer(self.plan_f)
                    d["linea"] = self.vista(d["plan"])
            except SystemExit as e:
                d["error"] = control.motivo(e)
            formato = (d["plan"] or {}).get("formato", "vertical") if isinstance(d["plan"], dict) else "vertical"
            marca = leer(RAIZ / "marca/marca.json")
            musica = RAIZ / "marca/musica"
            d |= {"formato": formato, "formatos": montaje.FORMATOS, "tomas": self.tomas(), "medios": self.medios(), "fuentes": fuentes(),
                  "notas": self.notas(d["linea"]), "tipografias": [*marca["tipografias"], "propia"],
                  "musicas": sorted(f.name for f in musica.iterdir() if f.suffix.lower() in MUSICA) if musica.is_dir() else [],
                  "opciones": {"movimiento": montaje.MOVIMIENTOS, "color": montaje.COLORES, "encuadre": ("llenar", "ajustar"),
                               "motivo": ("mostrar", "probar", "contrastar", "respirar"), "estilo": ("fecha", "nombre", "dato"),
                               "efecto": ("golpe", "aire", "clic")},
                  "efectos": {t: self.taller.efecto(t)[1] for t in ("golpe", "aire", "clic")}, "borrador": self.borrador()}
            return d

    def notas(self, linea):
        return notas.ubicar(notas.cargar(self.p), linea["voz"] if linea else [])

    def revision(self):
        """El control editorial sobre lo guardado."""
        with self.candado:
            self.refrescar()
            try:
                inf, l = control.analizar(self.nombre)
            except SystemExit as e:
                return {"filas": [["ERROR", "plan", control.motivo(e)]], "omitido": []}
            return {"filas": inf.filas + [("AVISO", "montaje", x) for x in l.avisos], "omitido": inf.omitido}

    def cambio(self):
        """Lo que la página pregunta cada par de segundos."""
        self.visto = time.monotonic()
        t = self.taller
        return {"base": huella(self.plan_f), "notas": huella(self.p / "notas.json"), "render": self.render, "avance": dict(t.avance),
                "cola": [f.name for f in list(t.cola)], "errores": dict(t.errores)}

    # ---------- notas ----------

    def poner_nota(self, d):
        with self.candado:
            voz = self.vista(leer(self.plan_f))["voz"] if self.plan_f.is_file() else []
            if d.get("id"):
                if d.get("borrar"):
                    notas.guardar(self.p, [n for n in notas.cargar(self.p) if n.get("id") != d["id"]])
                else:
                    notas.cambiar(self.p, d["id"], **{k: str(d[k]).strip() for k in ("texto", "estado") if d.get(k)})
            elif str(d.get("texto", "")).strip():
                notas.agregar(self.p, voz, float(d.get("en", 0)), str(d["texto"]))
            return {"notas": notas.ubicar(notas.cargar(self.p), voz)}

    # ---------- borrador ----------

    def borrador(self):
        f = self.p / "salida" / f"{self.nombre}_borrador.mp4"
        return {"archivo": f.name, "hecho": time.strftime("%H:%M del %d/%m", time.localtime(f.stat().st_mtime)), "version": f.stat().st_mtime_ns} if f.is_file() else None

    def armar(self):
        if self.render["estado"] == "armando":
            fallo("ya se está armando un borrador")
        self.render = {"estado": "armando", "desde": time.time()}

        def trabajo():
            try:
                with self.taller.pesado:
                    r = subprocess.run([sys.executable, str(RAIZ / "scripts/reel.py"), "armar", self.nombre, "--borrador"], capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"})
                texto = (r.stdout + r.stderr).strip()
                hecho = "Hoja de cuadros" in texto  # con avisos o errores del control el video sí queda armado
                self.render = {"estado": "listo" if hecho else "fallo", "texto": texto[-6000:], "borrador": self.borrador() if hecho else None}
            except OSError as e:
                self.render = {"estado": "fallo", "texto": str(e)}
        threading.Thread(target=trabajo, daemon=True).start()
        return self.render

    # ---------- archivos ----------

    def ruta(self, tipo, nombre):
        """Solo archivos del proyecto o de la marca, nunca una ruta de fuera."""
        bases = {"original": [self.p / "original"], "medio": [self.p / "recursos", RAIZ / "marca", RAIZ / "marca/musica"],
                 "salida": [self.p / "salida"], "fuente": [RAIZ / "marca/fuentes"]}.get(tipo) or fallo("tipo desconocido")
        for b in bases:
            if (f := dentro(b, nombre, "archivo")).is_file():
                return f
        fallo(f"no existe {nombre}")


# ---------- servidor ----------

class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # en Windows permitiría que dos programas compartan el puerto

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def hacer_peticion(ed, llave):
    class Peticion(BaseHTTPRequestHandler):
        protocol_version, server_version, sys_version = "HTTP/1.1", "reels", ""

        def log_message(self, *_):
            pass

        def permitido(self):
            """Solo esta máquina y solo la página que abrió el programa: otra web abierta no puede leer ni cambiar nada."""
            puerto = self.server.server_port
            if self.headers.get("Host") not in (f"127.0.0.1:{puerto}", f"localhost:{puerto}"):
                return False
            galleta = f"reels{puerto}="
            tiene = next((c.strip()[len(galleta):] for c in self.headers.get("Cookie", "").split(";") if c.strip().startswith(galleta)), "")
            if not secrets.compare_digest(tiene.encode(), llave.encode()):
                return False
            return self.command != "POST" or self.headers.get("X-Reels") == "1" and self.headers.get("Origin") in (f"http://{self.headers['Host']}", None)

        def responder(self, codigo, cuerpo=b"", tipo="application/json", **cabeceras):
            self.send_response(codigo)
            for k, v in {"Content-Type": tipo, "Content-Length": len(cuerpo), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                         "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'self'; media-src 'self' blob:; img-src 'self' data: blob:; "
                         "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
                         **{k.replace("_", "-"): v for k, v in cabeceras.items()}}.items():
                self.send_header(k, str(v))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(cuerpo)

        def json(self, d, codigo=200):
            self.responder(codigo, json.dumps(d, ensure_ascii=False, default=str).encode())

        def archivo(self, f, guardar=False):
            """Con rangos: sin ellos el navegador no puede saltar dentro de un video."""
            n = f.stat().st_size
            a, z, codigo = 0, n - 1, 200
            if m := re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "")):
                if m[1]:
                    a, z = int(m[1]), min(int(m[2]) if m[2] else n - 1, n - 1)
                elif m[2]:
                    a = max(0, n - int(m[2]))
                if a > z:
                    return self.responder(416, Content_Range=f"bytes */{n}")
                codigo = 206
            self.send_response(codigo)
            for k, v in {"Content-Type": TIPOS.get(f.suffix.lower(), "application/octet-stream"), "Content-Length": z - a + 1, "Accept-Ranges": "bytes",
                         "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=86400" if guardar else "no-cache",
                         **({"Content-Range": f"bytes {a}-{z}/{n}"} if codigo == 206 else {})}.items():
                self.send_header(k, str(v))
            self.end_headers()
            if self.command == "HEAD":
                return
            with open(f, "rb") as x:
                x.seek(a)
                falta = z - a + 1
                while falta and (trozo := x.read(min(falta, 1 << 18))):
                    self.wfile.write(trozo)
                    falta -= len(trozo)

        def atender(self, hacer):
            try:
                hacer()
            except ConnectionError:
                self.close_connection = True  # el navegador canceló: normal al saltar en un video
            except Conflicto as e:
                self.json({"error": str(e), "conflicto": True}, 409)
            except SystemExit as e:
                self.json({"error": control.motivo(e)}, 400)
            except Exception as e:  # la página debe enterarse; el detalle queda en la consola
                traceback.print_exc()
                self.json({"error": f"falló el programa: {type(e).__name__}: {e}"}, 500)

        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            q = dict(urllib.parse.parse_qsl(u.query))
            partes = [urllib.parse.unquote(x) for x in u.path.strip("/").split("/")]
            if partes[0] == "entrar" and secrets.compare_digest(q.get("k", "").encode(), llave.encode()):
                return self.responder(302, Location="/", Set_Cookie=f"reels{self.server.server_port}={llave}; HttpOnly; SameSite=Strict; Path=/")
            if not self.permitido():
                return self.responder(403, "Abre el editor con ./reel editor".encode(), "text/plain; charset=utf-8")
            self.atender(lambda: self.obtener(partes, q))

        do_HEAD = do_GET

        def obtener(self, partes, q):
            que = partes[0]
            if que in ("", "web"):
                f = dentro(WEB, partes[1] if que else "index.html", "archivo")
                return self.archivo(f) if f.is_file() else self.responder(404)
            if que == "api":
                return self.json({"estado": ed.estado, "cambio": ed.cambio, "revision": ed.revision}[partes[1]]())
            if que == "efecto" and partes[1] in ("golpe", "aire", "clic"):
                return self.archivo(ed.taller.efecto(partes[1])[0], True)
            f = ed.ruta(partes[1], partes[2])
            if que == "archivo":
                return self.archivo(f)
            if que == "video":
                if copia := ed.taller.video(f):
                    return self.archivo(copia)
                return self.json({"error": ed.taller.errores.get(f.name, "preparando")}, 503)
            if que in ("audio", "onda"):
                flac, onda = ed.taller.audio(f)
                return self.archivo(flac if que == "audio" else onda, True) if flac else self.responder(404)
            if que == "cuadro":
                return self.archivo(ed.taller.cuadro(f, float(q.get("t", 0)), min(480, max(40, int(q.get("h", 120))))), True)
            self.responder(404)

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 4_000_000:
                self.close_connection = True
                return self.responder(413)
            cuerpo = self.rfile.read(n)
            if not self.permitido():
                return self.responder(403)

            def hacer():
                d = json.loads(cuerpo or b"{}")
                self.json({"/api/nota": ed.poner_nota, "/api/armar": lambda _: ed.armar()}[self.path](d))
            self.atender(hacer)
    return Peticion


def abierto(f):
    """Dirección de un editor que ya esté corriendo para este proyecto."""
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                urllib.request.Request(f"http://127.0.0.1:{int(d['puerto'])}/api/cambio", headers={"Cookie": f"reels{d['puerto']}={d['llave']}"}), timeout=2):
            return f"http://127.0.0.1:{d['puerto']}/entrar?k={d['llave']}"
    except (OSError, ValueError, KeyError, TypeError):
        return None


def editor(a):
    ed = Editor(a.nombre)
    registro = ed.p / "trabajo/editor/abierto.json"
    if url := abierto(registro):
        print(f"El editor ya estaba abierto: {url}", flush=True)
        if not a.sin_abrir:
            webbrowser.open(url)
        return
    llave, servidor = secrets.token_urlsafe(24), None
    for puerto in (*range(a.puerto, a.puerto + 10), 0):
        try:
            servidor = Servidor(("127.0.0.1", puerto), hacer_peticion(ed, llave))
            break
        except OSError:
            continue
    escribir(registro, {"puerto": servidor.server_port, "llave": llave, "pid": os.getpid()})
    url = f"http://127.0.0.1:{servidor.server_port}/entrar?k={llave}"
    print(f"Editor de {a.nombre}: {url}\nCtrl+C para cerrarlo. Se cierra solo tras {OCIO // 60} minutos sin la página abierta.", flush=True)
    if not a.sin_abrir:
        webbrowser.open(url)

    def vigilar():
        while time.monotonic() - ed.visto < OCIO or ed.render["estado"] == "armando":
            time.sleep(20)
        servidor.shutdown()
    threading.Thread(target=vigilar, daemon=True).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        ed.taller.terminar()
        registro.unlink(missing_ok=True)
        print("Editor cerrado")


def registrar(s):
    x = s.add_parser("editor", help="abrir el Reel en el navegador: vista previa, línea del tiempo y notas")
    x.add_argument("nombre")
    x.add_argument("--sin-abrir", action="store_true", help="solo imprime la dirección")
    x.add_argument("--puerto", type=int, default=8765)
    x.set_defaults(f=editor)
