"""La portada del Reel: un cuadro limpio del montaje, sin subtítulos, con un título. Sale en 1080x1920.

El perfil de Instagram la recorta a 3:4 (el centro, 1080x1440): el título debe caber ahí."""
import montaje
from comun import FPS, existente, fallo, ff, leer

PERFIL = (0, 240, 1080, 1680)  # lo que se ve de la portada en la cuadrícula del perfil
ALTURA, BAJO_IMAGEN = 1230, 1310  # del título; en horizontal va debajo de la imagen


def entera(d, formato):
    """¿Se muestra la toma completa con franjas, en vez de llenar el cuadro? Lo normal en horizontal."""
    v = d.get("entera", formato == "horizontal")
    return v if isinstance(v, bool) else fallo("portada: 'entera' es true o false")


def titulo(plan):
    """(marca del lienzo vertical con la letra del Reel, renglones, altura, caja). Deja a montaje en vertical."""
    letra, formato, d = montaje.usar_formato(plan)["tipografia"], montaje.FORMATO, plan["portada"]
    marca = montaje.usar_formato({"formato": "vertical", "tipografia": letra})
    y = montaje.numero(d, "y", "portada", BAJO_IMAGEN if entera(d, formato) else ALTURA, 0, 1920)
    texto = str(d.get("texto") or "").strip()
    if not texto:
        return marca, [], y, None
    g, normal = marca["gancho"], marca["gancho"]["tamano"]
    for escala in (1.7, 1.5, 1.3, 1.15, 1):  # en la cuadrícula la portada mide 3 cm: el título va tan grande como quepa
        g["tamano"] = round(normal * escala)
        try:
            ls = montaje.lineas_gancho(texto, g)
        except SystemExit:
            if escala == 1:
                raise
            continue
        caja = montaje.caja_texto([(montaje.limpio(x), g["fuente"], g["tamano"], g["tamano"] * marca["textos"]["interlinea"]) for x in ls], y, marca["textos"]["margen_izquierdo"])
        if not caja or caja[2] <= 1000 and caja[3] <= PERFIL[3] - 24 or escala == 1:
            return marca, ls, y, caja


def medir(plan):
    try:
        return titulo(plan)[3]
    finally:
        montaje.usar_formato(plan)


def generar(p, plan, destino, r=None):
    """Escribe el JPG. La imagen sale de la toma original, no del video ya armado."""
    d = plan.get("portada") or fallo('el plan no tiene portada; agrega "portada": {"en": 3.2, "texto": "Tu título"}')
    marca = montaje.usar_formato(plan)
    r = r or montaje.resolver(p, plan, marca)
    formato, k = montaje.FORMATO, min(int(r["portada"] * FPS + 0.01), r["cuadros"] - 1)
    tipo, _, a, _, x = next(s for s in r["segs"] if s[2] <= k < s[3])
    try:
        marca, ls, y, _ = titulo(plan)
        completa, toma, tr = entera(d, formato), x["b"] if tipo == "broll" else x, p / "trabajo"
        # si el Reel es vertical, la portada parte del encuadre que ya tiene la toma
        num = lambda clave, propio, defecto, tope: montaje.numero(d, clave, "portada", toma.get(propio, defecto) if formato == "vertical" else defecto, 0 if tope == 1 else 1, tope)
        zoom, cx, cy = num("zoom", "zoom", 1, 4), num("imagen_x", "x", 0.5, 1), num("imagen_y", "y", 0.5, 1)
        color = x["color"] if tipo == "broll" else montaje.color_de(x, "corte")
        if formato == "horizontal" and "color" not in toma:
            color = "cine"
        png, franjas = None, ["pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black"] if completa else []
        if tipo == "broll" and x["foto"]:
            png = tr / "portada.png"
            fw, fh = montaje.medidas_foto(x["ruta"])
            c = min(1080 / fw, 1920 / fh)
            w, h = (montaje.par(fw * c), montaje.par(fh * c)) if completa else (1080, 1920)
            montaje.preparar_foto({"ruta": x["ruta"], "b": {"x": cx, "y": cy}, "donde": "portada", "color": color, "enc": "llenar", "zoom": 1 if completa else zoom}, w, h, 1, png)
            entrada, vf = ["-i", png], ["scale=out_color_matrix=bt709:out_range=tv", "format=yuv420p", *(montaje.tono(color) if color != "archivo" else []), *franjas]
        else:
            s = x["desde"] + (k - x["a"]) / FPS if tipo == "broll" else x["i"] + (k - x["base"]) / FPS
            entrada = ["-ss", f"{s:.4f}", "-i", x["ruta"]]
            cuadro = ["scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos"] if completa else montaje.llenar(1080, 1920, cx, cy, zoom)
            vf = [*cuadro, *montaje.a_sdr(x["ruta"]), *montaje.tono(color), *franjas]
        (tr / "portada.ass").write_text(montaje.ass([], [], {"lineas": ls, "fin": 9, "y": y} if ls else None, marca), encoding="utf-8")
        ff("-threads", "2", *entrada, "-frames:v", "1", "-vf", ",".join([*vf, "setsar=1", "setpts=0", "ass=portada.ass:fontsdir=../../../marca/fuentes",
           "scale=in_color_matrix=bt709:in_range=tv:out_color_matrix=bt601:out_range=pc", "format=yuvj444p"]), "-q:v", "2", "-update", "1", destino, cwd=tr)
        for f in (png, tr / "portada.ass"):
            if f:
                f.unlink(missing_ok=True)
        return destino
    finally:
        montaje.usar_formato(plan)


def portada(a):
    p = existente(a.nombre)
    f = generar(p, leer(p / "plan.json"), p / "salida" / f"{a.nombre}_portada.jpg")
    print(f"Portada: {f}\nEn el perfil solo se ve el centro, en 3:4: ábrela y revisa que el título y la cara queden dentro.")


def registrar(s):
    x = s.add_parser("portada", help="hacer la portada que describe 'portada' en plan.json")
    x.add_argument("nombre")
    x.set_defaults(f=portada)
