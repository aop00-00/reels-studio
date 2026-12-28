"""Del taller AOP al editor: lo aprobado abre un proyecto sin plan, se puede revertir y nunca pisa un plan que ya existe."""
import shutil, sqlite3, tempfile, threading, unittest
from pathlib import Path
from unittest import mock

from prueba_editor import ConServidor
import aprobados
from comun import RAIZ, escribir, leer

aprobados.taller()  # pone el taller en la ruta
import fichas, material  # noqa: E402


def voz(ws, a, z, **k):
    return {"id": f"v{a}-{z}", "kind": "voz", "text": "lo que diré", "shot": "mi cara", "reason": "gancho", "sound": "mi voz", "clip": "toma.mp4",
            "start": str(a), "end": str(z), "from": "", "to": "", "said": " ".join(w["t"] for w in ws[a:z + 1]), "ready": True, **k}


def silencio(a, z, **k):
    return {**voz([], 0, -1), "id": f"s{a}", "kind": "ambiente", "text": "", "start": "", "end": "", "from": a, "to": z, "said": "", **k}


class ConTaller(ConServidor):
    """El taller de verdad, con su base en una carpeta temporal: nunca la del usuario."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.db = Path(d.name) / "aop.sqlite"
        p = mock.patch.object(fichas, "home", lambda: self.db)
        p.start()
        self.addCleanup(p.stop)
        for f in (self.p / "plan.json", *(self.p / "trabajo/versiones").glob("*")):
            f.unlink(missing_ok=True)
        self.ws = leer(self.p / "trabajo/toma.palabras.json")

    def aprobar(self, *escenas, id="f1", **k):
        """Escribe la ficha, la guarda y la aprueba como lo haría el usuario en el taller."""
        self.assertIsNone(fichas.prepare(self.db))
        rev = next((x["rev"] for x in fichas.projects(self.db)[0] if x["id"] == id), 0)
        ficha = {"id": id, "rev": rev, "version": fichas.VERSION, "title": "Entreno solo", "template": "reflection", "format": "vertical", "pillar": "fitness",
                 "duration": 43, "source": self.nombre, "results": [{}, {}, {}], "scenes": list(escenas), **k}
        item, _ = fichas.save(self.db, ficha)
        return material.approve(self.db, self.p.parent, id, item["rev"])

    def base(self):
        return self.pedir("/api/cambio")[1]["base"]

    def editar(self, **d):
        return self.pedir("/api/editar", {"base": self.base(), **d})

    def empezar(self, hecho, id="f1", **d):
        return self.editar(op="aprobado", datos={"ficha": id, "huella": hecho["huella"]}, **d)

    def ver(self):
        r, d = self.pedir("/api/aprobados")
        self.assertEqual(r.status, 200, d)
        return d


class Empezar(ConTaller):
    def test_abre_los_cortes_y_se_revierte(self):
        hecho = self.aprobar(voz(self.ws, 0, 4), silencio(2.2, 3.1), voz(self.ws, 11, 15))
        x, = self.ver()["propuestas"]
        self.assertEqual((x["titulo"], x["objetivo"], x["cambios"], x["error"], x["compara"]), ("Entreno solo", 43, [], None, None))
        self.assertEqual([s["dice"] for s in x["escenas"]], ["Nadie lo veía entrenar solo.", "", "Y un día todo cambió."])
        self.assertFalse((self.p / "plan.json").exists())  # ver no escribe nada
        self.assertFalse((self.p / "trabajo/linea.json").exists())
        r, d = self.empezar(hecho)
        self.assertEqual(r.status, 200, d)
        self.assertEqual(leer(self.p / "plan.json"), {"formato": "vertical", "cortes": hecho["cortes"]})
        self.assertEqual(" ".join(w["t"] for w in d["linea"]["palabras"]), "Nadie lo veía entrenar solo. Y un día todo cambió.")
        self.assertAlmostEqual(d["linea"]["duracion"], x["duracion"]["final"], 2)  # la duración prometida es la del Reel
        self.assertGreater(x["duracion"]["final"], x["duracion"]["elegido"])
        guardado = (self.p / "plan.json").read_bytes()
        r, d = self.editar(op="sin_plan")
        self.assertEqual((r.status, d["plan"], d["linea"], d["base"], self.base()), (200, None, None, "", ""))
        self.assertFalse((self.p / "plan.json").exists())
        v = self.pedir("/api/versiones")[1]["versiones"]
        self.assertEqual([x["nombre"] for x in v], ["Aprobado en el taller"])
        self.assertEqual(self.editar(version=v[0]["archivo"])[0].status, 200)  # y se puede volver
        self.assertEqual((self.p / "plan.json").read_bytes(), guardado)

    def test_horizontal_y_en_el_orden_aprobado(self):
        hecho = self.aprobar(voz(self.ws, 11, 15), voz(self.ws, 0, 1), format="horizontal")
        d = self.empezar(hecho)[1]
        self.assertEqual((d["formato"], d["linea"]["ancho"]), ("horizontal", 1920))
        self.assertEqual(" ".join(w["t"] for w in d["linea"]["palabras"]), "Y un día todo cambió. Nadie lo")
        self.assertEqual(self.reel("armar", self.nombre, "--simular")[0], 0)

    def test_editar_y_volver_a_lo_aprobado(self):
        hecho = self.aprobar(voz(self.ws, 0, 4), voz(self.ws, 11, 15))
        self.empezar(hecho)
        self.assertEqual(self.editar(op="agregar", datos={"tipo": "texto", "t": 1, "texto": "Hola"})[0].status, 200)
        self.assertEqual(self.editar(op="quitar", datos={"tipo": "corte", "n": 0})[0].status, 200)
        v = next(x for x in self.pedir("/api/versiones")[1]["versiones"] if x["nombre"] == "Aprobado en el taller")
        self.assertEqual(self.editar(version=v["archivo"])[1]["plan"]["cortes"], hecho["cortes"])

    def test_nunca_pisa_un_plan(self):
        hecho = self.aprobar(voz(self.ws, 0, 4))
        for escrito in ('{"cortes": [{"clip": "toma.mp4", "inicio": 0.2, "fin": 4}], "mio": 1}', '{"cortes": [', ""):
            (self.p / "plan.json").write_text(escrito, encoding="utf-8")
            r, d = self.empezar(hecho)
            self.assertEqual(r.status, 400, d)
            self.assertIn("ya tiene plan", d["error"])
            self.assertEqual((self.p / "plan.json").read_text(encoding="utf-8"), escrito)

    def test_claude_escribe_el_plan_mientras_se_comprueba(self):
        hecho, suyo = self.aprobar(voz(self.ws, 0, 4)), {"cortes": [{"clip": "toma.mp4", "inicio": 0.2, "fin": 4}]}
        exportar = material.export

        def lento(*a):
            escribir(self.p / "plan.json", suyo)
            return exportar(*a)
        with mock.patch.object(material, "export", lento):
            r, d = self.empezar(hecho)
        self.assertEqual((r.status, d["conflicto"]), (409, True))
        self.assertEqual(leer(self.p / "plan.json"), suyo)

    def test_dos_clics_a_la_vez(self):
        hecho, salen, espera = self.aprobar(voz(self.ws, 0, 4)), [], threading.Barrier(2)

        def clic():
            espera.wait()
            salen.append(self.pedir("/api/editar", {"base": "", "op": "aprobado", "datos": {"ficha": "f1", "huella": hecho["huella"]}})[0].status)
        hilos = [threading.Thread(target=clic) for _ in range(2)]
        [h.start() for h in hilos], [h.join() for h in hilos]
        self.assertEqual(sorted(salen)[0], 200)
        self.assertIn(sorted(salen)[1], (400, 409))
        self.assertEqual(leer(self.p / "plan.json")["cortes"], hecho["cortes"])
        self.assertEqual(len(self.pedir("/api/versiones")[1]["versiones"]), 1)

    def test_deshacer_no_quita_un_plan_que_cambio(self):
        self.empezar(self.aprobar(voz(self.ws, 0, 4)))
        vieja, suyo = self.base(), {"cortes": [{"clip": "toma.mp4", "inicio": 0.2, "fin": 4}]}
        escribir(self.p / "plan.json", suyo)
        r, d = self.pedir("/api/editar", {"base": vieja, "op": "sin_plan"})
        self.assertEqual((r.status, d["conflicto"]), (409, True))
        self.assertEqual(leer(self.p / "plan.json"), suyo)


class YaNoSirve(ConTaller):
    """Todo lo que retira o deja en pausa una aprobación en el taller también la detiene aquí."""

    def setUp(self):
        super().setUp()
        self.video, self.voces = self.p / "original/toma.mp4", self.p / "trabajo/toma.palabras.json"
        antes = {f: f.read_bytes() for f in (self.video, self.voces)}
        self.addCleanup(lambda: [f.write_bytes(x) for f, x in antes.items()])
        self.hecho = self.aprobar(voz(self.ws, 0, 4))

    def rechaza(self, dice):
        r, d = self.empezar(self.hecho)
        self.assertEqual(r.status, 400, d)
        self.assertIn(dice, d["error"])
        self.assertFalse((self.p / "plan.json").exists())

    def test_otro_video_del_mismo_tamano(self):
        x = bytearray(self.video.read_bytes())
        x[len(x) // 2] ^= 1
        self.video.write_bytes(x)
        self.assertEqual(self.ver()["propuestas"][0]["cambios"], [])  # a simple vista es el mismo: lo detecta al usarlo
        self.rechaza("el video no es el mismo")

    def test_video_cambiado_o_ausente(self):
        self.video.write_bytes(self.video.read_bytes() + b"x")
        x, = self.ver()["propuestas"]
        self.assertEqual((x["cambios"], x["duracion"], x["compara"]), (["toma.mp4: el video no es el mismo"], None, None))
        self.rechaza("el video no es el mismo")

    def test_otra_transcripcion(self):
        escribir(self.voces, [{**w, "i": w["i"] + 0.01} for w in self.ws])
        self.assertEqual(self.ver()["propuestas"][0]["cambios"], ["toma.mp4: la transcripción cambió"])
        self.rechaza("la transcripción cambió")

    def test_retirada_o_cambiada_en_el_taller(self):
        self.aprobar(voz(self.ws, 0, 3))
        self.rechaza("se aprobó una versión distinta")
        ficha = fichas.projects(self.db)[0][0]
        fichas.save(self.db, {**ficha, "idea": "otra"})
        self.assertEqual(self.ver(), {"propuestas": [], "aviso": None})
        self.rechaza("ya no está aprobado")


class Comparar(ConTaller):
    def setUp(self):
        super().setUp()
        self.hecho = self.aprobar(voz(self.ws, 0, 4), silencio(2.2, 3.1), voz(self.ws, 11, 15), voz(self.ws, 16, 20))
        self.empezar(self.hecho)

    def compara(self):
        antes = (self.p / "plan.json").read_bytes()
        x, = self.ver()["propuestas"]
        self.assertEqual((self.p / "plan.json").read_bytes(), antes)
        return x["compara"]

    def test_igual_aunque_se_ajuste_a_mano(self):
        plan = leer(self.p / "plan.json")
        plan["cortes"][0] |= {"zoom": 1.2, "x": 0.4, "color": "sobrio", "fin": plan["cortes"][0]["fin"] + 0.1}
        plan |= {"gancho": {"texto": "Hola", "hasta": 1}, "textos": [{"texto": "2026", "estilo": "fecha", "inicio": 0.5, "duracion": 1}], "aire": 0.3}
        escribir(self.p / "plan.json", plan)
        self.assertEqual(self.editar(op="dividir", datos={"t": 1.0, "iman": True})[0].status, 200)
        self.assertEqual(len(leer(self.p / "plan.json")["cortes"]), 5)
        self.assertEqual(self.compara(), {"escenas": [{"estado": "igual", "falta": ""}] * 4, "mas": [], "orden": False, "formato": False})

    def test_dice_que_cambio(self):
        cs = leer(self.p / "plan.json")["cortes"]
        w = self.ws
        escribir(self.p / "plan.json", {"formato": "horizontal", "cortes": [
            cs[3], {**cs[0], "fin": w[2]["f"]}, {**cs[1], "fin": 2.6}, {"clip": "toma.mp4", "inicio": w[5]["i"], "fin": w[6]["f"]}]})
        c = self.compara()
        self.assertEqual([e["estado"] for e in c["escenas"]], ["cambio", "cambio", "fuera", "igual"])
        self.assertEqual(c["escenas"][0]["falta"], "le falta «entrenar solo.»")
        self.assertEqual(c["escenas"][1]["falta"], "dura 0.4 s de 0.9")
        self.assertEqual((c["mas"], c["orden"], c["formato"]), (["«Llegaba antes» (toma.mp4)"], True, True))

    def test_plan_que_no_se_puede_armar(self):
        for escrito in ({"cortes": []}, {"cortes": "no"}, {}, [1]):
            escribir(self.p / "plan.json", escrito)
            x, = self.ver()["propuestas"]
            self.assertIsNone(x["compara"])
            self.assertIn("hasta que tu plan se pueda armar", x["error"], escrito)
            self.assertGreater(x["duracion"]["final"], 1)
        (self.p / "plan.json").write_text("{", encoding="utf-8")
        self.assertEqual(len(self.ver()["propuestas"]), 1)


class SinTaller(ConTaller):
    def test_el_editor_no_depende_del_taller(self):
        self.assertEqual(self.ver(), {"propuestas": [], "aviso": None})  # nunca se ha usado
        self.assertFalse(self.db.exists())  # y preguntar no crea nada
        self.assertEqual(self.pedir("/api/cambio")[1]["aprobados"], "")
        with mock.patch.object(aprobados, "TALLER", RAIZ / "nada"):
            self.assertEqual(self.ver(), {"propuestas": [], "aviso": None})
            r, d = self.editar(op="aprobado", datos={"ficha": "f1", "huella": "x"})
            self.assertEqual((r.status, "no encuentro las fichas" in d["error"]), (400, True))

    def test_base_danada_ocupada_o_de_otra_version(self):
        self.aprobar(voz(self.ws, 0, 4))
        sana = self.db.read_bytes()
        self.db.write_bytes(b"no es una base" * 400)
        self.assertIn("No pude leer", self.ver()["aviso"])
        self.assertEqual(self.pedir("/api/estado")[0].status, 200)
        self.db.write_bytes(sana)
        con = sqlite3.connect(self.db)
        con.execute("PRAGMA user_version = 1")
        con.close()
        self.assertEqual(self.ver(), {"propuestas": [], "aviso": None})

    def test_solo_lo_de_este_proyecto(self):
        self.aprobar(voz(self.ws, 0, 4))
        otro = self.p.with_name(self.p.name + "_otro")
        self.addCleanup(shutil.rmtree, otro, ignore_errors=True)
        shutil.copytree(self.p, otro)
        self.aprobar(voz(self.ws, 5, 10), id="f2", title="De otro", source=otro.name)
        self.aprobar(voz(self.ws, 11, 15), id="f3", title="Otra versión", format="horizontal")
        self.assertEqual({x["titulo"] for x in self.ver()["propuestas"]}, {"Entreno solo", "Otra versión"})

    def test_la_marca_cambia_cuando_el_taller_guarda(self):
        self.aprobar(voz(self.ws, 0, 4))
        uno = self.pedir("/api/cambio")[1]["aprobados"]
        self.aprobar(voz(self.ws, 0, 3))
        self.assertNotEqual(self.pedir("/api/cambio")[1]["aprobados"], uno)
