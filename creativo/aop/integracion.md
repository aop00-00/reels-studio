# Taller local de AOP

Desde la raíz del repositorio, con Python 3.10 o posterior, ejecuta `python creativo/aop/estudio.py`. En Windows también puedes usar `py -3 creativo/aop/estudio.py`. Se abre el navegador local. Con `--sin-abrir` imprime el enlace de sesión. Mantenlo privado. Cierra el servidor con Ctrl+C.

Escribir y planear solo requiere Python y navegador. Para aprobar un montaje hace falta además ffprobe, que viene con FFmpeg y se instala con el editor.

Si cierras el taller por error, lo que escribiste sigue en la página: descarga la ficha antes de cerrarla, abre el taller otra vez y usa «Abrir una ficha descargada». El enlace cambia en cada arranque.

## Flujo
1. Elige un borrador o una plantilla. Completa Idea y selecciona un gancho. Guarda antes de salir. Un borrador incompleto se puede guardar siempre; lo que falta solo impide aprobar.
2. En Guion visual, completa las escenas. Cada una es «Con voz» o «Sin voz» (silencio o ambiente). Las duraciones son estimaciones. En Rodaje marca cada toma revisada y prepara la foto o cuadro de portada. Descarga el guion incluso con pendientes.
3. En el flujo habitual de Reels Studio, usa `./reel nuevo` y `./reel transcribir` con los archivos propios. En Montaje pulsa «Buscar tomas nuevas» y elige proyecto y toma. En una escena con voz, la palabra inicial y la final; en una sin voz, los segundos. El texto grabado se muestra junto al previsto. Si la frase cruza tomas, añade otra escena.
4. Aprueba únicamente tras revisar el material y abre el editor del proyecto con `./reel editor <proyecto>`. Si aún no tiene plan, «Empezar con lo aprobado» crea uno con esos cortes. Si ya tiene plan, el botón «Aprobado» solo compara: dice qué escena sigue igual, cuál cambió y cuál no está, sin tocar nada. Para volver atrás, Ctrl+Z mientras no cierres la página, o «Dejar sin plan» en Versiones en cualquier momento; el plan que tenías queda ahí guardado. Así también puedes empezar con una versión que aprobaste después. Completa B-roll, créditos, sonido y portada con el guion visual y el flujo nativo. El taller no escribe en proyectos ni renderiza: solo el editor escribe `plan.json`. «Descargar cortes aprobados» deja lo mismo en un archivo, por si lo quieres revisar aparte.
5. En Resultados registra métricas manuales y pulsa Actualizar métricas. Usa Guardar para conservarlas. Un campo vacío es «no lo sé», distinto de cero. El sistema compara por pilar, audiencia, formato y ventana con al menos seis fichas más. Las notas se quedan en la ficha hasta que Alfonso decida convertirlas en criterios de marca.

## Qué garantiza la aprobación
Aprobar y descargar se deciden en el taller, no en la página: cada vez lee la ficha guardada, los videos completos y sus transcripciones. Si algo ya no es lo que aprobaste, no entrega el archivo y dice qué cambió. Con tomas de varios GB tarda lo que tarde el disco en leerlas.

| Cambio | Qué pasa |
|---|---|
| Guion, formato, tramos, permisos o portada | La aprobación se retira. No vuelve sola aunque regreses al texto anterior |
| El video es otro, está incompleto o vacío | No se exporta. Si devuelves el archivo original, vuelve a servir |
| El video es más nuevo que su transcripción | Avisa, sin bloquear: puede que las palabras sean de otra versión de la toma |
| Transcribiste otra vez | Hay que aprobar de nuevo, porque los tiempos cambian. Si cambió una frase, muestra la de antes y la de ahora |
| Resultados, aprendizajes, fecha o audiencia | La aprobación se conserva |
| Ficha aprobada con la primera versión del taller | Conserva todo su contenido, pero hay que comprobarla y aprobarla otra vez |

