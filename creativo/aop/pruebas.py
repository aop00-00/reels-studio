"""Pruebas con proyectos sintéticos temporales. No requieren videos personales."""
import json
import tempfile
import unittest
from pathlib import Path
from threading import Thread
import estudio as app


class Taller(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / 'temp.sqlite'
        self.project = self.root / 'demo'
        for name in ['original', 'trabajo']:
            (self.project / name).mkdir(parents=True)
        (self.project / 'original/a.mp4').touch()
        self.words = self.project / 'trabajo/a.palabras.json'
        self.words.write_text(json.dumps([dict(t='Hola', i=1, f=1.5), dict(t='mundo', i=2, f=2.6)]))
        self.plan = self.project / 'plan.json'
        self.plan.write_text('{"original":true}')

    def test_catalog(self):
        self.assertEqual(len(app.catalog()), 5)
        self.assertEqual([len(x['rows']) for x in app.examples()], [5, 5, 6])

    def test_conflict(self):
        item = dict(id='a', rev=0, version=1)
        self.assertEqual(app.save(self.db, item.copy()), 1)
        self.assertIsNone(app.save(self.db, item.copy()))
        self.assertEqual(app.projects(self.db)[0]['rev'], 1)

    def test_bad_transcript(self):
        self.words.write_text('invalid')
        self.assertEqual(app.sources(self.root), {})

    def test_browser(self):
        from playwright.sync_api import sync_playwright

        server = app.ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        self.addCleanup(server.server_close)
        server.root, server.db = self.root, self.db
        server.host = '127.0.0.1:' + str(server.server_port)
        server.prefix = '/test/'
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('dialog', lambda d: d.accept())
            page.set_default_timeout(3500)
            page.goto('http://' + server.host + server.prefix)
            def click(action, index=0):
                page.locator('[data-action="%s"]' % action).nth(index).click()
            click('example')
            page.locator('#save').click()
            page.wait_for_selector('#status:text("Guardado")')
            page.reload()
            page.locator('#projects').select_option(index=1)
            click('tab', 2)
            for i in range(5):
                page.locator('[data-ready]').nth(i).check()
            click('tab', 3)
            self.assertEqual(page.locator('[data-action=approve]').count(), 0)
            page.locator('[data-key=source]').select_option('demo')
            for i in range(5):
                for key, value in [('clip','a.mp4'), ('start','0'), ('end','1')]:
                    page.locator('[data-key=%s]' % key).nth(i).select_option(value)
            click('approve')
            page.wait_for_selector('#status:text("Guardado")')
            with page.expect_download() as download:
                click('plan')
            result = json.loads(download.value.path().read_text())
            self.assertEqual(result['cortes'], [dict(clip='a.mp4', inicio=1, fin=2.6)] * 5)
            click('tab', 1)
            page.locator('[data-key=text]').first.fill('Cambio')
            click('tab', 3)
            self.assertEqual(page.locator('[data-action=plan]').count(), 0)
            click('tab', 4)
            page.locator('[data-key=Alcance]').first.fill('100')
            page.locator('[data-key=Guardados]').first.fill('3')
            click('refresh')
            self.assertIn('3.00%', page.locator('#page').inner_text())
            self.assertEqual(self.plan.read_text(), '{"original":true}')
            self.assertFalse(errors, errors)
            browser.close()


if __name__ == '__main__':
    unittest.main()
