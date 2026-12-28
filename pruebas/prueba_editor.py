import http.client, json, threading, time, unittest
from unittest import mock

from base import Caso
import biblioteca, editor, notas
from comun import escribir, fallo, ff, leer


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


class Guardar(ConServidor):
    def editar(self, **d):
        return self.pedir("/api/editar", {"base": self.base, **d})

    def setUp(self):
        self.plan(broll=[{"archivo": "foto.jpg", "inicio": {"frase": "Llegaba"}, "hasta": {"frase": "gimnasio"}, "motivo": "mostrar", "razon": "x"}])
        self.base = self.pedir("/api/estado")[1]["base"]

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.foto()

    def test_edita_guarda_y_deshace(self):
        antes = leer(self.p / "plan.json")
        r, d = self.editar(op="agregar", datos={"tipo": "texto", "t": 1, "texto": "Hola"})
        self.assertEqual((r.status, d["elegido"]), (200, {"tipo": "texto", "n": 0}), d)
        self.assertEqual(leer(self.p / "plan.json")["textos"][0]["texto"], "Hola")
        r, d = self.editar(plan=antes)  # con la base vieja
        self.assertEqual((r.status, d["conflicto"]), (409, True))
        self.base = self.pedir("/api/cambio")[1]["base"]
        self.assertEqual(self.editar(plan=antes)[0].status, 200)
        self.assertEqual(leer(self.p / "plan.json"), antes)

    def test_lo_que_no_se_puede_armar_no_se_guarda(self):
        antes = (self.p / "plan.json").read_bytes()
        for d in ({"op": "agregar", "datos": {"tipo": "broll", "archivo": "nada.jpg", "t": 1}}, {"op": "nada", "datos": {}},
                  {"plan": {"cortes": []}}, {"op": "propiedades", "datos": {"tipo": "broll", "n": 0, "cambios": {"zoom": 9}}}, {"version": "../../plan.json"}):
            r, x = self.editar(**d)
            self.assertEqual(r.status, 400, d)
            self.assertTrue(x["error"])
        self.assertEqual((self.p / "plan.json").read_bytes(), antes)

    def test_versiones(self):
        de_claude = leer(self.p / "plan.json")
        self.base = self.editar(op="quitar", datos={"tipo": "broll", "n": 0})[1]["base"]
        self.assertEqual(self.pedir("/api/versiones", {"nombre": "sin B-roll/.."})[1]["versiones"][0]["nombre"], "sin B-roll")
        vs = self.pedir("/api/versiones")[1]["versiones"]
        otra = next(v for v in vs if v["broll"] == 1)
        r, d = self.editar(version=otra["archivo"])
        self.assertEqual((r.status, d["plan"]), (200, de_claude))
        for _ in range(45):
            self.ed.copiar()
            escribir(self.p / "plan.json", {**de_claude, "aire": 0.25 + _ / 1000})
        vs = self.pedir("/api/versiones")[1]["versiones"]
        self.assertLessEqual(len(vs), editor.VERSIONES + 1)
        self.assertTrue(any(v["nombre"] for v in vs))

    def test_empezar_sin_plan(self):
        (self.p / "plan.json").unlink()
        self.base = self.pedir("/api/estado")[1]["base"]
        r, d = self.editar(op="empezar")
        self.assertEqual(r.status, 200, d)
        self.assertEqual(d["plan"]["cortes"][0]["clip"], "toma.mp4")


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


