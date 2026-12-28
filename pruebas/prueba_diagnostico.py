import re, tempfile, unittest
from pathlib import Path
from unittest import mock

import base  # noqa: F401  (pone scripts/ en la ruta)
import diagnostico, montaje
from comun import RAIZ


class Revisiones(unittest.TestCase):
    def estado(self, f):
        return f()[0]

    def test_paquetes(self):
        real = diagnostico.metadata.version

        def version(n):
            if n == "numpy":
                raise diagnostico.metadata.PackageNotFoundError(n)
            return real(n)
        with mock.patch.object(diagnostico.metadata, "version", version):
            estado, detalle, _ = diagnostico.r_paquetes()
        self.assertEqual(estado, "FALTA")
        self.assertIn("numpy", detalle)

    def test_ffmpeg_ausente_o_incompleto(self):
        with mock.patch.object(diagnostico, "dice", lambda *a, **k: None):
            self.assertEqual(self.estado(diagnostico.r_ffmpeg), "FALTA")
        with mock.patch.object(diagnostico, "dice", lambda *a, **k: "ffmpeg version 9.0 \n T. ass V->V\n V. libx264 x\n A. aac x\n"):
            estado, detalle, arreglo = diagnostico.r_ffmpeg()
        self.assertEqual(estado, "FALTA")
        self.assertIn("zscale", detalle)
        self.assertIn("Gyan.FFmpeg", arreglo)

    def test_driver_viejo(self):
        with mock.patch.object(diagnostico, "dice", lambda *a, **k: "NVIDIA GeForce, 560.1\n"), mock.patch.object(montaje, "hay_nvenc", lambda: False), \
                mock.patch.object(diagnostico.shutil, "which", lambda x: x):
            self.assertEqual(self.estado(diagnostico.r_gpu), "AVISO")

    def test_letra_que_falta(self):
        self.assertEqual(self.estado(diagnostico.r_letras), "OK")
        real = montaje.leer

        def leer(f):
            d = real(f)
            d.get("tipografias", {}).get("deportiva", {})["titulo"] = "Letra Inventada"
            return d
        with mock.patch.object(montaje, "leer", leer):
            estado, detalle, _ = diagnostico.r_letras()
        self.assertEqual(estado, "FALTA")
        self.assertIn("Letra Inventada", detalle)

    def test_modelo_cortado_no_cuenta(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(diagnostico, "WHISPER", Path(d)):
            for f in (*diagnostico.WHISPER_ARCHIVOS, "vocabulary.json"):
                (Path(d) / f).write_bytes(b"x")
            self.assertFalse(diagnostico.whisper_listo())
            with open(Path(d) / "model.bin", "wb") as f:
                f.truncate(int(1.6e9))  # disperso: no ocupa disco
            self.assertTrue(diagnostico.whisper_listo())

    def test_carpeta_en_la_nube(self):
        with mock.patch.object(diagnostico, "RAIZ", Path("/Users/yo/OneDrive - Casa/reels")):
            self.assertEqual(self.estado(diagnostico.r_carpeta), "AVISO")

    def test_una_descarga_que_falla_no_detiene_las_demas(self):
        hechas = []

        def mal():
            raise SystemExit("ERROR: sin red")
        with mock.patch.object(diagnostico, "AUTO_EDITOR", Path("/no/existe")), mock.patch.object(diagnostico, "bajar_auto_editor", mal), \
                mock.patch.object(diagnostico.ojos, "CARPETA", Path("/no")), mock.patch.object(diagnostico.ojos, "preparar", lambda: hechas.append(1)), \
                mock.patch.object(diagnostico, "whisper_listo", lambda: True), mock.patch("builtins.print") as dice:
            diagnostico.completar()
        self.assertEqual(hechas, [1])
        self.assertIn("sin red", dice.call_args[0][0])


class Instalador(unittest.TestCase):
    def test_archivos_que_windows_puede_leer(self):
        ps = (RAIZ / "instalar.ps1").read_bytes()
        self.assertTrue(ps.startswith(b"\xef\xbb\xbf"), "PowerShell 5 necesita la marca UTF-8 para leer los acentos")
        for f in ("instalar.cmd", "reel.cmd"):
            (RAIZ / f).read_bytes().decode("ascii")
        for f in ("instalar.cmd", "reel.cmd", "instalar.ps1"):
            self.assertNotIn(b"\n", (RAIZ / f).read_bytes().replace(b"\r\n", b""), f)

    def test_mismas_versiones_que_el_diagnostico(self):
        ps = (RAIZ / "instalar.ps1").read_text(encoding="utf-8-sig")
        self.assertEqual([int(x) for x in re.search(r"-ge (\d+) -and \[int\]\$Matches\[1\] -le (\d+)\)", ps).groups()],
                         [a * 100 + b for a, b in diagnostico.PYTHON])


if __name__ == "__main__":
    unittest.main()
