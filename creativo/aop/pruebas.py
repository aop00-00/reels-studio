"""Pruebas con carpetas temporales y videos sintéticos. No tocan ~/.reels-studio ni requieren videos personales.
Necesitan FFmpeg; las de navegador, además, Playwright con Chromium."""
import http.client
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from threading import Barrier, Thread
from unittest import mock

import estudio as app
import fichas
import material
from fichas import Rechazo

WORDS = [dict(t=f"voz{k}", i=round(k + .1, 3), f=round(k + .9, 3)) for k in range(10)]  # de 0.1 a 9.9 s en un video de 12 s
MEDIA = tempfile.TemporaryDirectory()
unittest.addModuleCleanup(MEDIA.cleanup)


def video(name="toma.mp4", *extra, image=12, sound=12):
    """Un video sintético que se genera una sola vez."""
    out = Path(MEDIA.name) / name
    if not out.exists():
        if not shutil.which("ffmpeg"):
            raise unittest.SkipTest("falta FFmpeg")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=size=160x90:rate=30:duration={image}", "-f", "lavfi", "-i",
                        f"sine=duration={sound}", "-pix_fmt", "yuv420p", *extra, str(out)], check=True)
    return out


def speech(a, b, words=WORDS, **k):
    said = " ".join(w["t"] for w in words[a:b + 1])
    return dict(id=f"v{a}-{b}", kind="voz", text="Lo que diré", shot="Cara", reason="Gancho", sound="voz", ready=True, clip="toma.mp4",
                start=str(a), end=str(b), said=said) | {"from": "", "to": ""} | k


def quiet(a, b, **k):
    return dict(id=f"a{a}-{b}".replace(".", "-"), kind="ambiente", text="", shot="Mar", reason="Respirar", sound="olas", ready=True, clip="toma.mp4",
                start="", end="", said="") | {"from": a, "to": b} | k


def sheet(*scenes, **k):
    return dict(id="f1", rev=0, version=2, title="Título", template="reflection", format="vertical", pillar="fitness", duration=43,
                distribution="Trial", source="demo", results=[{}, {}, {}], scenes=list(scenes)) | k


def old(key="v1", **k):
    """Una ficha como las guardaba la primera versión del taller."""
    return dict(id=key, rev=2, version=1, title="Año nuevo", template="reflection", format="vertical", pillar="fitness", duration=43, source="demo",
                distribution="Trial", approved=True, signature='[[{"clip":"toma.mp4","inicio":0.1,"fin":1.9},"voz0 voz1"]]', results=[{}, {}, {}],
                extra="se conserva", scenes=[dict(text="x", shot="x", reason="x", sound="voz", ready=True, clip="toma.mp4", start="0", end="1")]) | k


def query(db, sql="SELECT id, rev, data FROM reels ORDER BY id", *values):
    con = sqlite3.connect(db)
    try:
        with con:
            return con.execute(sql, values).fetchall()
    finally:
        con.close()


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "José Ñu #1 100%"  # nombres así pasan en Windows
        self.root = self.home / "proyectos"
        self.db = self.home / "taller" / "aop.sqlite"
        self.project = self.root / "demo"
        for name in ("original", "trabajo"):
            (self.project / name).mkdir(parents=True)
        self.plan = self.project / "plan.json"
        self.plan.write_text('{"original":true}')

    def film(self, source=None, words=WORDS, name="toma.mp4"):
        shutil.copy(source or video(), self.project / "original" / name)
        self.talk(words, name)
        return self.project / "original" / name

    def talk(self, words, name="toma.mp4"):
        (self.project / "trabajo" / (Path(name).stem + ".palabras.json")).write_text(json.dumps(words), encoding="utf-8")

    def refuse(self, text, work, *args, code=None, **k):
        with self.assertRaises(Rechazo) as e:
            work(*args, **k)
        self.assertIn(text, str(e.exception))
        if code:
            self.assertEqual(e.exception.code, code)
        return e.exception.datos

    def before(self, *items):
        """Deja en el disco una base de la primera versión."""
        self.db.parent.mkdir(exist_ok=True)
        query(self.db, "CREATE TABLE reels(id TEXT PRIMARY KEY, rev INTEGER, data TEXT)")
        for x in items:
            query(self.db, "INSERT INTO reels VALUES (?,?,?)", x["id"], x["rev"], json.dumps(x))
        return query(self.db)


