# Sacar una guía de estilo de Reels de referencia

El usuario entregará los archivos o los enlaces. Trabaja con archivos que él ponga en la PC; no los descargues de Instagram ni los guardes en `recursos/`. Sirven para medir, nunca como material.

## Medir
Para cada referencia, desde la raíz del proyecto:
```bash
S=.claude/skills/ffmpeg-skill/scripts
.venv/Scripts/python.exe $S/scenes.py referencia.mp4 --json
.venv/Scripts/python.exe $S/look.py referencia.mp4 --tiles 6x4 -o hoja.png
```
Escribe `-o` hacia una carpeta temporal, no junto al archivo del usuario. El detector puede perder cortes suaves o contar destellos: compáralo con la hoja.

Anota lo observado, con segundos:

| Qué | Cómo |
|---|---|
| Gancho | primera palabra, primer corte, cuánto tiempo se ve la cara |
| Ritmo | mediana, toma más corta y más larga, dónde se detiene |
| Imagen | proporción cámara / B-roll / fotos; abiertos, medios y detalles |
| Movimiento | cuántas tomas lo llevan y para qué |
| Texto | cantidad, tamaño aproximado, posición, segundos en pantalla |
| Color | contraste, temperatura, saturación |
| Sonido | sonido ambiente, música, silencios. Si no puedes oírlo, pregúntale |
| Estructura | dónde están la tensión, el giro y el cierre |

## Traducir a principios
Lo que se repite en dos o tres referencias es estilo; lo que sale una vez, casualidad. Pregunta qué le gusta de cada una: puede ser el tono y no la edición.

Entrega en el chat de 5 a 8 principios, cada uno con evidencia y cómo se aplica aquí:
> «Se queda en la cara hasta cerrar la primera idea (3.1 s, 2.8 s y 3.6 s). En los tuyos: el primer B-roll entra al terminar el gancho.»

Incluye qué **no** adoptar y por qué. Con su aprobación, pasa a `marca/marca.json` solo lo que ese archivo ya admite (fuente, tamaño, color) y guarda en `marca/estilo.md` los principios que apruebe, con la referencia como origen.

Toma principios, no contenido: nada de copiar el guion, la secuencia de tomas, los clips, la música, el logo o una firma visual reconocible. Si el resultado se confunde con el del otro creador, te pasaste.
