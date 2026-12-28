---
name: editar-reel
description: Criterio editorial para convertir las tomas del usuario en un Reel sobrio y profesional en Reels Studio. Usar al editar, planear, revisar o corregir un Reel; al elegir gancho, B-roll, fotos, textos, sonido o ritmo; al contar la historia de un atleta o artista; al sacar una guía de estilo de Reels de referencia; o cuando el usuario pregunte qué grabar.
---

# Editar un Reel

Trabaja como editor de documental corto: la voz cuenta y la imagen agrega algo que la voz no dice.

**Formato de este usuario:** sale a cámara en la primera toma y dice el gancho. Después su voz sigue sobre B-roll: su vida diaria o fotos de la persona de quien habla. No vende nada. No le gusta lo que parece hecho por IA.

Las reglas técnicas y el formato de `plan.json` están en `CLAUDE.md`; los comandos, en `./reel --help`. Los números de esta guía son puntos de partida: rómpelos cuando la historia lo pida y di por qué.

Lee siempre `marca/estilo.md` (reglas que el usuario aprobó; mandan sobre esta guía) y `references/memoria-de-estilo.md` (cómo aprender de sus correcciones).

Lee además, solo si aplica:
- `references/historias-de-personas.md`: el Reel habla de un atleta, artista u otra persona real, o usa fotos ajenas.
- `references/guia-de-estilo.md`: el usuario manda Reels de referencia.
- `references/guia-de-grabacion.md`: falta B-roll o pregunta qué grabar.

## Dos vertientes: decidir primero
Si el usuario no dijo cuál, propón una según la historia y el material, y pídele que la confirme junto con el guion visual.

| | `vertical`: cercano | `horizontal`: cinematográfico |
|---|---|---|
| Sirve para | confesión, consejo, algo que le pasó | historia de un atleta, lugar, esfuerzo, viaje |
| A cámara | cara y hombros, ojos en el tercio superior | plano medio o abierto, con el lugar visible y aire hacia donde mira |
| B-roll | manos, ojos, pies, textura; un abierto solo para ubicar | abiertos y siluetas; un detalle solo cuando importa |
| Encuadre | cierra con `zoom` 1.1 a 1.3 y `x`/`y` si la toma quedó lejos | sin `zoom`: la amplitud es el punto |
| Ritmo | más ágil, al paso de la voz | tomas más largas; la acción cruza el cuadro |
| Letra y color | grande, color natural | pequeña, abajo; color `cine` y `archivo` en momentos clave |
| Sonido | voz cerca, detalles (llaves, tela) | ambiente del lugar (viento, pasos), silencios |

No conviertas una en otra recortando. Si faltan tomas para la vertiente elegida, dilo y pide las que faltan o propón la otra.

## 1. Entender antes de cortar
Lee toda la transcripción y mira las tomas. Escribe para ti, en una línea cada una:
- **Idea:** lo único que debe quedar.
- **Tensión:** la pregunta o contradicción que hace seguir viendo.
- **Giro:** la frase donde cambia lo que creíamos.
- **Cierre:** la frase que resuelve. El Reel acaba ahí, no en un resumen.

Quita lo que no sirva a ninguna de las cuatro. Si no encuentras tensión o giro, dilo y propón otro orden o una pregunta para regrabar. No escribas frases que el usuario no dijo.

## 2. Elegir el gancho
Compara todas las tomas del gancho, no te quedes con la primera. `./reel repetidas <proyecto>` junta las frases que dijo más de una vez. Gana la que:
1. empieza en la primera palabra, sin saludo ni respiración larga;
2. plantea algo concreto (persona, hecho, contradicción) que después sí se cumple;
3. se dice con intención: mirada a cámara, voz viva, sin leer;
4. tiene cara visible, foco y sonido limpio.

Si una frase de la mitad es más fuerte que el inicio, propón abrir con ella, siempre que esté a cámara. Quédate en su cara hasta que termine la idea del gancho; el primer B-roll entra después. El texto del gancho es opcional: úsalo solo si agrega algo a lo que ya se oye. Mientras está no hay subtítulos, así que debe entenderse sin sonido. Usa `y` para que no toque la cabeza.

## 3. Guion visual: pedir aprobación
Antes de renderizar o de dar el plan por definitivo, muestra esta tabla en el chat y **espera el visto bueno**:

| # | Lo que dice (frase exacta) | Lo que vemos | Motivo | Por qué esta toma aquí | Sonido |
|---|---|---|---|---|---|
| 1 | «Nadie lo veía entrenar solo» | Tú a cámara, plano medio | gancho | Se ve que te importa | voz |
| 2 | «llegaba antes que todos» | Tus manos abren el gimnasio a oscuras | mostrar | Se entiende la hora sin decirla | llaves, bajo la voz |

Encima de la tabla: idea, duración estimada y qué frases quitaste. Debajo: lo que falta (tomas, fotos, permisos, datos por confirmar) y una alternativa para cada hueco. Marca como **FALTA** lo que no exista; no lo rellenes con algo parecido, y anótalo en `faltantes` del plan. Si el usuario prefiere verlo, escribe un plan provisional y ofrécele `./reel editor <proyecto>`: ahí el guion sale en tarjetas con cada toma y puede dejar notas. Si después cambia una toma o el orden, enseña solo las filas que cambian.

`motivo`, igual que en `plan.json`:
- **mostrar:** la acción o el lugar del que se habla.
- **probar:** evidencia de lo dicho (la foto, la fecha, la marca en el piso).
- **contrastar:** imagen que choca con la frase y le da otro sentido.
- **respirar:** pausa para que una frase pese.

Si no puedes escribir la `razon` sin decir «para que no se vea vacío», esa toma sobra: quédate a cámara.

