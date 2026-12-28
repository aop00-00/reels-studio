"""Fichas del taller: qué es una ficha válida, cómo se guarda, su historial y sus copias."""
import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

VERSION = 2       # de la ficha y de la base (PRAGMA user_version)
HISTORY = 40      # versiones anteriores que se conservan por ficha
APPROVED = 10     # y además las últimas aprobadas; la original v1 y las que marca el usuario no se borran
EVERY, DAYS = 1800, 7  # copia automática: como mucho una cada media hora; queda la última de cada uno de 7 días
WINDOWS = ("24 h", "72 h", "7 días")
METRICS = {"Alcance": True, "Vistas": True, "Promedio visto (s)": False, "Guardados": True, "Compartidos": True,
           "Comentarios": True, "Visitas": True, "Seguidores nuevos": True}  # True: es un conteo
NUMBERS = {"duration": "Duración objetivo", "real": "Duración publicada"}
ITEM = {k: "" for k in ("title template example pillar duration date idea hypothesis tension proof turn close hook0 hook1 "
                        "hook2 cover coverShot shoot permissions source real lesson next").split()} | {"format": "vertical", "distribution": "Trial"}
SCENE = {k: "" for k in "id text shot reason sound clip start end from to said".split()} | {"kind": "voz", "ready": False}
# no cambian lo que se ve ni lo que se oye: anotarlos no retira la aprobación
TRACKING = {"rev", "version", "date", "distribution", "results", "real", "lesson", "next"}

# Toda escritura en reels debe ser INSERT OR REPLACE: es lo que activa el historial.
# prepare compara este texto con el de la base: cambiar aunque sea un espacio exige subir VERSION.
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS reels(id TEXT PRIMARY KEY, rev INTEGER, data TEXT)",
    # fija suma 1 si no se borra y 2 si estuvo aprobada; con 0 rota
    """CREATE TABLE historial(n INTEGER PRIMARY KEY, id TEXT NOT NULL, rev INTEGER, data TEXT,
       cambiada TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')), fija INTEGER NOT NULL DEFAULT 0)""",
    "CREATE INDEX historial_id ON historial(id, n)",
    # vive en la base para proteger también lo que guarde una versión vieja del taller
    """CREATE TRIGGER reels_al_historial BEFORE INSERT ON reels BEGIN
       INSERT INTO historial(id, rev, data) SELECT id, rev, data FROM reels WHERE id = NEW.id; END""",
    "CREATE TABLE aprobaciones(id TEXT PRIMARY KEY, data TEXT NOT NULL)",
    f"PRAGMA user_version = {VERSION}")


LOCK = threading.RLock()


def alone(work):
    """Dos pestañas a la vez no crean, actualizan ni recuperan la base al mismo tiempo."""
    @wraps(work)
    def inner(*args):
        with LOCK:
            return work(*args)
    return inner


class Rechazo(Exception):
    """Algo que el usuario puede corregir. datos acompaña al mensaje en la respuesta."""
    def __init__(self, text, code=400, **datos):
        super().__init__(text)
        self.code, self.datos = code, {"error": text, **datos}


# ---------- qué es una ficha ----------

def loads(text):
    def no(value):
        raise ValueError("trae un número imposible")
    return json.loads(text, parse_constant=no, parse_int=lambda s: int(s) if len(s) < 300 else no(s))


