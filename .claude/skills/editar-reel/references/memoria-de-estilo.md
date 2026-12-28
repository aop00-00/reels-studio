# Memoria de estilo

Sirve para que cada Reel salga más parecido a lo que el usuario quiere sin que repita las correcciones.

- `marca/estilo.md`: reglas aprobadas. Se aplican siempre.
- `marca/estilo-notas.md`: observaciones. **No se aplican por su cuenta**; ayudan a preguntar mejor.

## Antes de planear
Aplica las reglas del formato y las de «ambos». Si una choca con la historia, dilo junto al guion visual y deja que él decida. Si dos reglas chocan, pregunta cuál sigue vigente.

## Cuando el usuario corrige o elige algo
1. Haz el cambio en el Reel.
2. Anota una fila con sus palabras, no con tu interpretación. Si ya hay una nota igual, suma 1 a `Veces` y agrega el proyecto; dos correcciones en el mismo Reel cuentan una vez.
3. No anotes errores técnicos, faltas de ortografía ni cambios que solo dependen de esa historia. Un silencio no es aprobación.

## Al entregar
Pregunta una sola vez qué cambiaría y anota la respuesta. No interrumpas a media edición para proponer reglas.

## De nota a regla
Propón una regla cuando la misma nota aparezca en 2 Reels distintos. Máximo 2 propuestas por entrega, concretas y con evidencia:
> «En los dos últimos horizontales pediste la letra más chica. ¿Lo dejo como regla: subtítulos a 64 en horizontal?»

- **Sí:** escribe la regla en `estilo.md` con fecha y origen, y marca la nota `aprobada`. Si es una medida que `marca/marca.json` admite (letra, tamaño, color, posición), cámbiala ahí, en `formatos.horizontal` si es solo de ese formato; valida con `./reel armar <proyecto> --simular`.
- **No:** márcala `rechazada` y no la vuelvas a proponer.
- **Sin respuesta:** queda `propuesta`. No la apliques.

Si dice «siempre», «nunca» o «de ahora en adelante», ya es una regla: guárdala sin esperar repeticiones y confírmaselo en una línea.

## Cambiar o quitar
Si pide lo contrario de una regla, pregunta si es solo para ese Reel o para todos. Si es para todos, edita la regla y pon la nueva fecha. Mantén `estilo.md` por debajo de 25 reglas: junta las parecidas, con su visto bueno.
