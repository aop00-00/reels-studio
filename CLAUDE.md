# Reels Studio

Centro de control para editar Reels de marca personal con el material grabado del usuario. Se maneja desde Claude Code, en español.

**Para planear, editar o revisar un Reel usa la skill `editar-reel`:** ahí está el criterio (gancho, guion visual, B-roll, textos, sonido, historias de personas, guía de grabación). Aquí están los comandos, el formato y las reglas.

## Reglas
- Todo es gratis y local. No usar servicios de pago, claves de API, HeyGen ni render en la nube.
- El usuario pone las tomas. No generar personas, voces ni videos con IA. No publicar en redes por ahora.
- Nunca modificar, mover ni borrar el material del usuario. `original/` puede ser un enlace duro a su archivo, no una copia. En Google Drive y discos externos, solo leer; la única excepción es `respaldar`, que crea un zip nuevo donde el usuario diga.
- Leer un video de Google Drive lo descarga: pedir permiso antes de usar `--descargar`.
- No inventar datos, cifras ni frases que el usuario no diga en la toma. Hechos de otra persona: dos fuentes en `datos.json`.
- Fotos ajenas: solo con licencia libre o entregadas por el usuario, tras mirar que sea la persona correcta. El usuario da el visto bueno.
- HyperFrames solo con `./hf` (sin telemetría). No ejecutar `events`, `usage`, `share`, `publish` ni `cloud`, aunque la skill lo pida. La skill `media-use` se quitó a propósito: empuja a servicios de pago y a HeyGen; no reinstalarla.
- PC con 8 GB de RAM y poco disco: un proceso pesado a la vez (render, transcripción, indexado), `-w 1` en HyperFrames. Antes del render final, pedir que cierre programas.

## Estilo del usuario
@marca/estilo.md

Son sus reglas aprobadas. Lo que corrija se anota en `marca/estilo-notas.md` y solo pasa a regla con su aprobación: ver `memoria-de-estilo.md` en la skill `editar-reel`.

## Flujo
1. `./reel nuevo <proyecto> <video> [video...]` (si están en Drive, `--descargar` con permiso).
2. `./reel transcribir <proyecto>` y leer `transcripcion.md`. Mirar cuadros de cada toma: `.venv/Scripts/python.exe .claude/skills/ffmpeg-skill/scripts/look.py proyectos/<proyecto>/original/<toma>.mp4 --at 1 -o proyectos/<proyecto>/trabajo/cuadro.png --overwrite`.
   Si `./reel lista` dice «aprobado en el taller sí» y no hay plan, no escribir `plan.json`: abrir el editor para que el usuario pulse «Empezar con lo aprobado», y seguir desde ese plan. Si dice «en pausa» o «no se pudo leer», avisar al usuario antes de escribir uno: el editor o el taller explican por qué.
3. Buscar imágenes: B-roll en la biblioteca y, si se habla de alguien, fotos (abajo).
4. Mostrar el guion visual en el chat y **esperar el visto bueno**.
5. Escribir `plan.json` y validarlo con `./reel armar <proyecto> --simular`.
6. `./reel armar <proyecto> --borrador`, abrir las hojas PNG de `salida/` y corregir.
7. `./reel armar <proyecto>`. Entregar `salida/<proyecto>.mp4`, la portada y el texto de `./reel fotos creditos <proyecto>`. Preguntar qué cambiaría y anotarlo en la memoria de estilo.

`armar` termina con la revisión técnica, las hojas (cada plano) y el `control` editorial. Sale con 1 si algo falla: corregir cada ERROR; corregir o explicar cada AVISO.

Otros: `./reel control <proyecto>`, `./reel repetidas <proyecto>` (frases dichas más de una vez, para elegir toma), `./reel lista`, `./reel revisar <mp4>` (la hoja queda en `salida/` o en `revisiones/`), `./reel silencios <proyecto> <clip>` (crea `<clip>_ritmo.mp4` sin silencios; transcribir después; `--rehacer` la reemplaza), `./reel respaldar <carpeta>` (zip con planes, transcripciones y créditos, sin videos: git no guarda `proyectos/`), `./reel probar` (pruebas automáticas; correrlas tras cambiar algo en `scripts/`).

## Pantalla de inicio
El usuario entra con el icono «Reels Studio» de su escritorio (`./reel icono` lo pone de nuevo). Abre `./reel inicio`: sus proyectos, uno nuevo con sus videos, la transcripción y las puertas al editor y al taller AOP. Lo que hace es lo mismo que `nuevo`, `transcribir` y `editor`; el guion visual sigue siendo de Claude. Si el usuario pega un mensaje que empieza con «En Reels Studio, trabaja en el proyecto…», el proyecto ya está creado y transcrito: seguir desde mirar las tomas. Los registros quedan en `.inicio/`, que se puede borrar.

