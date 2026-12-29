# Reels Studio

Un editor de Reels para tu marca personal, gratis y en tu computadora. Le das a Claude Code las tomas que grabaste, te propone cómo armarlas y las afinas en un editor con línea del tiempo. Nada se sube a internet.

- Transcribe lo que dices, junta tus mejores frases y pone subtítulos.
- Busca B-roll en tus propias tomas y fotos con licencia libre, con su crédito.
- Entrega vertical (1080x1920) u horizontal, con portada.

## Qué necesitas

- Windows 10 u 11 de 64 bits, 8 GB de memoria y unos 15 GB libres: la instalación ocupa cerca de 4 GB y el resto es para tus videos.
- [Claude Code](https://claude.com/claude-code).
- Una tarjeta NVIDIA acelera el armado, pero no es obligatoria.

## Instalar

1. Guarda esta carpeta en un lugar normal, por ejemplo `C:\reels-studio`. No en OneDrive ni en Google Drive: subirían cada video.
2. Haz doble clic en `instalar.cmd`. Te dice qué programas faltan (Git, Python y FFmpeg) y pregunta antes de instalarlos. Luego descarga cerca de 2 GB: tarda según tu conexión.
3. Cuando diga **LISTO** tendrás el icono **Reels Studio** en el escritorio. Cierra y abre Claude Code en esta carpeta.

Si algo se corta, vuelve a hacer doble clic: sigue donde iba y no toca tus proyectos.

Las animaciones de rótulos son opcionales. El instalador pregunta, y puedes agregarlas después.

## Tu primer Reel

1. Doble clic en el icono **Reels Studio**. Se abre en tu navegador, solo en tu computadora.
2. **Nuevo Reel**: ponle nombre y elige tus videos. Se transcriben solos; puede tardar varios minutos.
3. **Copiar mensaje para Claude** y pégalo en Claude Code. Mira las tomas y te muestra el guion visual: dile qué cambiar, o que siga. Si prefieres empezar tú, **Abrir editor** y elige tus frases en **Tomas**.
4. Ajusta en el editor y arma borradores. Cuando te guste, pídele a Claude el video final. Queda en `proyectos/<nombre>/salida/`, con la portada y los créditos.

También puedes saltarte el icono y escribirle a Claude: «Edita este video», con la ruta de tu toma.

## El editor

| Parte | Para qué |
|---|---|
| Guion | Ver cada plano con lo que se dice |
| Texto | Quitar palabras leyendo, y corregir subtítulos |
| Tomas | Comparar las veces que dijiste una frase y elegir la mejor |
| Medios | Tomas del proyecto, tu biblioteca y fotos libres: arrástralas a la línea del tiempo |
| Notas | Marcar un segundo y decirle a Claude qué cambiarías |
| Ajustes | Letra, pausas, música y lo que tengas elegido |
| Portada | Elegir el cuadro y el título, y ver cómo queda en tu perfil |
| Revisión | Lo que conviene corregir antes de publicar |

Si aprobaste los cortes en el taller AOP (`creativo/aop`), díselo a Claude antes de que proponga el guion: el editor abre el proyecto nuevo con **Empezar con lo aprobado**. Cuando ya hay plan, el botón **Aprobado** lo compara con lo que aprobaste, sin cambiar nada.

Espacio reproduce, Ctrl+Z deshace y `?` muestra los demás atajos. Todo se guarda solo, y en **Versiones** puedes volver atrás.

## Si algo falla

En esta carpeta, desde PowerShell:

```powershell
.\reel diagnostico
```

Dice qué falta y cómo arreglarlo. También puedes pedirle a Claude: «revisa la instalación».

| Qué pasa | Qué hacer |
|---|---|
| No está el icono en el escritorio | `.\reel icono` |
| No encuentra FFmpeg o Python recién instalados | Cierra y abre la terminal y Claude Code, o reinicia |
| Arma lento y tienes tarjeta NVIDIA | Actualiza su controlador; FFmpeg 9 pide el 610 o más nuevo |
| Faltan los modelos | `.\reel diagnostico --completar` |
| La computadora se queda sin memoria | Cierra el navegador y otros programas mientras arma |

## Tus archivos

Tus videos originales nunca se modifican ni se borran. Los proyectos se quedan en tu computadora: Git no los guarda. Para un respaldo de planes y transcripciones, sin videos, en una carpeta que ya exista:

```powershell
.\reel respaldar D:\respaldos
```

## Licencias

Usa FFmpeg, Whisper (con faster-whisper), SigLIP 2, amon-hen, auto-editor y HyperFrames. Las tipografías son de uso libre; su licencia está en `marca/fuentes/licencias/`.
