import http.client, json, os, shutil, subprocess, sys, threading, time, unittest
from pathlib import Path
from unittest import mock

from base import RAIZ, Caso

import editor, inicio


class ConInicio(Caso):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ini = inicio.Inicio()
        cls.servidor = editor.Servidor(("127.0.0.1", 0), inicio.hacer_peticion(cls.ini, "llave"))
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.servidor.server_close)
        cls.addClassCleanup(cls.servidor.shutdown)

    def setUp(self):
        self.ini.tarea = {"estado": "nada"}

    def pedir(self, ruta, cuerpo=None, **cabeceras):
        puerto = self.servidor.server_port
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=60)
        todas = {"Cookie": f"reels{puerto}=llave", **({"X-Reels": "1", "Origin": f"http://127.0.0.1:{puerto}"} if cuerpo is not None else {}), **cabeceras}
        c.request("GET" if cuerpo is None else "POST", ruta, None if cuerpo is None else json.dumps(cuerpo), {k: v for k, v in todas.items() if v is not None})
        r = c.getresponse()
        datos = r.read()
        c.close()
        return r, json.loads(datos) if r.getheader("Content-Type") == "application/json" and datos else datos

    def acabar(self, segundos=60):
        fin = time.monotonic() + segundos
        while self.ini.tarea["estado"] == "corriendo" and time.monotonic() < fin:
            time.sleep(0.05)
        return self.ini.tarea

    def mio(self):
        return next(x for x in self.pedir("/api/estado")[1]["proyectos"] if x["nombre"] == self.nombre)


class Pantalla(ConInicio):
    def test_solo_entra_quien_abrio_el_programa(self):
        for ruta in ("/", "/api/estado", f"/editor/{self.nombre}", "/taller", f"/mini/{self.nombre}"):
            self.assertEqual(self.pedir(ruta, Cookie=None)[0].status, 403, ruta)
        self.assertEqual(self.pedir("/api/nuevo", {}, Origin="http://malo.example")[0].status, 403)
        self.assertEqual(self.pedir("/api/elegir", {}, **{"X-Reels": None})[0].status, 403)
        self.assertEqual(self.pedir("/")[0].status, 200)
        for f in ("inicio.js", "inicio.css", "icono.ico"):
            self.assertEqual(self.pedir(f"/web/{f}")[0].status, 200, f)

    def test_dice_en_que_va_cada_proyecto(self):
        p = self.mio()
        self.assertEqual((p["clips"], p["transcrito"], p["plan"], p["final"]), (["toma.mp4"], False, False, False))
        (self.p / "transcripcion.md").write_text("hola", encoding="utf-8")
        self.addCleanup((self.p / "transcripcion.md").unlink)
        self.assertTrue(self.mio()["transcrito"])

    def test_miniatura_y_archivos_de_fuera(self):
        r, datos = self.pedir(f"/mini/{self.nombre}")
        self.assertEqual((r.status, datos[:2]), (200, b"\xff\xd8"))
        for ruta in ("/mini/..%2F..", "/final/..%2F..", "/web/..%2Finicio.py", "/api/otra", f"/final/{self.nombre}"):
            self.assertIn(self.pedir(ruta)[0].status, (400, 404), ruta)

    def test_abre_el_editor_una_sola_vez(self):
        r, _ = self.pedir(f"/editor/{self.nombre}")
        d = json.loads((self.p / "trabajo/editor/abierto.json").read_text(encoding="utf-8"))
        self.addCleanup(os.kill, d["pid"], 15)
        self.assertEqual((r.status, r.getheader("Location")), (302, f"http://127.0.0.1:{d['puerto']}/entrar?k={d['llave']}"))
        self.assertEqual(self.pedir(f"/editor/{self.nombre}")[0].getheader("Location"), r.getheader("Location"))

    def test_si_el_editor_no_abre_lo_dice(self):
        r, datos = self.pedir("/editor/no-existe")
        self.assertEqual(r.status, 500)
        self.assertIn("no existe el proyecto", datos.decode())

    def test_avisa_si_falta_ffmpeg(self):
        self.assertEqual(self.ini.estado()["aviso"], "")
        with mock.patch("inicio.shutil.which", return_value=None):
            self.assertIn("Reinicia", self.ini.estado()["aviso"])