## 4. Elegir y montar el B-roll
- **Acción concreta antes que ilustración literal.** «Me costó años»: atarse las agujetas otra vez, no un reloj ni un calendario. Nada de cerebros, engranes o gente señalando gráficas.
- **Variedad con lógica:** abierto (dónde), medio (quién hace qué), detalle (qué importa). Evita tres planos iguales seguidos.
- **Continuidad:** dirección del movimiento, ropa, luz y hora coherentes dentro de una misma acción. Si saltas de lugar, que coincida con un cambio de idea.
- **Corta por sentido:** al terminar una idea o durante un movimiento, no a intervalos fijos. La imagen puede entrar un poco antes o después de la palabra; si siempre cae exacta, se nota la plantilla.
- **Deja respirar:** la acción debe empezar y entenderse. Un detalle suele pedir 1 a 2 s; un plano abierto o una foto con información, 2 a 4 s. Una sola toma larga y buena gana a cuatro de relleno.
- **Volver a cámara** sirve para una confesión, el giro o el cierre. No vuelvas por medio segundo.
- **No repitas** un fragmento, salvo que el regreso signifique algo nuevo.
- **Movimiento:** `ninguno` es lo normal. `acercar` para fijarse en algo, `alejar` para revelar contexto, lateral para recorrer una foto ancha. No lo añadas a un video que ya se mueve.
- **Transiciones:** corte directo. Nada de fundidos, destellos ni barridos entre tomas.

## 5. Pausas y saltos a cámara
- El programa acorta las pausas de más de 0.45 s y `armar` imprime cada una. Léelas todas: una pausa antes del giro o después de una confesión se queda.
- Para conservarla: un B-roll `respirar` encima, o `pausa_maxima: 0` en ese corte. Si la persona habla pausado, sube `pausa_maxima` en todo el Reel (0.8, por ejemplo).
- Quitar una pausa a cámara deja un salto en la cara. En orden: cúbrelo con una toma que tenga su propia razón; conserva la pausa; o parte el corte ahí y cambia claramente el encuadre de un lado (`zoom` 1.2 o más), solo si coincide con un cambio de idea.

## 6. Sonido
- La voz manda y siempre se entiende.
- Prefiere el sonido real de la toma (`sonido` bajo): pasos, llaves, balón. `adelanto_sonido` deja oír el lugar antes de verlo; `cola_sonido` suaviza la salida. Un par de veces por Reel basta.
- Sin música también es una opción. Si la hay, instrumental, con licencia y de acuerdo con el tono; puede callar en el giro.
- `efectos` vacío por defecto. Un `golpe` se justifica en un giro, no en cada corte.

## 7. Tipografía
- Las fuentes, tamaños y colores de `marca.json`, sin agregar otras. Sin brillo, degradado, sombra pesada, rebotes ni emojis.
- Los subtítulos ya dicen lo hablado. `textos` es solo para lo que la voz no deja claro: una fecha, un nombre difícil, una cifra. En 30 s suelen bastar 1 a 3, y nunca dos a la vez. Si uno cae sobre una cara, muévelo con `y` o cambia el encuadre.
- No repitas en `textos` la frase del subtítulo ni tapes caras, manos o la acción.
- Todo entre x 90-890 y y 270-1480 (en horizontal, x 160-1690 y y 70-1010). Revisa ortografía, acentos y nombres propios.

## 8. Revisar antes de entregar
1. `./reel armar <proyecto> --simular` valida el plan y pasa `control` sin renderizar: corrige cada ERROR. Cada AVISO se corrige o se explica en una frase; no cambies una buena decisión solo para dejarlo en cero.
2. `./reel armar <proyecto> --borrador` y abre **todas** las hojas PNG: traen el primer cuadro, cada plano y el último. El control no detecta caras: mira en grande cada texto, en los segundos que lista. Desde la raíz del proyecto:
   `.venv/Scripts/python.exe .claude/skills/ffmpeg-skill/scripts/look.py proyectos/<proyecto>/salida/<proyecto>_borrador.mp4 --at 3.2 --safe reels -o proyectos/<proyecto>/trabajo/cuadro.png --overwrite`
3. Lee el `control` que imprime al final.
4. Critica la hoja como si fuera de otra persona:
   - ¿El primer cuadro es él, con los ojos abiertos y bien encuadrado?
   - Sin leer los subtítulos, ¿se entiende de qué trata?
   - ¿Cuál es la toma más débil? Cámbiala o quítala.
   - ¿Hay una cabeza cortada, una foto borrosa, un texto sobre una cara?
5. Haz la lista contra lo genérico:
   - [ ] Cada toma está por una razón propia de esta historia; no serviría igual en cualquier otro Reel.
   - [ ] Sin zooms, efectos ni textos «para dar dinamismo».
   - [ ] Las duraciones cambian con el contenido.
   - [ ] Las pausas que importan siguen ahí; ninguna frase queda cortada.
   - [ ] No hay tarjetas repetidas, pantallas llenas ni un resumen al final.
   - [ ] Ningún dato, cita o imagen es inventado.
6. Corrige, vuelve a mirar y solo entonces haz el render final.

Una hoja no permite oír el ritmo ni la mezcla. Dilo al entregar y pide al usuario que lo vea una vez en el celular con sonido. Propón una portada (`portada` en el plan): un cuadro con la cara nítida o que intrigue, y un título de 2 a 5 palabras que no repita el gancho entero; mira el JPG. Entrega la ruta del video y de la portada, qué decisiones tomaste, los avisos que dejaste y los créditos para la descripción. Pregunta qué cambiaría y anótalo en `marca/estilo-notas.md`; si una corrección ya salió en otro Reel, propón la regla.
