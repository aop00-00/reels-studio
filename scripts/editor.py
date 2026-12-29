"""Editor en el navegador: ve el Reel, la línea del tiempo y el guion, y deja notas para Claude.

Un servidor en 127.0.0.1, sin internet ni librerías: solo responde al navegador que abrió este programa. Trabaja sobre el
mismo plan.json que Claude, y cada tiempo sale de montaje.resolver, así que lo que se ve es lo que se va a renderizar."""
import contextlib, hashlib, json, math, os, re, secrets, subprocess, sys, threading, time, traceback, urllib.parse, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import aprobados, biblioteca, control, edicion, frases, fotos, montaje, notas, portada
from comun import IMAGEN, RAIZ, VIDEO, clips, dentro, en_json, escribir, existente, fallo, leer
from taller import Taller, fuentes

WEB = RAIZ / "scripts/web"
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json",
         ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".webm": "video/webm", ".flac": "audio/flac", ".wav": "audio/wav",
         ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".ttf": "font/ttf", ".otf": "font/otf", ".ico": "image/x-icon"}
MUSICA = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"}
VERSIONES, CADA = 40, 180  # cuántas copias de plan.json se guardan y cada cuántos segundos, como mucho
OCIO = 30 * 60  # segundos sin una página abierta para cerrarse solo


class Conflicto(Exception):
    """plan.json cambió fuera del editor."""


def huella(f):
    try:
        return hashlib.sha1(f.read_bytes()).hexdigest()[:16]
    except FileNotFoundError:
        return ""


