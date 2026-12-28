import copy, unittest

import base
import voz

SR = 16000


def audio(pals, ruido=0.0005):
    import numpy as np
    n = int((pals[-1]["f"] + 1) * SR)
    t, x = np.arange(n) / SR, np.random.default_rng(1).normal(0, ruido, n)
    for w in pals:
        k = (t >= w["i"]) & (t < w["f"] + 0.04)
        x[k] += 0.3 * np.sin(2 * np.pi * 210 * t[k])
    return x.astype("float32")


class Ajuste(unittest.TestCase):
    def setUp(self):
        self.real = base.palabras("Nadie lo veía entrenar. En cuatro años cambió todo. Eso fue lo que aprendí.")
        self.audio = audio(self.real)

    def compara(self, mal, margen=0.13):
        for r, w in zip(self.real, voz.ajustar(mal, self.audio)):
            self.assertAlmostEqual(w["i"], r["i"], delta=margen, msg=w["t"])
            self.assertAlmostEqual(w["f"], r["f"], delta=margen, msg=w["t"])
        self.assertTrue(all(a["f"] <= b["i"] for a, b in zip(mal, mal[1:])))

    def test_lo_que_estaba_bien_no_cambia(self):
        self.compara(copy.deepcopy(self.real), 0.07)

    def test_primera_palabra_antes_de_la_pausa(self):
        mal, k = copy.deepcopy(self.real), 4
        mal[k].update(i=mal[k - 1]["f"], f=mal[k - 1]["f"] + 0.5)
        self.compara(mal)

    def test_ultima_palabra_despues_de_la_pausa(self):
        mal, k = copy.deepcopy(self.real), 8
        mal[k].update(i=mal[k + 1]["i"] - 0.4, f=mal[k + 1]["i"])
        self.compara(mal)

    def test_silencio_dentro_de_la_primera_palabra(self):
        mal = copy.deepcopy(self.real)
        mal[4]["i"] -= 0.48
        self.compara(mal)

    def test_una_pausa_hablada_se_respeta(self):
        self.real = base.palabras("Entonces. Ganó ese día. No. Nunca se rindió.")
        self.audio = audio(self.real)
        self.compara(copy.deepcopy(self.real), 0.07)

    def test_con_mucho_ruido_no_toca_nada(self):
        mal = copy.deepcopy(self.real)
        mal[4]["i"] -= 0.48
        self.assertEqual(voz.ajustar(copy.deepcopy(mal), audio(self.real, 0.3)), mal)


if __name__ == "__main__":
    unittest.main()
