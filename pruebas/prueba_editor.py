import http.client, json, threading, time, unittest

from base import Caso
import editor, notas
from comun import RAIZ, escribir, ff, leer


class ConServidor(Caso):
    """Un servidor de verdad en un puerto libre, como lo abre el usuario."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ed = editor.Editor(cls.nombre)
        cls.servidor = editor.Servidor(("127.0.0.1", 0), editor.hacer_peticion(cls.ed, "llave"))
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.ed.taller.terminar)
        cls.addClassCleanup(cls.servidor.server_close)
        cls.addClassCleanup(cls.servidor.shutdown)

    def pedir(self, ruta, cuerpo=None, metodo=None, **cabeceras):
        puerto = self.servidor.server_port
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=30)
        todas = {"Cookie": f"reels{puerto}=llave", **({"X-Reels": "1", "Origin": f"http://127.0.0.1:{puerto}"} if cuerpo is not None else {}),
                 **{k.replace("_", "-"): v for k, v in cabeceras.items()}}
        c.request(metodo or ("POST" if cuerpo is not None else "GET"), ruta, json.dumps(cuerpo) if cuerpo is not None else None,
                  {k: v for k, v in todas.items() if v is not None})
        r = c.getresponse()
        datos = r.read()
        c.close()
        return r, json.loads(datos) if r.getheader("Content-Type") == "application/json" and datos else datos


class Servicio(ConServidor):
    def test_solo_entra_quien_abrio_el_programa(self):
        puerto = self.servidor.server_port
        self.assertEqual(self.pedir("/api/estado", Cookie=None)[0].status, 403)
        self.assertEqual(self.pedir("/api/estado", Cookie=f"reels{puerto}=otra")[0].status, 403)
        self.assertEqual(self.pedir("/api/estado", Host="malo.example")[0].status, 403)  # otra web que apunte a esta máquina
        self.assertEqual(self.pedir("/api/nota", {}, Origin="http://malo.example")[0].status, 403)
        self.assertEqual(self.pedir("/api/nota", {}, X_Reels=None)[0].status, 403)
        self.assertEqual(self.pedir("/entrar?k=mal", Cookie=None)[0].status, 403)
        r, _ = self.pedir("/entrar?k=llave", Cookie=None)
        self.assertEqual(r.status, 302)
        self.assertIn("HttpOnly; SameSite=Strict", r.getheader("Set-Cookie"))
        self.assertEqual(self.pedir("/")[0].status, 200)

    def test_no_sirve_archivos_de_fuera(self):
        for ruta in ("/archivo/original/..%2Fplan.json", "/archivo/original/..%2F..%2F..%2FCLAUDE.md", "/archivo/medio/%2Fetc%2Fpasswd",
                     "/web/..%2Feditor.py", "/archivo/trabajo/x", "/archivo/original/nada.mp4"):
            self.assertIn(self.pedir(ruta)[0].status, (400, 404), ruta)

    def test_rangos(self):
        f = (self.p / "original/toma.mp4").read_bytes()
        r, d = self.pedir("/archivo/original/toma.mp4", Range="bytes=100-199")
        self.assertEqual((r.status, d, r.getheader("Content-Range")), (206, f[100:200], f"bytes 100-199/{len(f)}"))
        self.assertEqual(self.pedir("/archivo/original/toma.mp4", Range="bytes=-50")[1], f[-50:])
        self.assertEqual(self.pedir("/archivo/original/toma.mp4", Range=f"bytes={len(f)}-")[0].status, 416)
        self.assertEqual(len(self.pedir("/archivo/original/toma.mp4")[1]), len(f))

    def test_estado_trae_el_montaje(self):
        self.plan(textos=[{"texto": "Agosto", "estilo": "fecha", "inicio": {"frase": "Llegaba"}}],
                  faltantes=[{"que": "tus manos", "inicio": {"frase": "un día"}, "hasta": {"frase": "cambió"}}])
        r, d = self.pedir("/api/estado")
        self.assertEqual(r.status, 200, d)
        self.assertEqual(d["linea"]["faltantes"][0]["que"], "tus manos")
        self.assertEqual({x["tipo"] for x in d["linea"]["dibujo"]}, {"texto", "sub"})
        self.assertIn("Oswald SemiBold", d["fuentes"])
        self.assertTrue(any("FALTA «tus manos»" in f[2] for f in self.pedir("/api/revision")[1]["filas"]))

    def test_plan_roto_no_tira_el_editor(self):
        (self.p / "plan.json").write_text('{"cortes": [', encoding="utf-8")
        d = self.pedir("/api/estado")[1]
        self.assertIn("no es JSON válido", d["error"])
        self.assertIsNone(d["linea"])
        (self.p / "plan.json").unlink()
        self.assertIsNone(self.pedir("/api/estado")[1]["error"])

    def test_audio_onda_y_cuadro(self):
        r, d = self.pedir("/audio/original/toma.mp4")
        self.assertEqual((r.status, r.getheader("Content-Type"), d[:4]), (200, "audio/flac", b"fLaC"))
        onda = self.pedir("/onda/original/toma.mp4")[1]
        self.assertGreater(onda["picos"][int(0.45 * 50)], 80)  # hay voz
        self.assertLess(onda["picos"][int(3.0 * 50)], 5)  # pausa después de «solo.»
        r, d = self.pedir("/cuadro/original/toma.mp4?t=1.2&h=120")
        self.assertEqual((r.status, d[:2]), (200, b"\xff\xd8"))

    def test_copia_ligera_para_lo_que_el_navegador_no_abre(self):
        self.assertEqual(self.pedir("/video/original/toma.mp4", metodo="HEAD")[0].status, 200)  # H.264 de 1080p: tal cual
        ff("-f", "lavfi", "-i", "testsrc2=s=2160x3840:r=30:d=1", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", self.p / "recursos/cuatro_k.mp4")
        estado = 0
        for _ in range(80):
            estado = self.pedir("/video/medio/cuatro_k.mp4", metodo="HEAD")[0].status
            if estado == 200:
                break
            self.assertEqual(estado, 503)
            time.sleep(0.25)
        self.assertEqual(estado, 200, self.ed.taller.errores)
        copia = next((self.p / "trabajo/editor/video").glob("*.mp4"))
        from comun import sondear
        v = sondear(copia)["video"]
        self.assertEqual((v["width"], v["height"]), (540, 960))


class Notas(ConServidor):
    def test_nota_sigue_a_la_voz(self):
        self.plan()
        voz = self.pedir("/api/estado")[1]["linea"]["voz"]
        en = voz[-1]["inicio"] + 0.5  # en «Eso fue lo que aprendí»
        n = self.pedir("/api/nota", {"en": en, "texto": " más corta "})[1]["notas"][-1]
        self.assertEqual((n["texto"], n["estado"], n["ahora"]), ("más corta", "pendiente", round(en, 3)))
        codigo, dice = self.reel("notas", self.nombre)
        self.assertIn("Eso fue", dice)
        ws = leer(self.p / "trabajo/toma.palabras.json")
        escribir(self.p / "plan.json", {"cortes": [{"clip": "toma.mp4", "inicio": ws[-5]["i"] - 0.1, "fin": self.fin()}]})  # se quitó todo lo anterior
        n = self.pedir("/api/estado")[1]["notas"][-1]
        self.assertLess(n["ahora"], 1)
        self.assertEqual(self.reel("notas", self.nombre, "--lista", n["id"], "--respuesta", "listo")[0], 0)
        self.assertEqual(notas.cargar(self.p)[-1]["estado"], "resuelta")
        self.assertEqual(self.pedir("/api/nota", {"id": n["id"], "borrar": True})[1]["notas"], [])


if __name__ == "__main__":
    unittest.main()