class Fichas(Base):
    """A05, A04 y A10: nada se pierde y una ficha mala no estorba a las demás."""

    def test_migrar(self):
        rows = self.before(old(), old("minima", scenes=[], approved=False), old("medio", results=[{"Guardados": 250.5}, {}, {}]))
        self.assertIsNone(fichas.prepare(self.db))
        self.assertEqual(query(self.db), rows)  # ni un byte distinto
        self.assertEqual(query(self.db, "PRAGMA user_version"), [(2,)])
        copy, = (self.db.parent / "copias").iterdir()
        self.assertEqual(query(copy), rows)
        self.assertIsNone(fichas.prepare(self.db))
        self.assertEqual(len(list((self.db.parent / "copias").iterdir())), 1)
        items, damaged, approvals, renew = fichas.projects(self.db)
        self.assertEqual((len(items), damaged, approvals, sorted(renew)), (3, [], {}, ["medio", "v1"]))
        x = next(i for i in items if i["id"] == "v1")
        self.assertEqual((x["extra"], x["scenes"][0]["said"], x["scenes"][0]["kind"]), ("se conserva", "voz0 voz1", "voz"))
        self.assertNotIn("approved", x)
        x = next(i for i in items if i["id"] == "medio")  # abre completa y se corrige al guardar
        self.refuse("24 h · Guardados: es un conteo", fichas.save, self.db, x)

    def test_migrar_sin_espacio(self):
        rows = self.before(old())
        for broken in (mock.patch.object(fichas.os, "replace", side_effect=OSError(28, "No space left on device")),
                       mock.patch.object(fichas, "SCHEMA", (*fichas.SCHEMA[:3], "ESTO FALLA"))):
            with broken:
                self.assertEqual(fichas.prepare(self.db)["kind"], "espera")
            self.assertEqual(query(self.db), rows)
            self.assertEqual(query(self.db, "PRAGMA user_version"), [(0,)])
            self.assertEqual(len(query(self.db, "SELECT name FROM sqlite_master WHERE type='table'")), 1)
            self.assertEqual(list((self.db.parent / "copias").glob("parcial-*")), [])
        self.assertIsNone(fichas.prepare(self.db))

    def test_migrar_con_apagon(self):
        rows = self.before(old())
        code = ("import os, sys; sys.path.insert(0, sys.argv[1]); import fichas; from pathlib import Path\n"
                "class S(tuple):\n def __iter__(self):\n  yield from tuple.__iter__(self); os._exit(9)\n"
                "fichas.SCHEMA = S(fichas.SCHEMA); fichas.prepare(Path(sys.argv[2]))")
        done = subprocess.run([sys.executable, "-B", "-c", code, str(app.HERE), str(self.db)])
        self.assertEqual(done.returncode, 9)
        self.assertEqual(query(self.db), rows)
        self.assertEqual(query(self.db, "PRAGMA user_version"), [(0,)])
        self.assertIsNone(fichas.prepare(self.db))

    def test_dos_pestanas_al_abrir(self):
        self.before(*(old(f"k{n}", title="x" * 5000) for n in range(50)))
        out, wall = [], Barrier(4)

        def tab():
            wall.wait()
            out.append(fichas.prepare(self.db))
        run = [Thread(target=tab) for _ in range(4)]
        [t.start() for t in run], [t.join() for t in run]
        self.assertEqual(out, [None] * 4)
        self.assertEqual(len(fichas.saved(self.db)), 1)

    def test_base_perdida_o_danada(self):
        fichas.prepare(self.db)
        for n in range(60):
            fichas.save(self.db, sheet(id=f"k{n}", idea="texto " * 700))
        fichas.copy(self.db, "diaria")
        good = self.db.read_bytes()
        page = bytearray(good)
        middle = len(page) // 8192 * 4096
        page[middle:middle + 4096] = os.urandom(4096)
        future = self.home / "futura.sqlite"
        shutil.copy(self.db, future)
        query(future, "PRAGMA user_version = 9")
        for content, kind in ((b"", "danada"), (b"no es una base " * 500, "danada"), (bytes(page), "danada"), (future.read_bytes(), "nueva")):
            self.db.write_bytes(content)
            self.assertEqual(fichas.prepare(self.db)["kind"], kind)
            self.assertEqual(self.db.read_bytes(), content)  # nunca la toca
        for at in range(4096 * 9, len(good) - 4096, 4096 * 5):  # lo que se lee, se sigue viendo
            self.db.write_bytes(good[:at] + bytes(4096) + good[at + 4096:])
            self.assertGreaterEqual(len(fichas.projects(self.db)[0]), 45)
        self.db.unlink()
        self.assertEqual(fichas.prepare(self.db)["kind"], "falta")
        (self.db.parent / "copias" / fichas.copies(self.db)[0]["file"]).write_bytes(b"tampoco se lee")
        self.assertIn("no se pueden leer", fichas.prepare(self.db)["text"])
        self.assertFalse(self.db.exists())

    def test_indice_danado(self):
        fichas.prepare(self.db)
        for n in range(6):
            fichas.save(self.db, sheet(id=f"ficha{n}"))
        page = query(self.db, "SELECT rootpage FROM sqlite_master WHERE name='sqlite_autoindex_reels_1'")[0][0]
        raw, at = bytearray(self.db.read_bytes()), (page - 1) * 4096
        raw[at:at + 4096] = raw[at:at + 4096].replace(b"ficha3", b"fichaX")
        self.db.write_bytes(raw)
        self.assertEqual(fichas.prepare(self.db)["kind"], "danada")

    def test_columna_danada(self):
        for n, (name, damaged) in enumerate(((b"rev INTEGER, data TEXT,", b"Xev INTEGER, data TEXT,"), (b"cambiada TEXT", b"Xambiada TEXT"),
                                             (b"aprobaciones(id TEXT PRIMARY KEY, data", b"aprobaciones(id TEXT PRIMARY KEY, Xata"),
                                             (b"CREATE INDEX", b"CREATE \xd4NDEX"), (b"SELECT id, rev, data FROM reels WHERE id = NEW.id", b"SELECT id, rev, data FROM reels WHERE id < NEW.id"))):
            with self.subTest(name):
                self.db = self.home / str(n) / "aop.sqlite"
                fichas.prepare(self.db)
                fichas.save(self.db, sheet())
                fichas.copy(self.db, "diaria")
                raw = self.db.read_bytes()
                self.assertEqual(raw.count(name), 1)
                self.db.write_bytes(raw.replace(name, damaged))
                self.assertEqual(fichas.prepare(self.db)["kind"], "danada")
                fichas.recover(self.db, fichas.copies(self.db)[0]["file"], True)
                self.assertIsNone(fichas.prepare(self.db))

    def test_byte_que_no_es_texto(self):
        """Un bit cambiado en una ficha: SQLite da la base por buena. Ni desaparece sin aviso ni detiene a las demás."""
        for first in (True, False):
            with self.subTest(v1=first):
                if first:
                    self.before(old("a", idea="una idea"), old("b"))
                else:
                    [f.unlink() for f in fichas.saved(self.db)]
                    self.db.unlink()
                    fichas.prepare(self.db)
                    fichas.save(self.db, sheet(id="a", idea="una idea"))
                    fichas.save(self.db, sheet(id="b"))
                raw = bytearray(self.db.read_bytes())
                raw[raw.rindex(b"una idea")] ^= 0x80
                self.db.write_bytes(raw)
                self.assertIsNone(fichas.prepare(self.db))
                self.assertIsNone(fichas.guard(self.db))
                items, damaged, _, _ = fichas.projects(self.db)
                self.assertEqual(([x["id"] for x in items], [x["id"] for x in damaged]), (["b"], ["a"]))
                self.assertEqual([c["count"] for c in fichas.copies(self.db)], [2])
                fichas.save(self.db, sheet(id="a", rev=damaged[0]["rev"], idea="otra vez"))
                self.assertEqual([(v["pin"], v["item"]) for v in fichas.history(self.db, "a")], [(1, None)])

    def test_recuperar_y_arrepentirse(self):
        """Ida y vuelta entre copias, con un guardado en cada lado: la otra ventana nunca ve su número en un guion distinto."""
        fichas.prepare(self.db)
        x, _ = fichas.save(self.db, sheet())
        fichas.copy(self.db, "diaria")
        fichas.save(self.db, {**x, "idea": "la buena"})
        fichas.recover(self.db, fichas.copies(self.db)[0]["file"])
        seen, _ = fichas.save(self.db, {**fichas.projects(self.db)[0][0], "idea": "sobre la equivocada"})
        fichas.recover(self.db, next(c["file"] for c in fichas.copies(self.db) if c["aside"]))
        self.assertEqual(fichas.projects(self.db)[0][0]["idea"], "la buena")
        self.refuse("Otra ventana", fichas.save, self.db, {**seen, "idea": "encima"}, code=409)
        self.refuse("Otra ventana", material.approve, self.db, self.root, "f1", seen["rev"], code=409)

    def test_recuperar_conserva_lo_legible(self):
        """Lo que se podía abrir antes de recuperar una base dañada se puede abrir después."""
        fichas.prepare(self.db)
        x, _ = fichas.save(self.db, sheet(id="a", idea="vieja"))
        fichas.save(self.db, sheet(id="igual"))
        fichas.copy(self.db, "diaria")
        fichas.save(self.db, {**x, "idea": "nueva"})
        fichas.save(self.db, sheet(id="despues"))
        query(self.db, "INSERT INTO reels VALUES ('rota', 9, '{')")
        page = query(self.db, "SELECT rootpage FROM sqlite_master WHERE name='historial_id'")[0][0]
        raw = bytearray(self.db.read_bytes())
        raw[(page - 1) * 4096:page * 4096] = bytes(4096)
        self.db.write_bytes(raw)
        self.assertEqual(fichas.prepare(self.db)["kind"], "danada")
        name = next(c["file"] for c in fichas.copies(self.db))
        fichas.recover(self.db, name, True)
        self.assertIsNone(fichas.prepare(self.db))
        items = {x["id"]: x["idea"] for x in fichas.projects(self.db)[0]}
        self.assertEqual((items["a"], sorted(items)), ("nueva", ["a", "despues", "igual"]))
        self.assertEqual([v["item"]["idea"] for v in fichas.history(self.db, "a")], ["vieja"])  # la de la copia tampoco se pierde
        self.assertEqual(fichas.history(self.db, "igual"), [])  # solo pasa lo que es más nuevo
        fichas.recover(self.db, name.replace("diaria", "anterior"))  # con la base sana, la copia manda
        self.assertEqual({x["id"]: x["idea"] for x in fichas.projects(self.db)[0]}["a"], "vieja")

    def test_dano_que_cambia_el_tipo(self):
        """SQLite da por buenos números y textos que ya no lo son: todo tiene que poder llegar a la pantalla."""
        fichas.prepare(self.db)
        for key in ("a", "b", "c", "d"):
            fichas.save(self.db, sheet(id=key))
            fichas.save(self.db, sheet(id=key, rev=1, idea="otra"))
        for sql in ("UPDATE reels SET data = CAST(data AS BLOB) WHERE id='a'", "UPDATE reels SET rev = x'ff', data = x'ff00' WHERE id='b'",
                    "UPDATE reels SET rev = x'ff' WHERE id='c'", "UPDATE historial SET rev = x'ff', cambiada = x'ff', fija = 'x' WHERE id='d'"):
            query(self.db, sql)
        self.assertIsNone(fichas.prepare(self.db))
        items, damaged, _, _ = fichas.projects(self.db)
        self.assertEqual(({x["id"]: x["rev"] for x in items}, [(x["id"], x["rev"]) for x in damaged]), ({"a": 2, "c": 0, "d": 2}, [("b", 0)]))
        self.assertEqual([(v["rev"], v["pin"]) for v in fichas.history(self.db, "d")], [(0, 0)])
        for key, rev in (("a", 2), ("b", 0), ("c", 0)):
            self.assertEqual(fichas.save(self.db, sheet(id=key, rev=rev, idea="sigue"))[0]["rev"], rev + 1)

    def test_volver_a_la_primera_version(self):
        self.before(old("a", idea="ñandú 🎬"), old("b"))
        fichas.prepare(self.db)
        fichas.recover(self.db, fichas.copies(self.db)[0]["file"])
        for _, rev, data in query(self.db):
            self.assertEqual(json.loads(data)["rev"], rev)  # así decide la primera versión si puede guardar
        self.assertEqual(fichas.projects(self.db)[0][-1]["idea"], "ñandú 🎬")

    def test_recuperar(self):
        """Con el diario pendiente de la base vieja al lado: SQLite lo aplicaría sobre la copia y mezclaría los datos."""
        fichas.prepare(self.db)
        for n in range(40):
            fichas.save(self.db, sheet(id=f"k{n}", idea="copia " * 700))
        fichas.copy(self.db, "diaria")
        rows, name = query(self.db, "SELECT id, data FROM reels ORDER BY id"), fichas.copies(self.db)[0]["file"]
        for n in range(40):
            fichas.save(self.db, sheet(id=f"k{n}", rev=1, idea="nueva " * 700))
        same = lambda: self.assertEqual(query(self.db, "SELECT id, data FROM reels ORDER BY id"), rows)
        code = ("import os, sqlite3, sys; con = sqlite3.connect(sys.argv[1], isolation_level=None); con.execute('PRAGMA cache_size=5')\n"
                "con.execute('BEGIN IMMEDIATE'); con.execute(\"UPDATE reels SET data = replace(data, 'nueva', 'mezcla')\"); os._exit(1)")
        subprocess.run([sys.executable, "-c", code, str(self.db)])
        self.assertTrue(self.db.with_name("aop.sqlite-journal").exists())
        fichas.recover(self.db, name)
        same()
        self.assertTrue(list((self.db.parent / "copias").glob("apartada-*.sqlite-journal")))
        self.assertTrue(list((self.db.parent / "copias").glob("*-anterior*.sqlite")))  # la de hoy ya no rota
        self.assertIsNone(fichas.prepare(self.db))
        self.assertIsNone(fichas.guard(self.db))
        self.refuse("ya no está", fichas.recover, self.db, "../aop.sqlite")
        fichas.recover(self.db, "")
        self.assertEqual(query(self.db), [])
        self.assertIsNone(fichas.guard(self.db))  # empezar de cero fue decisión del usuario
        fichas.recover(self.db, next(c["file"] for c in fichas.copies(self.db) if c["aside"]))  # y tiene vuelta atrás
        same()

    def test_recuperar_no_repite_revisiones(self):
        """Otra ventana sigue mostrando la revisión 2 de antes; la 2 de después sería otro guion."""
        fichas.prepare(self.db)
        x, _ = fichas.save(self.db, sheet())
        fichas.copy(self.db, "diaria")
        seen, _ = fichas.save(self.db, {**x, "idea": "lo que ve la otra ventana"})
        fichas.recover(self.db, fichas.copies(self.db)[0]["file"])
        now = fichas.projects(self.db)[0][0]
        fichas.save(self.db, {**now, "idea": "otra"})
        self.refuse("Otra ventana", fichas.save, self.db, {**seen, "idea": "encima"}, code=409)
        self.refuse("Otra ventana", material.approve, self.db, self.root, "f1", seen["rev"], code=409)

    def test_recuperar_sin_espacio_para_la_copia(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet())
        fichas.copy(self.db, "original")
        self.db.write_bytes(b"x" * 9000)
        with mock.patch.object(fichas, "copy", side_effect=OSError(28, "No space left on device")):
            fichas.recover(self.db, fichas.copies(self.db)[0]["file"])  # ya se recuperó: no decir que falló
            self.refuse("No hay espacio", fichas.recover, self.db, None, code=503)
        self.assertEqual(len(fichas.projects(self.db)[0]), 1)

    def test_apagon_al_recuperar(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet())
        fichas.copy(self.db, "diaria")
        os.replace(self.db, self.db.with_name("aop.sqlite.lista"))
        self.assertIsNone(fichas.prepare(self.db))
        self.assertEqual(len(fichas.projects(self.db)[0]), 1)

    def test_recuperar_ocupada(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet())
        fichas.copy(self.db, "diaria")
        fichas.save(self.db, sheet(rev=1, idea="nueva"))
        rows, real = query(self.db), os.replace
        for stuck in (self.db, self.db.with_name("aop.sqlite.lista")):
            def busy(a, b):  # así responde Windows si otra ventana la tiene abierta
                if Path(a) == stuck:
                    raise PermissionError(13, "en uso")
                real(a, b)
            with mock.patch.object(fichas.os, "replace", busy):
                self.refuse("No cambié nada", fichas.recover, self.db, fichas.copies(self.db)[0]["file"], code=503)
            self.assertEqual(query(self.db), rows)
            self.assertFalse(self.db.with_name("aop.sqlite.lista").exists())

    def test_copias(self):
        fichas.prepare(self.db)
        self.assertIsNone(fichas.guard(self.db))
        self.assertEqual(fichas.saved(self.db), [])  # sin fichas no hay qué copiar
        fichas.save(self.db, sheet())
        clock = [time.mktime((2026, 12, 1, 9, 0, 0, 0, 0, -1))]
        with mock.patch.object(fichas.time, "time", lambda: clock[0]), \
                mock.patch.object(fichas, "stamp", lambda: time.strftime("%Y%m%d-%H%M%S", time.localtime(clock[0]))):
            for _ in range(10):
                for _ in range(8):  # cada 15 minutos
                    self.assertIsNone(fichas.guard(self.db))
                    clock[0] += 900
                clock[0] += 86400 - 7200
            names = [f.name for f in fichas.saved(self.db)]
            self.assertEqual([n[4:12] for n in names], [f"202612{d:02}" for d in range(4, 11)])
            self.assertTrue(all(n[13:17] == "1030" for n in names), names)  # la última de cada día
            query(self.db, "DELETE FROM reels")  # como si otra versión hubiera creado una base vacía
            clock[0] += 86400
            self.assertEqual(fichas.guard(self.db)["kind"], "menos")
            self.assertEqual([f.name for f in fichas.saved(self.db)], names)
            fichas.recover(self.db, None)
            self.assertIsNone(fichas.guard(self.db))

    def test_copias_reloj_atrasado(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet())
        for d in range(1, 8):
            shutil.copy(self.db, fichas.folder(self.db) / f"aop-209901{d:02}-120000-diaria.sqlite")
        self.assertIsNone(fichas.guard(self.db))
        self.assertIn(time.strftime("aop-%Y%m%d"), [f.name[:12] for f in fichas.saved(self.db)])
        fichas.recover(self.db, None)
        self.assertEqual([f.name for f in fichas.saved(self.db, "diaria", "revisada") if f.name[4:8] == "2099"], [])

    def test_copias_con_problemas(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet())
        with mock.patch.object(fichas, "duplicate", side_effect=OSError(28, "No space left on device")):
            self.assertEqual(fichas.guard(self.db)["kind"], "copia")
        real = fichas.sqlite3.connect

        class Empty(sqlite3.Connection):
            def backup(self, target, **k):  # una copia que sale mal no llega a tener nombre de copia
                target.execute("CREATE TABLE reels(id TEXT PRIMARY KEY, rev INTEGER, data TEXT)")
                target.commit()
        with mock.patch.object(fichas.sqlite3, "connect", lambda *a, **k: real(*a, factory=Empty, **k)):
            self.assertEqual(fichas.guard(self.db)["kind"], "copia")
        self.assertEqual(list(fichas.folder(self.db).iterdir()), [])
        shutil.copy(self.db, fichas.folder(self.db) / "aop-20200101-120000-diaria.sqlite")
        for d in range(2, 10):
            shutil.copy(self.db, fichas.folder(self.db) / f"aop-202001{d:02}-120000-diaria.sqlite")
        with mock.patch.object(Path, "unlink", side_effect=PermissionError(13, "en uso")):
            with mock.patch.object(fichas, "duplicate", lambda a, b: shutil.copy(a, b)):
                self.assertIsNone(fichas.guard(self.db))  # la copia sí se hizo: no alarmar

    def test_copiar_mientras_guardan(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet())
        with fichas.base(self.db, True):
            t = Thread(target=fichas.copy, args=(self.db, "diaria"), daemon=True)
            t.start()
            t.join(10)
            self.assertFalse(t.is_alive(), "la copia se quedó esperando")
        self.assertEqual(len(fichas.copies(self.db)), 1)

    def test_historial(self):
        self.before(old())
        fichas.prepare(self.db)
        x = fichas.projects(self.db)[0][0]
        for n in range(60):
            x, _ = fichas.save(self.db, {**x, "idea": str(n)})
        past = fichas.history(self.db, "v1")
        self.assertEqual(len(past), 41)
        self.assertEqual(json.loads(query(self.db, "SELECT data FROM historial ORDER BY n")[0][0]), old())  # la original sigue
        self.assertEqual(past[0]["item"]["idea"], "58")
        fichas.keep(self.db, "v1", past[39]["n"], True)
        for n in range(45):
            x, _ = fichas.save(self.db, {**x, "idea": f"b{n}"})
        self.assertIn(past[39]["n"], [v["n"] for v in fichas.history(self.db, "v1")])
        back, _ = fichas.save(self.db, {**fichas.history(self.db, "v1")[3]["item"], "rev": x["rev"]})
        self.assertEqual(back["rev"], x["rev"] + 1)  # recuperar crea una revisión nueva
        self.assertEqual(fichas.history(self.db, "v1")[0]["item"]["idea"], "b44")
        n = fichas.history(self.db, "v1")[0]["n"]
        query(self.db, "UPDATE historial SET fija=2 WHERE n=?", n)
        for on, pin in ((True, 3), (False, 2)):  # conservar y soltar no borra que estuvo aprobada
            fichas.keep(self.db, "v1", n, on)
            self.assertEqual(fichas.history(self.db, "v1")[0]["pin"], pin)
        # lo que guarde una copia vieja del programa también queda en el historial
        query(self.db, "INSERT OR REPLACE INTO reels VALUES ('v1', 200, ?)", json.dumps(old(rev=200)))
        self.assertEqual(fichas.history(self.db, "v1")[0]["rev"], back["rev"])

    def test_conflicto(self):
        fichas.prepare(self.db)
        x, _ = fichas.save(self.db, sheet())
        out, wall = [], Barrier(4)

        def window(n):
            wall.wait()
            try:
                out.append(fichas.save(self.db, {**x, "idea": str(n)})[0]["rev"])
            except Rechazo as e:
                out.append(e.code)
        run = [Thread(target=window, args=(n,)) for n in range(4)]
        [t.start() for t in run], [t.join() for t in run]
        self.assertEqual(sorted(out), [2, 409, 409, 409])
        mine = {**x, "rev": 2, "idea": "se guardó y la respuesta se perdió"}
        fichas.save(self.db, mine)
        self.assertEqual(fichas.save(self.db, mine)[0]["rev"], 3)
        self.assertEqual(self.refuse("Otra ventana", fichas.save, self.db, {**x, "idea": "z"}, code=409)["current"]["idea"], mine["idea"])

    def test_ficha_danada(self):
        self.before(old())
        for key, data in (("a", "{roto"), ("b", "[]"), ("c", '{"version": 7}'), ("d", '{"version": 1, "scenes": 5}'), ("e", '{"version":1,"scenes":[{"text":8}]}'),
                          ("f", '{"version": 1}'), ("g", None), ("h", '{"version":1,"results":[{"Alcance":1e999},{},{}]}'),
                          ("i", '{"version":1,"real":1' + "0" * 400 + "}")):
            query(self.db, "INSERT INTO reels VALUES (?,1,?)", key, data)
        fichas.prepare(self.db)
        items, damaged, _, _ = fichas.projects(self.db)
        self.assertEqual(sorted(x["id"] for x in items), ["f", "v1"])
        self.assertEqual(sorted(x["id"] for x in damaged), ["a", "b", "c", "d", "e", "g", "h", "i"])
        x, _ = fichas.save(self.db, sheet(id="a", rev=1))  # guardar encima deja la ilegible en el historial
        self.assertEqual(fichas.history(self.db, "a")[0]["raw"], "{roto")
        self.assertEqual(fichas.history(self.db, "a")[0]["pin"], 1)

    def test_borrador_y_numeros(self):
        fichas.prepare(self.db)
        fichas.save(self.db, dict(id="vacia", rev=0, version=2))
        save = lambda **k: fichas.save(self.db, sheet(id="n" + str(len(query(self.db))), **k))
        for value, text in ((-4, "no puede ser negativo"), ("-4", "no puede ser negativo"), (250.5, "es un conteo"), ("2.000", "es un conteo"), ("4e", "escribe solo el número"), (1e12, "es demasiado grande")):
            self.refuse("24 h · Guardados: " + text, save, results=[{"Guardados": value}, {}, {}])
        for value in (True, [1], {"a": 1}, float("inf"), float("nan")):
            self.refuse("los resultados no se pueden leer", save, results=[{"Guardados": value}, {}, {}])
        self.refuse("Duración objetivo: no puede ser negativo", save, duration=-1)
        x, _ = save(results=[{"Promedio visto (s)": 4.5, "Guardados": 0, "Alcance": "", "Otra": 1.5}, {}, {}], real=12.5, duration="")
        self.assertEqual(x["results"][0], {"Promedio visto (s)": 4.5, "Guardados": 0, "Alcance": "", "Otra": 1.5})  # vacío no es cero
        self.refuse("identificador", fichas.save, self.db, sheet(id="../x"))
        self.refuse("Escena 1 · Desde", save, scenes=[quiet("0:04", 6)])
        save(scenes=[quiet("0:04", 6, kind="voz")])  # ya no hay campo donde corregirlo: no estorba

    def test_huella_de_todo(self):
        x = fichas.upgrade(sheet(speech(0, 1), speech(3, 4)))
        one, two = x["scenes"]
        others = [{**x, k: "otro"} for k in set(fichas.ITEM) - {"date", "distribution", "real", "lesson", "next"}]
        others += [{**x, "scenes": [{**one, k: "otro"}, two]} for k in fichas.SCENE] + [{**x, "scenes": [two, one]}]
        for y in others:
            self.assertNotEqual(fichas.editorial(y), fichas.editorial(x), y)
        self.assertEqual(fichas.editorial({**x, "duration": 43.0}), fichas.editorial(x))

    def test_v1_con_firma_rota(self):
        self.before(old(), old("rota", signature="{"), old("sin", signature=None))
        fichas.prepare(self.db)
        self.assertEqual((len(fichas.projects(self.db)[0]), fichas.projects(self.db)[1]), (3, []))

    def test_cada_dano_se_aparta(self):
        bad = {"campo": dict(title=5), "formato": dict(format="x"), "muchas": dict(scenes=[{}] * 101), "meses": dict(results=[{}]),
               "voz": dict(scenes=[dict(speech(0, 1), kind="x")]), "gemelas": dict(version=2, scenes=[speech(0, 1)] * 2), "nan": dict(otra=float("nan"))}
        self.before(old(), *(old(k, **v) for k, v in bad.items()))
        fichas.prepare(self.db)
        items, damaged, _, _ = fichas.projects(self.db)
        self.assertEqual(([x["id"] for x in items], sorted(x["id"] for x in damaged)), (["v1"], sorted(bad)))
        self.assertEqual(json.loads(next(x["raw"] for x in damaged if x["id"] == "campo")), old("campo", title=5))  # se puede descargar

    def test_aprobaciones_danadas(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet())
        query(self.db, "INSERT INTO aprobaciones VALUES ('f1', '{roto')")
        self.assertEqual((len(fichas.projects(self.db)[0]), fichas.projects(self.db)[2]), (1, {}))
        page = query(self.db, "SELECT rootpage FROM sqlite_master WHERE name='aprobaciones'")[0][0]
        raw = bytearray(self.db.read_bytes())
        raw[(page - 1) * 4096:page * 4096] = bytes(4096)
        self.db.write_bytes(raw)
        self.assertEqual((len(fichas.projects(self.db)[0]), fichas.projects(self.db)[2]), (1, {}))

    def test_final_danado(self):
        fichas.prepare(self.db)
        for n in range(60):
            fichas.save(self.db, sheet(id=f"k{n}", idea="texto " * 700))
        good = self.db.read_bytes()
        for at in range(4096 * 5, len(good), 4096):
            self.db.write_bytes(good[:at] + bytes(4096) + good[at + 4096:])
            try:
                query(self.db, "SELECT max(rowid) FROM reels")
            except sqlite3.DatabaseError:
                break
        self.assertGreaterEqual(len(fichas.projects(self.db)[0]), 45)

    def test_posicion_danada(self):
        """Un número interno enorme no deja al taller buscando para siempre."""
        fichas.prepare(self.db)
        for n in range(60):
            fichas.save(self.db, sheet(id=f"k{n}", idea="texto " * 700))
        query(self.db, "UPDATE reels SET rowid = 4372878839225 WHERE id = 'k59'")
        good = self.db.read_bytes()
        for at in range(4096 * 5, len(good), 4096):
            self.db.write_bytes(good[:at] + bytes(4096) + good[at + 4096:])
            try:
                if query(self.db, "SELECT max(rowid) FROM reels")[0][0] > 1e12:
                    query(self.db, "SELECT data FROM reels ORDER BY rowid DESC")
            except sqlite3.DatabaseError:
                if query(self.db, "SELECT max(rowid) FROM reels"):
                    break
        start = time.monotonic()
        found = [x["id"] for x in fichas.projects(self.db)[0]]
        self.assertGreaterEqual(len(found), 45)
        self.assertIn("k59", found)
        self.assertLess(time.monotonic() - start, 20)

    def test_revisiones_y_vecinas(self):
        fichas.prepare(self.db)
        x, _ = fichas.save(self.db, sheet(rev=5))
        self.assertEqual(x["rev"], 6)
        self.refuse("Otra ventana", fichas.save, self.db, {**x, "rev": 9, "idea": "b"}, code=409)
        for key in ("f1", "f2"):
            for n in range(3):
                fichas.save(self.db, sheet(id=key, rev=(6 if key == "f1" else 0) + n, idea=f"{key} {n}"))
        past = fichas.history(self.db, "f1")
        self.assertEqual([v["item"]["id"] for v in past], ["f1"] * 3)
        fichas.keep(self.db, "f1", past[-1]["n"], True)
        self.assertEqual([v["pin"] for k in ("f1", "f2") for v in fichas.history(self.db, k)], [0, 0, 1, 0, 0])

    def test_copias_danadas(self):
        fichas.prepare(self.db)
        for n in range(3):
            fichas.save(self.db, sheet(id=f"k{n}"))
        good = fichas.copy(self.db, "diaria")
        time.sleep(1.1)
        bad = fichas.copy(self.db, "diaria")
        page = query(bad, "SELECT rootpage FROM sqlite_master WHERE name='historial'")[0][0]
        raw = bytearray(bad.read_bytes())
        raw[(page - 1) * 4096:page * 4096] = bytes(4096)
        bad.write_bytes(raw)
        self.assertEqual([c["file"] for c in fichas.copies(self.db)], [good.name])  # no ofrecer una a medias
        bad.write_bytes(b"no se lee")
        query(self.db, "DELETE FROM reels WHERE id='k1'")
        self.assertEqual(fichas.guard(self.db)["kind"], "menos")  # manda la última que sí se lee

    def test_original_no_rota_y_lista_vieja(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet())
        shutil.copy(self.db, self.db.with_name("aop.sqlite.lista"))  # se apagó antes de cambiar el archivo
        fichas.save(self.db, sheet(rev=1, idea="después"))
        self.assertIsNone(fichas.prepare(self.db))
        self.assertEqual(fichas.projects(self.db)[0][0]["idea"], "después")
        place = fichas.folder(self.db)
        for name in ["aop-20200101-120000-original", *(f"aop-202002{d:02}-120000-diaria" for d in range(1, 10))]:
            shutil.copy(self.db, place / f"{name}.sqlite")
        self.assertIsNone(fichas.guard(self.db))
        self.assertTrue((place / "aop-20200101-120000-original.sqlite").exists())
        self.assertEqual(len(fichas.saved(self.db, "diaria")), 7)
        for f in fichas.saved(self.db):
            f.unlink()
        self.db.with_name("aop.sqlite.lista").unlink()
        os.replace(self.db, place / "apartada-20200101-120000.sqlite")
        self.assertEqual(fichas.prepare(self.db)["kind"], "falta")


