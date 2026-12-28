"""Del taller AOP al editor: lo aprobado abre un proyecto sin plan, se puede revertir y nunca pisa un plan que ya existe."""
import shutil, sqlite3, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
from unittest import mock

from prueba_editor import ConServidor
import aprobados, reel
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

    def test_quitar_el_plan_guarda_lo_ultimo(self):
        """Lo que se ajustó hace un momento también queda en Versiones, aunque la copia automática sea cada pocos minutos."""
        self.empezar(self.aprobar(voz(self.ws, 0, 4)))
        for t in ("Uno", "Dos"):
            self.editar(op="agregar", datos={"tipo": "texto", "t": 1, "texto": t})
        ultimo = (self.p / "plan.json").read_bytes()
        self.assertEqual(self.editar(op="sin_plan")[0].status, 200)
        self.assertIn(ultimo, [f.read_bytes() for f in (self.p / "trabajo/versiones").glob("*.json")])

    def test_quitar_espera_a_quien_lo_este_leyendo(self):
        """En Windows, un antivirus o el sondeo pueden tenerlo abierto un instante."""
        self.empezar(self.aprobar(voz(self.ws, 0, 4)))
        base, quitar, veces = self.base(), Path.unlink, []

        def ocupado(f, **k):
            if f.name == "plan.json" and len(veces) < 3:
                veces.append(1)
                raise PermissionError(13, "en uso")
            return quitar(f, **k)
        with mock.patch.object(Path, "unlink", ocupado):
            r, d = self.pedir("/api/editar", {"base": base, "op": "sin_plan"})
        self.assertEqual((r.status, len(veces), (self.p / "plan.json").exists()), (200, 3, False), d)

    def test_sin_espacio_no_deja_nada_a_medias(self):
        hecho, escribe = self.aprobar(voz(self.ws, 0, 4)), Path.write_bytes

        def lleno(f, datos):
            escribe(f, datos[:0])
            raise OSError(28, "No space left on device")
        with mock.patch.object(Path, "write_bytes", lleno), mock.patch("traceback.print_exc"):
            self.assertEqual(self.empezar(hecho)[0].status, 500)
        self.assertFalse((self.p / "plan.json").exists())
        self.assertEqual(self.pedir("/api/versiones")[1]["versiones"], [])
        self.assertEqual(list((self.p / "trabajo/versiones").glob("*.json")), [])
        self.assertEqual(self.empezar(hecho)[0].status, 200)

    def test_claude_escribe_mientras_se_resuelve(self):
        hecho, suyo, vista = self.aprobar(voz(self.ws, 0, 4)), {"cortes": [{"clip": "toma.mp4", "inicio": 0.2, "fin": 4}]}, self.ed.vista

        def lenta(plan):
            escribir(self.p / "plan.json", suyo)
            return vista(plan)
        with mock.patch.object(self.ed, "vista", lenta):
            self.assertEqual(self.empezar(hecho)[0].status, 409)
        self.assertEqual(leer(self.p / "plan.json"), suyo)

    def test_no_cruza_proyectos(self):
        """Una pestaña vieja puede hablarle al editor de otro proyecto: en uno sin plan, la base vacía es igual en todos."""
        otro = self.p.with_name(self.p.name + "_b")
        self.addCleanup(shutil.rmtree, otro, ignore_errors=True)
        shutil.copytree(self.p, otro)
        r, d = self.empezar(self.aprobar(voz(self.ws, 0, 4), source=otro.name))
        self.assertEqual((r.status, "es de otro proyecto" in d["error"]), (400, True), d)
        hecho = self.aprobar(voz(self.ws, 0, 4), id="f2")
        r, d = self.empezar(hecho, id="f2", proyecto=otro.name)
        self.assertEqual((r.status, self.nombre in d["error"]), (409, True), d)
        self.assertFalse((self.p / "plan.json").exists())
        self.assertEqual(self.pedir("/api/cambio")[1]["proyecto"], self.nombre)
        self.assertEqual(self.empezar(hecho, id="f2", proyecto=self.nombre)[0].status, 200)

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
        self.assertEqual(c["escenas"][1]["falta"], "le faltan 0.5 s")
        self.assertEqual((c["mas"], c["orden"], c["formato"]), (["«Llegaba antes» (toma.mp4)"], True, True))

    def queda(self, *cortes, **mas):
        """Escribe ese plan y devuelve cómo quedó cada escena, lo que hay de más y si cambió el orden."""
        escribir(self.p / "plan.json", {"cortes": list(cortes), **mas})
        c = self.compara()
        return [e["falta"] or e["estado"] for e in c["escenas"]], c["mas"], c["orden"]

    def test_escena_sin_voz_repetida_estirada_o_al_reves(self):
        a, s, b, d = self.hecho["cortes"]
        for dice, cs in {"igual": (s,), "se ve más de una vez": (s, s), "se ve en otro orden": ({**s, "inicio": 2.6}, {**s, "fin": 2.6}),
                         "le faltan 0.5 s": ({**s, "fin": 2.6}, {**s, "fin": 2.6})}.items():
            self.assertEqual(self.queda(a, *cs, b, d), (["igual", dice, "igual", "igual"], [], False), dice)
        for medio, cambia in ((2.6, True), (2.8, False)):  # el orden lo da donde está la mayor parte
            self.assertEqual(self.queda(a, {**s, "fin": medio}, b, {**s, "inicio": medio}, d), (["igual", "va partida, con otra parte en medio", "igual", "igual"], [], cambia))
        # el silencio que sobra junto a una frase, y el que está solo
        larga = {**d, "fin": d["fin"] + 0.7}
        self.assertEqual(self.queda(a, s, b, larga)[0][:3], ["igual"] * 3)
        self.assertRegex(self.queda(a, s, b, larga)[0][3], r"trae 0\.\d s más sin voz")
        self.assertEqual(self.queda(a, s, b, d, {"clip": "toma.mp4", "inicio": 5.5, "fin": 6}), (["igual"] * 4, ["0.5 s sin voz (toma.mp4)"], False))
        self.hecho = self.aprobar(voz(self.ws, 0, 4), silencio(5.6, 5.9))
        a, s = self.hecho["cortes"]
        for fin, dice in ((5.98, "igual"), (6.4, "dura 0.5 s más")):
            self.assertEqual(self.queda(a, {**s, "fin": fin}), (["igual", dice], [], False))

    def test_frase_partida_repetida_o_en_otro_orden(self):
        a, s, b, d = self.hecho["cortes"]
        w = self.ws
        a1, a2 = {**a, "fin": w[1]["f"]}, {**a, "inicio": w[2]["i"]}
        self.assertEqual(self.queda(a1, a2, s, b, d), (["igual"] * 4, [], False))
        self.assertEqual(self.queda(a1, b, a2, s, d)[0], ["va partida, con otra parte en medio", "igual", "igual", "igual"])
        for cs in ((a, a), (a2, a1)):
            self.assertEqual(self.queda(*cs, s, b, d), (["se oye en otro orden o más de una vez", "igual", "igual", "igual"], [], False))
        self.assertEqual(self.queda(b, a, s, d), (["igual"] * 4, [], True))
        otra = {"clip": "toma.mp4", "inicio": w[5]["i"], "fin": w[6]["f"]}
        self.assertEqual(self.queda(a1, otra, a2, s, b, d)[:2], (["va partida, con otra parte en medio", "igual", "igual", "igual"], ["«Llegaba antes» (toma.mp4)"]))

    def test_el_aire_de_una_frase_no_es_la_escena_de_al_lado(self):
        """S empieza justo donde acaba A en la toma, pero va al final del Reel. Quitar y recuperar una palabra le deja 0.12 s de aire a A."""
        w = self.ws
        self.hecho = self.aprobar(voz(w, 0, 4), voz(w, 11, 15), silencio(2.05, 3.1))
        a, b, s = self.hecho["cortes"]
        a = {**a, "fin": 2.16}
        self.assertEqual(self.queda(a, b, s), (["igual"] * 3, [], False))
        self.assertEqual(self.queda(a, b), (["igual", "igual", "fuera"], [], False))

    def test_unir_dos_escenas_seguidas(self):
        self.hecho = self.aprobar(voz(self.ws, 0, 4), silencio(2.05, 3.1), voz(self.ws, 5, 10))
        a, s, b = self.hecho["cortes"]
        juntas = {**a, "fin": b["fin"]}
        self.assertEqual(self.queda(juntas, pausa_maxima=0), (["igual"] * 3, [], False))
        self.assertEqual(self.queda(juntas), (["igual", "fuera", "igual"], [], False))  # el montaje quitó esa pausa: la escena ya no se ve
        self.assertEqual(self.queda({**a, "fin": 2.4}, {**b, "inicio": 2.4}, pausa_maxima=0), (["igual"] * 3, [], False))

    def test_se_compara_lo_que_se_ve(self):
        """Los segundos escritos en el plan no son los del Reel: el montaje deja aire y quita pausas."""
        w = self.ws
        self.hecho = self.aprobar(voz(w, 0, 4), voz(w, 11, 15), silencio(2.05, 3.1))
        a, b, s = self.hecho["cortes"]
        self.assertEqual(self.queda({**a, "fin": 2.25}, b, s), (["igual"] * 3, [], False))  # el aire ya llegaba hasta ahí
        con_aire = self.queda(a, b, s, aire=1)[0]
        self.assertRegex(con_aire[1], r"trae \d\.\d s más sin voz")
        self.assertEqual(con_aire[2], "se ve más de una vez")
        # una pausa de fondo que lo aprobado acorta y el plan conserva
        self.hecho = self.aprobar(voz(w, 0, 4), silencio(3.0, 5.98, note="se oye de fondo"))
        a, s = self.hecho["cortes"]
        self.assertEqual(self.queda(a, s), (["igual"] * 2, [], False))
        quitada = sum(t["quitada"]["duracion"] for t in aprobados.montar(self.p, {"cortes": [a, s]}) if t["quitada"])
        if quitada:
            self.assertEqual(self.queda(a, {**s, "pausa_maxima": 0})[0], ["igual", f"dura {quitada:.1f} s más"])

    def test_escena_tan_corta_como_el_aire(self):
        """Entre dos frases casi pegadas, la escena se ve completa aunque los cortes se partan en otro punto."""
        f, w = self.p / "trabajo/toma.palabras.json", leer(self.p / "trabajo/toma.palabras.json")
        self.addCleanup(f.write_bytes, f.read_bytes())
        w[5]["i"] = 2.45
        escribir(f, w)
        self.hecho = self.aprobar(voz(w, 0, 4), silencio(2.05, 2.44), voz(w, 5, 10))
        a, s, b = self.hecho["cortes"]
        for cs in ((a, s, b), ({**a, "fin": b["fin"]},), ({**a, "fin": 2.25}, {**b, "inicio": 2.25})):
            self.assertEqual(self.queda(*cs), (["igual"] * 3, [], False), cs)

    def test_una_toma_ajena_en_medio(self):
        a, s, b, d = self.hecho["cortes"]
        w, ajena = self.ws, {"clip": "toma.mp4", "inicio": 5.5, "fin": 6}
        partes = {**a, "fin": w[1]["f"]}, {**a, "inicio": w[2]["i"]}
        self.assertEqual(self.queda(partes[0], ajena, partes[1], s, b, d), (["va partida, con otra parte en medio", "igual", "igual", "igual"], ["0.5 s sin voz (toma.mp4)"], False))
        self.assertEqual(self.queda(a, {**s, "fin": 2.6}, ajena, {**s, "inicio": 2.6}, b, d)[0], ["igual", "va partida, con otra parte en medio", "igual", "igual"])
        media = {"clip": "toma.mp4", "inicio": (w[5]["i"] + w[5]["f"]) / 2 + 0.01, "fin": w[5]["f"]}
        self.assertRegex(self.queda(a, s, b, d, media)[1][0], r"^0\.\d s con una palabra cortada \(toma\.mp4\)$")

    def test_plan_que_no_se_puede_armar(self):
        for escrito in ({"cortes": []}, {"cortes": "no"}, {}, [1], {"cortes": [{"clip": "toma.mp4", "inicio": 2, "fin": 0.3}]},
                        {"cortes": [{"clip": "no.mp4", "inicio": 0, "fin": 1}]}):
            escribir(self.p / "plan.json", escrito)
            x, = self.ver()["propuestas"]
            self.assertIsNone(x["compara"])
            self.assertIn("hasta que tu plan se pueda armar", x["error"], escrito)
            self.assertGreater(x["duracion"]["final"], 1)
        (self.p / "plan.json").write_text("{", encoding="utf-8")
        self.assertIn("hasta que tu plan se pueda armar", self.ver()["propuestas"][0]["error"])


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

    def test_no_toca_una_escritura_a_medias(self):
        """Si la computadora se apagó mientras el taller guardaba, terminarlo le toca al taller, no al editor."""
        hecho = self.aprobar(voz(self.ws, 0, 4))
        codigo = ("import os, sqlite3, sys; c = sqlite3.connect(sys.argv[1], isolation_level=None); c.execute('PRAGMA cache_size = 1'); c.execute('BEGIN IMMEDIATE'); "
                  "c.execute('CREATE TABLE t (x)'); [c.execute('INSERT INTO t VALUES (?)', ('x' * 4000,)) for _ in range(200)]; os._exit(1)")
        subprocess.run([sys.executable, "-c", codigo, str(self.db)])
        antes = {f.name: f.read_bytes() for f in self.db.parent.iterdir()}
        self.assertIn("aop.sqlite-journal", antes)
        self.assertIn("No pude leer", self.ver()["aviso"])
        self.assertIn("No pude leer", self.empezar(hecho)[1]["error"])
        self.assertEqual({f.name: f.read_bytes() for f in self.db.parent.iterdir()}, antes)
        self.assertIsNone(fichas.prepare(self.db))  # el taller sí la termina
        self.assertEqual(len(self.ver()["propuestas"]), 1)

    def test_taller_a_medio_instalar(self):
        with mock.patch.object(aprobados, "taller", side_effect=ModuleNotFoundError("fichas")):
            self.assertEqual(self.pedir("/api/cambio")[0].status, 200)
            self.assertIn("No pude leer", self.ver()["aviso"])

    def test_texto_roto_no_esconde_lo_demas(self):
        self.aprobar(voz(self.ws, 0, 4), title="Medio emoji \ud83d")
        self.aprobar(voz(self.ws, 5, 10), id="f2", title="Sana")
        self.assertEqual({x["titulo"] for x in self.ver()["propuestas"]}, {"Medio emoji ?", "Sana"})

    def test_editar_sin_plan_lo_dice_claro(self):
        r, d = self.editar(op="quitar", datos={"tipo": "corte", "n": 0})
        self.assertEqual((r.status, d["error"]), (400, "el proyecto quedó sin plan: no hay nada que cambiar"))

    def test_lista_dice_que_hay_algo_aprobado(self):
        def linea():
            with mock.patch("builtins.print") as di:
                reel.lista(None)
            return next(c.args[0] for c in di.call_args_list if c.args[0].startswith(self.nombre + ":"))
        self.assertNotIn("aprobado", linea())
        self.aprobar(voz(self.ws, 0, 4))
        self.assertTrue(linea().endswith("aprobado en el taller sí"))
        f, sana = self.p / "trabajo/toma.palabras.json", self.db.read_bytes()
        self.addCleanup(f.write_bytes, f.read_bytes())
        escribir(f, self.ws[:-1])
        self.assertTrue(linea().endswith("aprobado en el taller en pausa"))
        self.db.write_bytes(b"no es una base" * 400)
        self.assertTrue(linea().endswith("aprobado en el taller no se pudo leer"))
        self.db.write_bytes(sana)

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
