"""Tomas reales: qué hay grabado, si se puede usar y si sigue siendo lo que se aprobó. Solo lee."""
import hashlib
import json
import math
import os
import shutil
import subprocess
import threading
import time

import fichas
from fichas import Rechazo

VIDEO = {".mp4", ".mov", ".mkv", ".m4v", ".webm", ".avi"}  # las mismas que acepta el editor
FRAME = 1 / 30
TAIL = 0.5     # más allá de esto, la transcripción parece de otra toma
OVERLAP = 0.05  # solape natural entre tramos vecinos
INSIDE = 0.12  # igual que el control del editor: más adentro de una palabra es cortarla a la mitad, también al acabarse la imagen
HEAVY = threading.Lock()  # una comprobación completa a la vez
NO_PROBE = ("Para aprobar hace falta comprobar los videos con ffprobe, que viene con FFmpeg y se instala con el editor. No lo encontré "
            "en esta computadora. Puedes seguir escribiendo, planeando y guardando.")
known = {}     # (ruta, tamaño, fecha) -> duración. Una falla no se recuerda: pudo ser pasajera


def mark(path):
    st = path.stat()
    return str(path), st.st_size, st.st_mtime_ns


# ---------- qué hay grabado ----------

def transcript(path):
    """(palabras, por qué no hay voz, si está dañada). Una palabra rara no descarta la toma: se revisa solo si alguien la elige."""
    if path.is_symlink():
        return [], "Su transcripción es un enlace, no un archivo.", True
    try:
        words = fichas.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(words, list):
            raise ValueError
    except FileNotFoundError:
        return [], "Sin transcribir: usa ./reel transcribir para elegir frases. Mientras, sirve para escenas sin voz.", False
    except (ValueError, OSError, RecursionError):
        return [], "No se puede leer su transcripción. Vuelve a transcribirla.", True
    out = []
    for n, w in enumerate(words, 1):
        if not (isinstance(w, dict) and isinstance(w.get("t"), str) and all(type(w.get(k)) in (int, float) and math.isfinite(w[k]) for k in "if")):
            return [], f"La palabra {n} de su transcripción no trae texto y tiempos. Vuelve a transcribirla.", True
        out.append(dict(t=w["t"], i=w["i"], f=w["f"]))
    return out, "" if out else "No se oyó voz. Sirve para escenas sin voz.", False


def clips(project):
    """{nombre: {file, words, voz, note, stop, bad, old}}. stop: no se puede usar; note: no hay frases que elegir.
    bad: la transcripción existe y no se puede leer; old: es de antes que el video."""
    orig, work = project / "original", project / "trabajo"
    if any(x.is_symlink() for x in (project, orig, work)) or not orig.is_dir():
        return {}
    files = [f for f in sorted(orig.iterdir()) if f.suffix.lower() in VIDEO and not f.name.startswith(".") and not f.is_symlink() and f.is_file()]
    out = {}
    for f in files:
        twins = [x.name for x in files if x.stem.casefold() == f.stem.casefold() and x != f]
        path = work / (f.stem + ".palabras.json")
        words, note, bad = transcript(path)
        old = bool(words) and f.stat().st_mtime > path.stat().st_mtime + 2
        stop = "Está vacía: el archivo pesa 0 bytes." if not f.stat().st_size else (
            f"Se llama igual que {twins[0]} y las dos usarían la misma transcripción. Cambia el nombre de una y transcríbela otra vez." if twins else "")
        out[f.name] = dict(file=f, words=[] if stop else words, voz=fichas.digest(words), note=note, stop=stop, bad=bad, old=old)
    return out


def folders(root):
    return {p.name: p for p in sorted(root.iterdir())} if root.is_dir() and not root.is_symlink() else {}


def sources(root):
    """Proyectos con tomas, sin rutas del equipo. Uno ilegible no estorba a los demás."""
    out = {}
    for name, p in folders(root).items():
        try:
            found = clips(p)
        except OSError:
            continue
        if found:
            out[name] = {clip: {k: c[k] for k in ("words", "voz", "note", "stop")} for clip, c in found.items()}
    return out