class Medios(ConServidor):
    """Portada, biblioteca, fotos y borradores. Buscar de verdad necesita el modelo o internet: aquí se simula ese comando."""

    def test_portada_se_rehace_solo_si_cambia_el_plan(self):
        self.plan()
        self.assertEqual(self.pedir("/portada")[0].status, 400)
        self.plan(portada={"en": 1, "texto": "Uno"})
        r, uno = self.pedir("/portada")
        self.assertEqual((r.status, uno[:2]), (200, b"\xff\xd8"))
        f = next((self.p / "trabajo/editor").glob("portada_*.jpg"))
        nacio = f.stat().st_mtime_ns
        self.pedir("/portada")
        self.assertEqual(f.stat().st_mtime_ns, nacio)
        self.plan(portada={"en": 1, "texto": "Dos"})
        self.assertNotEqual(self.pedir("/portada")[1], uno)
        self.assertEqual(len(list((self.p / "trabajo/editor").glob("portada_*.jpg"))), 1)

    def test_traer_de_la_biblioteca(self):
        self.plan()
        pide = {"video": "disco/tomas/Mi pista (2).mp4", "inicio": 3, "fin": 40, "mejor": 9}
        self.assertIn("no es de tu biblioteca", self.pedir("/api/traer", pide)[1]["error"])
        llamadas = []

        def comando(*a, **_):
            llamadas.append(a)
            if "--descargar" not in a:
                fallo("Mi pista (2).mp4 está en Google Drive y pesa 2.0 GB: leerlo lo descarga. Si el usuario está de acuerdo, repite con --descargar")
            n = a[a.index("--nombre") + 1]
            (self.p / "recursos" / f"{n}.mp4").write_bytes(b"x")
            return f'en plan.json usa "archivo": "{n}.mp4", "desde": 0.50\n'
        with mock.patch.object(biblioteca, "fuentes", lambda: [{"id": "disco"}]), mock.patch.object(self.ed, "comando", comando):
            d = self.pedir("/api/traer", pide)[1]
            self.assertIn("2.0 GB", d["pregunta"])  # nada se descarga sin preguntar
            self.assertNotIn("--descargar", d["pregunta"])
            d = self.pedir("/api/traer", {**pide, "descargar": True})[1]
            self.assertEqual(d, {"archivo": "Mi_pista_2.mp4", "desde": 0.5})
            self.assertEqual([llamadas[-1][k] for k in (5, 7)], [7, 19])  # 12 s alrededor de lo mejor, no los 37
            self.pedir("/api/traer", {**pide, "descargar": True})
            self.assertEqual(len(llamadas), 2)  # el mismo tramo no se copia otra vez

    def test_fotos_piden_confirmar_a_la_persona(self):
        self.plan()
        c = {"numero": 4, "titulo": "Foto", "autor": "A", "licencia": "CC0", "tipo_licencia": "libre", "fuente_url": "u", "ancho": 9, "alto": 9, "via": ["texto"]}
        (self.p / "trabajo/fotos").mkdir(exist_ok=True)
        escribir(self.p / "trabajo/fotos/candidatos.json", {"siguiente": 5, "busquedas": [{"consulta": "x", "persona": "Quien", "numeros": [4, 4]}], "candidatos": [c]})
        g = self.pedir("/api/fotos")[1]["grupos"]
        self.assertEqual((g[0]["consulta"], g[0]["fotos"][0]["mini"], g[0]["fotos"][0]["ya"]), ("Quien", "004.jpg", None))
        with mock.patch.object(self.ed, "comando", lambda *a, **_: "4. recursos/foto-buena.jpg 100x90 | CC0 | A\n   chica para llenar el cuadro\n"):
            self.assertIn("confirmar", self.pedir("/api/elegir", {"numero": 4})[1]["error"])
            d = self.pedir("/api/elegir", {"numero": 4, "confirmada": True})[1]
        self.assertEqual(d, {"archivo": "foto-buena.jpg", "avisos": ["chica para llenar el cuadro"]})

    def test_borradores_del_mas_nuevo_al_mas_viejo(self):
        self.plan()
        (self.p / "trabajo/borradores").mkdir(exist_ok=True)
        (self.p / "trabajo/borradores/20260101-100000.mp4").write_bytes(b"viejo")
        time.sleep(0.02)
        (self.p / f"salida/{self.nombre}_borrador.mp4").write_bytes(b"nuevo")
        vs = self.pedir("/api/borradores")[1]["videos"]
        self.assertEqual([v["tipo"] for v in vs], ["salida", "anterior"])
        self.assertEqual([self.pedir(f"/archivo/{v['tipo']}/{v['archivo']}")[1] for v in vs], [b"nuevo", b"viejo"])


if __name__ == "__main__":
    unittest.main()
