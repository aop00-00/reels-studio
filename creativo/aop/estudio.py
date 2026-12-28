"""Taller local de preproducción. Python 3.10+ sin dependencias; ffprobe solo hace falta para aprobar."""
import argparse
import json
import math
import secrets
import sqlite3
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import fichas
import material
from fichas import Rechazo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PILLARS = ["tecnologia", "fitness", "habitos", "wellness", "mejora_personal", "vida"]
FORMATS = {"vertical", "horizontal"}
LIMIT = 2000000
RESCUE = ("danada", "falta", "menos")  # cuando el taller ofrece las copias por su cuenta


# ---------- plantillas y ejemplos ----------

def entries(name, key, check):
    """Lee una lista de un catálogo. Un elemento roto se aparta con su motivo y los demás siguen."""
    good, bad = [], []
    try:
        data = json.loads((HERE / name).read_text(encoding="utf-8-sig"))
        if data["version"] != 1 or not isinstance(data[key], list):
            raise ValueError("versión desconocida")
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [], [f"{name} no se puede leer ({e})"]
    for n, x in enumerate(data[key], 1):
        try:
            check(x)
            if x["id"] in {g["id"] for g in good}:
                raise ValueError("su id está repetido")
            good.append(x)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            bad.append(f"{name}: no se ofrece «{x.get('id', n) if isinstance(x, dict) else n}», {'falta ' + str(e) if isinstance(e, KeyError) else e}")
    return good, bad


def texts(x, *keys):
    for k in keys:
        if not isinstance(x[k], str):
            raise ValueError(f"{k} no es texto")


def template(t):
    texts(t, "id", "nombre", "promesa", "gancho", "cta", "evitar")
    low, high = t["duracion_s"]
    if not 0 < low <= high < math.inf:
        raise ValueError("la duración no es válida")
    if not t["formatos"] or set(t["formatos"]) - FORMATS or not t["pilares"] or set(t["pilares"]) - set(PILLARS):
        raise ValueError("el formato o el pilar no existe")
    if not isinstance(t["requiere"], list) or not all(isinstance(x, str) for x in t["requiere"]):
        raise ValueError("requiere no es una lista de textos")
    end = 0
    for beat in t["beats"]:
        texts(beat, "id", "intencion")
        if beat["desde_pct"] != end or not end < beat["hasta_pct"] <= 100:
            raise ValueError("los tramos no van seguidos de 0 a 100")
        end = beat["hasta_pct"]
    if end != 100:
        raise ValueError("los tramos no van seguidos de 0 a 100")


def catalog():
    return entries("plantillas.json", "plantillas", template)


def examples(templates):
    formats = {t["id"]: t["formatos"] for t in templates}

    def example(e):
        """Un ejemplo usa las mismas claves que una ficha."""
        fichas.upgrade({**{k: v for k, v in e.items() if k != "scenes"}, "rev": 0, "version": fichas.VERSION,
                        "scenes": [{**s, "id": str(n)} for n, s in enumerate(e["scenes"])]})
        if e["format"] not in formats.get(e["template"], ()):
            raise ValueError(f"la plantilla {e['template']} no está o no admite ese formato")
        if e["pillar"] not in PILLARS or not 0 < e["duration"] < math.inf or not e["title"] or not e["scenes"]:
            raise ValueError("falta el título, el pilar, la duración o las escenas")
    return entries("ejemplos.json", "ejemplos", example)


