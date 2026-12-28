import os, tempfile, unittest
from pathlib import Path

import base
import montaje
from comun import RAIZ, ff, leer

NOMBRES = list(leer(RAIZ / "marca/marca.json")["tipografias"])


class Letras(unittest.TestCase):
    def test_cada_fuente_existe_y_tiene_licencia(self):
        for n in NOMBRES:
            t = montaje.usar_formato({"tipografia": n})
            for f in (t["gancho"]["fuente"], t["subtitulos"]["fuente"], t["textos"]["nombre"]["fuente2"]):
                self.assertIsNotNone(montaje.fuente_pil(f), f)
        familias = {f.name.split("-")[0].removesuffix("Display") for f in (RAIZ / "marca/fuentes").glob("*.ttf")}
        licencias = {f.name.split("-")[0].removesuffix("Display") for f in (RAIZ / "marca/fuentes/licencias").glob("*-OFL.txt")}
        self.assertEqual(familias, licencias)

    def test_una_por_formato_y_la_del_plan_gana(self):
        self.assertEqual(montaje.usar_formato({})["gancho"]["fuente"], "Oswald SemiBold")
        self.assertEqual(montaje.usar_formato({"formato": "horizontal"})["gancho"]["fuente"], "Source Serif 4 Display Bold")
        self.assertEqual(montaje.usar_formato({"tipografia": "cine"})["textos"]["fecha"]["fuente"], "Instrument Serif")
        self.assertEqual(montaje.usar_formato({"tipografia": "propia"})["subtitulos"]["tamano"], leer(RAIZ / "marca/marca.json")["subtitulos"]["tamano"])
        with self.assertRaises(SystemExit):
            montaje.usar_formato({"tipografia": "comic"})

    def test_no_falta_ninguna_en_el_render(self):
        with tempfile.TemporaryDirectory(dir=RAIZ / "proyectos") as d:
            tr = Path(d) / "trabajo"
            tr.mkdir()
            for n in NOMBRES:
                self.assertEqual(montaje.fuentes_faltantes(montaje.usar_formato({"tipografia": n}), tr), [], n)

    def test_la_caja_medida_es_la_que_se_dibuja(self):
        """El control confía en la caja para avisar de lo que tapa Instagram: debe coincidir con lo que pinta libass."""
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            for n in NOMBRES:
                marca = montaje.usar_formato({"tipografia": n})
                marca["subtitulos"] |= {"grosor_borde": 0, "sombra": 0}
                r = {"textos": [{"texto": "Ágil, 2008", "estilo": "fecha", "inicio": 0, "fin": 1}], "gancho": None,
                     "subs": [{"texto": "", "lineas": ["¿Quién llegaba", "antes, Ñu?"], "inicio": 0, "fin": 1, "pal": []}]}
                montaje.medir_textos(r, marca)
                (Path(d) / "a.ass").write_text(montaje.ass(r["subs"], r["textos"], None, marca), encoding="utf-8")
                fuentes = os.path.relpath(RAIZ / "marca/fuentes", d).replace("\\", "/")
                ff("-f", "lavfi", "-i", "color=black:s=1080x1920", "-vf", f"ass=a.ass:fontsdir={fuentes}", "-frames:v", "1", "a.png", cwd=d)
                with Image.open(Path(d) / "a.png") as im:
                    for zona, caja in ((im.crop((0, 0, 1080, 900)), r["textos"][0]["caja"]), (im.crop((0, 900, 1080, 1920)), r["subs"][0]["caja"])):
                        real = zona.convert("L").point(lambda v: 255 * (v > 110)).getbbox()
                        alto = 0 if caja[1] < 900 else 900
                        real = [real[0], real[1] + alto, real[2], real[3] + alto]
                        # la caja lleva 3 px de borde; a lo ancho Pillow no aplica todo el ajuste entre pares de letras
                        self.assertTrue(all(abs(a - b) <= t for a, b, t in zip(real, caja, (15, 7, 15, 7))), f"{n}: dibuja {real}, mide {caja}")


class Hoja(base.Caso):
    ANCHO, ALTO = 1920, 1080

    def test_hoja_sobre_una_toma(self):
        codigo, dice = self.reel("tipografias", self.nombre, "--formato", "horizontal")
        self.assertEqual(codigo, 0, dice)
        self.assertTrue((self.p / "salida/tipografias_horizontal.png").is_file())
        self.assertEqual([f.name for f in (self.p / "trabajo").glob("muestra_*")], [])  # no deja temporales


if __name__ == "__main__":
    unittest.main()
