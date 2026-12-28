import tempfile, unittest, zipfile
from pathlib import Path

from base import Caso
import fotos


class Fotos(unittest.TestCase):
    """Una foto se mide para el formato del Reel, no siempre para el vertical."""

    def test_encuadre_segun_formato(self):
        ancha, alta, grande = ({"ancho": w, "alto": h} for w, h in ((1600, 1067), (900, 1350), (2400, 1800)))
        self.assertEqual(fotos.encuadre(ancha, ["vertical"]), "ajustar")
        self.assertEqual(fotos.encuadre(ancha, ["horizontal"]), "llenar")
        self.assertEqual(fotos.encuadre(alta, ["vertical"]), "llenar")
        self.assertEqual(fotos.encuadre(alta, ["horizontal"]), "ajustar")
        self.assertEqual(fotos.encuadre(grande, ["vertical", "horizontal"]), "llenar")
        self.assertEqual(fotos.encuadre(ancha, ["vertical", "horizontal"]), "ajustar en vertical, llenar en horizontal")

    def test_filtro_no_descarta_lo_que_sirve_en_horizontal(self):
        c = {"clave": "a", "via": ["P18"], "ancho": 1280, "alto": 590, "lic": ("CC0", "", "libre"), "duda": False, "mime": "image/jpeg", "titulo": ""}
        self.assertEqual(len(fotos.filtrar([dict(c)], "x", False, ["vertical"])[0]), 0)
        c["alto"] = 720
        self.assertEqual(len(fotos.filtrar([dict(c)], "x", False, ["horizontal"])[0]), 1)

    def test_licencias(self):
        self.assertEqual(fotos.licencia("CC BY-SA 4.0")[2], "compartir-igual")
        self.assertEqual(fotos.licencia("Public domain")[0], "Dominio público")
        for mala in ("CC BY-NC 2.0", "CC BY-ND 4.0", "GFDL", ""):
            self.assertIsNone(fotos.licencia(mala))


class Proyecto(Caso):
    def test_formato_sale_del_plan(self):
        (self.p / "plan.json").unlink(missing_ok=True)
        self.assertEqual(fotos.formatos(self.p), ["vertical", "horizontal"])
        self.plan(formato="horizontal")
        self.assertEqual(fotos.formatos(self.p), ["horizontal"])
        self.assertEqual(fotos.formatos(self.p, "vertical"), ["vertical"])

    def test_respaldo_sin_videos(self):
        self.plan()
        with tempfile.TemporaryDirectory() as d:
            codigo, dice = self.reel("respaldar", d)
            self.assertEqual(codigo, 0, dice)
            zips = list(Path(d).iterdir())
            self.assertEqual([z.suffix for z in zips], [".zip"])
            with zipfile.ZipFile(zips[0]) as z:
                nombres = z.namelist()
        self.assertIn(f"proyectos/{self.nombre}/plan.json", nombres)
        self.assertIn(f"proyectos/{self.nombre}/trabajo/toma.palabras.json", nombres)
        self.assertFalse([n for n in nombres if n.endswith((".mp4", ".jpg"))])
        self.assertEqual(self.reel("respaldar", self.p / "no-existe")[0], 1)

    def test_nuevo_no_toca_el_original(self):
        import shutil
        from comun import RAIZ
        origen = self.p / "original/toma.mp4"
        antes = origen.read_bytes()
        nombre = f"{self.nombre}_nuevo"
        self.addCleanup(shutil.rmtree, RAIZ / "proyectos" / nombre, ignore_errors=True)
        codigo, dice = self.reel("nuevo", nombre, origen)
        self.assertEqual(codigo, 0, dice)
        self.assertEqual((RAIZ / "proyectos" / nombre / "original/toma.mp4").read_bytes(), antes)
        shutil.rmtree(RAIZ / "proyectos" / nombre)
        self.assertEqual(origen.read_bytes(), antes)


if __name__ == "__main__":
    unittest.main()
