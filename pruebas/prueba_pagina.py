"""La página del editor en un navegador de verdad. Pide Playwright con Chromium; sin ellos se omite y lo dice."""
import unittest
from unittest import mock

from prueba_aprobados import ConTaller, silencio, voz
from comun import escribir, leer


class Pagina(ConTaller):
    def setUp(self):
        super().setUp()
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("falta Playwright")
        play = sync_playwright().start()
        self.addCleanup(play.stop)
        try:
            nav = play.chromium.launch()
        except Exception as e:
            self.skipTest("no se pudo abrir Chromium: " + str(e).splitlines()[0])
        self.addCleanup(nav.close)
        self.fallas, self.plan_f = [], self.p / "plan.json"
        self.g = nav.new_page(viewport={"width": 1366, "height": 650})
        self.g.set_default_timeout(8000)
        self.g.on("pageerror", lambda e: self.fallas.append(str(e)))
        self.hecho = self.aprobar(voz(self.ws, 0, 4), silencio(2.2, 3.1), voz(self.ws, 5, 10), voz(self.ws, 11, 15), voz(self.ws, 16, 20))

    def tearDown(self):
        self.assertEqual(self.fallas, [])

    def abrir(self):
        self.g.goto(f"http://127.0.0.1:{self.servidor.server_port}/entrar?k=llave")

    def empezar_ahi(self):
        self.g.click(".aprobado >> text=Empezar con lo aprobado")
        self.g.wait_for_selector(".tarjeta")

    def test_empezar_deshacer_y_rehacer(self):
        g = self.g
        self.abrir()
        g.wait_for_selector(".aprobado dl")
        self.assertRegex(g.inner_text(".aprobado"), r"Duración final\s+\d+\.\d s\s+Tu objetivo\s+43\.0 s")
        self.empezar_ahi()
        self.assertEqual(leer(self.plan_f)["cortes"], self.hecho["cortes"])
        g.click("#derecha >> text=Revisión")
        g.wait_for_selector("#derecha .rev")
        g.click("#tocar")  # deshacer mientras suena no puede dejarlo sonando
        g.wait_for_function("document.querySelector('#tocar').textContent === '⏸'")
        g.keyboard.press("Control+z")
        g.wait_for_selector(".aprobado")
        self.assertFalse(self.plan_f.exists())
        self.assertEqual((g.inner_text("#tocar"), g.inner_text("#tiempo")), ("▶", "0:00.0 / 0:00.0"))
        self.assertEqual(g.locator("#derecha .rev").count(), 0)
        g.keyboard.press("Control+y")
        g.wait_for_selector(".tarjeta")
        self.assertEqual(leer(self.plan_f)["cortes"], self.hecho["cortes"])

    def test_deshacer_antes_de_que_termine_un_cambio(self):
        g = self.g
        self.abrir()
        self.empezar_ahi()
        g.locator(".pieza.camara").nth(1).click()
        g.route("**/api/editar", lambda r: (g.wait_for_timeout(300), r.continue_()))
        g.keyboard.press("Delete")
        g.keyboard.press("Control+z")
        g.wait_for_function("document.querySelector('#estado').textContent === 'Guardado' && document.querySelectorAll('.pieza.camara').length === 5")
        self.assertEqual(leer(self.plan_f)["cortes"], self.hecho["cortes"])

    def test_un_plan_danado_no_se_borra(self):
        g = self.g
        self.abrir()
        self.empezar_ahi()
        self.plan_f.write_text('{"cortes": [,]}', encoding="utf-8")
        g.wait_for_selector("#vacio:visible")
        for tecla in ("Control+z", "Control+y"):
            g.keyboard.press(tecla)
            g.wait_for_timeout(300)
        self.assertEqual(self.plan_f.read_text(encoding="utf-8"), '{"cortes": [,]}')
        g.click("#aprobado")
        g.wait_for_selector("#dialogo .escenas")
        self.assertIn("No se puede comparar", g.inner_text("#dialogo"))
        self.assertEqual(g.locator("#dialogo >> text=Empezar con lo aprobado").count(), 0)
        g.keyboard.press("Escape")
        g.click("#deshacer")  # el botón sí vuelve a lo anterior, pero lo dañado se guarda, se ve en Versiones y rehacer no inventa nada
        g.wait_for_selector(".tarjeta")
        self.assertEqual(leer(self.plan_f)["cortes"], self.hecho["cortes"])
        self.assertTrue(g.is_disabled("#rehacer"))
        g.click("#versiones")
        g.wait_for_selector("#dialogo >> text=No se puede abrir")
        self.assertIn('{"cortes": [,]}', [f.read_text(encoding="utf-8") for f in (self.p / "trabajo/versiones").glob("*.json")])

    def test_deshacer_tras_un_choque_vuelve_a_lo_que_se_veia(self):
        g = self.g
        self.abrir()
        self.empezar_ahi()
        g.route("**/api/cambio", lambda r: r.abort())  # aún no se entera del cambio de Claude
        escribir(self.plan_f, {"cortes": self.hecho["cortes"][:2]})
        g.locator(".pieza.camara").nth(4).click()
        g.keyboard.press("Delete")
        g.wait_for_function("document.querySelectorAll('.pieza.camara').length === 2")
        g.keyboard.press("Control+z")
        g.wait_for_function("document.querySelectorAll('.pieza.camara').length === 5")
        self.assertEqual(leer(self.plan_f)["cortes"], self.hecho["cortes"])

    def test_comparar_y_empezar_de_nuevo(self):
        g, cs = self.g, self.hecho["cortes"]
        escribir(self.plan_f, {"cortes": [cs[1], cs[0], cs[3]]})
        g.set_viewport_size({"width": 1024, "height": 500})  # que la lista no quepa completa
        self.abrir()
        g.click("#aprobado")
        g.wait_for_selector("#dialogo .escenas")
        self.assertEqual(g.locator("#dialogo .escenas .sello").all_inner_texts(), ["Igual", "Igual", "No está", "Igual", "No está"])
        self.assertIn("Las escenas van en otro orden", g.inner_text("#dialogo"))
        self.assertEqual(g.evaluate("document.querySelector('#dialogo').scrollTop"), 0)  # se abre por el principio
        g.keyboard.press("Escape")
        g.click("#versiones")
        g.click("#dialogo >> text=Dejar sin plan")
        g.wait_for_selector(".aprobado")
        self.assertFalse(self.plan_f.exists())
        g.click(".aprobado >> text=Ver escenas")
        g.click("#dialogo >> text=Empezar con lo aprobado")
        g.wait_for_selector(".tarjeta")
        self.assertEqual(leer(self.plan_f)["cortes"], cs)

    def test_lo_que_llega_mientras_se_comprueba_tambien_aparece(self):
        g = self.g
        self.abrir()
        g.wait_for_selector(".aprobado")
        g.click("#izquierda >> text=Medios")
        g.wait_for_timeout(2300)  # que ya haya preguntado una vez
        g.route("**/api/editar", lambda r: (g.wait_for_timeout(5000), r.continue_()))
        g.click("#izquierda >> text=Guion")
        g.click(".aprobado >> text=Empezar con lo aprobado")
        self.foto("nueva.jpg")
        self.addCleanup((self.p / "recursos/nueva.jpg").unlink)
        g.wait_for_selector(".tarjeta", timeout=15000)
        g.click("#izquierda >> text=Medios")
        g.wait_for_selector("#izquierda >> text=nueva.jpg")

    def test_otro_proyecto_en_la_misma_direccion(self):
        """Se cerró este editor y se abrió el de otro proyecto: la pestaña vieja se recarga en vez de escribirle encima."""
        g = self.g
        self.abrir()
        g.wait_for_selector(".aprobado")
        with g.expect_navigation(timeout=6000):
            with mock.patch.object(self.ed, "nombre", self.nombre + "_b"):
                g.wait_for_event("framenavigated", timeout=6000)

    def test_un_error_no_deja_el_boton_apagado(self):
        g = self.g
        self.abrir()
        g.wait_for_selector(".aprobado")
        g.route("**/api/editar", lambda r: (g.wait_for_timeout(300), r.abort()))
        g.click(".aprobado >> text=Empezar con lo aprobado")
        g.wait_for_selector(".aviso.malo")
        self.assertTrue(g.is_enabled(".aprobado >> text=Empezar con lo aprobado"))


if __name__ == "__main__":
    unittest.main()