class Editor:
    def __init__(self, nombre):
        self.nombre, self.p = nombre, existente(nombre)
        self.plan_f = self.p / "plan.json"
        self.taller = Taller(self.p / "trabajo/editor")
        self.candado = threading.RLock()  # montaje guarda el formato en variables del módulo: un cálculo a la vez
        self.habladas = None, {}  # (tomas, frases ya calculadas)
        self.traidas = {}  # tramos de la biblioteca copiados en esta sesión
        self.archivos, self.render, self.visto = None, {"estado": "nada"}, time.monotonic()
        self.versiones_d, self.mio, self.copiado = self.p / "trabajo/versiones", None, -math.inf  # mio: lo último que escribió este editor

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
        for t, x in zip(r["textos"], d["textos"]):
            x["y"] = t.get("y", marca["textos"][t["estilo"]]["y"])
        if r["gancho"]:
            d["gancho"]["y"] = r["gancho"]["y"]
        d |= {"guion": edicion.guion(self.p, r), "dibujo": montaje.dibujo(r, marca), "tipografia": marca["tipografia"],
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

    def frases(self):
        """Todo lo dicho en las tomas, por frase, y qué frases son la misma idea."""
        tomas = frases.leer_tomas(self.p)
        clave = [(c, len(ws), ws[-1]["f"] if ws else 0) for c, ws in tomas.items()]
        if self.habladas[0] != clave:
            fs, grupos = frases.de_tomas({c: ws for c, ws in tomas.items() if ws})
            self.habladas = clave, {"frases": fs, "repetidas": grupos}
        return self.habladas[1]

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
            d |= {"formato": formato, "formatos": montaje.FORMATOS, "tomas": self.tomas(), **self.frases(), "medios": self.medios(), "fuentes": fuentes(),
                  "notas": self.notas(d["linea"]), "tipografias": [*marca["tipografias"], "propia"],
                  "musicas": sorted(f.name for f in musica.iterdir() if f.suffix.lower() in MUSICA) if musica.is_dir() else [],
                  "opciones": {"movimiento": montaje.MOVIMIENTOS, "color": montaje.COLORES, "encuadre": ("llenar", "ajustar"),
                               "motivo": ("mostrar", "probar", "contrastar", "respirar"), "estilo": ("fecha", "nombre", "dato"),
                               "efecto": ("golpe", "aire", "clic")},
                  "efectos": {t: self.taller.efecto(t)[1] for t in ("golpe", "aire", "clic")}, "borrador": self.borrador(),
                  "biblioteca": biblioteca.INDICE.is_file()}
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
        hay = sorted((f.name, f.stat().st_size) for d in ("original", "recursos") for f in (self.p / d).iterdir() if f.is_file())
        return {"proyecto": self.nombre, "base": huella(self.plan_f), "aprobados": aprobados.marca(), "archivos": hashlib.sha1(repr(hay).encode()).hexdigest()[:16], "notas": huella(self.p / "notas.json"), "render": self.render, "avance": dict(t.avance),
                "cola": [f.name for f in list(t.cola)], "errores": dict(t.errores)}

    def aprobados(self):
        """Lo aprobado en el taller AOP para este proyecto, junto al plan que hay. No cambia nada."""
        with self.candado:
            self.refrescar()
            return aprobados.propuestas(self.p, self.plan_f if self.plan_f.is_file() else None)

    # ---------- edición ----------

    def editar(self, d):
        """Aplica una operación, o pone un plan completo (deshacer, volver a una versión). Si no se puede armar, no se guarda nada."""
        op, traido = d.get("op"), None
        if d.get("proyecto", self.nombre) != self.nombre:  # una pestaña que quedó abierta de otro editor
            raise Conflicto(f"Aquí ahora está abierto el proyecto {self.nombre}. No cambié nada")
        if op == "aprobado":  # fuera del candado: lee los videos completos y puede tardar
            if self.plan_f.is_file():
                fallo("este proyecto ya tiene plan: aquí solo se compara")
            traido = aprobados.traer(self.p, str(d["datos"]["ficha"]), str(d["datos"]["huella"]))
        with self.candado:
            self.refrescar()
            self.vigente(d)
            dice, elegido = [], None
            if op == "sin_plan":  # deshacer el primer paso: el proyecto vuelve a estar sin plan
                return self.quitar_plan()
            if traido:
                nuevo = traido
            elif d.get("version"):
                nuevo = leer(dentro(self.versiones_d, d["version"], "versión"))
            elif op == "empezar":
                nuevo = edicion.empezar(self.p, **d.get("datos", {})) if not self.plan_f.is_file() else fallo("este proyecto ya tiene plan")
            elif "plan" in d:
                nuevo = d["plan"]
            elif not self.plan_f.is_file():  # se pulsó antes de que terminara de quitarse
                fallo("el proyecto quedó sin plan: no hay nada que cambiar")
            else:
                nuevo, dice, elegido = edicion.aplicar(self.p, leer(self.plan_f), op, d["datos"])
            linea = self.vista(nuevo)
            self.vigente(d)  # Claude pudo escribir mientras se resolvía
            if traido:  # primero la copia: con nombre no se borra sola, y si no cabe tampoco se crea el plan
                self.copiar("Aprobado en el taller", en_json(nuevo))
            self.guardar(nuevo, bool(d.get("version")))
            return {"plan": nuevo, "linea": linea, "base": self.mio, "dice": dice, "elegido": elegido, "formato": montaje.FORMATO, "notas": self.notas(linea)}

    def vigente(self, d):
        if d.get("base") != huella(self.plan_f):
            raise Conflicto("El plan cambió fuera del editor. Ya ves la versión nueva: repite el cambio")

    def quitar_plan(self):
        """plan.json deja de estar en el proyecto, pero lo que tenía queda en trabajo/versiones/."""
        for intento in range(10):
            try:
                if self.plan_f.is_file():
                    self.copiar()  # en cada intento: pudo cambiar mientras tanto
                    self.plan_f.unlink()
                break
            except PermissionError:  # Windows no deja borrar un archivo que otro programa está leyendo
                time.sleep(0.05 * (intento + 1))
        else:
            fallo("no pude quitar plan.json: ciérralo en el otro programa")
        return {"plan": None, "linea": None, "base": "", "dice": [], "elegido": {}, "formato": "vertical", "notas": self.notas(None)}

    def guardar(self, plan, seguro=False):
        """Antes de escribir, deja copia de lo que había: siempre si lo escribió otro (Claude o el usuario a mano) y cada pocos minutos."""
        if self.plan_f.is_file() and (seguro or huella(self.plan_f) != self.mio or time.monotonic() - self.copiado > CADA):
            self.copiar()
        escribir(self.plan_f, plan)
        self.mio = huella(self.plan_f)

    def copiar(self, nombre="", datos=None):
        """Copia plan.json, o lo que está por ser plan.json, a trabajo/versiones/. Las que tienen nombre no se borran solas."""
        self.versiones_d.mkdir(parents=True, exist_ok=True)
        datos = datos or self.plan_f.read_bytes()
        todas = sorted(self.versiones_d.glob("*.json"))
        nombre = re.sub(r"[^\w -]", "", nombre).strip()[:40]
        if todas and todas[-1].read_bytes() == datos and nombre in ("", todas[-1].stem.partition("_")[2]):
            self.copiado = time.monotonic()
            return
        f = self.versiones_d / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() // 1_000_000 % 1000:03d}{'_' + nombre if nombre else ''}.json"
        try:
            f.write_bytes(datos)
        except OSError:  # sin espacio: que no quede una versión vacía
            f.unlink(missing_ok=True)
            raise
        self.copiado = time.monotonic()
        for vieja in [x for x in todas if "_" not in x.stem][:-VERSIONES + 1]:
            vieja.unlink()

    def versiones(self, d=None):
        """De la más nueva a la más vieja. Con 'nombre', guarda antes la actual."""
        with self.candado:
            if d and self.plan_f.is_file():
                self.copiar(str(d.get("nombre") or "sin nombre"))
            out = []
            for f in sorted(self.versiones_d.glob("*.json"), reverse=True) if self.versiones_d.is_dir() else []:
                fecha, _, nombre = f.stem.partition("_")
                try:
                    plan = leer(f)
                    que = {k: len(plan.get(k, [])) for k in ("cortes", "broll", "textos")}
                except (SystemExit, AttributeError):
                    que = {"rota": True}  # se dice que existe: puede ser lo que alguien escribió a mano con una coma de más
                out.append({"archivo": f.name, "nombre": nombre, "hecho": time.strftime("%H:%M:%S del %d/%m", time.strptime(fecha[:15], "%Y%m%d-%H%M%S")), **que})
            return {"versiones": out}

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

    # ---------- portada, biblioteca y fotos ----------

    def portada(self):
        """El JPG de la portada guardada en el plan; se rehace solo si el plan cambió."""
        with self.candado:
            plan, d = leer(self.plan_f), self.p / "trabajo/editor"
            f = d / f"portada_{huella(self.plan_f)}.jpg"
            if not f.is_file():
                for vieja in d.glob("portada_*.jpg"):
                    vieja.unlink(missing_ok=True)
                portada.generar(self.p, plan, f)
            return f

    def comando(self, *args, pesado=False):
        """Un comando de reel en otro proceso: al terminar devuelve toda la memoria que usó."""
        with self.taller.pesado if pesado else contextlib.nullcontext():
            r = subprocess.run([sys.executable, str(RAIZ / "scripts/reel.py"), *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env={**os.environ, "PYTHONUTF8": "1"})
        if r.returncode:
            fallo(control.motivo((r.stderr.strip() or r.stdout.strip())[-1500:]))
        return r.stdout

    def buscar(self, d):
        """Tomas de la biblioteca que se parecen a la descripción."""
        texto = str(d.get("texto", "")).strip().lstrip("-") or fallo("describe lo que quieres ver")
        return json.loads(self.comando("biblioteca", "buscar", texto, "--json", "--max", 24, pesado=True))

    def traer(self, d):
        """Copia el tramo a recursos/. Si está en Drive y hay que descargarlo, primero lo pregunta."""
        if str(d["video"]).split("/")[0] not in {f["id"] for f in biblioteca.fuentes()}:
            fallo("ese video no es de tu biblioteca")
        a = max(float(d["inicio"]), float(d["mejor"]) - 2)
        z = max(a + 1, min(float(d["fin"]), a + 12))
        clave = (d["video"], round(a, 2), round(z, 2))
        if (ya := self.traidas.get(clave)) and (self.p / "recursos" / ya["archivo"]).is_file():
            return ya  # el mismo tramo dos veces no necesita otra copia
        base = re.sub(r"[^\w-]+", "_", Path(str(d["video"])).stem)[:40].strip("_") or "toma"
        hay = {f.stem.lower() for f in (self.p / "recursos").iterdir()}
        nombre = next(x for x in (base, *(f"{base}_{n}" for n in range(2, 1000))) if x.lower() not in hay)
        try:
            dice = self.comando("biblioteca", "traer", self.nombre, d["video"], "--desde", round(a, 2), "--hasta", round(z, 2), "--nombre", nombre,
                                *(["--descargar"] if d.get("descargar") is True else []))
        except SystemExit as e:
            if "--descargar" in str(e):
                return {"pregunta": control.motivo(e).split(" Si el usuario")[0]}
            raise
        m = re.search(r'"archivo": "(.+?)", "desde": ([\d.]+)', dice)
        self.traidas[clave] = {"archivo": m[1], "desde": float(m[2])}
        return self.traidas[clave]

    def candidatas(self, d=None):
        """Las fotos que ya se buscaron, de la búsqueda más nueva a la más vieja. Con 'consulta', busca antes en Commons y Openverse."""
        dice = ""
        if d:
            consulta, persona = (str(d.get(k) or "").strip().lstrip("-") for k in ("consulta", "persona"))
            dice = self.comando("fotos", "buscar", self.nombre, consulta or persona, *(["--persona", persona] if persona else []))
        f = self.p / "trabajo/fotos/candidatos.json"
        reg = leer(f) if f.is_file() else {"busquedas": [], "candidatos": []}
        ya = {v.get("fuente_url"): k for k, v in fotos.leer_creditos(self.p).items() if (self.p / "recursos" / k).is_file()}
        grupos = [{"consulta": b["persona"] or b["consulta"], "fotos": [
            {**{k: c.get(k) for k in ("numero", "titulo", "autor", "fecha", "licencia", "tipo_licencia", "fuente_url", "ancho", "alto", "via")},
             "mini": f"{c['numero']:03}.jpg", "ya": ya.get(c["fuente_url"])} for c in reg["candidatos"] if b["numeros"][0] <= c["numero"] <= b["numeros"][1]]}
            for b in reversed(reg["busquedas"])]
        return {"grupos": grupos[:6], "avisos": [x for x in dice.splitlines() if x.startswith("AVISO")]}

    def elegir_foto(self, d):
        """El usuario la miró en grande y dijo que es la persona correcta: ese es el visto bueno."""
        if d.get("confirmada") is not True:
            fallo("falta confirmar que es la persona correcta")
        dice = self.comando("fotos", "elegir", self.nombre, int(d["numero"]), "--verificada")
        m = re.search(r"recursos/(.+?) \d+x\d+ \|", dice) or re.search(r"ya estaba: (.+?)(?:;|$)", dice, re.M) or fallo("no se guardó la foto")
        return {"archivo": m[1], "avisos": [x.strip() for x in dice.splitlines() if x.startswith(("Aviso", "   chica")) or "FALTA el autor" in x]}

    # ---------- borrador ----------

    def borradores(self):
        """Todo lo que se puede comparar, de lo más nuevo a lo más viejo."""
        hay = [("salida", self.p / "salida" / f"{self.nombre}{x}.mp4", n) for x, n in (("_borrador", "Borrador"), ("", "Video final"))]
        d = self.p / "trabajo/borradores"
        hay += [("anterior", f, "Borrador anterior") for f in (d.glob("*.mp4") if d.is_dir() else [])]
        hay = sorted((x for x in hay if x[1].is_file()), key=lambda x: -x[1].stat().st_mtime)
        return {"videos": [{"tipo": t, "archivo": f.name, "nombre": f"{n}, {time.strftime('%H:%M del %d/%m', time.localtime(f.stat().st_mtime))}",
                            "version": f.stat().st_mtime_ns} for t, f, n in hay]}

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
                 "salida": [self.p / "salida"], "foto": [self.p / "trabajo/fotos"], "anterior": [self.p / "trabajo/borradores"], "fuente": [RAIZ / "marca/fuentes"]}.get(tipo) or fallo("tipo desconocido")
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
        CERRADO = "Abre el editor desde el icono de Reels Studio, o con ./reel editor"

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
            self.responder(codigo, json.dumps(d, ensure_ascii=False, default=str).encode("utf-8", "replace"))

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
                return self.responder(403, self.CERRADO.encode(), "text/plain; charset=utf-8")
            self.atender(lambda: self.obtener(partes, q))

        do_HEAD = do_GET

        def obtener(self, partes, q):
            que = partes[0]
            if que in ("", "web"):
                f = dentro(WEB, partes[1] if que else "index.html", "archivo")
                return self.archivo(f) if f.is_file() else self.responder(404)
            if que == "api":
                return self.json({"estado": ed.estado, "cambio": ed.cambio, "revision": ed.revision, "aprobados": ed.aprobados, "versiones": ed.versiones, "fotos": ed.candidatas, "borradores": ed.borradores}[partes[1]]())
            if que == "portada":
                return self.archivo(ed.portada())
            if que == "mini":  # cuadro de la biblioteca: se ve aunque el disco esté desconectado
                f = biblioteca.carpeta_mini(q["v"]) / f"{int(q['t'])}.jpg"
                return self.archivo(f, True) if f.is_file() else self.responder(404)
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
                self.json(self.acciones()[self.path](d))
            self.atender(hacer)

        def acciones(self):
            return {"/api/nota": ed.poner_nota, "/api/editar": ed.editar, "/api/versiones": ed.versiones, "/api/buscar": ed.buscar, "/api/traer": ed.traer,
                    "/api/fotos": ed.candidatas, "/api/elegir": ed.elegir_foto, "/api/armar": lambda _: ed.armar()}
    return Peticion


def abierto(f, ruta="cambio"):
    """Dirección de un editor, o de la pantalla de inicio, que ya esté corriendo."""
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                urllib.request.Request(f"http://127.0.0.1:{int(d['puerto'])}/api/{ruta}", headers={"Cookie": f"reels{d['puerto']}={d['llave']}"}), timeout=2):
            return f"http://127.0.0.1:{d['puerto']}/entrar?k={d['llave']}"
    except (OSError, ValueError, KeyError, TypeError):
        return None


