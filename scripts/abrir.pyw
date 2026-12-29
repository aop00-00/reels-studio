"""Lo que ejecuta el icono del escritorio: abre la pantalla de inicio sin ventana negra, y avisa si algo falla."""
import os, subprocess, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def avisar(texto):
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, texto, "Reels Studio", 0x40010)  # icono de error, al frente
    else:
        print(texto)


def main():
    registro = RAIZ / ".inicio/registro.txt"
    try:
        registro.parent.mkdir(exist_ok=True)
        # python.exe con consola oculta: los programas que abra (ffmpeg...) la heredan y tampoco muestran ventana
        python = Path(sys.executable).with_name("python.exe") if os.name == "nt" else sys.executable
        with open(registro, "wb") as salida:
            p = subprocess.Popen([str(python), str(RAIZ / "scripts/reel.py"), "inicio", *sys.argv[1:]], cwd=RAIZ, stdin=subprocess.DEVNULL, stdout=salida,
                                 stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"},
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if not p.wait(60):
            return  # ya estaba abierto: solo mostró la página
        texto = registro.read_text(encoding="utf-8", errors="replace").strip()
    except subprocess.TimeoutExpired:
        return  # sigue abierto: todo bien
    except OSError as e:
        texto = str(e)
    avisar(f"No se pudo abrir Reels Studio.\n\n{texto[-900:]}\n\nHaz doble clic en instalar.cmd para repararlo:\n{RAIZ}")


if __name__ == "__main__":
    main()