Antes de aprobar compara tu objetivo, lo escrito y lo elegido. No bloquea por duración: tú decides. El editor deja aire después de cada frase y acorta las pausas largas, así que la duración final la da el editor, junto a tu objetivo y a la suma de los tramos.

El editor lee la aprobación del mismo archivo de fichas y vuelve a comprobar los videos completos antes de crear el plan. Si algo cambió, no lo crea y dice qué fue.

No se puede aprobar si dos escenas usan el mismo tramo de una toma, si una escena usa un video que se llama igual que otro salvo la extensión (compartirían transcripción), si una escena sin voz corta una palabra a la mitad o si la transcripción de la toma está dañada.

La comprobación mira que la imagen llegue hasta el final y que ese final no esté en blanco, pero no revisa cada cuadro: un daño a la mitad del video se vería al armar el borrador en el editor.

## Tus fichas y sus copias
Viven en `~/.reels-studio/aop.sqlite`, fuera del repositorio. No subas fichas con datos sensibles a GitHub ni uses máquinas compartidas: el navegador recibe las transcripciones locales al cargar.

- **Versiones anteriores**, en la pestaña Idea: cada vez que guardas, la versión que reemplazas queda ahí. Se conservan las últimas 40 de cada ficha, las 10 aprobadas más recientes, la original de la primera versión del taller y las que marques con «Conservar siempre». Recuperar una crea una revisión nueva; no borra las demás.
- **Copias automáticas**, en `~/.reels-studio/copias/`: una por día, de los últimos 7 días de uso, actualizada como mucho cada media hora. Además se guarda una copia `original` antes de actualizar una base de la primera versión, y esa no se borra. Están en el mismo disco: si quieres protegerte de que falle la computadora, copia de vez en cuando la carpeta `~/.reels-studio` a otro lado con el taller cerrado.
- **Si el archivo se daña o desaparece**, el taller lo dice, no lo toca y ofrece las copias. La ficha que tengas abierta se queda en pantalla, y al usar una copia se conservan las fichas que todavía se pueden abrir y son más nuevas. Después de un daño hay que volver a aprobar los montajes. El archivo que se reemplaza se aparta en `copias/` con el nombre `apartada-…`. No repongas archivos a mano: usa el botón.
- **Copias de seguridad**, al final de la pantalla de inicio: la misma lista, siempre disponible. Usar una cambia todas tus fichas a la vez; las que había se apartan y también aparecen ahí, así que tiene vuelta atrás. La excepción es un archivo que estaba dañado: se aparta, pero no se ofrece. Para regresar una sola ficha usa Versiones anteriores.
- **Para llevar una ficha a otra computadora**, «Descargar ficha JSON» y luego «Abrir una ficha descargada» en la pantalla de inicio. Nada se guarda hasta que pulses Guardar, y nunca llega aprobada. Si ya la tenías, eliges entre versión nueva o copia.
- **Dos ventanas abiertas**: si otra guardó antes, lo que escribiste sigue en pantalla y eliges entre guardarlo como copia, guardarlo encima (la otra versión queda en Versiones anteriores), descargarlo o abrir la guardada.
- **Volver a la primera versión del taller**: abre con normalidad las fichas que no hayas guardado con esta. Las guardadas aquí ya no las admite; para eso está la copia `original`.

## Archivos
`fichas.py` valida, guarda, versiona y copia. `material.py` lee tomas y transcripciones, aprueba y exporta. `estudio.py` carga plantillas y ejemplos y atiende al navegador. `plantillas.json` y `ejemplos.json` son los catálogos: un elemento con errores se avisa y no impide usar los demás.

## Pruebas
Desde creativo/aop, `python pruebas.py` (requiere FFmpeg, y Playwright con Chromium para las de navegador; sin ellos se omiten y lo dice). `node pruebas.js` verifica la lógica de la página por separado. Usan carpetas temporales y videos sintéticos: no tocan tus fichas ni tus proyectos.