# ---------- servidor ----------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, value, mime="application/json"):
        content = (json.dumps(value, allow_nan=False, default=repr) if mime == "application/json" else value).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src blob:; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def allowed(self):
        return self.headers.get("Host") == self.server.host and self.path.startswith(self.server.prefix)

    def answer(self, work):
        """Toda falla llega a la pantalla como una frase; ninguna deja la petición sin respuesta."""
        try:
            status, value = 200, work()
        except Rechazo as e:
            status, value = e.code, e.datos
        except (sqlite3.Error, OSError) as e:
            status, value = 503, dict(error=fichas.why(e))
        except (KeyError, ValueError, TypeError, AttributeError, RecursionError, ArithmeticError):
            status, value = 400, dict(error="No entendí la petición. Descarga tu ficha y recarga la página.")
        try:
            self.send(status, value)
        except ConnectionError:
            pass  # se cerró la página

    def do_GET(self):
        if not self.allowed():
            return self.send(403, dict(error="Acceso local"))
        route, _, key = self.path[len(self.server.prefix):].partition("/")
        if route == "data" and not key:
            return self.answer(self.data)
        if route == "sources" and not key:
            return self.answer(lambda: material.sources(self.server.root))
        if route == "copies" and not key:
            return self.answer(lambda: fichas.copies(self.server.db))
        if route == "item" and key:
            return self.answer(lambda: self.item(key))
        if route == "history" and key:
            return self.answer(lambda: fichas.history(self.server.db, key))
        if key or route not in ("", "app.js", "estudio.css", "benchmark.md", "produccion.md", "README.md"):
            return self.send(404, dict(error="Ruta desconocida"))
        mime = {"": "text/html", "app.js": "text/javascript", "estudio.css": "text/css"}.get(route, "text/plain")
        self.send(200, (HERE / (route or "estudio.html")).read_text(encoding="utf8"), mime)

    def data(self):
        db = self.server.db
        store = fichas.prepare(db)
        try:
            items, damaged, approvals, renew = fichas.projects(db)
        except (sqlite3.DatabaseError, OSError):
            items, damaged, approvals, renew = [], [], {}, []
        templates, bad = catalog()
        drafts, worse = examples(templates)
        return dict(templates=templates, examples=drafts, problems=bad + worse, items=items, damaged=damaged, approvals=approvals, renew=renew,
                    store=self.offer(store) if store else fichas.guard(db), sources=material.sources(self.server.root), pillars=PILLARS, metrics=fichas.METRICS,
                    windows=fichas.WINDOWS, cover=(ROOT / "scripts/portada.py").is_file())

    def offer(self, store):
        return dict(store, copies=fichas.copies(self.server.db)) if store["kind"] in RESCUE else store

    def item(self, key):
        with fichas.base(self.server.db) as con:
            return dict(zip(("item", "approval"), fichas.get(con, key)))

    def do_POST(self):
        size = self.headers.get("Content-Length", "")
        if not self.allowed() or self.headers.get("Origin") != "http://" + self.server.host:
            return self.send(403, dict(error="Origen incorrecto"))
        if not size.isdigit() or int(size) > LIMIT:
            return self.send(413, dict(error="La ficha es demasiado grande para guardarse."))
        body = self.rfile.read(int(size))
        self.answer(lambda: self.act(self.path[len(self.server.prefix):], body))

    def act(self, route, body):
        db, root = self.server.db, self.server.root
        if route == "import":  # solo abre: la ficha nace cuando el usuario guarda
            return self.bring(body)
        d = fichas.loads(body)
        if route == "review":
            return self.check(fichas.upgrade(d))
        if route == "recover":
            return self.recover(d["copy"], d["kind"])
        if store := fichas.prepare(db):
            raise Rechazo(store["text"], 503, **dict(store=self.offer(store)) if store["kind"] in RESCUE else {})
        if route == "save":
            item, approval = fichas.save(db, d)
            return dict(item=item, approval=approval, store=fichas.guard(db))
        if route == "approve":
            return material.approve(db, root, d["id"], d["rev"], d.get("notes"))
        if route == "export":
            return material.export(db, root, d["id"], d["huella"])
        if route == "revoke":
            return material.revoke(db, d["id"], d["huella"])
        if route == "keep":
            return fichas.keep(db, d["id"], d["n"], d["keep"])
        raise Rechazo("Ruta desconocida", 404)

    def recover(self, copy, seen):
        """seen: el problema que mostraba la ventana. Si ya no es ese, otra lo resolvió y recuperar quitaría lo que se guardó después."""
        db = self.server.db
        with fichas.LOCK:
            blocked = fichas.prepare(db)
            now = (blocked or fichas.guard(db) or {}).get("kind")
            if blocked and now not in RESCUE:
                raise Rechazo(blocked["text"], 503)
            if (now if now in RESCUE else None) != (seen if seen in RESCUE else None):
                raise Rechazo("Tus fichas ya no están como se ven aquí; quizá se recuperaron en otra ventana. No cambié nada. Recarga la página.", 409)
            return fichas.recover(db, copy, now == "danada")

    def check(self, item):
        """Lo que falta para aprobar y cómo está ahora la ficha guardada: otra ventana pudo cambiarla."""
        r = material.review(item, self.server.root)
        r = {k: r[k] for k in ("errors", "notes", "clips", "lengths")}
        try:
            with fichas.base(self.server.db) as con:
                saved, done = fichas.get(con, item["id"])
        except (Rechazo, sqlite3.Error):
            return dict(r, late=[])
        return dict(r, rev=saved["rev"], approval=done, late=material.glance(done, self.server.root) if done else [])

    def bring(self, body):
        try:
            item = fichas.upgrade({**fichas.loads(body.decode("utf-8-sig")), "rev": 0})
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, RecursionError):
            raise Rechazo("Ese archivo no es una ficha del taller.") from None
        except ValueError as e:
            raise Rechazo(f"No pude abrir ese archivo: {e}.") from None
        try:
            with fichas.base(self.server.db) as con:
                row = con.execute("SELECT rev FROM reels WHERE id=?", (item["id"],)).fetchone()
        except sqlite3.Error:
            row = None
        return dict(item=item, rev=row[0] if row else None)


def taller(db, root, prefix):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.db, server.root, server.prefix = db, root, prefix
    server.host = "127.0.0.1:" + str(server.server_port)
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sin-abrir", action="store_true")
    args = parser.parse_args()
    server = taller(Path.home() / ".reels-studio" / "aop.sqlite", ROOT / "proyectos", "/" + secrets.token_urlsafe(24) + "/")
    url = "http://" + server.host + server.prefix
    print(url, flush=True)
    if not args.sin_abrir:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