# ---------- si el video sirve ----------

def duration(path):
    """Segundos hasta donde de verdad llega la imagen, o Rechazo."""
    key = mark(path)
    length = known.get(key) or measure(path)
    if isinstance(length, str):
        raise Rechazo(length)
    known[key] = length
    return length


def ask(path, *args):
    r = subprocess.run([shutil.which("ffprobe") or "ffprobe", "-v", "error", "-protocol_whitelist", "file", *args, "-of", "json", str(path)],
                       capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return json.loads(r.stdout or b"{}")


def measure(path):
    """Un archivo cortado a la mitad dice durar lo de siempre: por eso se busca el último cuadro."""
    try:
        d = ask(path, "-show_entries", "format=duration,start_time:stream=codec_type,duration:stream_disposition=attached_pic")
        video = next(s for s in d["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic"))
        says = min(float(x["duration"]) for x in (d["format"], video) if x.get("duration"))
        for start in (max(0, says - 1.5), 0):  # si el final no responde, se recorre entero
            packets = ask(path, "-select_streams", "v:0", "-show_entries", "packet=pts_time,dts_time,duration_time,pos,size",
                          "-read_intervals", f"{start}%+{says + 60}").get("packets", [])  # sin final explícito, a veces no devuelve nada
            ends = [float(x.get("pts_time", x.get("dts_time", 0))) + float(x.get("duration_time", 0)) for x in packets]
            if ends:
                break
        real = min(says, max(ends) - float(d["format"].get("start_time") or 0))  # hay MKV cuyo reloj no empieza en cero
        if not 0 < real < math.inf:
            raise ValueError
        # una copia interrumpida puede traer el índice completo y ceros en vez de imagen. No se decodifica: un recorte sin recomprimir
        # empieza en cuadros que no se muestran, y ffprobe lo daría por ilegible
        last = max((x for x in packets if "pos" in x), key=lambda x: int(x["pos"]), default=None)
        if last:
            with open(path, "rb") as f:
                f.seek(int(last["pos"]))
                image = f.read(int(last["size"]))
            if image and not any(image):
                raise ValueError
    except (StopIteration, KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError):
        return "no se puede leer como video. Vuelve a copiarla desde el original."
    if video.get("duration") and real < says - 1:
        return f"está incompleta: dice durar {says:.1f} s y la imagen llega a {real:.1f} s. Vuelve a copiarla desde el original."
    return round(real, 3)


def media_hash(path):
    """Del archivo completo, por partes para no ocupar memoria."""
    x = hashlib.sha256()
    with open(path, "rb") as f:
        while part := f.read(1 << 20):
            x.update(part)
    return x.hexdigest()


# ---------- si el tramo sirve ----------

def inside(words, start, end):
    """Posiciones de las palabras que se oirán. El editor usa la misma regla: cuenta la que tiene su centro dentro."""
    return [k for k, w in enumerate(words) if start <= (w["i"] + w["f"]) / 2 < end]


def phrase(words, ks):
    return " ".join(words[k]["t"].strip() for k in ks)


def voice(name, clip, s, dur):
    """(inicio, fin, posiciones) de una escena con voz, o Rechazo con toma y palabra."""
    words = clip["words"]
    if clip["note"]:
        raise Rechazo(f"{name}: {clip['note']}")
    try:
        a, b = int(s["start"]), int(s["end"])
        if not 0 <= a <= b < len(words):
            raise ValueError
    except ValueError:
        raise Rechazo("elige la palabra inicial y la final") from None

    def bad(k, what):
        w = words[k]
        return Rechazo(f"{name}, palabra {k + 1} («{w['t'].strip() or 'vacía'}», {w['i']:.2f} s): {what}. Elige otro tramo o vuelve a transcribir la toma")
    for k in range(a, b + 1):
        w = words[k]
        if not w["t"].strip():
            raise bad(k, "no tiene texto")
        if w["i"] < 0 or w["f"] < w["i"]:
            raise bad(k, "termina antes de empezar")
        if w["f"] == w["i"] and k == b:  # al final su centro queda fuera del corte y el editor la omite
            raise bad(k, "no tiene duración")
        if k > a and w["i"] < words[k - 1]["i"] - OVERLAP:
            raise bad(k, "empieza antes que la palabra anterior")
        if dur is not None and (w["f"] > dur + INSIDE or w["i"] >= dur):
            raise bad(k, f"termina en {w['f']:.2f} s y la toma dura {dur:.2f} s")
    start, end = words[a]["i"], words[b]["f"] if dur is None else min(words[b]["f"], dur)
    if end - start < FRAME:
        raise Rechazo("el tramo dura menos de un cuadro")
    other = set(inside(words, start, end)) ^ set(range(a, b + 1))
    if other:
        raise bad(min(other), "sus tiempos se enciman con el tramo")
    return start, end, range(a, b + 1)


def silent(name, clip, s, dur):
    """(inicio, fin, posiciones que se oyen de fondo) de una escena sin voz."""
    if clip["bad"]:  # el editor tampoco abre el proyecto así
        raise Rechazo(f"{name}: {clip['note']}")
    start, end = s["from"], s["to"]
    if start in ("", None) or end in ("", None):
        raise Rechazo("escribe desde qué segundo y hasta cuál")
    if fichas.wrong(start) or fichas.wrong(end):
        raise Rechazo("los segundos no son válidos")
    if dur is not None:
        if end > dur + FRAME:
            raise Rechazo(f"el tramo termina en {end:.2f} s y la toma dura {dur:.2f} s")
        end = min(end, dur)
    if end - start < FRAME:
        raise Rechazo("el final debe ir después del inicio")
    for t in (start, end):
        cut = next((w for w in clip["words"] if min(t - w["i"], w["f"] - t) > INSIDE), None)
        if cut:
            raise Rechazo(f"{name}: el segundo {t:.2f} corta la palabra «{cut['t'].strip()}» ({cut['i']:.2f} a {cut['f']:.2f} s). Muévelo un poco")
    return start, end, inside(clip["words"], start, end)


def review(item, root, strict=False):
    """Compara la ficha con lo que hay en el disco ahora mismo. strict exige que cada frase ya esté confirmada."""
    errors, notes, cuts, used, spans = [], [], [], {}, []

    def wrong(text, n=None):
        errors.append(text if n is None else f"Escena {n + 1} · {text}")
    if not item["title"].strip():
        wrong("Falta el título")
    if not item["scenes"]:
        wrong("Falta al menos una escena")
    for text in fichas.mistakes(item):
        wrong(text)
    if item["duration"] in ("", 0):
        wrong("Falta la duración objetivo")
    project = folders(root).get(item["source"])
    found = clips(project) if project else {}
    if not item["source"]:
        wrong("Elige el proyecto con tus tomas")
    elif not found:
        wrong(f"No encuentro tomas en el proyecto «{item['source']}»")
    probe = bool(shutil.which("ffprobe"))
    if not probe:
        wrong(NO_PROBE)
    for n, s in enumerate(item["scenes"]):
        speaks, name = s["kind"] == "voz", s["clip"]
        empty = [label for k, label in (("text", "lo que dirás"), ("shot", "lo que veremos"), ("reason", "el motivo"), ("sound", "el sonido"))
                 if not s[k].strip() and (speaks or k != "text")]
        if empty:
            wrong("falta " + ", ".join(empty), n)
        if not s["ready"]:
            wrong("falta confirmar la toma en Rodaje", n)
        if not found:
            continue
        clip = found.get(name)
        if not clip:
            wrong(f"no encuentro la toma {name}" if name else "elige la toma", n)
            continue
        try:
            if clip["stop"]:
                raise Rechazo(f"{name}: {clip['stop']}")
            if probe:
                try:
                    clip["duration"] = duration(clip["file"])
                except Rechazo as e:
                    raise Rechazo(f"{name} {e}") from None
            start, end, heard = (voice if speaks else silent)(name, clip, s, clip.get("duration"))
        except Rechazo as e:
            wrong(str(e), n)
            continue
        now = phrase(clip["words"], heard)
        if speaks and s["said"] != now and (s["said"] or strict):
            wrong(f"la transcripción cambió. Antes decía «{s['said']}» y ahora «{now}». Confirma la frase o elige otra", n)
        for m, other, a, b, ks, spoke in spans:
            if other == name and (set(ks) & set(heard) if speaks and spoke else min(end, b) - max(start, a) > OVERLAP):
                wrong(f"usa parte del mismo tramo que la escena {m + 1}", n)
                break
        if not speaks:
            if now:
                notes.append(f"Escena {n + 1} · es sin voz, pero ahí se oye «{now}» y el editor lo subtitulará")
            if s["text"].strip():
                notes.append(f"Escena {n + 1} · es sin voz: lo escrito en «Lo que diré» no se oirá")
            if not n:
                notes.append("La primera escena no lleva voz, y tu regla es abrir a cámara con el gancho")
        spans.append((n, name, start, end, heard, speaks))
        cuts.append(dict(clip=name, inicio=round(start, 3), fin=round(end, 3)))
        used[name] = clip
    for name, clip in used.items():
        late = [w for w in clip["words"] if w["f"] > clip.get("duration", math.inf) + TAIL]
        if late:
            notes.append(f"{name}: su transcripción sigue después del final del video. ¿Es la de otra toma?")
        elif clip["old"]:
            notes.append(f"{name}: el video es más nuevo que su transcripción. Si lo cambiaste después de transcribir, transcríbelo otra vez")
    return dict(errors=errors, notes=notes, cuts=cuts, used=used, clips={name: [c[k] for k in ("voz", "note", "stop")] for name, c in found.items()},
                lengths={name: c["duration"] for name, c in found.items() if "duration" in c})


# ---------- aprobar y entregar ----------

def evidence(files):
    """Huella de cada video y transcripción. Lee los videos completos y comprueba que no cambien mientras tanto."""
    try:
        before = {name: mark(c["file"]) for name, c in files.items()}
        seal = {name: dict(video=media_hash(c["file"]), bytes=before[name][1], voz=c["voz"]) for name, c in sorted(files.items())}
        same = all(mark(c["file"]) == before[name] for name, c in files.items())
    except OSError:
        raise Rechazo("No pude leer una de las tomas. Ciérrala en otros programas y vuelve a intentarlo.", 503) from None
    if not same:
        raise Rechazo("Las tomas cambiaron mientras las revisaba. Si se están copiando, espera a que terminen y repite.", 409)
    return seal


def approve(db, root, key, rev, seen=None):
    """Aprueba la versión guardada, no lo que diga el navegador. seen: los avisos que la persona leyó antes de confirmar."""
    with HEAVY:
        with fichas.base(db) as con:
            item, done = fichas.get(con, key)
        if item["rev"] != rev:
            raise fichas.conflict(item["rev"], item, done)
        known.clear()  # medir otra vez: aquí no basta con que el archivo parezca el mismo
        r = review(item, root, strict=True)
        if r["errors"]:
            raise Rechazo("No se aprobó. Falta:\n" + "\n".join(r["errors"]), 422)
        if seen is not None and seen != r["notes"]:
            raise Rechazo("No se aprobó: las tomas cambiaron desde que las viste aquí. Lee los avisos y vuelve a aprobar.", 409)
        seal = evidence(r["used"])
        again = review(item, root, strict=True)
        if again["errors"] or again["cuts"] != r["cuts"] or any(again["used"][name]["voz"] != x["voz"] for name, x in seal.items()):
            raise Rechazo("Las tomas cambiaron mientras las revisaba. Vuelve a intentarlo.", 409)
        done = dict(editorial=fichas.editorial(item), formato=item["format"], tomas=seal, cortes=r["cuts"], source=item["source"])
        done |= dict(huella=fichas.digest(done), when=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        with fichas.base(db, True) as con:
            now, other = fichas.get(con, key)
            if now["rev"] != rev:
                raise fichas.conflict(now["rev"], now, other)
            con.execute("INSERT OR REPLACE INTO aprobaciones VALUES (?,?)", (key, json.dumps(done)))
        return done


def approved(db, key, huella, source=None):
    with fichas.base(db, guest=source is not None) as con:
        item, done = fichas.get(con, key)
    if not done:
        raise Rechazo("No se exportó: el guion guardado ya no está aprobado. Alguien lo cambió o retiró la aprobación en otra ventana.", 409,
                      rev=item["rev"], current=item, approval=None)
    if done["huella"] != huella:
        raise Rechazo("No se exportó: en otra ventana se aprobó una versión distinta de la que ves aquí.", 409, rev=item["rev"], current=item, approval=done)
    if source is not None and not same(done["source"], source):
        raise Rechazo("No se exportó: esa ficha es de otro proyecto.", 409)
    return done


def same(a, b):
    """¿Es el mismo proyecto? En Windows, Demo y demo son la misma carpeta."""
    return os.path.normcase(a) == os.path.normcase(b)


def changes(done, now):
    """Qué toma ya no es la aprobada. Con solo tamaño y voz descarta lo evidente sin leer el video entero."""
    out = []
    for name, was in done["tomas"].items():
        if name not in now:
            out.append(f"{name}: ya no está")
        elif now[name].get("video", was["video"]) != was["video"] or now[name]["bytes"] != was["bytes"]:
            out.append(f"{name}: el video no es el mismo")
        elif now[name]["voz"] != was["voz"]:
            out.append(f"{name}: la transcripción cambió")
    return out


def present(done, root):
    project = folders(root).get(done["source"])
    found = clips(project) if project else {}
    return {name: found[name] for name in done["tomas"] if name in found}


def glance(done, root):
    """Revisión rápida para la pantalla. Exportar siempre hace la completa."""
    return changes(done, {name: dict(bytes=c["file"].stat().st_size, voz=c["voz"]) for name, c in present(done, root).items()})


def offers(db, root, source):
    """Lo aprobado de un proyecto, lo más nuevo primero, para verlo en el editor. late: qué cambió desde entonces.
    Para usarlo hay que pasar por export, que lee los videos completos."""
    out = []
    with fichas.base(db, guest=True) as con:
        if con.execute("PRAGMA user_version").fetchone()[0] != fichas.VERSION:
            return out  # de otra versión del taller: ahí no hay aprobaciones que sirvan aquí
        for key, in con.execute("SELECT id FROM aprobaciones").fetchall():
            try:
                item, done = fichas.get(con, key)
            except Rechazo:
                continue
            if done and same(done["source"], source):
                out.append(dict(id=key, title=item["title"], duration=item["duration"], scenes=item["scenes"], late=glance(done, root),
                                **{k: done[k] for k in ("huella", "when", "formato", "cortes")}))
    return sorted(out, key=lambda x: x["when"], reverse=True)


def export(db, root, key, huella, source=None):
    """El plan mínimo para el editor: los cortes que se aprobaron, solo si todo sigue igual.
    source: el proyecto abierto en el editor, cuando es él quien lo pide."""
    with HEAVY:
        done = approved(db, key, huella, source)
        late = changes(done, evidence(present(done, root))) or glance(done, root)
        if late:
            raise Rechazo("No se exportó: las tomas cambiaron desde que aprobaste. Revisa y aprueba otra vez.\n" + "\n".join(late), 422)
        approved(db, key, huella, source)  # otra ventana pudo retirarla mientras se leían los videos
        return dict(formato=done["formato"], cortes=done["cortes"])


def revoke(db, key, huella):
    """Retira la aprobación que se ve en pantalla, no la de otra ventana."""
    with fichas.base(db, True) as con:
        item, done = fichas.get(con, key)
        if done and done["huella"] != huella:
            raise Rechazo("No retiré nada: en otra ventana se aprobó una versión distinta de la que ves aquí.", 409, rev=item["rev"], current=item, approval=done)
        con.execute("DELETE FROM aprobaciones WHERE id=?", (key,))
