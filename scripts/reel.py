"""Centro de control de Reels. Uso: reel <comando> --help"""
import argparse, os, shutil, subprocess, sys
from pathlib import Path

from comun import AUTO_EDITOR, FFS, FPS, RAIZ, VIDEO, clips, correr, dentro, escribir, existente, fallo, ff, leer, proyecto, sondear
import aprobados, biblioteca, control, diagnostico, editor, frases, fotos, inicio, montaje, notas, portada, respaldo, tipografias, voz  # lo pesado (numpy, modelos, PIL) se carga dentro de cada función


def nuevo(a):
    p = proyecto(a.nombre)
    if p.exists():
        fallo(f"{p} ya existe")
    origenes = [Path(v).resolve() for v in a.videos]
    for o in origenes:
        if not o.is_file() or o.suffix.lower() not in VIDEO:
            fallo(f"no es un video: {o}")
    datos = [o.stat() for o in origenes]
    remotos = [biblioteca.en_linea(st, biblioteca.volumen(o.anchor) or {"drive": False}) for o, st in zip(origenes, datos)]
    baja = sum(st.st_size for st, r in zip(datos, remotos) if r)
    if baja and not a.descargar:
        fallo(f"{sum(remotos)} video(s) están en Google Drive o solo en línea y pesan {biblioteca.gb(baja)}: leerlos los descarga. "
              "Si el usuario está de acuerdo, repite con --descargar")
    if len({o.stem.lower() for o in origenes}) != len(origenes):
        fallo("hay dos videos con el mismo nombre")
    try:
        for d in ("original", "trabajo", "salida", "recursos"):
            (p / d).mkdir(parents=True)
        copiar = []
        for o, st in zip(origenes, datos):
            try:
                os.link(o, p / "original" / o.name)  # mismo disco: no ocupa espacio extra
            except OSError:
                copiar.append((o, st.st_size))
        # lo que baja de Drive ocupa además su caché en este mismo disco
        necesita = baja + sum(n for _, n in copiar) + biblioteca.RESERVA
        if (copiar or baja) and biblioteca.libre() < necesita:
            fallo(f"no hay espacio: hacen falta {biblioteca.gb(necesita)} contando una reserva y quedan {biblioteca.gb(biblioteca.libre())}")
        for o, _ in copiar:
            parcial = p / "original" / f"{o.name}.parcial"
            shutil.copy2(o, parcial)
            os.replace(parcial, p / "original" / o.name)
    except BaseException as e:  # la carpeta la creó este comando; borrar un enlace duro no toca el archivo del usuario
        shutil.rmtree(p, ignore_errors=True)
        if isinstance(e, OSError):
            fallo(f"no pude crear el proyecto: {e}. No quedó nada a medias y tus videos siguen intactos")
        if isinstance(e, KeyboardInterrupt):
            fallo("cancelado; no quedó nada a medias")
        raise
    print(p)


def audio16k(f):
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-map", "0:a:0", "-af", "aresample=async=1:first_pts=0",
                        "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True)
    if r.returncode:
        fallo(r.stderr.decode(errors="replace"))
    return np.frombuffer(r.stdout, dtype=np.float32)


