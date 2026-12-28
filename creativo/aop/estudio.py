"""Taller local de preproducción. Python 3.10+ sin dependencias."""
import argparse
import json
import math
import re
import secrets
import sqlite3
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PILLARS = ["tecnologia", "fitness", "habitos", "wellness", "mejora_personal", "vida"]


def catalog():
    data = json.loads((HERE / "plantillas.json").read_text(encoding="utf8"))
    items = data["plantillas"]
    if data["version"] != 1 or len(items) != 5 or {t["id"] for t in items} != {
        "reflection", "experiment", "discovery", "curator", "journey"
    }:
        raise ValueError("Catálogo incompatible")
    for t in items:
        if not t["formatos"] or set(t["formatos"]) - {"vertical", "horizontal"}:
            raise ValueError("Formato incorrecto")
        end = 0
        for beat in t["beats"]:
            if beat["desde_pct"] != end or not end < beat["hasta_pct"] <= 100:
                raise ValueError("Tramos incorrectos")
            end = beat["hasta_pct"]
        if end != 100 or set(t["pilares"]) - set(PILLARS):
            raise ValueError("Plantilla incompleta")
    return items


def examples():
    source = (HERE / "primeros-reels.md").read_text(encoding="utf8")
    result = []
    for part in re.split(r"^## \d+ · ", source, flags=re.M)[1:]:
        lines = part.splitlines()
        rows = [[v.strip() for v in line.strip("|").split("|")]
                for line in lines if re.match(r"^\| \d", line)]
        script = part.split("**Guion propuesto**")[1].split("|")[0].strip().splitlines()
        if len(script) > len(rows):
            index = 3 if len(result) == 1 else 4
            script[index:index+2] = [" ".join(script[index:index+2])]
        result.append(dict(title=lines[0], hypothesis=lines[2].split(": ", 1)[1],
                           cover=part.split("«")[1].split("»")[0], rows=rows, script=script,
                           shots=next(line for line in lines if line.startswith("Primeros encargos"))))
    return result


def sources(root):
    """Solo proyectos locales con original y tiempos de palabra. Ignorar enlaces."""
    result = {}
    if not root.is_dir() or root.is_symlink():
        return result
    for p in sorted(root.iterdir()):
        orig, work = p / "original", p / "trabajo"
        if any(x.is_symlink() or not x.is_dir() for x in (p, orig, work)):
            continue
        for clip in sorted(orig.iterdir()):
            path = work / (clip.stem + ".palabras.json")
            if clip.is_symlink() or not clip.is_file() or path.is_symlink() or not path.is_file():
                continue
            try:
                words = json.loads(path.read_text(encoding="utf8"))
                if words and all(isinstance(w["t"], str) and 0 <= w["i"] < w["f"]
                                 and math.isfinite(w["f"]) for w in words):
                    result.setdefault(p.name, {})[clip.name] = words
            except (KeyError, ValueError, TypeError, OSError):
                continue
    return result


def save(db, item):
    key = item["id"]
    if not re.fullmatch("[a-zA-Z0-9-]{1,80}", key) or item["version"] != 1:
        raise ValueError("Ficha inválida")
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE IF NOT EXISTS reels(id TEXT PRIMARY KEY, rev INTEGER, data TEXT)")
        con.execute("BEGIN IMMEDIATE")
        old = con.execute("SELECT rev FROM reels WHERE id=?", (key,)).fetchone()
        if (old[0] if old else 0) != item["rev"]:
            return None
        item["rev"] += 1
        con.execute("INSERT OR REPLACE INTO reels VALUES (?,?,?)",
                    (key, item["rev"], json.dumps(item, allow_nan=False)))
    return item["rev"]


def projects(db):
    if not db.exists():
        return []
    with sqlite3.connect(db) as con:
        return [json.loads(row[0]) for row in con.execute("SELECT data FROM reels ORDER BY rowid DESC")]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, value, mime="application/json"):
        content = (json.dumps(value, allow_nan=False) if mime == "application/json" else value).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src blob:; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def allowed(self):
        return self.headers.get("Host") == self.server.host and self.path.startswith(self.server.prefix)

    def do_GET(self):
        if not self.allowed():
            return self.send(403, "Acceso local")
        route = self.path[len(self.server.prefix):]
        if route == "data":
            return self.send(200, dict(templates=catalog(), examples=examples(), items=projects(self.server.db),
                                       sources=sources(self.server.root), pillars=PILLARS,
                                       cover=(ROOT / "scripts/portada.py").is_file()))
        if route not in ("", "app.js", "estudio.css", "benchmark.md", "produccion.md", "README.md"):
            return self.send(404, "Ruta desconocida")
        mime = {"": "text/html", "app.js": "text/javascript", "estudio.css": "text/css"}.get(route, "text/plain")
        self.send(200, (HERE / (route or "estudio.html")).read_text(encoding="utf8"), mime)

    def do_POST(self):
        if not self.allowed() or self.path != self.server.prefix + "save" or self.headers.get("Origin") != "http://" + self.server.host:
            return self.send(403, "Origen incorrecto")
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 2000000:
                raise ValueError()
            rev = save(self.server.db, json.loads(self.rfile.read(size)))
            self.send(200 if rev else 409, rev)
        except (KeyError, ValueError, TypeError, sqlite3.Error, OSError):
            self.send(400, "No se pudo guardar la ficha")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sin-abrir", action="store_true")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.db = Path.home() / ".reels-studio" / "aop.sqlite"
    server.db.parent.mkdir(mode=0o700, exist_ok=True)
    server.root = ROOT / "proyectos"
    server.host = "127.0.0.1:" + str(server.server_port)
    server.prefix = "/" + secrets.token_urlsafe(24) + "/"
    url = "http://" + server.host + server.prefix
    print(url, flush=True)
    if not args.sin_abrir:
        webbrowser.open(url)
    server.serve_forever()
