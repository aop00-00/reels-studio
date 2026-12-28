import json, unittest
from unittest import mock

from base import Caso
import control, montaje
from comun import FPS, sondear


class Tiempos(Caso):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.clip()

    def resolver(self, **extra):
        plan = self.plan(**extra)
        return montaje.resolver(self.p, plan, montaje.usar_formato(plan))

    def test_no_pierde_una_palabra_corta_entre_cortes_seguidos(self):
        """«solo | y nadie»: la «y» dura casi nada y el segundo corte empieza donde terminó el cuadro anterior."""
        for ms in range(0, 34, 3):
            t, ws = 0.3, []
            for w, d in (("Entreno", 0.3), ("solo", 0.3 + ms / 1000), ("y", 0.02), ("nadie", 0.3), ("mira", 0.3)):
                ws.append({"t": w, "i": round(t, 3), "f": round(t + d, 3)})
                t = ws[-1]["f"]
            plan = {"cortes": [{"clip": "toma.mp4", "inicio": ws[a]["i"], "fin": ws[z]["f"]} for a, z in ((0, 1), (2, 4))]}
            with mock.patch.object(montaje, "leer", lambda f: ws):
                ts = montaje.tramos(plan, self.p)
            self.assertEqual([w["t"] for w in montaje.palabras(ts, plan)], [w["t"] for w in ws], ms)

    def test_quita_pausas_largas(self):
        r = self.resolver()
        self.assertEqual(len([t for t in r["ts"] if t["quitada"]]), 3)
        self.assertEqual(r["cuadros"], sum(t["cuadros"] for t in r["ts"]))

    def test_broll_junto_a_una_pausa_quitada_no_deja_destello(self):
        """El hueco que deja el aire de la voz se cierra solo, igual que en un corte."""
        r = self.resolver(broll=[{"archivo": "broll.mp4", "desde": 1, "inicio": {"frase": "Llegaba antes"}, "hasta": {"frase": "gimnasio"},
                                  "motivo": "mostrar", "razon": "x"}])
        cortos = [(tipo, (e - a) / FPS) for tipo, _, a, e, _ in r["segs"] if tipo == "camara" and e - a < montaje.DESTELLO]
        self.assertEqual(cortos, [])
        bases = [t["base"] for t in r["ts"]]
        self.assertIn(r["broll"][0]["a"], bases)
        self.assertIn(r["broll"][0]["e"], bases)

    def test_sin_material_el_broll_no_se_estira(self):
        r = self.resolver(broll=[{"archivo": "broll.mp4", "desde": 3.95, "inicio": {"frase": "Llegaba antes"}, "duracion": 2,
                                  "motivo": "mostrar", "razon": "x"}])
        self.assertLessEqual((r["broll"][0]["e"] - r["broll"][0]["a"]) / FPS, 6 - 3.95 + 1 / FPS)

    def test_respirar_conserva_la_pausa(self):
        r = self.resolver(broll=[{"archivo": "broll.mp4", "inicio": {"frase": "solo"}, "hasta": {"frase": "Llegaba"},
                                  "motivo": "respirar", "razon": "x"}])
        self.assertEqual(len([t for t in r["ts"] if t["quitada"]]), 2)

    def test_errores_claros(self):
        for extra, dice in (({"broll": [{"archivo": "nada.mp4", "inicio": 0, "duracion": 1}]}, "no encuentro el recurso"),
                            ({"textos": [{"texto": "x", "inicio": {"frase": "frase que nadie dijo"}}]}, "Lo más parecido"),
                            ({"formato": "cuadrado"}, "no existe")):
            with self.assertRaises(SystemExit) as e:
                self.resolver(**extra)
            self.assertIn(dice, str(e.exception))

    def test_aviso_de_duracion(self):
        self.assertIsNone(control.aviso_duracion(100))  # antes avisaba desde 90 s
        self.assertIn("3 minutos", control.aviso_duracion(181))


class Vertical(Caso):
    TOMAS = {"toma": "Nadie lo veía. Y un día todo cambió."}

    def test_borrador(self):
        self.clip()
        self.plan(broll=[{"archivo": "broll.mp4", "inicio": {"frase": "un día"}, "duracion": 1.2, "sonido": 0.4, "motivo": "mostrar", "razon": "x"}],
                  efectos=[{"tipo": "golpe", "en": {"frase": "cambió"}}])
        codigo, dice = self.reel("armar", self.nombre, "--borrador")
        self.assertEqual(codigo, 0, dice)
        linea = json.loads((self.p / "trabajo/linea.json").read_text(encoding="utf-8"))
        v = sondear(self.p / "salida" / f"{self.nombre}_borrador.mp4")
        self.assertEqual((v["video"]["width"], v["video"]["height"], int(v["video"]["nb_frames"])), (1080, 1920, linea["cuadros"]))
        self.assertEqual(list((self.p / "trabajo").glob("pieza_*")), [])  # no deja temporales


class Horizontal(Caso):
    TOMAS = {"toma": "Nadie lo veía. Y un día todo cambió."}
    ANCHO, ALTO = 1920, 1080

    def test_borrador_entrega_las_dos_versiones(self):
        self.foto()
        self.plan(formato="horizontal", broll=[{"archivo": "foto.jpg", "inicio": {"frase": "un día"}, "duracion": 1.5, "movimiento": "acercar",
                                                "motivo": "mostrar", "razon": "x"}])
        codigo, dice = self.reel("armar", self.nombre, "--borrador")
        self.assertIn("no está en creditos.json", dice)  # la foto no tiene crédito: el control lo exige
        self.assertEqual(codigo, 1, dice)
        for sufijo, medida in (("", (1080, 1920)), ("_16x9", (1920, 1080))):
            v = sondear(self.p / "salida" / f"{self.nombre}_borrador{sufijo}.mp4")["video"]
            self.assertEqual((v["width"], v["height"]), medida)


if __name__ == "__main__":
    unittest.main()