class Nuevo(ConInicio):
    def test_nombres(self):
        self.assertEqual(inicio.nombre_de("  ¡Mi primer Reel!  "), "mi-primer-reel")
        self.assertEqual(inicio.nombre_de("Mañana en Pekín 2"), "mañana-en-pekín-2")
        self.assertEqual(inicio.nombre_de("../../x"), "x")
        self.assertEqual(inicio.nombre_de("¿?"), "")

    def test_revisa_lo_que_se_elige(self):
        toma = self.p / "original/toma.mp4"
        self.assertEqual([v["nombre"] for v in self.ini.revisar({"rutas": [f' "{toma}" ']})["videos"]], ["toma.mp4"])
        self.assertEqual([v["ruta"] for v in self.ini.revisar({"rutas": [str(toma.parent)]})["videos"]], [str(toma)])
        for mala in ("toma.mp4", str(self.p / "nada.mp4"), str(Path(__file__)), str(self.p / "salida"), ""):
            with self.assertRaises(SystemExit, msg=mala):
                self.ini.revisar({"rutas": [mala]})

    def test_crea_sin_tocar_el_original_y_no_repite_nombre(self):
        toma, nombre = self.p / "original/toma.mp4", f"{self.nombre}-n".strip("_").lower()
        self.addCleanup(shutil.rmtree, RAIZ / "proyectos" / nombre, True)
        antes = (toma.read_bytes(), toma.stat().st_mtime_ns)
        with mock.patch.object(self.ini, "pasos_voz", return_value=[]):
            r, d = self.pedir("/api/nuevo", {"nombre": nombre, "rutas": [str(toma)]})
            self.assertEqual((r.status, d["proyecto"]), (200, nombre))
            self.assertEqual(self.acabar()["estado"], "lista", self.ini.tarea)
            self.assertIn("ya tienes un proyecto", self.pedir("/api/nuevo", {"nombre": nombre, "rutas": [str(toma)]})[1]["error"])
        self.assertTrue((RAIZ / "proyectos" / nombre / "original/toma.mp4").is_file())
        self.assertEqual((toma.read_bytes(), toma.stat().st_mtime_ns), antes)

    def test_de_drive_pide_permiso_antes_de_bajar(self):
        codigo = "import sys, biblioteca, reel; biblioteca.en_linea = lambda *_: True; sys.argv[0] = 'reel'; reel.main()"
        with mock.patch.object(self.ini, "pasos_voz", return_value=[]), mock.patch("inicio.subprocess.Popen", side_effect=lambda c, **k: Popen(
                [c[0], "-c", codigo, *c[2:]], cwd=RAIZ / "scripts", **k)):
            self.ini.nuevo({"nombre": "de-drive", "rutas": [str(self.p / "original/toma.mp4")]})
            t = self.acabar()
        self.assertEqual((t["estado"], t["drive"]), ("fallo", True), t)
        self.assertFalse((RAIZ / "proyectos/de-drive").exists())

    def test_los_trabajos_van_de_uno_en_uno(self):
        self.ini.tarea = {"estado": "corriendo", "proyecto": "otro", "paso": "x", "avance": None}
        with self.assertRaises(SystemExit) as e:
            self.ini.lanzar(self.nombre, [("y", ["lista"])])
        self.assertIn("espera a que termine otro", str(e.exception))

    def test_transcribir_avanza_se_detiene_y_explica_un_fallo(self):
        def con(codigo):
            with mock.patch("inicio.diagnostico.whisper_listo", return_value=True), \
                    mock.patch("inicio.subprocess.Popen", side_effect=lambda c, **k: Popen([c[0], "-c", codigo], **k)):
                self.ini.transcribir({"nombre": self.nombre})
                fin = time.monotonic() + 20
                while self.ini.tarea["avance"] != 0.5 and self.ini.tarea["estado"] == "corriendo" and time.monotonic() < fin:
                    time.sleep(0.02)
                return self.ini.tarea
        t = con("import time; print('AVANCE 0.500', flush=True); time.sleep(60)")
        self.assertEqual(t["avance"], 0.5)
        self.ini.detener()
        self.assertEqual(self.acabar(20)["estado"], "detenida")
        con("import sys; print('ruido'); sys.exit('ERROR: no hay memoria')")
        self.assertEqual((self.acabar(20)["estado"], self.ini.tarea["texto"]), ("fallo", "no hay memoria"))

    def test_sin_el_modelo_lo_dice_antes_de_crear(self):
        with mock.patch("inicio.diagnostico.whisper_listo", return_value=False), self.assertRaises(SystemExit) as e:
            self.ini.nuevo({"nombre": "sin-modelo", "rutas": [str(self.p / "original/toma.mp4")]})
        self.assertIn("instalar.cmd", str(e.exception))
        self.assertFalse((RAIZ / "proyectos/sin-modelo").exists())


class Icono(unittest.TestCase):
    def test_el_archivo_del_icono_trae_todos_los_tamanos(self):
        from PIL import Image
        with Image.open(RAIZ / "scripts/web/icono.ico") as im:
            self.assertLessEqual({(16, 16), (32, 32), (48, 48), (256, 256)}, im.info["sizes"])

    def test_abre_una_vez_y_el_segundo_doble_clic_la_reusa(self):
        """Lo que hace el icono, sin navegador."""
        orden = [sys.executable, str(RAIZ / "scripts/reel.py"), "inicio", "--sin-abrir", "--puerto", "9871"]
        a, b = (subprocess.Popen(orden, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8") for _ in range(2))
        try:
            fin = time.monotonic() + 40
            while a.poll() is None and b.poll() is None and time.monotonic() < fin:
                time.sleep(0.05)
            vivo, otro = (a, b) if a.poll() is None else (b, a)
            self.assertEqual(otro.returncode, 0)
            self.assertIsNone(vivo.poll())
            url = vivo.stdout.readline().split()[-1]
            self.assertIn(url, otro.stdout.read())
        finally:
            for x in (a, b):
                if x.poll() is None:
                    x.terminate()
                x.wait(10)
                x.stdout.close()
            (inicio.CARPETA / "abierto.json").unlink(missing_ok=True)

    def test_el_lanzador_avisa_si_no_abre(self):
        r = subprocess.run([sys.executable, str(RAIZ / "scripts/abrir.pyw"), "--no-existe"], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertIn("No se pudo abrir Reels Studio", r.stdout)
        self.assertIn("--no-existe", r.stdout)

    @unittest.skipIf(os.name == "nt", "en Windows crearía el icono de verdad")
    def test_fuera_de_windows_dice_que_usar(self):
        with self.assertRaises(SystemExit) as e:
            inicio.icono(None)
        self.assertIn("./reel inicio", str(e.exception))


Popen = subprocess.Popen  # el de verdad, para cuando se sustituye

if __name__ == "__main__":
    unittest.main()
