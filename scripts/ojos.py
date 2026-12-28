"""Convierte imágenes y descripciones en vectores comparables con SigLIP 2 (Google, Apache 2.0), en CPU y sin internet.

Sustituye al modelo que trae amon-hen (MobileCLIP2), cuya licencia solo permite investigación no comercial.
"""
import urllib.request

from comun import RAIZ, fallo

CARPETA = RAIZ / "modelos/siglip2"
ORIGEN = ("https://huggingface.co/onnx-community/siglip2-base-patch16-224-ONNX/resolve/"
          "dedd1e35000301332db9d8d769b3c0f9d5af72ad/")
ARCHIVOS = {"vision_model.onnx": "onnx/", "text_model_quantized.onnx": "onnx/", "tokenizer.json": ""}
MODELO, DIM, LADO, LARGO = "siglip2-base-patch16-224", 768, 224, 64


def preparar():
    for nombre, sub in ARCHIVOS.items():
        destino = CARPETA / nombre
        if destino.is_file():
            continue
        print(f"Primera vez: descargando {nombre}...", flush=True)
        CARPETA.mkdir(parents=True, exist_ok=True)
        parcial = destino.with_suffix(".parcial")
        try:
            pedido = urllib.request.Request(ORIGEN + sub + nombre, headers={"User-Agent": "reels-studio/1.0"})
            with urllib.request.urlopen(pedido, timeout=60) as r, open(parcial, "wb") as f:
                while b := r.read(1 << 20):
                    f.write(b)
                esperado = int(r.headers.get("Content-Length") or 0)
        except OSError as e:
            fallo(f"no pude descargar el modelo de búsqueda: {e}")
        if esperado and parcial.stat().st_size != esperado:
            fallo("la descarga del modelo quedó incompleta; repite el comando")
        parcial.replace(destino)


def sesion(nombre):
    import onnxruntime as ort
    op = ort.SessionOptions()
    op.enable_cpu_mem_arena = False  # la PC tiene poca memoria
    op.intra_op_num_threads = 4
    return ort.InferenceSession(str(CARPETA / nombre), op, providers=["CPUExecutionProvider"])


def salida(s, entradas):
    import numpy as np
    nombre = next(o.name for o in s.get_outputs() if o.name == "pooler_output")
    v = s.run([nombre], entradas)[0].astype(np.float32)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


class Imagenes:
    def __init__(self, archivo="vision_model.onnx"):
        self.archivo, self.s = archivo, None

    def embed(self, imgs):
        import numpy as np
        from PIL import Image
        self.s = self.s or sesion(self.archivo)
        x = np.stack([np.asarray(Image.fromarray(i).resize((LADO, LADO), Image.BILINEAR), np.float32) for i in imgs])
        return salida(self.s, {self.s.get_inputs()[0].name: (x / 127.5 - 1).transpose(0, 3, 1, 2)})


def texto(t):
    import numpy as np
    from tokenizers import Tokenizer
    tk = Tokenizer.from_file(str(CARPETA / "tokenizer.json"))
    tk.no_padding()
    tk.no_truncation()
    ids = [i for i in tk.encode(t.lower(), add_special_tokens=False).ids][:LARGO - 1] + [1]  # 1 = fin, 0 = relleno
    s = sesion("text_model_quantized.onnx")
    return salida(s, {s.get_inputs()[0].name: np.array([ids + [0] * (LARGO - len(ids))], np.int64)})[0]