def digest(value):
    """El mismo contenido da siempre la misma huella, aunque el navegador escriba 1 y Python 1.0."""
    same = json.loads(json.dumps(value, allow_nan=False), parse_int=float)
    return hashlib.sha256(json.dumps(same, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def filled(value):
    return {k: v for k, v in value.items() if v not in ("", None)}


def editorial(item):
    """Huella de lo que se aprueba: todo menos el seguimiento. Un campo vacío es igual que uno que no está."""
    return digest({**filled({k: v for k, v in item.items() if k not in TRACKING}), "scenes": [filled(s) for s in item["scenes"]]})


def content(item):
    return digest({k: v for k, v in item.items() if k != "rev"})


def upgrade(item):
    """Abre también fichas v1. No toca la base: la v2 se escribe hasta que el usuario guarda."""
    if not isinstance(item, dict) or type(item.get("version")) is not int or item["version"] < 1:
        raise ValueError("no es una ficha del taller")
    if item["version"] > VERSION:
        raise ValueError("la hizo una versión más nueva del taller")
    old, item = item, {"results": [{}, {}, {}], "scenes": [], **ITEM, **item}
    if not isinstance(item["scenes"], list) or not all(isinstance(s, dict) for s in item["scenes"]):
        raise ValueError("las escenas no se pueden leer")
    if old["version"] == 1:
        heard = []
        try:  # la firma v1 traía la frase aprobada: sirve para notar si la transcripción cambió
            heard = [x[1] for x in json.loads(old["signature"])] if old.get("approved") else []
        except (ValueError, TypeError, IndexError, KeyError):
            pass
        same = len(heard) == len(item["scenes"]) and all(isinstance(x, str) for x in heard)
        item["scenes"] = [{**s, "id": f"e{n}", "said": heard[n - 1] if same else ""} for n, s in enumerate(item["scenes"], 1)]
        item["version"] = VERSION
    item["scenes"] = [{**SCENE, **s} for s in item["scenes"]]
    for k in ("approved", "signature"):  # una ficha no puede declararse aprobada: eso lo sabe la base
        item.pop(k, None)
    shape(item)
    return item


def shape(item):
    """Solo lo que rompería la pantalla. Lo incompleto y los números mal escritos pasan."""
    def must(ok, what):
        if not ok:
            raise ValueError(what)

    def number(v):
        return type(v) in (int, float) and math.isfinite(v)
    must(isinstance(item.get("id"), str) and re.fullmatch("[a-zA-Z0-9-]{1,80}", item["id"]), "no trae un identificador válido")
    must(type(item.get("rev")) is int and item["rev"] >= 0, "no trae número de revisión")
    for k in ITEM:
        must(isinstance(item[k], str) or k in NUMBERS and number(item[k]), f"el campo {k} no es texto")
    must(item["format"] in ("vertical", "horizontal"), "el formato no es vertical ni horizontal")
    results, scenes = item["results"], item["scenes"]
    must(isinstance(results, list) and len(results) == len(WINDOWS) and all(isinstance(m, dict) for m in results)
         and all(v is None or isinstance(v, str) or number(v) for m in results for v in m.values()), "los resultados no se pueden leer")
    must(len(scenes) <= 100, "tiene más de 100 escenas")
    for n, s in enumerate(scenes, 1):
        for k in SCENE:
            ok = type(s[k]) is bool if k == "ready" else isinstance(s[k], str) or k in ("from", "to") and number(s[k])
            must(ok, f"la escena {n} no se puede leer ({k})")
        must(s["kind"] in ("voz", "ambiente"), f"la escena {n} no dice si lleva voz")
    ids = [s["id"] for s in scenes]
    must(all(ids) and len(set(ids)) == len(ids), "hay dos escenas con el mismo identificador")


def wrong(value, whole=False):
    """'' si está vacío o bien escrito; si no, qué corregir."""
    if value in ("", None):
        return ""
    if type(value) not in (int, float) or not math.isfinite(value):
        text = str(value).strip()
        if whole and "." in text:  # 2.000 puede ser dos mil o dos: que lo diga el usuario
            return "es un conteo: va sin puntos ni decimales"
        return "no puede ser negativo" if text.startswith("-") else "escribe solo el número, por ejemplo " + ("1250" if whole else "12.5")
    if value < 0:
        return "no puede ser negativo"
    if value > 1e9:
        return "es demasiado grande"
    return "es un conteo: va sin puntos ni decimales" if whole and value != int(value) else ""


def mistakes(item):
    """Números que el usuario puede corregir, todos de una vez."""
    found = [(name, wrong(item[k])) for k, name in NUMBERS.items()]
    found += [(f"{WINDOWS[i]} · {k}", wrong(v, METRICS.get(k, False))) for i, m in enumerate(item["results"]) for k, v in m.items()]
    found += [(f"Escena {n} · {name}", wrong(s[k])) for n, s in enumerate(item["scenes"], 1) if s["kind"] == "ambiente"
              for k, name in (("from", "Desde"), ("to", "Hasta"))]
    return [f"{name}: {why}" for name, why in found if why]


# ---------- base ----------

def home():
    """Dónde viven las fichas. También lo usa el editor de Reels, que solo lee."""
    return Path.home() / ".reels-studio" / "aop.sqlite"


@contextmanager
def base(db, write=False, create=False, guest=False):
    """Siempre cierra: en Windows, un archivo abierto no se puede mover. Una base que falta no reaparece vacía.
    guest: quien solo mira (el editor) no la toca ni para terminar una escritura que quedó a medias."""
    if not create and not db.is_file():
        raise sqlite3.OperationalError("no existe el archivo")
    con = sqlite3.connect(db.absolute().as_uri() + "?mode=ro" if guest else db, uri=guest, isolation_level=None, timeout=5)
    con.text_factory = lambda b: b.decode("utf-8", "surrogateescape")  # un byte dañado en una ficha no impide leer ni copiar las demás
    try:
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield con
        if write:  # al leer sobra, y en una base dañada fallaría después de haber rescatado lo legible
            con.execute("COMMIT")
    except UnicodeDecodeError:  # el daño está en la estructura, y hasta el mensaje de SQLite trae bytes que no son texto
        raise sqlite3.DatabaseError("malformed") from None
    finally:
        con.close()  # sin COMMIT, cerrar deshace todo


def broken(e):
    return "malformed" in str(e) or "not a database" in str(e)


def why(e):
    """Qué decirle al usuario cuando falla el disco o la base."""
    s = str(e)
    if "locked" in s or "busy" in s:
        return "Otra ventana está guardando. Espera unos segundos y vuelve a intentarlo."
    if "full" in s or getattr(e, "errno", 0) == 28:
        return "No hay espacio en el disco. Libera espacio y vuelve a intentarlo."
    if broken(e):
        return "El archivo de fichas está dañado. Descarga lo que estés escribiendo y recarga la página para recuperarlo."
    return f"No pude usar {'el archivo de fichas' if isinstance(e, sqlite3.Error) else 'un archivo'} ({s})."


def rows(con):
    """(id, rev, data), la guardada más reciente primero. Con una base dañada, salta lo que no se lee."""
    try:
        return con.execute("SELECT id, rev, data FROM reels ORDER BY rowid DESC").fetchall()
    except sqlite3.DatabaseError:
        out = []
    try:
        top = con.execute("SELECT max(rowid) FROM reels").fetchone()[0] or 0
    except sqlite3.DatabaseError:
        top = 20000
    for k in (top, *range(min(top - 1, 100000), 0, -1)):  # un número dañado puede ser de billones: no recorrerlos
        try:
            out += con.execute("SELECT id, rev, data FROM reels WHERE rowid=?", (k,)).fetchall()
        except sqlite3.DatabaseError:
            continue
    return out


def integer(value):
    """El número guardado en una fila. Un disco dañado puede devolver cualquier otra cosa en su lugar."""
    return value if type(value) is int else 0


def read(key, rev, data):
    """Una fila hecha ficha v2. Manda la fila, no lo que diga su texto. Lanza ValueError si no se puede abrir."""
    try:
        if isinstance(data, bytes):  # el daño puede estar solo en la marca que dice que esto es texto
            data = data.decode()
        item = loads(data)
        data.encode()  # falla si traía bytes que no son texto
    except (ValueError, TypeError, RecursionError):
        raise ValueError("el contenido está dañado") from None
    return upgrade({**item, "id": key, "rev": integer(rev)} if isinstance(item, dict) else item)


def projects(db):
    """(fichas, dañadas, aprobaciones vigentes por id, ids que la v1 tenía aprobadas)."""
    items, damaged, approvals, renew = [], [], {}, []
    with base(db) as con:
        found = rows(con)
        try:
            approved = dict(con.execute("SELECT id, data FROM aprobaciones"))
        except sqlite3.DatabaseError:
            approved = {}
    for key, rev, data in found:
        try:
            item = read(key, rev, data)
        except ValueError as e:
            damaged.append(dict(id=str(key), rev=integer(rev), why=str(e), raw=data if isinstance(data, str) else repr(data)))
            continue
        items.append(item)
        if done := valid(approved.get(key), item):
            approvals[key] = done
        elif loads(data).get("approved") is True:  # solo lo trae una ficha v1
            renew.append(key)
    return items, damaged, approvals, renew


def valid(data, item):
    """La aprobación guardada, si es de este mismo guion."""
    try:
        done = json.loads(data) if data else None
        return done if done and done["editorial"] == editorial(item) else None
    except (ValueError, KeyError, TypeError):
        return None


def get(con, key):
    """(ficha, aprobación vigente o None) tal como está guardada ahora."""
    row = con.execute("SELECT rev, data FROM reels WHERE id=?", (key,)).fetchone()
    if not row:
        raise Rechazo("Esta ficha ya no está guardada.", 404)
    try:
        item = read(key, *row)
    except ValueError as e:
        raise Rechazo(f"La ficha guardada no se puede abrir: {e}.") from None
    done = con.execute("SELECT data FROM aprobaciones WHERE id=?", (key,)).fetchone()
    return item, valid(done and done[0], item)


def conflict(rev, current, approval=None):
    return Rechazo("Otra ventana guardó cambios en esta ficha. Lo que escribiste sigue aquí.", 409, rev=rev, current=current, approval=approval)


def put(con, key, rev, data):
    """Escribe una ficha y devuelve su aprobación si sigue vigente. La que reemplaza queda en el historial, protegida
    si era la original v1, no se podía abrir o estuvo aprobada."""
    row = con.execute("SELECT data FROM reels WHERE id=?", (key,)).fetchone()
    try:
        current, approval = get(con, key)
    except Rechazo:
        current = approval = None
    con.execute("INSERT OR REPLACE INTO reels VALUES (?,?,?)", (key, rev, data))
    pin = 1 if row and (not current or loads(row[0])["version"] != VERSION) else 0
    now = approval if approval and approval["editorial"] == editorial(read(key, rev, data)) else None
    if not now:
        con.execute("DELETE FROM aprobaciones WHERE id=?", (key,))  # no revive aunque se vuelva al texto anterior
        pin = pin or (2 if approval else 0)
    if pin:
        con.execute("UPDATE historial SET fija=? WHERE n=(SELECT max(n) FROM historial WHERE id=?)", (pin, key))
    return now


def save(db, item):
    """Guarda si nadie guardó antes. Devuelve (ficha, aprobación vigente o None)."""
    try:
        item = upgrade(item)
    except ValueError as e:
        raise Rechazo(f"No se guardó: {e}.") from None
    if found := mistakes(item):
        raise Rechazo("No se guardó. Corrige:\n" + "\n".join(found))
    key = item["id"]
    with base(db, True) as con:
        row = con.execute("SELECT rev FROM reels WHERE id=?", (key,)).fetchone()
        current = approval = None
        if row:
            try:
                current, approval = get(con, key)
            except Rechazo:
                pass
        if current and content(current) == content(item):  # nada nuevo, o sí se guardó y la respuesta no llegó
            return current, approval
        rev = integer(row[0]) if row else item["rev"]
        if rev != item["rev"]:
            raise conflict(rev, current, approval)
        item["rev"] = rev + 1
        now = put(con, key, item["rev"], json.dumps(item, allow_nan=False))
        for kind, limit in ((0, HISTORY), (2, APPROVED)):
            con.execute("DELETE FROM historial WHERE id=? AND fija=? AND n NOT IN "
                        "(SELECT n FROM historial WHERE id=? AND fija=? ORDER BY n DESC LIMIT ?)", (key, kind, key, kind, limit))
    return item, now


def history(db, key):
    """Versiones anteriores, la más nueva primero, ya convertidas para verse en pantalla."""
    out = []
    with base(db) as con:
        found = con.execute("SELECT n, rev, data, cambiada, fija FROM historial WHERE id=? ORDER BY n DESC", (key,)).fetchall()
    for n, rev, data, when, pin in found:
        entry = dict(n=n, rev=integer(rev), when=when, pin=integer(pin))
        try:
            out.append(dict(entry, item=read(key, rev, data)))
        except ValueError as e:
            out.append(dict(entry, item=None, why=str(e), raw=str(data)))
    return out


def keep(db, key, n, on):
    """Marca una versión para que la rotación no la borre."""
    with base(db, True) as con:
        con.execute("UPDATE historial SET fija=(fija & 2) | ? WHERE id=? AND n=?", (1 if on else 0, key, n))


# ---------- copias ----------

def folder(db):
    place = db.parent / "copias"
    place.mkdir(mode=0o700, exist_ok=True)
    return place


def free(place, name):
    """Un nombre que no pise nada, aunque haya dos en el mismo segundo."""
    n, target = 1, place / f"{name}.sqlite"
    while target.exists():
        n, target = n + 1, place / f"{name}-{n}.sqlite"
    return target


def stamp():
    return time.strftime("%Y%m%d-%H%M%S")


def saved(db, *kinds):
    """Copias por fecha, la última al final. Se llaman aop-AAAAMMDD-HHMMSS-motivo.sqlite"""
    files = sorted((db.parent / "copias").glob("aop-????????-??????-*.sqlite"), key=lambda f: f.stem)
    return [f for f in files if not kinds or f.stem.split("-")[3] in kinds]


def aside(db):
    """Las bases que se cambiaron al recuperar. Con su diario al lado no se abren: SQLite las modificaría."""
    return [f for f in (db.parent / "copias").glob("apartada-????????-??????*.sqlite") if not f.with_name(f.name + "-journal").exists()]


def count(path, whole=False):
    """Cuántas fichas trae una copia; None si no se puede leer. Con whole la revisa entera."""
    try:
        with base(path) as con:
            if whole and con.execute("PRAGMA integrity_check(1)").fetchone()[0] != "ok":
                return None
            return con.execute("SELECT count(*) FROM reels").fetchone()[0]
    except sqlite3.DatabaseError:
        return None


def copies(db):
    """Las que sirven para recuperar, la más nueva primero. Incluye las apartadas: recuperar tiene vuelta atrás."""
    found = [(f.stem.split("-", 1)[1], f) for f in saved(db) + aside(db)]
    return [dict(file=f.name, when=when[:15], aside=f.name.startswith("apartada"), count=n) for when, f in sorted(found, reverse=True) if (n := count(f, True))]


def duplicate(source, target):
    """Copia consistente aunque otra ventana esté guardando, y comprobada antes de darle su nombre."""
    part = free(target.parent, f"parcial-{os.getpid()}-{time.monotonic_ns()}")
    q = "SELECT id, rev, data FROM reels ORDER BY id"
    try:
        with base(source) as a:
            original = a.execute(q).fetchall()  # leer antes fija el momento que se copia
            b = sqlite3.connect(part)
            b.text_factory = a.text_factory
            try:
                a.backup(b)
                if b.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or b.execute(q).fetchall() != original:
                    raise sqlite3.DatabaseError("la copia no salió igual")
            finally:
                b.close()
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)


def copy(db, reason):
    target = free(folder(db), f"aop-{stamp()}-{reason}")
    duplicate(db, target)
    return target


def age(f):
    return abs(time.time() - time.mktime(time.strptime(f.name[4:19], "%Y%m%d-%H%M%S")))


@alone
def guard(db):
    """Copia automática. Devuelve None o un aviso; que falle no impide guardar."""
    try:
        have = count(db)
        last = next((n for f in reversed(saved(db, "diaria", "revisada")) if (n := count(f)) is not None), 0)
        if have is not None and have < last:  # el taller no borra fichas: no pisar copias que traen más
            return dict(kind="menos", copies=copies(db), text=f"Aquí hay {have} fichas y tu última copia tiene {last}. "
                        "No reemplacé ninguna copia. Si te faltan fichas, recupéralas.")
        if not have or any(age(f) < EVERY for f in saved(db)):
            return None
        made = copy(db, "diaria")
        daily = saved(db, "diaria")
        stay = [made, *list({f.name[4:12]: f for f in daily}.values())[-DAYS:]]  # la recién hecha, aunque el reloj se haya atrasado
        for f in [f for f in daily if f not in stay] + list(folder(db).glob("parcial-*")):
            try:
                if f in daily or time.time() - f.stat().st_mtime > 86400:  # las parciales son de un apagón
                    f.unlink()
            except OSError:
                pass  # en uso en Windows: se borrará en la próxima
    except (sqlite3.DatabaseError, OSError, ValueError) as e:
        return dict(kind="copia", text="No pude hacer la copia de seguridad. " + why(e))


def build(db):
    with base(db, True, create=True) as con:
        if con.execute("PRAGMA user_version").fetchone()[0] < VERSION:
            for s in SCHEMA:
                con.execute(s)


@alone
def prepare(db):
    """Crea, revisa y actualiza la base. Devuelve None o {kind, text} si no se puede guardar. Nunca la reemplaza."""
    damaged = dict(kind="danada", text="El archivo de fichas está dañado o vacío, o no se puede leer. No lo toqué. Elige una copia para recuperarlas; "
                   "las que todavía se pueden abrir y son más nuevas que la copia se conservan.")
    try:
        db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        ready = db.with_name(db.name + ".lista")
        if not db.exists() and ready.exists():
            os.replace(ready, db)  # se apagó justo al recuperar: ya estaba completa
        if not db.exists():
            if saved(db) or aside(db):
                return dict(kind="falta", text="No encuentro tus fichas, pero hay copias guardadas. Elige una para recuperarlas." if copies(db) else
                            "No encuentro tus fichas, y las copias que hay en la carpeta copias no se pueden leer. No las toqué.")
            build(db)
            return None
        with base(db) as con:
            parts = dict(con.execute("SELECT name, sql FROM sqlite_master"))
            version = con.execute("PRAGMA user_version").fetchone()[0]
            fine = con.execute("PRAGMA integrity_check(1)").fetchone()[0] == "ok"
            if version == VERSION and not {SCHEMA[0].replace("IF NOT EXISTS ", ""), *SCHEMA[1:-1]} <= set(parts.values()):
                fine = False  # integrity_check no nota una columna o un disparador alterados
        if version > VERSION:
            return dict(kind="nueva", text="Tus fichas ya se abrieron con una versión más nueva del taller. Actualiza este programa. No cambié nada.")
        if not fine or "reels" not in parts:
            return damaged
        if version < VERSION:
            with base(db, True) as con:  # con el candado puesto nadie guarda entre la copia y el cambio
                if con.execute("PRAGMA user_version").fetchone()[0] < VERSION:
                    copy(db, "original")
                    for s in SCHEMA:
                        con.execute(s)
    except (sqlite3.DatabaseError, OSError) as e:
        return damaged if broken(e) or "disk I/O" in str(e) else dict(kind="espera", text="No cambié tus fichas, pero por ahora no puedo guardar. " + why(e))


def legible(db):
    """Las filas de una base dañada que todavía se pueden abrir, la guardada más reciente al final."""
    out = []
    try:
        with base(db) as con:
            found = rows(con)
    except (sqlite3.DatabaseError, OSError):
        return out
    for key, rev, data in reversed(found):
        try:
            read(key, rev, data)
        except ValueError:
            continue
        out.append((key, integer(rev), data.decode() if isinstance(data, bytes) else data))
    return out


@alone
def recover(db, name, damaged=False):
    """Pone una copia, o una base vacía si name es '', en lugar de la actual. La actual se aparta en copias/, no se borra.
    Si estaba dañada no habrá vuelta atrás: conserva lo que aún se lee y es más nuevo que la copia, y retira las aprobaciones.
    Con name None no cambia nada: el usuario revisó y así está bien."""
    if name and name not in {c["file"] for c in copies(db)}:
        raise Rechazo("Esa copia ya no está o no se puede leer. Elige otra.")
    place = folder(db)
    try:
        if name is not None:
            swap(db, place, name, legible(db) if name and damaged else None)
    except (sqlite3.DatabaseError, OSError) as e:
        raise Rechazo(why(e), 503) from None
    try:
        for f in saved(db, "diaria", "revisada"):  # las de hoy podrían traer más fichas: que la rotación no las borre
            if f.name[4:12] >= time.strftime("%Y%m%d"):
                os.replace(f, free(place, f.name[:20] + "anterior"))
        copy(db, "revisada")
    except (sqlite3.DatabaseError, OSError) as e:
        if name is None:  # si no, las fichas ya están en su lugar: guard volverá a intentar la copia y avisará
            raise Rechazo(why(e), 503) from None


def swap(db, place, name, readable):
    work, ready = free(place, f"parcial-{os.getpid()}-{time.monotonic_ns()}"), db.with_name(db.name + ".lista")
    try:
        if name:
            duplicate(place / name, work)
        build(work)
        with base(work, True) as con:
            have = {key: integer(rev) for key, rev in con.execute("SELECT id, rev FROM reels")}
            for key, rev, data in readable or ():
                if rev > have.get(key, -1):
                    put(con, key, rev, data)
            if readable is not None:  # no se sabe cuáles se retiraron o cambiaron después de la copia
                con.execute("DELETE FROM aprobaciones")
            # la hora no se repite aunque se recupere varias veces: ninguna ventana abierta confunde estas revisiones con las que ya vio
            con.execute("UPDATE reels SET rev = ?", (time.time_ns() // 10**6,))
            # la primera versión del taller compara también la que va dentro del texto
            con.execute("UPDATE reels SET data = json_set(data, '$.rev', rev) WHERE CASE WHEN json_valid(data) THEN json_extract(data, '$.version') = 1 END")
        os.replace(work, ready)  # con este nombre ya está completa
    finally:
        work.unlink(missing_ok=True)
    old, moved = free(place, f"apartada-{stamp()}"), []
    try:
        # juntas: sin su -journal SQLite no podría repararla, y junto a otra base la mezclaría
        for end in ("-journal", "-wal", "-shm", ""):
            if (part := db.with_name(db.name + end)).exists():
                os.replace(part, old.with_name(old.name + end))
                moved.append(end)
        os.replace(ready, db)
    except OSError:
        for end in moved:
            os.replace(old.with_name(old.name + end), db.with_name(db.name + end))
        ready.unlink(missing_ok=True)
        raise Rechazo("No pude cambiar el archivo. Cierra las otras ventanas del taller y vuelve a intentarlo. No cambié nada.", 503) from None