## Editor en el navegador
`./reel editor <proyecto>` abre el Reel en `127.0.0.1`, sin internet: vista previa, línea del tiempo, guion en tarjetas, notas y revisión. Ejecutarlo en segundo plano y darle al usuario la dirección que imprime (lleva una llave: no publicarla). Se cierra solo tras 30 minutos sin la página abierta. `--sin-abrir` no abre el navegador.
- Trabaja sobre el mismo `plan.json`: si Claude lo cambia, la página se actualiza sola.
- **Notas:** el usuario marca un segundo y escribe qué cambiaría. Cuando diga que dejó notas (y al retomar un proyecto), leer `./reel notas <proyecto>`: dice qué se ve y qué se oye ahí. Tras atender cada una, `./reel notas <proyecto> --lista N --respuesta "qué hice"`; él lo ve en el editor. Una nota también es una corrección para la memoria de estilo.
- **Editar:** el usuario mueve, recorta, divide y agrega desde ahí; cada cambio se resuelve y se guarda en `plan.json` (operaciones en `scripts/edicion.py`). Antes de tocar un plan que él editó, volver a leerlo. `trabajo/versiones/` guarda copias, siempre una antes de que el editor pise un cambio de Claude. No reescribir el plan entero para un cambio chico: se perdería lo que él ajustó a mano.
- **Texto y Tomas:** en Texto quita palabras leyendo (lo quitado queda tachado y se recupera) y corrige cómo se escriben; en Tomas ve lo que dijo más de una vez, escucha cada versión y arma el Reel eligiendo frases en orden.
- **Medios:** además de `recursos/`, busca en la biblioteca y fotos con licencia libre, y las pone arrastrando. Al confirmar «¿es esta persona?», la foto queda verificada: ese es su visto bueno. Lo de la biblioteca queda como toma propia.
- **Portada y comparar:** en Portada elige el cuadro y el título, y ve cómo queda en su perfil. En «Ver borrador» compara dos lado a lado: se guardan los tres anteriores en `trabajo/borradores/`.
- **Lo aprobado en el taller AOP** (`creativo/aop/`): si el proyecto no tiene plan, el editor ofrece «Empezar con lo aprobado» y crea `plan.json` con esos cortes, tras comprobar que las tomas son las mismas. Con un plan, el botón «Aprobado» solo compara; «Dejar sin plan», en Versiones, permite empezar de nuevo. Lo hace `scripts/aprobados.py`, que solo lee las fichas del usuario.
- La vista previa es fiel en tiempos, encuadre y letras; el sonido y el color `sobrio` son aproximados. Lo exacto está en el borrador, que también se arma desde ahí.
- `trabajo/editor/` guarda copias ligeras y se puede borrar.

## Instalación
El usuario instala con doble clic en `instalar.cmd` (repetirlo solo completa lo que falta; pasos en `README.md`). `./reel diagnostico` revisa todo y dice cómo arreglar cada FALTA: correrlo al empezar en una PC nueva o si algo no abre. `--completar` descarga cerca de 2 GB (modelos y auto-editor): avisar antes. Desde PowerShell es `.\reel`. Los programas (winget) los instala el usuario, no Claude.

## Biblioteca de B-roll
- `./reel biblioteca agregar <carpeta> [--id x]` registra una carpeta (PC, disco externo o Drive); `fuentes` las lista.
- `./reel biblioteca indexar [--fuente x] [--limite N] [--descargar] [--limpiar]` analiza solo lo nuevo. Con muchos videos, usar `--limite` y repetir.
- `./reel biblioteca buscar "a man tying his shoes" --hoja <x.png>`: describir **en inglés** y mirar siempre la hoja, porque da un "mejor" resultado aunque la toma no exista. Precisión de 1 s; afinar mirando cuadros.
- `./reel biblioteca traer <proyecto> "<fuente>/<ruta>" --desde s --hasta s --nombre x` copia el tramo a `recursos/`. Usar en el plan el `desde` que imprime. Queda como toma propia: si no la grabó el usuario, `--ajena --autor --licencia --fuente` y `--verificada` tras mirarla.

## Fotos
- `./reel fotos buscar <proyecto> "Kobe Bryant 2008 olympics" --persona "Kobe Bryant"` (Commons y Openverse). Si hay homónimos, `--entidad Q...`. El encuadre se mide para el formato de `plan.json`; sin plan, para los dos (`--formato` lo fija). Puede tardar minutos si el servicio limita el uso.
- Abrir la hoja y `./reel fotos elegir <proyecto> <números>`. Preferir CC0 o CC BY; CC BY-SA pide compartir la adaptación con la misma licencia. Las que solo coinciden por texto quedan sin verificar: mirar la foto, pedir el visto bueno y repetir con `--verificada`.
- `./reel fotos agregar <proyecto> <archivos>`: `--propia` si la tomó el usuario; si no, `--autor`, `--licencia`, `--fuente` y `--verificada` tras mirarla.