def transcribir(a):
    p = existente(a.nombre)
    from faster_whisper import WhisperModel
    marca = leer(RAIZ / "marca/marca.json")
    modelo = WhisperModel(str(RAIZ / "modelos/whisper-turbo"), device="cpu", compute_type="int8", cpu_threads=6)
    md = [f"# Transcripción: {a.nombre}", ""]
    tomas = [(c, sondear(c)) for c in clips(p)]
    total, antes = sum(i["dur"] for _, i in tomas) or 1, 0
    for c, info in tomas:
        md += [f"## {c.name} ({info['dur']:.1f} s)", ""]
        palabras, segmentos = [], []
        if info["audio"]:
            audio = audio16k(c)
            segs, _ = modelo.transcribe(audio, language=a.idioma, word_timestamps=True, vad_filter=True,
                                        condition_on_previous_text=False,
                                        hotwords=", ".join(marca.get("vocabulario", [])) or None)
            for s in segs:
                suyas = [{"t": w.word.strip(), "i": round(w.start, 3), "f": round(w.end, 3)} for w in s.words]
                palabras += suyas
                segmentos.append((suyas, s))
                if a.avance:
                    print(f"AVANCE {min(0.99, (antes + s.end) / total):.3f}", flush=True)
            voz.ajustar(palabras, audio)
            md += [f"- [{(ps[0]['i'] if ps else s.start):.2f} - {(ps[-1]['f'] if ps else s.end):.2f}] {s.text.strip()}" for ps, s in segmentos]
        if not palabras:
            md.append("- (sin voz)")
        escribir(p / "trabajo" / f"{c.stem}.palabras.json", palabras)
        md.append("")
        antes += info["dur"]
    (p / "transcripcion.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


def silencios(a):
    p = existente(a.nombre)
    c = dentro(p / "original", a.clip, "silencios")
    if not c.is_file():
        fallo(f"no existe {c}")
    s = c.with_name(f"{c.stem}_ritmo.mp4")
    if s.exists() and not a.rehacer:
        fallo(f"ya existe {s.name}; si lo creó este comando y quieres repetirlo, usa --rehacer")
    parcial = p / "trabajo" / s.name
    correr([AUTO_EDITOR, c, "--margin", a.margen, "--no-open", "-o", parcial])
    os.replace(parcial, s)  # cambia el nombre de lugar: nunca escribe dentro de un archivo enlazado
    print(f"{s}  {sondear(c)['dur']:.1f}s -> {sondear(s)['dur']:.1f}s")


def armar(a):
    salida = montaje.armar(a.nombre, a.borrador, a.simular)
    bien = True
    if salida:
        print(salida)
        bien = revisar_tecnica(salida)
        linea, entero = leer(existente(a.nombre) / "trabajo/linea.json"), salida
        if linea["formato"] == "horizontal":
            entero = salida.with_name(f"{salida.stem}_16x9.mp4")
            print(f"Versión 16:9 sin franjas: {entero}")
        if linea.get("portada") is not None:
            f = salida.with_name(f"{a.nombre}_portada.jpg")
            print(f"Portada: {portada.generar(existente(a.nombre), leer(existente(a.nombre) / 'plan.json'), f)}")
        for h in hojas(entero, linea):
            print(f"Hoja de cuadros: {h}")
        print()
    if control.informar(a.nombre) or not bien:
        sys.exit(1)


def revisar(a):
    if not a.archivo.is_file():
        fallo(f"no existe {a.archivo}")
    f = a.archivo.resolve()
    bien = revisar_tecnica(f)
    if aviso := control.aviso_duracion(sondear(f)["dur"]):
        print(f"AVISO  duración: {aviso}\n")
    # nunca junto al video: puede ser una carpeta del usuario
    proyectos = RAIZ / "proyectos"
    carpeta = proyectos / f.relative_to(proyectos).parts[0] / "salida" if f.is_relative_to(proyectos) else RAIZ / "revisiones"
    carpeta.mkdir(exist_ok=True)
    hoja = carpeta / f"{f.stem}_revision.png"
    correr([sys.executable, FFS / "look.py", f, "--tiles", "6x2", "--width", "1800", "--safe", "reels", "-o", hoja,
            "--overwrite"])
    print(f"Hoja de cuadros: {hoja}")
    if not bien:
        sys.exit(1)


def hojas(f, linea):
    """Cuadros de cada plano, sin nada encima, de 12 en 12: así ninguna toma se queda sin mirar."""
    from PIL import Image, ImageDraw, ImageFont
    ns = {0, linea["cuadros"] - 1}
    for s in linea["segmentos"]:
        a, n = round(s["inicio"] * FPS), s["cuadros"]
        ns |= {a + round(n * k) for k in ((0.15, 0.8) if n > 2.5 * FPS else (0.4,))}
    col, an = (6, 300) if linea["alto"] > linea["ancho"] else (3, 600)
    ns, al, pie = sorted(ns), round(an * linea["alto"] / linea["ancho"] / 2) * 2, 30
    letra, salidas = ImageFont.load_default(18), []
    for h in range(0, len(ns), 12):
        g = ns[h:h + 12]
        png = f.parent / f"{f.stem}_hoja{h // 12 + 1}.png"
        ff("-i", f, "-vf", "select='" + "+".join(f"eq(n,{n})" for n in g) + f"',scale={an}:{al},pad=iw:ih+{pie}:0:{pie}:color=0x181818,"
           f"tile={col}x{-(-len(g) // col)}", "-frames:v", "1", png)
        with Image.open(png) as im:
            im = im.convert("RGB")
        d = ImageDraw.Draw(im)
        for k, n in enumerate(g):
            d.text((k % col * an + 6, k // col * (al + pie) + 4), f"{n / FPS:.2f} s", "white", letra)
        im.save(png)
        salidas.append(png)
    return salidas


def revisar_tecnica(f):
    """Revisión técnica del mp4. Devuelve si pasó."""
    r = subprocess.run([sys.executable, str(FFS / "check.py"), str(f), "--platform", "reels", "--content",
                        "--max-duration", str(control.LIMITE)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout or r.stderr)
    return not r.returncode


def probar(a):
    """Pruebas automáticas con tomas sintéticas. Crean y borran sus propios proyectos «_prueba_...»."""
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(RAIZ / "pruebas"), "-p", f"prueba_{a.parte or '*'}.py"])
    sys.exit(r.returncode)


def lista(_):
    for p in sorted((RAIZ / "proyectos").iterdir()):
        if (p / "original").is_dir():
            pasos = [("transcrito", p / "transcripcion.md"), ("plan", p / "plan.json"),
                     ("final", p / "salida" / f"{p.name}.mp4")]
            hechos = [f"{n} {'sí' if f.exists() else 'no'}" for n, f in pasos]
            fichas, aviso = aprobados.leer_fichas(p)
            if fichas or aviso:
                hechos.append("aprobado en el taller " + ("no se pudo leer" if aviso else "en pausa" if all(x["late"] for x in fichas) else "sí"))
            print(f"{p.name}: {len(clips(p))} clip(s); " + ", ".join(hechos))


def main():
    for x in (sys.stdout, sys.stderr):
        x.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="reel", description=__doc__)
    s = ap.add_subparsers(required=True)
    x = s.add_parser("nuevo", help="crear proyecto con uno o más videos"); x.add_argument("nombre"); x.add_argument("videos", nargs="+"); x.add_argument("--descargar", action="store_true", help="permite leer videos de Google Drive, lo que los descarga"); x.set_defaults(f=nuevo)
    x = s.add_parser("transcribir", help="voz a texto con tiempos por palabra"); x.add_argument("nombre"); x.add_argument("--idioma", default="es"); x.add_argument("--avance", action="store_true", help=argparse.SUPPRESS); x.set_defaults(f=transcribir)
    x = s.add_parser("silencios", help="versión sin silencios de un clip (auto-editor)"); x.add_argument("nombre"); x.add_argument("clip"); x.add_argument("--margen", default="0.15s"); x.add_argument("--rehacer", action="store_true", help="reemplaza la versión anterior"); x.set_defaults(f=silencios)
    x = s.add_parser("armar", help="render según plan.json y revisión"); x.add_argument("nombre"); x.add_argument("--borrador", action="store_true"); x.add_argument("--simular", action="store_true", help="valida el plan sin renderizar: linea.json y control"); x.set_defaults(f=armar)
    x = s.add_parser("revisar", help="revisar un mp4"); x.add_argument("archivo", type=Path); x.set_defaults(f=revisar)
    x = s.add_parser("lista", help="estado de los proyectos"); x.set_defaults(f=lista)
    x = s.add_parser("probar", help="pruebas automáticas del programa, tras cambiar algo en scripts/"); x.add_argument("parte", nargs="?", help="solo una: montaje, archivos..."); x.set_defaults(f=probar)
    for m in (inicio, editor, notas, frases, portada, diagnostico, biblioteca, fotos, control, tipografias, respaldo):
        m.registrar(s)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
