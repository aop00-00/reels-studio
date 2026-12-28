import os, unittest

from base import Caso
import montaje, portada


class Vertical(Caso):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.clip()
        cls.foto()

    def hacer(self, **d):
        from PIL import Image
        plan = self.plan(broll=[{"archivo": "broll.mp4", "inicio": {"frase": "Llegaba"}, "hasta": {"frase": "gimnasio"}, "motivo": "mostrar", "razon": "x"},
                                {"archivo": "foto.jpg", "inicio": {"frase": "Eso fue"}, "hasta": {"frase": "aprendí"}, "motivo": "probar", "razon": "x"}],
                         **({"portada": d} if d else {}))
        with Image.open(portada.generar(self.p, plan, self.p / "salida/portada.jpg")) as im:
            return im.convert("RGB")

    def test_cuadro_de_camara_broll_y_foto(self):
        for en in (1.0, {"frase": "Llegaba antes"}, {"frase": "lo que"}):
            for entera in (False, True):
                im = self.hacer(en=en, texto="Nadie lo veía", entera=entera)
                self.assertEqual(im.size, (1080, 1920), (en, entera))
        self.assertLess(max(im.getpixel((540, 60))), 8)  # la foto es horizontal: entera lleva franjas negras
        self.assertEqual(montaje.FORMATO, "vertical")
        self.assertFalse(list((self.p / "trabajo").glob("portada.*")))

    def test_errores_claros(self):
        for d, dice in (({"en": 900}, "fuera del Reel"), ({"en": 1, "entera": "si"}, "true o false"), ({"en": {"frase": "no lo dice"}}, "no lo dice"),
                        ({"en": 1, "texto": "palabra " * 60}, "3 renglones"), ({}, "no tiene portada")):
            with self.assertRaises(SystemExit) as e:
                self.hacer(**d)
            self.assertIn(dice, str(e.exception))

    def test_el_titulo_se_ve_completo_en_el_perfil(self):
        for texto in ("Solo", "Nadie lo veía entrenar", "Llegaba antes que todos y se iba cuando ya no quedaba nadie"):
            for t in montaje.leer(montaje.RAIZ / "marca/marca.json")["tipografias"]:
                x0, y0, x1, y1 = portada.medir(self.plan(tipografia=t, portada={"en": 1, "texto": texto}))
                self.assertTrue(x0 > 40 and x1 < 1040 and y0 > 240 and y1 < 1680, (texto, t, x0, y0, x1, y1))

    def test_control_avisa_si_el_perfil_corta_el_titulo(self):
        self.plan(portada={"en": 1, "texto": "Solo", "y": 1700})
        self.assertIn("en el perfil se ve de 240 a 1680", self.reel("control", self.nombre)[1])

    def test_se_guardan_los_borradores_anteriores(self):
        f, d = self.p / "salida/x_borrador.mp4", self.p / "trabajo/borradores"
        for n in range(5):
            f.write_bytes(bytes([n]))
            os.utime(f, (1_700_000_000 + n * 60,) * 2)
            montaje.guardar_anterior(f)
            self.assertFalse(f.exists())
        self.assertEqual([x.read_bytes() for x in sorted(d.glob("*.mp4"))], [b"\2", b"\3", b"\4"])


class Horizontal(Caso):
    ANCHO, ALTO = 1920, 1080

    def test_con_franjas_y_titulo_debajo(self):
        from PIL import Image
        plan = self.plan(formato="horizontal", portada={"en": 1, "texto": "Nadie lo veía"})
        with Image.open(portada.generar(self.p, plan, self.p / "salida/portada.jpg")) as im:
            self.assertEqual(im.size, (1080, 1920))
            self.assertLess(max(im.convert("RGB").getpixel((540, 300))), 8)
            self.assertGreater(max(im.convert("RGB").getpixel((540, 900))), 40)
        self.assertGreater(portada.medir(plan)[1], 1264)  # debajo de la imagen
        self.assertEqual((montaje.FORMATO, montaje.W), ("horizontal", 1920))


if __name__ == "__main__":
    unittest.main()