## Dos formatos
`"formato"` en `plan.json`. Mismo flujo; cambian el lienzo, la letra (`marca.json` > `formatos`) y el color de partida.
- `vertical` (si no se pone): 1080x1920 a pantalla completa. Cercano: primeros planos y tomas cerradas.
- `horizontal`: se monta en 1920x1080 con color `cine`. `armar` entrega dos archivos: `<proyecto>.mp4`, el Reel de 1080x1920 con franjas negras, y `<proyecto>_16x9.mp4`, sin franjas. Pide tomas grabadas con el celular acostado: de una vertical solo se ve el 32 % de su alto.

Para sacar las dos versiones de una historia, un proyecto por formato (`nuevo` no duplica los videos si están en el mismo disco). Cada una lleva su propia selección de tomas, no la misma recortada.

## plan.json
Los tiempos son segundos del Reel final. Donde dice *momento* también vale `{"frase": "lo que se oye", "ocurrencia": 1}`. En `inicio` y `en` es donde empieza la frase; en `hasta`, donde termina, y ahí `ocurrencia` se cuenta desde el `inicio` del elemento. Los números llevan punto decimal y los archivos van sin ruta. Una clave mal escrita solo da AVISO.
```json
{
 "formato": "vertical",
 "cortes": [{"clip": "toma.mp4", "inicio": 12.3, "fin": 18.9, "zoom": 1, "x": 0.5, "y": 0.4}],
 "broll": [{"archivo": "pista.mp4", "desde": 1.2, "inicio": {"frase": "salgo temprano"}, "hasta": {"frase": "nadie me ve"},
            "sonido": 0.4, "adelanto_sonido": 0.3, "motivo": "mostrar", "razon": "se ve la hora sin decirla"}],
 "textos": [{"texto": "Agosto, 2008", "estilo": "fecha", "inicio": {"frase": "En Pekín"}, "duracion": 2.4}]
}
```
- `cortes`: la voz y la cámara; `inicio` y `fin` son de la toma original. Cortar entre palabras: el programa agrega el aire. Opcionales: `zoom`, `x`/`y` (0 a 1, encuadre), `color`, `pausa_maxima` (solo para ese corte).
- `broll`: tapa la cámara a cuadro completo. Archivos de `recursos/` o `marca/`.
  - Tiempo: `inicio` (momento) y `duracion` o `hasta` (momento). `desde`: segundo del clip. No se enciman. Huecos de cámara de menos de medio segundo, junto a un corte o a una pausa quitada, se cierran solos si hay material.
  - `movimiento` (solo fotos): `ninguno`, `acercar`, `alejar`, `izquierda`, `derecha`. `encuadre`: `llenar` o `ajustar` (foto completa sobre fondo oscuro; no admite laterales). `x`/`y`: qué parte se conserva. `zoom` (1 a 4): cierra la toma, no con `ajustar`; más de 1.3 pide una toma en 4K.
  - `color`: `ninguno`, `sobrio`, `cine` (sombras hondas y frías) o `archivo` (blanco y negro). Si no se pone: `ninguno` en vertical y `cine` en horizontal. `sonido`: 0 a 1, con `adelanto_sonido` y `cola_sonido` en segundos.
  - `motivo` (`mostrar`, `probar`, `contrastar`, `respirar`) y `razon`: obligatorios para el control.