class Catalogo(unittest.TestCase):
    """A03 y A04: los ejemplos son datos con id, y uno roto no quita a los demás."""

    def test_catalogo(self):
        templates, bad = app.catalog()
        self.assertEqual((len(templates), bad), (5, []))
        drafts, bad = app.examples(templates)
        self.assertEqual(([e["id"] for e in drafts], bad), (["software", "proceso", "largo-plazo"], []))
        self.assertEqual([(e["template"], e["format"], e["pillar"], e["duration"], len(e["scenes"])) for e in drafts],
                         [("reflection", "vertical", "tecnologia", 43, 5), ("discovery", "vertical", "tecnologia", 38, 5), ("journey", "horizontal", "fitness", 46, 6)])
        self.assertTrue(all(s["text"] and s["shot"] and "FALTA" not in s["shot"] for e in drafts for s in e["scenes"]))
        self.assertNotIn("Portada", drafts[1]["hypothesis"])

    def test_catalogo_roto(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(app, "HERE", Path(temp)):
            data = json.loads((app.ROOT / "creativo/aop/plantillas.json").read_text(encoding="utf-8"))
            del data["plantillas"][0]["duracion_s"]
            data["plantillas"][1]["beats"][0]["hasta_pct"] = 5
            (Path(temp) / "plantillas.json").write_text(json.dumps(data))
            drafts = json.loads((app.ROOT / "creativo/aop/ejemplos.json").read_text(encoding="utf-8"))
            drafts["ejemplos"].reverse()  # el orden no importa
            (Path(temp) / "ejemplos.json").write_text(json.dumps(drafts))
            good, bad = app.catalog()
            self.assertEqual([t["id"] for t in good], ["discovery", "curator", "journey"])
            self.assertIn("«reflection», falta 'duracion_s'", bad[0])
            self.assertIn("«experiment»", bad[1])
            drafts, bad = app.examples(good)
            self.assertEqual([(e["id"], e["duration"], e["format"]) for e in drafts], [("largo-plazo", 46, "horizontal"), ("proceso", 38, "vertical")])
            self.assertIn("«software»", bad[0])
            (Path(temp) / "plantillas.json").write_text("{roto")
            self.assertEqual(app.catalog()[0], [])

    def test_catalogo_cada_regla(self):
        def look(change, name="plantillas"):
            data = {k: json.loads((app.ROOT / f"creativo/aop/{k}.json").read_text(encoding="utf-8")) for k in ("plantillas", "ejemplos")}
            change(data[name])
            with tempfile.TemporaryDirectory() as temp, mock.patch.object(app, "HERE", Path(temp)):
                for k, v in data.items():
                    (Path(temp) / f"{k}.json").write_text(json.dumps(v))
                good, bad = app.catalog()
                drafts, worse = app.examples(good)
                return len(good), len(drafts), len(bad + worse)
        first = lambda **k: lambda d: d.get("plantillas", d.get("ejemplos"))[0].update(k)
        self.assertEqual(look(lambda d: d.update(version=2))[0], 0)
        for change in (first(id="journey"), first(duracion_s=[45, 28]), first(formatos=["cuadrado"]), first(pilares=["otro"]), first(nombre=7), first(requiere="x"),
                       lambda d: d["plantillas"][0]["beats"].pop()):
            self.assertEqual(look(change)[0], 4)
        for change in (first(title=""), first(duration=0), first(pillar="otro"), first(format="cuadrado"), first(scenes=[]), first(scenes=[dict(text=7)])):
            self.assertEqual(look(change, "ejemplos"), (5, 2, 1))


class Tomas(Base):
    """A01, A02, A11, N1 a N4 y A08: no se puede exportar nada distinto de lo que se aprobó."""

    def setUp(self):
        super().setUp()
        fichas.prepare(self.db)

    def approve(self, *scenes, **k):
        item, _ = fichas.save(self.db, sheet(*scenes, **k))
        return item, material.approve(self.db, self.root, item["id"], item["rev"])

    def export(self, done, key="f1"):
        return material.export(self.db, self.root, key, done["huella"])

    def problems(self, *scenes, strict=False, **k):
        r = material.review(fichas.upgrade(sheet(*scenes, **k)), self.root, strict)
        return "\n".join(r["errors"]), "\n".join(r["notes"]), r["cuts"]

    def test_bueno(self):
        self.film()
        _, done = self.approve(speech(0, 1), quiet(10.2, 11.5), speech(3, 4))
        self.assertEqual(self.export(done), {"formato": "vertical", "cortes": [dict(clip="toma.mp4", inicio=.1, fin=1.9),
                         dict(clip="toma.mp4", inicio=10.2, fin=11.5), dict(clip="toma.mp4", inicio=3.1, fin=4.9)]})
        self.assertEqual(self.plan.read_text(), '{"original":true}')
        self.assertEqual(sorted(p.name for p in self.project.rglob("*") if p.is_file()), ["plan.json", "toma.mp4", "toma.palabras.json"])

    def test_lo_que_ve_el_editor(self):
        """offers solo lee: lo vigente de ese proyecto, lo más nuevo primero, y qué cambió en las tomas."""
        path = self.film()
        item, done = self.approve(speech(0, 1), quiet(10.2, 11.5))
        fichas.save(self.db, sheet(speech(0, 1), id="sin", title="Sin aprobar"))
        before = self.db.read_bytes()
        one, = material.offers(self.db, self.root, item["source"])
        self.assertEqual({k: one[k] for k in ("id", "title", "late", "huella", "cortes")}, dict(id="f1", title=item["title"], late=[], huella=done["huella"], cortes=done["cortes"]))
        self.assertEqual(len(one["scenes"]), len(one["cortes"]))
        self.assertEqual(material.offers(self.db, self.root, "otro"), [])
        with mock.patch.object(material.os.path, "normcase", str.lower):  # Windows
            self.assertEqual(len(material.offers(self.db, self.root, item["source"].upper())), 1)
        path.write_bytes(path.read_bytes() + b"x")
        self.assertEqual(material.offers(self.db, self.root, item["source"])[0]["late"], ["toma.mp4: el video no es el mismo"])
        self.assertEqual(self.db.read_bytes(), before)
        fichas.save(self.db, {**item, "idea": "otra cosa"})
        self.assertEqual(material.offers(self.db, self.root, item["source"]), [])
        with fichas.base(self.db, write=True) as con:
            con.execute("PRAGMA user_version = 1")
        self.assertEqual(material.offers(self.db, self.root, item["source"]), [])

    def test_no_se_declara_aprobada(self):
        self.film()
        item, approval = fichas.save(self.db, sheet(speech(0, 1), approved=True, signature="x"))
        self.assertIsNone(approval)
        self.assertNotIn("approved", item)
        self.refuse("ya no está aprobado", material.export, self.db, self.root, "f1", "", code=409)

    def test_cambia_el_material(self):
        path = self.film()
        with path.open("ab") as f:
            f.write(bytes(2 << 20))  # más de una parte: la huella es del archivo completo
        _, done = self.approve(speech(0, 2))
        good, clean = path.read_bytes(), json.loads(json.dumps(WORDS))
        flipped = bytearray(good)
        flipped[len(good) // 2] ^= 1
        date = path.stat().st_mtime_ns

        def swap(content):
            path.write_bytes(content)
            os.utime(path, ns=(date, date))
        for content in (flipped, good[:-1] + b"x"):  # mismo tamaño y misma fecha
            swap(content)
            self.refuse("el video no es el mismo", self.export, done, code=422)
        for bad in (b"", good[:len(good) // 2], video("otra.mp4", "-vf", "hue=s=0").read_bytes()):
            path.write_bytes(bad)
            self.refuse("el video no es el mismo", self.export, done)
        path.unlink()
        self.refuse("ya no está", self.export, done)
        swap(good)
        self.export(done)  # quitarlo pausa la aprobación; devolverlo la recupera
        for k, key, value in ((0, "t", "Otra"), (1, "i", 1.12), (1, "f", 1.88)):
            words = json.loads(json.dumps(clean))
            words[k][key] = value
            self.talk(words)
            self.refuse("la transcripción cambió", self.export, done)
        (self.project / "trabajo/toma.palabras.json").unlink()
        self.refuse("la transcripción cambió", self.export, done)

    def test_cambia_durante_la_lectura(self):
        path = self.film()
        real = material.media_hash

        def moving(p):
            out = real(p)
            with path.open("ab") as f:
                f.write(b"x")
            return out
        item, _ = fichas.save(self.db, sheet(speech(0, 1)))
        with mock.patch.object(material, "media_hash", moving):
            self.refuse("cambiaron mientras", material.approve, self.db, self.root, "f1", item["rev"], code=409)

        def other(p):  # otra ventana guarda mientras se leen los videos
            fichas.save(self.db, sheet(speech(0, 1), rev=1, idea="otra"))
            return real(p)
        with mock.patch.object(material, "media_hash", other):
            self.refuse("Otra ventana", material.approve, self.db, self.root, "f1", 1, code=409)
        done = material.approve(self.db, self.root, "f1", 2)

        def undo(p):
            material.revoke(self.db, "f1", done["huella"])
            return real(p)
        with mock.patch.object(material, "media_hash", undo):
            self.refuse("ya no está aprobado", self.export, done, code=409)

    def test_otra_ventana(self):
        self.film()
        item, done = self.approve(speech(0, 1))
        for k in (dict(results=[{"Alcance": 100}, {}, {}]), dict(lesson="x"), dict(next="x"), dict(real=40), dict(date="2026-12-31"), dict(distribution="Normal")):
            item, approval = fichas.save(self.db, {**item, **k})
            self.assertEqual(approval, done)  # anotar resultados no retira la aprobación
            self.export(done)
        first = item
        for k in (dict(title="Otro"), dict(format="horizontal"), dict(permissions="Falta firma"), dict(duration=30), dict(cover="x"), dict(coverShot="x"), dict(source="otro"),
                  *(dict(scenes=[speech(0, 1, **{x: "Otra"})]) for x in ("text", "shot", "reason", "sound"))):
            item, approval = fichas.save(self.db, {**item, **k})
            self.assertIsNone(approval)
            self.refuse("ya no está aprobado", self.export, done, code=409)
            item, approval = fichas.save(self.db, {**first, "rev": item["rev"]})
            self.assertIsNone(approval)  # volver al texto anterior no revive la aprobación
            self.refuse("ya no está aprobado", self.export, done, code=409)
            done = material.approve(self.db, self.root, "f1", item["rev"])
        fichas.save(self.db, {**item, "title": "Nueva"})
        again = material.approve(self.db, self.root, "f1", item["rev"] + 1)
        self.refuse("versión distinta", self.export, done, code=409)
        self.refuse("No retiré nada", material.revoke, self.db, "f1", done["huella"], code=409)
        self.export(again)
        self.assertEqual(sum(v["pin"] == 2 for v in fichas.history(self.db, "f1")), 10)  # las 10 aprobadas más recientes
        item = fichas.projects(self.db)[0][0]
        query(self.db, "INSERT OR REPLACE INTO reels VALUES ('f1', ?, ?)", item["rev"], json.dumps({**item, "title": "Por fuera"}))
        self.refuse("ya no está aprobado", self.export, again, code=409)
        fichas.save(self.db, item)
        material.revoke(self.db, "f1", material.approve(self.db, self.root, "f1", item["rev"] + 1)["huella"])
        self.assertEqual(fichas.projects(self.db)[2], {})

    def test_v1_se_comprueba_otra_vez(self):
        self.film()
        query(self.db, "INSERT INTO reels VALUES ('v1', 2, ?)", json.dumps(old()))
        self.refuse("ya no está aprobado", material.export, self.db, self.root, "v1", "")
        done = material.approve(self.db, self.root, "v1", 2)
        self.assertEqual(self.export(done, "v1")["cortes"], [dict(clip="toma.mp4", inicio=.1, fin=1.9)])

    def test_video_que_no_sirve(self):
        fast = ("-movflags", "+faststart")
        whole = video("rapido.mp4", *fast).read_bytes()
        for content, text in ((b"", "pesa 0 bytes"), (b"no soy un video" * 99, "no se puede leer como video"), (whole[:len(whole) // 2], "está incompleta"),
                              (video("sonido.mp4", "-map", "1:a").read_bytes(), "no se puede leer como video")):
            path = self.film()
            path.write_bytes(content)
            errors, _, _ = self.problems(speech(0, 1))
            self.assertIn("Escena 1 · toma.mp4", errors)
            self.assertIn(text, errors)
        for name in ("rapido.mp4", "toma.mp4"):  # copia interrumpida: tamaño e índice completos, y ceros en vez de imagen
            raw = bytearray(video(name).read_bytes())
            at = raw.index(b"mdat")
            size = int.from_bytes(raw[at - 4:at], "big")
            raw[at + size // 2:at - 4 + size] = bytes(size - 4 - size // 2)
            self.film().write_bytes(raw)
            self.assertIn("no se puede leer como video", self.problems(speech(0, 1))[0])
        for codec in ("mpeg4", "libx264"):  # casi llegó entera, y los cuadros clave están lejos del final
            name = f"{codec}.mp4"
            raw = bytearray(video(name, *fast, "-c:v", codec, "-g", "250").read_bytes())
            self.film(name=name)
            self.assertEqual(self.problems(speech(0, 1, clip=name))[0], "")
            for part in (3, 25):
                (self.project / "original" / name).write_bytes(raw[:-len(raw) * part // 100] + bytes(len(raw) * part // 100))
                self.assertIn("no se puede leer como video", self.problems(speech(0, 1, clip=name))[0])
        path = self.film()
        date = path.stat().st_mtime_ns
        self.assertEqual(self.problems(speech(0, 1))[0], "")
        path.write_bytes(os.urandom(path.stat().st_size))  # lo cambian con el mismo tamaño y fecha después de verlo en pantalla
        os.utime(path, ns=(date, date))
        self.refuse("no se puede leer como video", self.approve, speech(0, 1))
        self.film()
        material.known.clear()
        with mock.patch.object(material, "ask", side_effect=subprocess.TimeoutExpired("ffprobe", 60)):
            self.assertIn("no se puede leer", self.problems(speech(0, 1))[0])
        self.assertEqual(self.problems(speech(0, 1))[0], "")  # una falla pasajera no se recuerda
        shutil.copy(video("reloj.mkv", "-output_ts_offset", "5"), self.home / "reloj.mkv")
        self.assertAlmostEqual(material.duration(self.home / "reloj.mkv"), 12, delta=.1)
        for name in ("largo.mkv", "largo.webm"):  # el audio sigue 4 s después de la imagen: es normal
            path = video(name, *(("-c:v", "libvpx", "-c:a", "libopus") if name.endswith("webm") else ()), image=8)
            self.assertAlmostEqual(material.duration(path), 8, delta=.1)

    def test_recorte_sin_recomprimir(self):
        """Empieza con cuadros que no se muestran, hasta el corte. Está sano y el editor lo usa."""
        source = video("espaciado.mp4", "-c:v", "libx264", "-g", "250")
        for start, length in ((2.4, 2), (5.3, 5), (6.1, 1)):
            cut = Path(MEDIA.name) / f"recorte-{start}.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(start), "-i", str(source), "-t", str(length), "-c", "copy", str(cut)], check=True)
            self.film(cut, WORDS[:1])
            self.assertEqual(self.problems(speech(0, 0))[0], "", cut.name)

    def test_solo_videos(self):
        self.film()
        for name in ("toma.srt", "notas.txt", ".oculta.mp4"):
            (self.project / "original" / name).write_text("x")
        self.assertEqual(list(material.sources(self.root)["demo"]), ["toma.mp4"])
        self.film(name="IMG_1.MOV")
        self.assertEqual(self.problems(speech(0, 1, clip="IMG_1.MOV"))[0], "")
        (self.root / "otro/original").mkdir(parents=True)
        shutil.copy(video(), self.root / "otro/original/a.mp4")
        real = Path.iterdir

        def denied(p):
            if p.parent.name == "otro":
                raise PermissionError(13, "sin permiso")
            return real(p)
        with mock.patch.object(Path, "iterdir", denied):
            self.assertEqual(list(material.sources(self.root)), ["demo"])
        shutil.copy(video(), self.project / "original/TOMA.mov")
        self.assertIn("Se llama igual que TOMA.mov", self.problems(speech(0, 1))[0])
        self.assertEqual([k for k, c in material.sources(self.root)["demo"].items() if c["stop"]], ["TOMA.mov", "toma.mp4"])
        self.assertEqual(self.problems(speech(0, 1, clip="IMG_1.MOV"))[0], "")
        self.assertIn("No encuentro tomas", self.problems(speech(0, 1), source="../demo")[0])
        (self.root / "suelto.txt").write_text("x")
        self.assertNotIn(str(self.home), json.dumps(material.sources(self.root), ensure_ascii=False))

    def test_palabras_raras(self):
        for k, change, text in ((1, dict(t=" "), "no tiene texto"), (1, dict(f=1.0), "termina antes de empezar"), (2, dict(f=2.1), "no tiene duración"),
                                (1, dict(i=0.0, f=0.2), "empieza antes"), (3, dict(i=2.0, f=2.2), "se enciman"), (2, dict(f=1000), "la toma dura 12.00 s")):
            words = json.loads(json.dumps(WORDS))
            words[k] |= change
            self.film(words=words)
            errors, notes, _ = self.problems(speech(0, 2, words))
            self.assertIn(text, errors)
            self.assertIn("toma.mp4, palabra", errors)
            self.assertEqual(self.problems(speech(4, 5, words))[0], "")  # la que nadie usa no estorba
        self.assertIn("¿Es la de otra toma?", self.problems(speech(4, 5, words))[1])
        for bad in ("roto", '{"a":1}', '[{"t":"x"}]', '[{"t":"x","i":0,"f":Infinity}]', '[{"t":"x","i":true,"f":2}]'):
            self.film()
            (self.project / "trabajo/toma.palabras.json").write_text(bad)
            self.film(name="otra.mp4")
            self.assertIn("toma.mp4: ", self.problems(speech(0, 1))[0])
            self.assertEqual(self.problems(speech(0, 1, clip="otra.mp4"))[0], "")
            self.assertIn("Vuelve a transcribirla", self.problems(quiet(1, 3))[0])  # el editor tampoco abre el proyecto así

    def test_palabras_de_whisper(self):
        """Lo que sí trae una transcripción normal."""
        words = [dict(t="uno", i=1.0, f=1.5), dict(t="dos", i=1.6, f=1.6), dict(t="tres", i=2.5, f=3.0), dict(t="cuatro.", i=11.4, f=12.1)]
        path = self.film(words=words)
        self.assertEqual(self.problems(speech(1, 2, words)), ("", "", [dict(clip="toma.mp4", inicio=1.6, fin=3.0)]))
        self.assertIn("no tiene duración", self.problems(speech(0, 1, words))[0])
        self.assertEqual(self.problems(speech(3, 3, words))[2], [dict(clip="toma.mp4", inicio=11.4, fin=12)])
        words[3]["f"] = 12.3  # más de 0.12 s después de la imagen el editor lo rechaza
        self.talk(words)
        self.assertIn("la toma dura 12.00 s", self.problems(speech(3, 3, words))[0])
        later = path.stat().st_mtime + 60
        os.utime(path, (later, later))
        self.assertIn("más nuevo que su transcripción", self.problems(speech(0, 0, words))[1])

    def test_retranscribir(self):
        self.film()
        item, done = self.approve(speech(0, 1), speech(3, 4))
        self.talk([dict(w, i=round(w["i"] + .01, 3), f=round(w["f"] + .01, 3)) for w in WORDS])
        self.refuse("la transcripción cambió", self.export, done)
        done = material.approve(self.db, self.root, "f1", item["rev"])  # mismo texto: basta aprobar otra vez
        self.assertEqual(self.export(done)["cortes"][0], dict(clip="toma.mp4", inicio=.11, fin=1.91))
        self.talk([dict(w, t="Voz0," if w["t"] == "voz0" else w["t"]) for w in WORDS])
        self.assertIn("Antes decía «voz0 voz1» y ahora «Voz0, voz1»", self.problems(speech(0, 1))[0])
        self.assertEqual(self.problems(speech(0, 1, said=""))[0], "")
        self.assertIn("la transcripción cambió", self.problems(speech(0, 1, said=""), strict=True)[0])

    def test_tramos_repetidos(self):
        self.film(words=[dict(w, f=round(w["f"] + (.26 if k == 2 else 0), 3)) for k, w in enumerate(WORDS)])  # voz2 y voz3 se enciman 0.06 s
        self.assertEqual(self.problems(speech(0, 2), speech(3, 4))[0], "")
        self.film(name="otra.mp4")
        self.assertEqual(self.problems(speech(0, 1), speech(0, 1, id="b", clip="otra.mp4"))[0], "")
        for a, b in ((speech(0, 1), speech(0, 1, id="b")), (speech(0, 3), speech(3, 4)), (speech(0, 5), speech(1, 2)),
                     (quiet(10, 11), quiet(10.5, 11.5)), (speech(0, 1), quiet(1.95, 2.05, id="c"))):
            errors = self.problems(a, b)[0]
            if b["id"] == "c":
                self.assertEqual(errors, "")
            else:
                self.assertIn("Escena 2 · usa parte del mismo tramo que la escena 1", errors)

    def test_sin_voz(self):
        self.film()
        self.assertEqual(self.problems(speech(0, 1), quiet(10.2, 11.5)), ("", "", mock.ANY))
        self.assertIn("se oye «voz4 voz5» y el editor lo subtitulará", self.problems(speech(0, 1), quiet(4, 6))[1])
        self.assertIn("corta la palabra «voz5»", self.problems(speech(0, 1), quiet(5.5, 6.05))[0])
        self.assertIn("la toma dura 12.00 s", self.problems(speech(0, 1), quiet(11, 12.4))[0])
        for a, b, text in (("", 3, "escribe desde"), (5, 5, "después del inicio"), (-1, 3, "negativo"), ("x", 3, "solo el número")):
            self.assertIn(text, self.problems(speech(0, 1), quiet(a, b, id="z"))[0])
        self.assertIn("abrir a cámara", self.problems(quiet(10.2, 11.5))[1])
        shutil.rmtree(self.project / "trabajo")  # una toma de ambiente no necesita transcripción
        self.assertEqual(self.problems(quiet(1, 3))[0], "")
        self.assertIn("Sin transcribir", self.problems(speech(0, 1))[0])

    def test_sin_ffprobe(self):
        self.film()
        _, done = self.approve(speech(0, 1))
        with mock.patch.object(material.shutil, "which", return_value=None):
            fichas.save(self.db, sheet(speech(0, 1), id="f2"))
            self.refuse("ffprobe", material.approve, self.db, self.root, "f2", 1, code=422)
            self.export(done)

    def test_incompleta(self):
        self.film()
        errors = self.problems(speech(0, 1, text=" ", ready=False), speech(3, 4, start=""), title="", duration="")[0]
        for text in ("Falta el título", "Falta la duración objetivo", "Escena 1 · falta lo que dirás", "Escena 1 · falta confirmar", "Escena 2 · elige la palabra"):
            self.assertIn(text, errors)
        self.assertIn("Falta al menos una escena", self.problems()[0])

    def test_escena_sin_toma(self):
        self.film()
        self.assertIn("Escena 2 · elige la toma", self.problems(speech(0, 1), speech(3, 4, clip=""))[0])
        self.assertIn("Escena 2 · no encuentro la toma otra.mp4", self.problems(speech(0, 1), quiet(10, 11, clip="otra.mp4"))[0])
        self.assertIn("corta la palabra «voz5»", self.problems(speech(0, 1), quiet(4, 5.5))[0])  # también al final del tramo
        for bad in ("null", "{}"):
            (self.project / "trabajo/toma.palabras.json").write_text(bad)
            self.assertIn("No se puede leer su transcripción", self.problems(speech(0, 1))[0])
            self.assertEqual(list(material.sources(self.root)), ["demo"])
        words = [dict(WORDS[0], i=-.1), *WORDS[1:]]
        self.talk(words)
        self.assertIn("termina antes de empezar", self.problems(speech(0, 1))[0])

    def test_avisos_que_no_se_vieron(self):
        self.film(words=[])
        item, _ = fichas.save(self.db, sheet(quiet(3, 5.95)))
        seen = self.problems(quiet(3, 5.95))[1].split("\n")
        self.talk(WORDS)
        self.refuse("Lee los avisos", material.approve, self.db, self.root, "f1", 1, seen, code=409)
        seen = self.problems(quiet(3, 5.95))[1].split("\n")
        self.assertIn("ahí se oye «voz3 voz4 voz5»", seen[0])
        material.approve(self.db, self.root, "f1", 1, seen)

    def test_se_transcribe_durante_la_lectura(self):
        self.film()
        item, _ = fichas.save(self.db, sheet(speech(0, 1)))
        real = material.media_hash

        def again(p):  # las mismas palabras con otros tiempos
            self.talk([dict(w, f=round(w["f"] + .02, 3)) for w in WORDS])
            return real(p)
        with mock.patch.object(material, "media_hash", again):
            self.refuse("cambiaron mientras", material.approve, self.db, self.root, "f1", 1, code=409)
        self.talk(WORDS)
        done = material.approve(self.db, self.root, "f1", 1)
        with mock.patch.object(material, "media_hash", again):
            self.refuse("la transcripción cambió", self.export, done)


class Servidor(Base):
    def setUp(self):
        super().setUp()
        self.server = app.taller(self.db, self.root, "/secreto/")
        self.addCleanup(self.server.server_close)
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.url = "http://" + self.server.host + self.server.prefix

    def call(self, method, path, body=None, prefix="/secreto/", **headers):
        con = http.client.HTTPConnection(self.server.host, timeout=20)
        self.addCleanup(con.close)
        body = json.dumps(body) if body is not None and not isinstance(body, (str, bytes)) else body
        con.request(method, prefix + path, body, {"Origin": "http://" + self.server.host, **headers})
        r = con.getresponse()
        return r.status, r.read(), r.headers


class Seguridad(Servidor):
    def test_acceso(self):
        status, _, headers = self.call("GET", "data")
        self.assertEqual((status, headers["Cache-Control"], headers["Referrer-Policy"]), (200, "no-store", "no-referrer"))
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(self.call("GET", "data", Host="otro.com")[0], 403)
        self.assertEqual(self.call("GET", "data", prefix="/")[0], 403)
        for route in ("save", "approve", "export", "recover", "import", "revoke", "keep", "review"):
            self.assertEqual(self.call("POST", route, {}, Origin="http://otro.com")[0], 403)
            self.assertIn(self.call("POST", route, {})[0], (400, 404))
        self.assertEqual(self.call("POST", "save", "{", **{"Content-Length": "9999999"})[0], 413)
        for route in ("fichas.py", "../estudio.py", "ejemplos.json", "item/x", "data/x", "copies/x"):
            self.assertEqual(self.call("GET", route)[0], 404)

    def test_abrir_archivo(self):
        self.call("GET", "data")
        status, body, _ = self.call("POST", "import", ("\ufeff" + json.dumps(old())).encode())
        r = json.loads(body)
        self.assertEqual((status, r["rev"], r["item"]["rev"], r["item"]["extra"], "approved" in r["item"]), (200, None, 0, "se conserva", False))
        self.assertEqual(json.loads(self.call("GET", "data")[1])["items"], [])  # abrir no guarda
        self.call("POST", "save", r["item"])
        self.assertEqual(json.loads(self.call("POST", "import", old())[1])["rev"], 1)
        for bad in ("", "{roto", "[1]", '{"a":1}', "\"texto\"", b"\xff\xfe\x00", '{"version":1,"real":1' + "0" * 400 + "}"):
            status, body, _ = self.call("POST", "import", bad)
            self.assertEqual(status, 400, bad)
            self.assertIn("archivo", json.loads(body)["error"])

    def test_disco(self):
        self.call("GET", "data")
        with mock.patch.object(fichas, "save", side_effect=sqlite3.OperationalError("database or disk is full")):
            status, body, _ = self.call("POST", "save", sheet())
        self.assertEqual(status, 503)
        self.assertIn("No hay espacio", json.loads(body)["error"])
        with mock.patch.object(fichas, "copy", side_effect=OSError(28, "No space left on device")):
            status, body, _ = self.call("POST", "save", sheet())
        self.assertEqual((status, json.loads(body)["store"]["kind"]), (200, "copia"))  # se guardó, aunque no se pudo copiar

    def test_copias_automaticas(self):
        self.call("GET", "data")
        self.call("POST", "save", sheet())
        self.assertEqual(len(fichas.saved(self.db)), 1)
        fichas.saved(self.db)[0].unlink()
        self.call("GET", "data")
        self.assertEqual(len(fichas.saved(self.db)), 1)

    def test_base_que_no_se_puede_usar(self):
        self.call("GET", "data")
        self.call("POST", "save", sheet())
        good = self.db.read_bytes()
        query(self.db, "PRAGMA user_version = 9")
        future = self.db.read_bytes()
        for route, body in (("save", sheet(rev=1, idea="x")), ("recover", dict(copy="", kind="nueva"))):
            status, answer, _ = self.call("POST", route, body)
            self.assertEqual((status, "versión más nueva" in json.loads(answer)["error"], "store" in json.loads(answer)), (503, True, False))
        self.assertEqual(self.db.read_bytes(), future)
        self.db.unlink()
        for _ in range(2):
            status, answer, _ = self.call("GET", "data")
            store = json.loads(answer)["store"]
            self.assertEqual((status, store["kind"], len(store["copies"]), self.db.exists()), (200, "falta", 1, False))
        status, answer, _ = self.call("POST", "save", sheet(rev=1, idea="x"))  # con la página ya abierta también ofrece las copias
        self.assertEqual((status, json.loads(answer)["store"]), (503, store))
        self.db.write_bytes(good)
        copy = store["copies"][0]["file"]
        status, answer, _ = self.call("POST", "recover", dict(copy=copy, kind="falta"))  # otra ventana ya lo resolvió
        self.assertEqual((status, self.db.read_bytes()), (409, good))
        self.assertEqual(self.call("POST", "recover", dict(copy=copy, kind=None))[0], 200)
        self.assertEqual([c["aside"] for c in json.loads(self.call("GET", "copies")[1])].count(True), 1)

    def test_archivo_con_base_danada(self):
        self.call("GET", "data")
        self.assertEqual(self.call("POST", "review", sheet())[0], 200)  # revisar sin haber guardado
        self.db.write_bytes(b"basura" * 1000)
        self.assertEqual(json.loads(self.call("POST", "import", sheet())[1])["rev"], None)
        with mock.patch.object(fichas, "base", side_effect=sqlite3.OperationalError("disk I/O error")):
            self.assertEqual(fichas.prepare(self.db)["kind"], "danada")

    def test_recuperar_base_danada(self):
        self.call("GET", "data")
        fichas.save(self.db, sheet())
        copy = fichas.copy(self.db, "diaria").name
        fichas.save(self.db, sheet(id="nueva"))
        raw, page = bytearray(self.db.read_bytes()), query(self.db, "SELECT rootpage FROM sqlite_master WHERE name='historial_id'")[0][0]
        raw[(page - 1) * 4096:page * 4096] = bytes(4096)
        self.db.write_bytes(raw)
        self.assertEqual(self.call("POST", "recover", dict(copy=copy, kind="danada"))[0], 200)
        self.assertEqual(sorted(x["id"] for x in json.loads(self.call("GET", "data")[1])["items"]), ["f1", "nueva"])

    def test_danos_que_llegan_a_la_pantalla(self):
        self.call("GET", "data")
        fichas.save(self.db, sheet())
        fichas.save(self.db, sheet(rev=1, idea="otra"))
        query(self.db, "UPDATE historial SET cambiada = x'ff'")
        query(self.db, "INSERT INTO reels VALUES ('rota', x'ff', x'ff00')")
        self.assertEqual([len(json.loads(self.call("GET", "data")[1])[k]) for k in ("items", "damaged")], [1, 1])
        self.assertEqual(len(json.loads(self.call("GET", "history/f1")[1])), 1)

    def test_un_dano_no_revive_aprobaciones(self):
        """Retirada después de la copia: al mezclar la ficha nueva con la copia no puede volver."""
        self.film()
        self.call("GET", "data")
        x, _ = fichas.save(self.db, sheet(speech(0, 1)))
        fichas.save(self.db, sheet(speech(3, 4), id="igual"))
        y, _ = fichas.save(self.db, sheet(speech(6, 7), id="cambia"))
        material.approve(self.db, self.root, "cambia", 1)
        done = material.approve(self.db, self.root, "f1", 1)
        material.approve(self.db, self.root, "igual", 1)
        copy = fichas.copy(self.db, "diaria").name
        material.revoke(self.db, "f1", done["huella"])
        material.revoke(self.db, "igual", fichas.projects(self.db)[2]["igual"]["huella"])
        fichas.save(self.db, {**x, "lesson": "no usar: falta el permiso"})
        fichas.save(self.db, {**y, "idea": "otra"})
        raw, page = bytearray(self.db.read_bytes()), query(self.db, "SELECT rootpage FROM sqlite_master WHERE name='historial_id'")[0][0]
        raw[(page - 1) * 4096:page * 4096] = bytes(4096)
        self.db.write_bytes(raw)
        self.assertEqual(self.call("POST", "recover", dict(copy=copy, kind="danada"))[0], 200)
        data = json.loads(self.call("GET", "data")[1])
        self.assertEqual((data["approvals"], [x["lesson"] for x in data["items"] if x["id"] == "f1"]), ({}, ["no usar: falta el permiso"]))
        self.assertEqual(self.call("POST", "export", dict(id="f1", huella=done["huella"]))[0], 409)
        self.assertEqual([v["pin"] for v in fichas.history(self.db, "cambia")], [2])  # la que estuvo aprobada sigue protegida

    def test_plantilla_mal_escrita(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(app, "HERE", Path(temp)):
            data = json.loads((app.ROOT / "creativo/aop/plantillas.json").read_text(encoding="utf-8"))
            data["plantillas"][0]["duracion_s"] = 30
            (Path(temp) / "plantillas.json").write_text(json.dumps(data))
            self.assertEqual(len(app.catalog()[0]), 4)


class Navegador(Servidor):
    """El recorrido completo en Chromium, como lo haría una persona."""

    def setUp(self):
        super().setUp()
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("falta Playwright")
        play = sync_playwright().start()
        self.addCleanup(play.stop)
        try:
            self.browser = play.chromium.launch()
        except Exception as e:
            self.skipTest("no se pudo abrir Chromium: " + str(e).splitlines()[0])
        self.addCleanup(self.browser.close)
        self.errors = []
        self.page = self.window()

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def window(self):
        page = self.browser.new_page(viewport=dict(width=1280, height=800))
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.said, page.agree = [], True
        page.on("dialog", lambda d: (page.said.append(d.message), d.accept() if page.agree else d.dismiss()))
        page.set_default_timeout(8000)
        page.goto(self.url)
        page.wait_for_selector("[data-action=example]")
        return page

    def click(self, action, index=0, page=None):
        (page or self.page).locator(f"[data-action={action}]").nth(index).click()

    def status(self, text, page=None):
        (page or self.page).wait_for_function("t => document.getElementById('status').textContent === t", arg=text)

    def save(self, page=None):
        (page or self.page).locator("#save").click()
        self.status("Guardado", page)

    def pick(self, page=None):
        (page or self.page).locator("#projects").select_option(index=1)

    def stored(self):
        return fichas.projects(self.db)[0][0]

    def seen(self, text, page=None):
        """El aviso está a la vista, sin desplazarse."""
        box = (page or self.page).locator("#notice")
        box.get_by_text(text).first.wait_for()
        place = box.bounding_box()
        self.assertGreaterEqual(place["y"], 0)
        self.assertLess(place["y"], 700)

    def exported(self, page=None):
        with (page or self.page).expect_download() as d:
            self.click("plan", page=page)
        return json.loads(d.value.path().read_text())

    def test_recorrido(self):
        self.film()
        page = self.page
        self.assertTrue(page.locator("#save").is_disabled())  # A14
        self.click("example")
        self.save()
        page.reload()
        self.pick()
        self.click("tab", 2)
        for i in range(5):
            page.locator("[data-ready]").nth(i).check()
        self.click("tab", 3)
        page.get_by_text("Elige el proyecto con tus tomas").wait_for()
        self.assertEqual(page.locator("[data-action=approve]").count(), 0)
        page.locator("[data-key=source]").select_option("demo")
        for i in range(5):  # el mismo tramo en las cinco escenas no se puede aprobar
            for key, value in (("clip", "toma.mp4"), ("start", "0"), ("end", "1")):
                page.locator(f"[data-key={key}]").nth(i).select_option(value)
        page.get_by_text("Escena 5 · usa parte del mismo tramo que la escena 1").wait_for()
        self.assertEqual(page.locator("[data-action=approve]").count(), 0)
        for i in range(5):
            page.locator("[data-key=end]").nth(i).select_option(str(2 * i + 1))
            page.locator("[data-key=start]").nth(i).select_option(str(2 * i))
        page.get_by_text("Tramos completos").wait_for()
        self.assertIn("34.0 s menos que el objetivo", page.locator("#checks").inner_text())  # A08
        self.click("approve")
        self.status("Aprobada")
        self.assertIn("34.0 s menos que el objetivo", page.said[-1])
        expected = [dict(clip="toma.mp4", inicio=round(2 * i + .1, 3), fin=round(2 * i + 1.9, 3)) for i in range(5)]
        self.assertEqual(self.exported(), dict(formato="vertical", cortes=expected))
        self.click("tab", 4)  # anotar resultados sin guardar no estorba
        page.locator("[data-key=Alcance]").first.fill("1,250")
        page.locator("[data-key=Guardados]").first.fill("50")
        self.click("refresh")
        self.assertIn("4.00%", page.locator("#page").inner_text())
        self.click("tab", 3)
        self.assertEqual(self.exported()["cortes"], expected)
        self.save()
        self.assertEqual(self.stored()["results"][0], {"Alcance": 1250, "Guardados": 50})
        self.click("tab", 1)
        page.locator("[data-key=text]").first.fill("Cambio")
        self.click("tab", 3)
        page.get_by_text("Tramos completos").wait_for()
        self.assertEqual(page.locator("[data-action=plan]").count(), 0)
        self.assertEqual(self.plan.read_text(), '{"original":true}')

    def ready(self, *scenes):
        """Una ficha aprobada y abierta en Montaje."""
        self.film()
        fichas.prepare(self.db)
        item, _ = fichas.save(self.db, sheet(*(scenes or (speech(0, 1), speech(3, 4), speech(6, 7)))))
        material.approve(self.db, self.root, "f1", 1)
        self.page.reload()
        self.pick()
        self.click("tab", 3)
        self.page.locator("[data-action=plan]").wait_for()
        return item

    def test_ventana_vieja(self):
        item = self.ready()
        two = self.window()
        self.pick(two)
        two.locator("[data-key=idea]").fill("Otra idea")
        self.save(two)
        self.click("plan")
        self.seen("el guion guardado ya no está aprobado")
        self.click("theirs")
        self.assertEqual(self.page.locator("[data-key=idea]").count(), 0)
        self.click("tab", 0)
        self.assertEqual(self.page.locator("[data-key=idea]").input_value(), "Otra idea")
        self.assertEqual(item["rev"], 1)

    def test_video_cambiado(self):
        self.ready()
        (self.project / "original/toma.mp4").write_bytes(b"")
        self.click("plan")  # la página ya estaba abierta y mostraba la aprobación
        self.seen("el video no es el mismo")
        self.page.get_by_text("La aprobación está en pausa").wait_for()
        self.assertEqual(self.page.locator("[data-action=plan]").count(), 0)

    def test_retranscribir(self):
        self.ready()
        self.talk([dict(w, t="Voz0," if w["t"] == "voz0" else w["t"]) for w in WORDS])
        self.click("tab", 3)
        self.page.get_by_text("Antes decía · voz0 voz1").wait_for()
        self.click("accept")
        self.page.get_by_text("Tramos completos").wait_for()
        self.click("approve")
        self.status("Aprobada")
        self.assertEqual(self.stored()["scenes"][0]["said"], "Voz0, voz1")

    def test_sin_voz(self):
        self.ready()
        self.page.locator("[data-key=kind]").nth(1).select_option("ambiente")
        self.page.locator("[data-key=from]").fill("4")
        self.page.locator("[data-key=to]").fill("5.95")
        self.page.get_by_text("se oye «voz4 voz5»").wait_for()
        self.click("approve")
        self.status("Aprobada")
        self.assertIn("se oye «voz4 voz5»", self.page.said[-1])  # también con cambios sin guardar
        self.assertEqual(self.exported()["cortes"][1], dict(clip="toma.mp4", inicio=4, fin=5.95))

    def test_numeros(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet(results=[{"Guardados": 7}, {}, {}]))
        self.page.reload()
        self.pick()
        self.click("tab", 4)
        box = self.page.locator("[data-key=Guardados]").first
        for typed, text in (("4e", "Escribe solo el número"), ("-4", "No puede ser negativo"), ("2.5", "sin puntos ni decimales"), ("2.000", "sin puntos ni decimales")):
            box.fill(typed)
            self.page.locator("#save").click()
            self.seen("24 h · Guardados")
            self.click("tab", 0)
            self.click("tab", 4)
            self.assertEqual(box.input_value(), typed)  # lo escrito no se pierde
            self.assertIn(text, self.page.locator("#page").inner_text())
            self.assertEqual(self.stored()["results"][0], {"Guardados": 7})
        box.fill("")
        self.save()
        self.assertEqual(self.stored()["results"][0], {"Guardados": ""})
        box.fill("0")
        self.save()
        self.assertEqual(self.stored()["results"][0], {"Guardados": 0})

    def test_conflicto(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet(speech(0, 1)))
        for way in ("mine", "apart", "theirs"):
            one, two = self.window(), self.window()
            for page, text in ((two, f"otra {way}"), (one, f"mía {way}")):
                page.locator("#projects").select_option("f1")
                page.locator("[data-key=idea]").fill(text)
            self.save(two)
            one.locator("#save").click()
            self.seen("Lo que escribiste sigue aquí", one)
            self.assertEqual(one.locator("[data-key=idea]").input_value(), f"mía {way}")
            with one.expect_download() as d:
                self.click("backup", page=one)
            self.assertEqual(json.loads(d.value.path().read_text())["idea"], f"mía {way}")
            self.click(way, page=one)
            if way != "theirs":
                self.status("Guardado", one)
            self.assertEqual(one.locator("[data-key=idea]").input_value(), f"{'otra' if way == 'theirs' else 'mía'} {way}")
            one.close(), two.close()
        ideas = {x["id"]: x["idea"] for x in fichas.projects(self.db)[0]}
        self.assertEqual(ideas.pop("f1"), "otra theirs")
        self.assertEqual(list(ideas.values()), ["mía apart"])
        self.assertIn("otra mine", [v["item"]["idea"] for v in fichas.history(self.db, "f1")])

    def test_versiones_y_archivo(self):
        fichas.prepare(self.db)
        item, _ = fichas.save(self.db, sheet(idea="primera"))
        fichas.save(self.db, {**item, "idea": "segunda"})
        self.page.reload()
        self.pick()
        self.click("history")
        self.click("restore")
        self.assertEqual(self.page.locator("[data-key=idea]").input_value(), "primera")
        self.save()
        self.assertEqual((self.stored()["idea"], self.stored()["rev"]), ("primera", 3))
        for way, count in (("dismiss", 1), ("ascopy", 2), ("asnew", 2)):
            self.page.locator("#new").click()
            self.page.locator("#file").set_input_files(dict(name="f.json", mimeType="application/json", buffer=json.dumps(sheet(idea=way, approved=True)).encode()))
            self.seen("Ya tienes esta ficha")
            self.click(way)
            if way != "dismiss":
                self.save()
            self.assertEqual(len(fichas.projects(self.db)[0]), count)
        self.page.locator("#new").click()
        self.page.locator("#file").set_input_files(dict(name="f.json", mimeType="application/json", buffer=b"{roto"))
        self.seen("no es una ficha del taller")

    def test_danos(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet(title="Buena", template="ya-no-existe"))
        fichas.save(self.db, sheet(title="Mala", id="mala", idea="antes"))
        query(self.db, "INSERT OR REPLACE INTO reels VALUES ('mala', 5, '{roto')")
        self.page.reload()
        self.page.get_by_text("mala · el contenido está dañado").wait_for()
        self.click("rescue")
        self.click("restore")
        self.assertEqual(self.page.locator("[data-key=idea]").input_value(), "antes")
        self.save()
        self.page.locator("#projects").select_option("f1")
        self.page.get_by_text("ya no está. Tu ficha se conserva completa").wait_for()
        fichas.copy(self.db, "diaria")
        self.db.write_bytes(b"basura" * 1000)
        self.page.locator("[data-key=idea]").fill("sin guardar")
        self.page.locator("#save").click()
        self.seen("El archivo de fichas está dañado")
        late = self.window()  # otra ventana que se queda con el aviso
        late.get_by_text("Usar la copia del").first.wait_for()
        self.click("recover")
        self.page.wait_for_function("() => !document.getElementById('notice').textContent")
        self.status("Sin guardar")
        self.assertIn("se queda en pantalla", self.page.said[-1])
        self.assertEqual(self.page.locator("[data-key=idea]").input_value(), "sin guardar")
        self.page.locator("#save").click()  # la copia trae otra revisión: elige qué hacer
        self.click("mine")
        self.status("Guardado")
        self.assertEqual({x["title"]: x["idea"] for x in fichas.projects(self.db)[0]}, {"Buena": "sin guardar", "Mala": "antes"})
        self.click("recover", page=late)
        self.seen("quizá se recuperaron en otra ventana", late)
        self.assertIn("sin guardar", [x["idea"] for x in fichas.projects(self.db)[0]])
        self.page.locator("#new").click()  # se equivocó de copia: tiene vuelta atrás
        self.click("shelf")
        self.page.get_by_text("Usar la copia del").first.click()
        self.status("Listo")
        self.assertNotIn("sin guardar", [x["idea"] for x in fichas.projects(self.db)[0]])
        self.click("shelf")
        self.page.get_by_text("Usar la que se apartó el").first.click()
        self.page.wait_for_function("() => !document.getElementById('notice').textContent")
        self.status("Listo")
        self.assertIn("sin guardar", [x["idea"] for x in fichas.projects(self.db)[0]])

    def test_lo_guardado_solo_queda_en_pantalla(self):
        """La base desaparece después de guardar y la copia es de antes: la página tiene la única versión."""
        for harm in (lambda: self.db.unlink(), lambda: self.db.write_bytes(b"basura" * 1000)):
            self.page.reload()
            self.click("example")
            self.save()
            time.sleep(1.1)  # que sea la más nueva de la lista
            fichas.copy(self.db, "diaria")
            self.page.locator("[data-key=idea]").fill("lo guardado")
            self.save()
            harm()
            self.page.locator("#save").click()
            self.click("recover")
            self.status("Sin guardar")
            self.assertEqual("se apartan" in self.page.said[-1], "basura" in str(harm.__code__.co_consts))
            self.page.locator("#save").click()
            self.click("mine")
            self.status("Guardado")
            self.assertIn("lo guardado", [x["idea"] for x in fichas.projects(self.db)[0]])

    def test_moverse_con_el_teclado(self):
        fichas.prepare(self.db)
        fichas.save(self.db, sheet(*(speech(n, n, id=f"s{n}", text=f"T{n}", sound="https://ejemplo.mx/" + "a1" * 60) for n in range(4))))
        page = self.page
        page.reload()
        self.pick()
        self.click("tab", 1)
        page.locator("[data-action=up]").last.focus()
        order = lambda: page.locator("[data-key=text]").evaluate_all("x => x.map(e => e.value).join(' ')")
        page.keyboard.press("Enter")
        page.keyboard.press("Enter")
        self.assertEqual(order(), "T0 T3 T1 T2")
        self.assertEqual(page.evaluate("document.activeElement.dataset.action + document.activeElement.dataset.i"), "remove1")  # ya no puede subir más
        page.set_viewport_size(dict(width=683, height=700))  # media pantalla de una laptop
        for tab in range(5):
            self.click("tab", tab)
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), tab)
        page.set_viewport_size(dict(width=1280, height=800))
        self.click("tab", 0)
        page.locator("[data-key=duration]").fill("x")
        page.locator("#save").click()
        self.seen("No se guardó. Corrige")
        page.locator("[data-key=turn]").evaluate("e => scrollBy(0, e.getBoundingClientRect().top - document.getElementById('notice').offsetHeight - 40)")
        before = page.evaluate("scrollY")
        page.locator("[data-key=turn]").click()
        page.keyboard.type("4")
        self.assertGreater(before, 200)
        self.assertEqual(page.evaluate("scrollY"), before)  # el aviso no lo tapa: la página no brinca
        page.set_viewport_size(dict(width=500, height=800))
        page.wait_for_function("() => document.documentElement.style.scrollPaddingTop === document.getElementById('notice').offsetHeight + 'px'")
        tall = page.evaluate("document.getElementById('notice').offsetHeight")
        page.evaluate("document.querySelector('#notice p').textContent += ' más texto'.repeat(60)")  # crece sin volver a dibujarse
        page.wait_for_function("t => parseInt(document.documentElement.style.scrollPaddingTop) > t", arg=tall)

    def test_menos_fichas(self):
        fichas.prepare(self.db)
        for n in range(2):
            fichas.save(self.db, sheet(id=f"f{n}"))
        fichas.copy(self.db, "diaria")
        query(self.db, "DELETE FROM reels WHERE id='f1'")
        self.page.reload()
        self.pick()
        self.page.locator("[data-key=idea]").fill("x")
        self.seen("Aquí hay 1 fichas y tu última copia tiene 2")
        self.click("fine")
        self.page.wait_for_function("() => !document.getElementById('notice').textContent")
        self.status("Sin guardar")

    def test_versiones_de_ficha_danada(self):
        """Abrir dos versiones seguidas de una ficha que no estaba en la lista."""
        fichas.prepare(self.db)
        fichas.save(self.db, sheet(title="Buena"))
        for n in range(2):
            fichas.save(self.db, sheet(id="mala", title="Mala", rev=n, idea=f"v{n}"))
        query(self.db, "INSERT OR REPLACE INTO reels VALUES ('mala', 5, '{roto')")
        for visit in (False, True):
            self.page.reload()
            self.page.locator("[data-action=rescue]").wait_for()
            if visit:
                self.page.locator("#projects").select_option("f1")
                self.status("")
                self.page.locator("#new").click()
            self.click("rescue")
            self.click("restore")
            self.assertEqual(self.page.locator("[data-key=idea]").input_value(), "v1")
            self.click("history")
            self.click("restore", 1)
            self.assertEqual(self.page.locator("[data-key=idea]").input_value(), "v0")
        self.page.locator("[data-key=idea]").fill("corregida")
        self.save()
        self.assertIn("corregida", [x["idea"] for x in fichas.projects(self.db)[0]])

    def test_taller_cerrado(self):
        self.click("example")
        self.save()
        self.click("tab", 1)
        self.page.locator("[data-key=text]").first.fill("lo último")
        self.server.shutdown()
        self.server.server_close()
        self.click("tab", 3)  # el aviso manda usar «el botón de abajo»
        self.page.locator("#checks").get_by_text("El taller no responde").wait_for()
        with self.page.expect_download() as d:
            self.page.locator("#checks [data-action=backup]").click()
        self.assertEqual(json.loads(d.value.path().read_text())["scenes"][0]["text"], "lo último")
        self.page.locator("#save").click()
        self.seen("Abrir una ficha descargada")
        with self.page.expect_download() as d:
            self.click("backup")
        self.assertEqual(json.loads(d.value.path().read_text())["scenes"][0]["text"], "lo último")

    def test_decir_que_no(self):
        """Cancelar una pregunta nunca pierde lo escrito, y descartar no deja rastro en la lista."""
        self.film()
        fichas.prepare(self.db)
        x, _ = fichas.save(self.db, sheet(speech(0, 1), speech(3, 4), idea="vieja"))
        fichas.save(self.db, {**x, "idea": "guardada", "hook0": "Gancho"})
        page = self.page
        page.reload()
        self.pick()
        page.locator("[data-key=title]").fill('Dije "hola" <b>fuerte</b> & <img src=x onerror=alert(1)>')
        page.agree = False
        self.click("history")
        self.click("restore")
        page.locator("#new").click()
        page.locator("#projects").select_option("")
        self.click("hook")
        self.click("tab", 1)
        self.click("remove")
        self.click("tab", 3)
        page.locator("[data-key=source]").select_option("")
        self.assertEqual(len(page.said), 6)
        self.assertEqual(page.locator("[data-key=source]").input_value(), "demo")
        self.assertEqual(page.locator("[data-key=start]").nth(1).input_value(), "3")
        self.click("tab", 0)
        self.assertEqual(page.locator("[data-key=title]").input_value(), 'Dije "hola" <b>fuerte</b> & <img src=x onerror=alert(1)>')
        self.assertEqual(page.locator("h1 b, h1 img").count(), 0)
        fichas.save(self.db, {**x, "rev": 2, "idea": "de otra ventana"})
        page.locator("#save").click()
        self.click("theirs")
        self.assertEqual(page.locator("[data-key=idea]").input_value(), "guardada")
        leave = "() => !dispatchEvent(new Event('beforeunload', {cancelable: true}))"
        self.assertTrue(page.evaluate(leave))  # al cerrar la página, el navegador también pregunta
        page.agree = True
        page.locator("#new").click()
        self.assertEqual(page.locator("#projects option").all_text_contents(), ["Elegir proyecto", "Título"])
        self.assertFalse(page.evaluate(leave))

    def test_sin_perder_el_lugar(self):
        """Montaje se redibuja mientras se escribe: ni el cursor, ni las teclas, ni los segundos se pierden."""
        self.film()
        (self.root / "fitness/original").mkdir(parents=True)
        shutil.copy(video(), self.root / "fitness/original/a.mp4")
        fichas.prepare(self.db)
        fichas.save(self.db, sheet(speech(0, 1), quiet("", "", clip="")))
        page = self.page
        page.reload()
        self.pick()
        self.click("tab", 3)
        self.assertEqual(page.locator("[data-key=source] option").all_text_contents(), ["Elegir…", "demo", "fitness"])
        page.locator("[data-key=from]").fill("10.2")
        page.locator("[data-key=clip]").nth(1).select_option("toma.mp4")
        self.assertEqual(page.locator("[data-key=from]").input_value(), "10.2")  # lo escribió antes de elegir la toma
        page.get_by_text("La toma dura 12.00 s").wait_for()  # aunque el tramo aún no sirva
        page.locator("[data-key=to]").press_sequentially("11")
        self.film(name="otra.mp4")
        page.wait_for_function("() => document.querySelectorAll('[data-key=clip]')[1].options.length === 3")
        page.keyboard.type(".5")
        self.assertEqual(page.locator("[data-key=to]").input_value(), "11.5")
        page.locator("[data-key=from]").fill("")
        page.locator("[data-key=from]").press_sequentially("1.0")
        self.film(name="tercera.mp4")
        page.wait_for_function("() => document.querySelectorAll('[data-key=clip]')[1].options.length === 4")
        page.keyboard.type("5")
        self.assertEqual(page.locator("[data-key=from]").input_value(), "1.05")  # no 15
        page.locator("[data-key=end]").focus()
        page.keyboard.type("3.10", delay=60)
        self.assertEqual(page.locator("[data-key=end]").input_value(), "3")
        page.get_by_text("Grabado · voz0 voz1 voz2 voz3").wait_for()
        page.locator("[data-key=clip]").nth(1).select_option("otra.mp4")
        self.assertEqual(page.locator("[data-key=from]").input_value(), "")  # otra toma: otros segundos
        self.click("tab", 2)
        page.locator("[data-ready]").nth(1).focus()
        page.keyboard.press("Space")
        page.keyboard.press("Space")
        self.assertTrue(page.locator("[data-ready]").nth(1).is_checked())
        self.click("tab", 1)
        self.click("add")
        page.locator("[data-key=shot]").nth(2).fill("la nueva")
        page.locator("[data-action=up]").dblclick()
        self.assertEqual(page.locator("[data-key=shot]").nth(1).input_value(), "la nueva")
        page.locator("[data-key=shot]").nth(0).fill("otro plano")  # cambiar el plano pide revisar la toma otra vez
        self.click("tab", 2)
        self.assertFalse(page.locator("[data-ready]").first.is_checked())

    def test_otra_ventana_aprueba_o_retira(self):
        self.ready()
        two = self.window()
        self.pick(two)
        self.click("tab", 3, two)
        self.click("revoke", page=two)
        self.status("Aprobación retirada", two)
        self.click("tab", 4)
        self.page.locator("[data-key=lesson]").fill("algo")
        self.click("tab", 3)
        self.page.locator("[data-action=approve]").wait_for()  # al volver a Montaje ya no dice aprobada
        self.assertEqual(self.page.locator("[data-action=plan]").count(), 0)
        self.click("approve")
        self.status("Aprobada")
        self.click("tab", 4)
        self.page.locator("[data-key=lesson]").fill("algo más")
        self.click("tab", 3)
        self.exported()
        self.status("Sin guardar")  # descargar no tapa que falta guardar
        self.click("tab", 0, two)
        two.locator("[data-key=idea]").fill("otra")
        two.locator("#save").click()
        self.click("mine", page=two)
        self.status("Guardado", two)
        self.click("tab", 3)
        self.page.get_by_text("se guardó otra versión de esta ficha").wait_for()

    def test_mismo_archivo_e_impresion(self):
        self.page.locator("#file").wait_for()
        path = self.home / "ficha.json"
        for content in (b"", b"{roto", json.dumps(sheet(shoot="Encargo largo. " * 60)).encode()):  # corregido con el mismo nombre
            path.write_bytes(content)
            cdp = self.page.context.new_cdp_session(self.page)  # como el diálogo real: no avisa si el archivo es el mismo
            doc = cdp.send("DOM.getDocument")["root"]["nodeId"]
            node = cdp.send("DOM.querySelector", dict(nodeId=doc, selector="#file"))["nodeId"]
            cdp.send("DOM.setFileInputFiles", dict(files=[str(path)], nodeId=node))
            if len(content) < 9:
                self.seen("no es una ficha del taller")
                self.click("dismiss")
        self.status("Abierta sin guardar")
        self.click("tab", 2)
        self.page.emulate_media(media="print")
        self.assertTrue(self.page.locator("[data-key=shoot]").evaluate("e => e.scrollHeight <= e.clientHeight + 2"))
        self.page.emulate_media(media="screen")
        self.page.set_viewport_size(dict(width=390, height=800))
        self.click("tab", 0)
        self.page.locator("[data-key=title]").fill("Reel_IA_en_la_empresa_version_final_2026_12_28_corregido")
        self.click("tab", 1)
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def titles(self):
        return self.page.locator("#projects option").all_text_contents()[1:]

    def test_todo_cambio_avisa(self):
        """Quitar, subir, marcar y usar un gancho también cuentan como cambios sin guardar y pausan la aprobación."""
        self.ready()
        for tab, act in ((1, lambda: self.click("remove", 1)), (1, lambda: self.click("up")), (0, lambda: self.click("hook")),
                         (2, lambda: self.page.locator("[data-ready]").first.uncheck())):
            self.click("tab", 0)
            if tab == 0:
                self.page.locator("[data-key=hook0]").fill("Lo que diré")
                self.save()
            self.click("tab", tab)
            act()
            self.status("Sin guardar")
            self.click("tab", 3)
            self.assertEqual(self.page.locator("[data-action=plan]").count(), 0)
            self.page.locator("#new").click()
            self.pick()
            self.status("")

    def test_formato_y_proyecto(self):
        self.ready(quiet(10.2, 11.5), speech(0, 1))
        (self.root / "otro/original").mkdir(parents=True)
        shutil.copy(video(), self.root / "otro/original/toma.mp4")
        self.click("sources")
        self.page.locator("[data-key=source]").select_option("otro")
        self.assertEqual(self.page.locator("[data-key=clip]").first.input_value(), "")  # mismo nombre, otro video
        self.assertEqual(self.page.locator("[data-key=from]").first.input_value(), "")
        self.click("tab", 0)
        self.page.locator("[data-key=format]").select_option("horizontal")
        self.click("tab", 2)
        self.assertEqual(self.page.locator("[data-ready]:checked").count(), 0)

    def test_frase_elegida_se_recuerda(self):
        self.film()
        fichas.prepare(self.db)
        fichas.save(self.db, sheet(speech(0, 1, start="", end="", said="")))
        self.page.reload()
        self.pick()
        self.click("tab", 3)
        self.page.locator("[data-key=start]").select_option("0")
        self.page.locator("[data-key=end]").select_option("1")
        self.save()
        self.talk([dict(w, t="Otra") for w in WORDS])
        self.click("tab", 3)
        self.page.get_by_text("Antes decía · voz0 voz1").wait_for()

    def test_guardar_falla_al_aprobar(self):
        self.ready()
        self.page.locator("[data-key=end]").nth(0).select_option("0")
        self.page.locator("[data-action=approve]").wait_for()
        with mock.patch.object(fichas, "save", side_effect=sqlite3.OperationalError("disk is full")):
            self.click("approve")
            self.seen("No hay espacio")
        self.assertEqual(self.page.said, [])  # no pregunta ni aprueba la versión vieja

    def test_mientras_guarda(self):
        self.click("example")
        real, go = fichas.save, Barrier(2)
        with mock.patch.object(fichas, "save", lambda *a: (go.wait(), real(*a))[1]):
            self.page.locator("#save").click()
            self.status("Guardando…")
            state = self.page.evaluate("['main', '#projects', '#new', '#save'].map(s => document.querySelector(s)).map(e => e.inert || !!e.disabled)")
            go.wait()
            self.status("Guardado")
        self.assertEqual(state, [True] * 4)  # lo que escribiera ahora se perdería

    def test_descartar(self):
        """La lista dice lo que está guardado, pase lo que pase con lo que se descarta."""
        page = self.page
        self.click("example")
        page.locator("#new").click()
        self.assertEqual(self.titles(), [])  # nunca se guardó
        x, _ = fichas.save(self.db, sheet(title="Uno"))
        page.reload()
        self.pick()
        page.locator("[data-key=title]").fill("Dos")
        self.save()
        self.assertEqual(self.titles(), ["Dos"])
        page.locator("[data-key=title]").fill("Tres")
        page.locator("#new").click()
        self.assertEqual(self.titles(), ["Dos"])
        self.pick()
        self.click("history")
        self.click("restore")
        self.assertEqual(self.titles(), ["Uno"])
        page.locator("#new").click()
        self.assertEqual(self.titles(), ["Dos"])
        page.locator("#file").set_input_files(dict(name="f.json", mimeType="application/json", buffer=json.dumps(sheet(title="Archivo")).encode()))
        self.click("asnew")
        self.assertEqual(self.titles(), ["Archivo"])
        page.locator("#new").click()
        self.assertEqual(self.titles(), ["Dos"])
        page.agree = False
        self.pick()
        page.locator("[data-key=title]").fill("Cuatro")
        page.locator("#projects").select_option("")
        self.assertEqual(page.locator("#projects").input_value(), "f1")  # dijo que no

    def test_abre_la_vigente(self):
        fichas.prepare(self.db)
        x, _ = fichas.save(self.db, sheet(idea="vieja"))
        fichas.save(self.db, sheet(id="f2", title="Otra"))
        self.page.reload()
        self.page.locator("#projects option").nth(2).wait_for(state="attached")
        y, _ = fichas.save(self.db, {**x, "idea": "de otra ventana"})
        idea = self.page.locator("[data-key=idea]")
        self.page.locator("#projects").select_option("f1")
        self.status("")
        self.assertEqual(idea.input_value(), "de otra ventana")
        fichas.save(self.db, {**y, "idea": "otra más"})
        idea.fill("la mía")
        self.page.locator("#save").click()
        self.seen("Lo que escribiste sigue aquí")
        self.click("apart")
        self.status("Guardado")
        self.assertEqual(sorted(self.titles()), ["Otra", "Título", "Título (copia)"])

    def test_sin_copias(self):
        self.click("example")
        self.save()
        [f.unlink() for f in fichas.saved(self.db)]
        self.db.write_bytes(b"basura" * 1000)
        self.page.locator("[data-key=idea]").fill("lo último")
        self.page.locator("#save").click()
        self.page.get_by_text("Empezar sin fichas").click()
        self.status("Sin guardar")
        self.save()
        self.assertEqual(self.stored()["idea"], "lo último")

    def test_danadas_se_descargan(self):
        fichas.prepare(self.db)
        x, _ = fichas.save(self.db, sheet())
        query(self.db, "INSERT OR REPLACE INTO reels VALUES ('f1', 5, '{rota')")
        query(self.db, "INSERT OR REPLACE INTO reels VALUES ('f1', 6, '{roto')")
        self.page.reload()
        for action, text in (("raw", "{roto"), ("rawold", "{rota")):
            with self.page.expect_download() as d:
                self.click(action)
            self.assertEqual(d.value.path().read_text(), text)
            self.click("rescue")
        for text, pin in (("Dejar de conservar", 1), ("Conservar siempre", 0)):
            self.click("keep")
            self.page.locator("[data-action=keep]").first.get_by_text(text).wait_for()
            self.assertEqual(fichas.history(self.db, "f1")[0]["pin"], pin)
        self.click("restore")
        self.save()
        self.page.locator("#new").click()
        self.assertEqual(self.page.locator("[data-action=rescue]").count(), 0)

    def test_aviso_al_guardar(self):
        self.click("example")
        with mock.patch.object(fichas, "copy", side_effect=OSError(28, "No space left on device")):
            self.save()
        self.seen("No pude hacer la copia de seguridad")

    def test_el_guion_no_dice_aprobada(self):
        self.ready()
        self.click("tab", 1)
        with self.page.expect_download() as d:  # se descarga sin comprobar las tomas: no puede asegurarlo
            self.click("doc")
        self.assertNotIn("Aprobada", d.value.path().read_text())

    def test_aviso_nuevo_al_aprobar(self):
        self.film(words=[])
        fichas.prepare(self.db)
        fichas.save(self.db, sheet(quiet(3, 5.95)))
        self.page.reload()
        self.pick()
        self.click("tab", 3)
        self.page.locator("[data-action=approve]").wait_for()
        self.talk(WORDS)  # se transcribe con Montaje abierto
        self.click("approve")
        self.seen("Lee los avisos y vuelve a aprobar")
        self.page.locator("#checks").get_by_text("ahí se oye «voz3 voz4 voz5»").wait_for()
        self.click("approve")
        self.status("Aprobada")
        self.assertIn("ahí se oye «voz3 voz4 voz5»", self.page.said[-1])


if __name__ == "__main__":
    unittest.main()