def servir(peticion, puerto):
    for n in (*range(puerto, puerto + 10), 0):
        try:
            return Servidor(("127.0.0.1", n), peticion)
        except OSError:
            continue
    fallo("no pude abrir una dirección en esta computadora")


def cerrar_solo(servidor, en_uso):
    def vigilar():
        while True:
            antes = time.monotonic()
            time.sleep(20)
            if time.monotonic() - antes > 60:  # la computadora estuvo suspendida: la página necesita un momento para volver a llamar
                time.sleep(90)
            if not en_uso():
                return servidor.shutdown()
    threading.Thread(target=vigilar, daemon=True).start()


def editor(a):
    ed = Editor(a.nombre)
    registro = ed.p / "trabajo/editor/abierto.json"
    if url := abierto(registro):
        print(f"El editor ya estaba abierto: {url}", flush=True)
        if not a.sin_abrir:
            webbrowser.open(url)
        return
    llave = secrets.token_urlsafe(24)
    servidor = servir(hacer_peticion(ed, llave), a.puerto)
    escribir(registro, {"puerto": servidor.server_port, "llave": llave, "pid": os.getpid()})
    url = f"http://127.0.0.1:{servidor.server_port}/entrar?k={llave}"
    print(f"Editor de {a.nombre}: {url}\nCtrl+C para cerrarlo. Se cierra solo tras {OCIO // 60} minutos sin la página abierta.", flush=True)
    if not a.sin_abrir:
        webbrowser.open(url)
    cerrar_solo(servidor, lambda: time.monotonic() - ed.visto < OCIO or ed.render["estado"] == "armando")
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