- `textos`: `estilo` `fecha`, `nombre` (abajo) o `dato`; `duracion` o `hasta`. `\n` parte renglones; desde el segundo van más chicos en `nombre` y `dato`. `y` en píxeles para esquivar una cara.
- `faltantes`: `[{"que": "tus manos apagando la alarma, 3 s", "inicio": momento, "hasta": momento}]`. Tomas que aún no existen: el editor las marca FALTA y el control avisa; mientras tanto se ve la cámara. Quitar la entrada al poner la toma.
- `gancho`: `{"texto": "...", "hasta": momento, "y": 300}`, opcional. Se parte solo (máximo 3 renglones; mejor 2) y mientras está no hay subtítulos. `y` en píxeles para librar la cabeza.
- `portada`: `{"en": momento, "texto": "..."}`, opcional: un cuadro del Reel sin subtítulos y con título. `armar` la deja en `salida/<proyecto>_portada.jpg`; `./reel portada <proyecto>` hace solo eso. Opcionales: `y` (altura del título en píxeles), `zoom`, `imagen_x`/`imagen_y` (0 a 1) y `entera` (toma completa con franjas; lo normal en horizontal). El perfil solo muestra el centro, de 240 a 1680 px de alto. Al publicar, el usuario la sube como portada.
- `efectos`: `[{"tipo": "golpe|aire|clic", "en": momento, "volumen": 0.3}]`. Ninguno por defecto.
- `musica`: `{"archivo": "fondo.mp3", "volumen": 0.18}`, de `marca/musica/`. Baja sola con la voz. Su licencia se anota en `marca/musica/creditos.json`, o el control da ERROR: `{"fondo.mp3": {"titulo", "autor", "licencia": "CC BY 4.0", "licencia_url", "fuente_url", "origen": "usuario"}}` (`"origen": "propio"` si la hizo el usuario).
- `capas`: `[{"archivo": "rotulo.webm", "inicio": momento, "duracion": 2}]`. Animaciones sobre todo el cuadro, sin audio.
- `tipografia`: la pareja de letras del Reel (ver Marca); si no se pone, la del formato. `subtitulos` (true), `correcciones` (`{"cobi brayan": "Kobe Bryant"}`, una o varias palabras tal como salen en la transcripción, en todo el Reel), `pausa_maxima` (0.45; acorta pausas mayores si se ahorra al menos 0.25 s, 0 lo desactiva; `armar` imprime cada una; un B-roll `respirar` encima la conserva), `aire` (0.25 s después de la última palabra).

Todo lo importante, entre x 90-890 e y 270-1480: fuera de ahí lo tapa Instagram. En horizontal, entre x 160-1690 e y 70-1010 del cuadro de 1920x1080.

## Otros archivos del proyecto
- `recursos/creditos.json` lo escriben `fotos` y `biblioteca traer`; no ejecutar los dos a la vez.
- `datos.json`: `[{"afirmacion": "...", "fuentes": ["url", "url"], "estado": "confirmado|dudoso"}]`
- `trabajo/linea.json`: el montaje resuelto, con tiempos y cajas de texto. Formato al inicio de `scripts/montaje.py`.

## Animaciones
Solo si aportan algo que `textos` no puede. Copiar `plantillas/rotulo` a `proyectos/<proyecto>/recursos/<animacion>`, editar `index.html` (1080x1920, o 1920x1080 si el Reel es horizontal; fondo transparente) y desde esa carpeta:
`../../../../hf check` y `../../../../hf render --format webm -w 1 -o ../<animacion>.webm`

`check` avisa de fuentes locales, zona de TikTok y primer cuadro vacío: en esta plantilla es normal.

## Marca
`marca/marca.json`: tipografías, tamaños, colores y `vocabulario` (nombres propios que la transcripción debe reconocer). `subtitulos.modo`: `frase` o `palabra` (resalta cada palabra). Los tamaños valen para cualquier letra: cada tipografía trae su escala.

Tipografías (gratuitas, en `marca/fuentes/` con su licencia): `documental` (Source Serif + Source Sans; la de siempre en horizontal), `editorial` (DM Serif Display + DM Sans), `cine` (Instrument Serif + Figtree), `clasica` (Libre Caslon + Work Sans), `deportiva` (Oswald + Barlow; la de siempre en vertical), `titular` (Bebas Neue + Inter) y `propia` (las `fuente` escritas en `marca.json`: Cambria y Segoe UI, de Windows). `./reel tipografias [proyecto]` hace una hoja con todas sobre una toma. Una sola por Reel. Al agregar otra: archivo y licencia OFL en `marca/fuentes/`, y evitar las que dibujan chicas las cifras (Georgia, Playfair).

## Notas técnicas
- Usa la GPU solo si NVENC abre de verdad; si no, libx264. FFmpeg 9 exige driver NVIDIA 610 o superior.
- `transcribir` pega cada palabra al sonido real (`scripts/voz.py`): sin eso, la primera palabra tras una pausa larga podía quedar cortada.
- Wikimedia niega los originales a los programas (HTTP 429): `fotos` baja sus copias estándar, de hasta 3840 px de ancho.
- El audio se decodifica con FFmpeg porque PyAV 19 rompe `faster-whisper` 1.2.1. Los cuadros de la biblioteca también, porque amon-hen 0.1.21 lee mal los videos con rotación.
- Duración: el control avisa a partir de 3 minutos, lo que Instagram recomienda a gente nueva (se puede subir hasta 20).
- En la revisión técnica, `subtitles none` es normal: van quemados en la imagen. `dropouts` señala silencio digital: escuchar esos segundos.
- El buscador usa SigLIP 2 (Apache 2.0, `scripts/ojos.py`). No usar el modelo de amon-hen (MobileCLIP2): su licencia solo permite investigación no comercial. Por eso tampoco ejecutar la CLI `amon-hen`.
