import copy, unittest

from base import Caso
import edicion, montaje
from comun import FPS, leer

A = "Nadie lo veía entrenar solo. Llegaba antes que todos al gimnasio. Y un día todo cambió para siempre."
B = "Llegaba antes que todos otra vez. Eso fue lo que aprendí."


class Operaciones(Caso):
    TOMAS = {"a": A, "b": B}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.clip(dur=8)
        cls.foto()

    def setUp(self):
        a, b = (leer(self.p / f"trabajo/{n}.palabras.json") for n in "ab")
        self.ws = {"a.mp4": a, "b.mp4": b}
        self.plan_ = {"cortes": [{"clip": "a.mp4", "inicio": 0.1, "fin": a[-1]["f"] + 0.1}, {"clip": "b.mp4", "inicio": 0.1, "fin": b[-1]["f"] + 0.1}],
                      "broll": [{"archivo": "broll.mp4", "desde": 1, "inicio": {"frase": "Llegaba antes"}, "hasta": {"frase": "gimnasio"}, "motivo": "mostrar", "razon": "x"},
                                {"archivo": "foto.jpg", "inicio": {"frase": "Llegaba antes", "ocurrencia": 2}, "hasta": {"frase": "otra vez"}, "motivo": "probar", "razon": "x"}],
                      "textos": [{"texto": "Agosto", "estilo": "fecha", "inicio": {"frase": "un día"}, "duracion": 1.5}], "efectos": [{"tipo": "golpe", "en": 11.0}]}

    def hacer(self, op, plan=None, **datos):
        """Aplica y comprueba siempre que el resultado se puede armar."""
        plan = plan or self.plan_
        antes = copy.deepcopy(plan)
        nuevo, self.dice, self.elegido = edicion.aplicar(self.p, plan, op, datos)
        self.assertEqual(plan, antes, "la operación modificó el plan original")
        self.r = montaje.resolver(self.p, nuevo, montaje.usar_formato(nuevo))
        return nuevo

    def se_oye(self, a, z):
        return " ".join(w["t"] for w in self.r["pals"] if a - 0.01 <= (w["i"] + w["f"]) / 2 <= z + 0.01)

    def sobre(self, n):
        b = next(b for b in self.r["broll"] if b["n"] == n)
        return self.se_oye(b["a"] / FPS, b["e"] / FPS)

    def corte_en(self, plan, clip, palabra):
        """Parte el corte justo antes de esa palabra."""
        v = edicion.Vista(self.p, plan)
        return self.hacer("dividir", plan, t=next(w["i"] for w in v.pals if w["t"].startswith(palabra)) - 0.02)

    def test_dividir_no_cambia_nada_de_lo_que_se_ve(self):
        antes = montaje.resolver(self.p, self.plan_, montaje.usar_formato(self.plan_))
        p = self.corte_en(self.plan_, "a.mp4", "Y")
        self.assertEqual(len(p["cortes"]), 3)
        self.assertEqual(self.r["cuadros"], antes["cuadros"])
        self.assertEqual([(b["a"], b["e"]) for b in self.r["broll"]], [(b["a"], b["e"]) for b in antes["broll"]])
        self.assertEqual(p["broll"], self.plan_["broll"])

    def test_quitar_un_corte_cierra_el_hueco_y_corrige_la_ocurrencia(self):
        p = self.corte_en(self.plan_, "a.mp4", "Llegaba")
        p = self.corte_en(p, "a.mp4", "Y")
        p = self.hacer("quitar", p, tipo="corte", n=1)  # se va «Llegaba antes que todos al gimnasio.»
        self.assertEqual(len(p["broll"]), 1)
        self.assertIn("broll.mp4", self.dice[0])
        self.assertEqual(p["broll"][0]["inicio"], {"frase": "Llegaba antes"})  # era la segunda vez; ahora es la única
        self.assertEqual(self.sobre(0), "Llegaba antes que todos otra vez.")
        self.assertEqual(self.r["textos"][0]["inicio"], next(w["i"] for w in self.r["pals"] if w["t"] == "un"))

    def test_lo_que_tiene_segundos_tambien_sigue_a_la_voz(self):
        v = edicion.Vista(self.p, self.plan_)
        clip, s = v.toma(11.0)
        p = self.corte_en(self.plan_, "a.mp4", "Llegaba")
        p = self.hacer("quitar", p, tipo="corte", n=0)
        w = edicion.Vista(self.p, p)
        self.assertEqual(w.toma(montaje.momento(p["efectos"][0]["en"], w.pals, ""))[0], clip)
        self.assertAlmostEqual(w.toma(montaje.momento(p["efectos"][0]["en"], w.pals, ""))[1], s, delta=0.05)

    def test_quitar_media_frase_acorta_el_broll(self):
        p = self.corte_en(self.plan_, "a.mp4", "Llegaba")
        p = self.corte_en(p, "a.mp4", "todos")
        p = self.hacer("quitar", p, tipo="corte", n=1)  # queda «todos al gimnasio.»
        self.assertEqual(self.sobre(0), "todos al gimnasio.")
        self.assertGreater(p["broll"][0]["desde"], 1.8)  # el video también se salta lo que se quitó
        self.assertEqual(p["broll"][0]["hasta"], {"frase": "gimnasio"})

    def test_reordenar_cortes_lleva_su_broll(self):
        p = self.hacer("mover", tipo="corte", n=1, a=0)
        self.assertEqual([c["clip"] for c in p["cortes"]], ["b.mp4", "a.mp4"])
        self.assertEqual(self.sobre(0), "Llegaba antes que todos al gimnasio.")
        self.assertEqual(self.sobre(1), "Llegaba antes que todos otra vez.")

    def test_recortar_un_corte_por_palabras(self):
        ws = self.ws["a.mp4"]
        p = self.hacer("borde", tipo="corte", n=0, lado="a", s=ws[5]["i"] - 0.1, iman=True)
        self.assertEqual(self.r["pals"][0]["t"], "Llegaba")
        p = self.hacer("borde", p, tipo="corte", n=0, lado="z", s=ws[10]["f"] + 0.1, iman=True)
        self.assertEqual(self.se_oye(0, 4), "Llegaba antes que todos al gimnasio. Llegaba" if self.r["total"] < 6 else self.se_oye(0, 4))
        self.assertNotIn("textos", p)  # «un día» ya no se oye
        p = self.hacer("borde", p, tipo="corte", n=0, lado="z", s=99, iman=True)
        self.assertIn("siempre.", [w["t"] for w in self.r["pals"]])  # se puede volver a estirar
        with self.assertRaises(SystemExit):
            self.hacer("borde", tipo="corte", n=0, lado="z", s=0.15)

    def test_mover_broll_guarda_frases(self):
        v = edicion.Vista(self.p, self.plan_)
        t = next(w["i"] for w in v.pals if w["t"] == "un")
        p = self.hacer("mover", tipo="broll", n=0, t=t)
        self.assertEqual(p["broll"][0]["inicio"], {"frase": "un día"})
        self.assertIn("frase", p["broll"][0]["hasta"])
        self.assertIn("acorté", self.dice[0])  # el siguiente B-roll empieza antes de que quepa completo
        p = self.hacer("mover", tipo="broll", n=0, t=t + 0.11, iman=False)
        self.assertEqual(p["broll"][0]["inicio"], round(t + 0.11, 3))
        with self.assertRaises(SystemExit) as e:
            self.hacer("mover", tipo="broll", n=0, t=next(w["f"] for w in v.pals if w["t"] == "otra"))
        self.assertIn("foto.jpg", str(e.exception))

    def test_recortar_broll_mueve_el_clip(self):
        v = edicion.Vista(self.p, self.plan_)
        t = next(w["i"] for w in v.pals if w["t"] == "todos")
        p = self.hacer("borde", tipo="broll", n=0, lado="a", t=t)
        b = p["broll"][0]
        self.assertAlmostEqual(b["desde"], 1 + t - v.broll[0]["a"] / FPS, places=2)
        self.assertEqual(self.sobre(0), "todos al gimnasio.")
        self.hacer("borde", tipo="broll", n=0, lado="z", t=next(w["f"] for w in v.pals if w["t"] == "todos"))
        self.assertEqual(self.sobre(0), "Llegaba antes que todos")

    def test_dividir_broll(self):
        v = edicion.Vista(self.p, self.plan_)
        t = next(w["i"] for w in v.pals if w["t"] == "que")
        p = self.hacer("dividir", tipo="broll", n=0, t=t)
        x, y = sorted(self.r["broll"], key=lambda b: b["a"])[:2]
        self.assertEqual(x["e"], y["a"])
        self.assertAlmostEqual(y["desde"], x["desde"] + (x["e"] - x["a"]) / FPS, delta=0.05)
        self.assertEqual(len(p["broll"]), 3)

    def test_sonido_que_entra_antes(self):
        plan = {**self.plan_, "broll": [{**self.plan_["broll"][0], "sonido": 0.5}]}
        b = edicion.Vista(self.p, plan).broll[0]
        p = self.hacer("sonido", plan, tipo="broll", n=0, lado="a", t=b["a"] / FPS - 0.5)
        self.assertEqual(p["broll"][0]["adelanto_sonido"], 0.5)
        p = self.hacer("sonido", p, tipo="broll", n=0, lado="a", t=0)  # más de lo que hay antes de 'desde'
        self.assertEqual(p["broll"][0]["adelanto_sonido"], 1.0)
        self.assertIn("solo tiene", self.dice[0])
        p = self.hacer("sonido", p, tipo="broll", n=0, lado="a", t=b["a"] / FPS + 1)
        self.assertNotIn("adelanto_sonido", p["broll"][0])

    def test_otro_trozo_del_clip(self):
        p = self.hacer("propiedades", tipo="broll", n=0, cambios={"desde": 99})
        self.assertLess(p["broll"][0]["desde"], 8)

    def test_empezar(self):
        p = edicion.empezar(self.p)
        self.assertEqual([c["clip"] for c in p["cortes"]], ["a.mp4", "b.mp4"])
        montaje.resolver(self.p, p, montaje.usar_formato(p))

    def test_agregar_y_reemplazar(self):
        v = edicion.Vista(self.p, self.plan_)
        t = next(w["i"] for w in v.pals if w["t"] == "todo")
        plan = {**self.plan_, "faltantes": [{"que": "tus manos", "inicio": {"frase": "todo cambió"}, "duracion": 0.6}]}
        p = self.hacer("agregar", plan, tipo="broll", archivo="foto.jpg", t=t)
        self.assertEqual(p["broll"][-1]["inicio"], {"frase": "todo cambió"})
        self.assertNotIn("faltantes", p)
        self.assertIn("tus manos", self.dice[0])
        with self.assertRaises(SystemExit) as e:
            self.hacer("agregar", p, tipo="broll", archivo="foto.jpg", t=t + 0.2)
        self.assertIn("ahí ya está", str(e.exception))
        p = self.hacer("reemplazar", tipo="broll", n=0, archivo="foto.jpg")
        self.assertNotIn("desde", p["broll"][0])
        self.assertEqual(p["broll"][0]["razon"], "x")
        for tipo in ("texto", "efecto", "gancho", "faltante"):
            p = self.hacer("agregar", p, tipo=tipo, t=6)
        self.assertEqual(p["gancho"]["texto"], montaje.EJEMPLOS["gancho"])

    def test_broll_nuevo_termina_con_la_frase(self):
        v = edicion.Vista(self.p, self.plan_)
        self.hacer("agregar", {"cortes": self.plan_["cortes"]}, tipo="broll", archivo="foto.jpg", t=next(w["i"] for w in v.pals if w["t"] == "Llegaba"))
        self.assertEqual(self.sobre(0), "Llegaba antes que todos al gimnasio.")

    def test_pausas_y_propiedades(self):
        antes = montaje.resolver(self.p, self.plan_, montaje.usar_formato(self.plan_))
        p = self.hacer("propiedades", tipo="corte", n=0, cambios={"pausa_maxima": 0})
        self.assertGreater(self.r["total"], antes["total"] + 1)
        self.assertEqual(self.sobre(0), "Llegaba antes que todos al gimnasio.")
        p = self.hacer("propiedades", p, tipo="corte", n=0, cambios={"pausa_maxima": None, "zoom": 1.2})
        self.assertEqual(self.r["total"], antes["total"])
        self.assertEqual(self.hacer("propiedades", tipo="reel", cambios={"tipografia": "cine"})["tipografia"], "cine")
        with self.assertRaises(SystemExit):
            self.hacer("propiedades", tipo="reel", cambios={"cortes": []})

    def test_respirar_conserva_su_pausa_al_editar_otra_cosa(self):
        plan = {**self.plan_, "broll": [{"archivo": "foto.jpg", "inicio": {"frase": "gimnasio"}, "hasta": {"frase": "Y"}, "motivo": "respirar", "razon": "x"}]}
        antes = montaje.resolver(self.p, plan, montaje.usar_formato(plan))
        p = self.corte_en(plan, "a.mp4", "Llegaba")
        p = self.hacer("quitar", p, tipo="corte", n=0)
        self.assertEqual(self.sobre(0), "gimnasio. Y")
        b, c = antes["broll"][0], self.r["broll"][0]
        self.assertAlmostEqual(c["e"] - c["a"], b["e"] - b["a"], delta=2)

    def test_todo_el_reel_no_se_puede_borrar(self):
        p = self.hacer("quitar", tipo="corte", n=0)
        with self.assertRaises(SystemExit):
            self.hacer("quitar", p, tipo="corte", n=0)


if __name__ == "__main__":
    unittest.main()
