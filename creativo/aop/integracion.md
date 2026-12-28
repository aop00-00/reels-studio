# Taller local de AOP

Desde la raíz del repositorio, con Python 3.10 o posterior, ejecuta `python creativo/aop/estudio.py`. En Windows también puedes usar `py -3 creativo/aop/estudio.py`. Se abre el navegador local. Con `--sin-abrir` imprime el enlace de sesión. Mantenlo privado. Cierra el servidor con Ctrl+C.

## Flujo
1. Elige un borrador o una plantilla. Completa Idea y selecciona un gancho. Guarda antes de salir. El selector superior abre fichas guardadas. Los cambios simultáneos se detectan por revisión. Si hay conflicto, descarga la ficha JSON desde Resultados antes de recargar.
2. En Guion visual, completa las escenas. Las duraciones son estimaciones. En Rodaje marca cada toma revisada y prepara la foto o cuadro de portada. Descarga el guion incluso con pendientes.
3. En el flujo habitual de Reels Studio, usa `./reel nuevo` y `./reel transcribir` con los archivos propios. Guarda y recarga el taller. Montaje lee los originales por nombre y los tiempos de trabajo/*.palabras.json. Selecciona proyecto, clip y palabra inicial y final por escena. El texto grabado se muestra junto al previsto. Si la frase cruza clips, añade otra escena. Confirma que los fragmentos coinciden con la intención al escucharlos en el editor.
4. Aprueba únicamente tras revisar el material. Descarga cortes-propuestos.json con formato y cortes de voz. Es una propuesta separada. Para un proyecto nuevo sin plan, revisa el archivo antes de usarlo como plan.json. En proyectos existentes conserva el plan y añade solo los cambios deseados en el editor. Completa B-roll, créditos, sonido y portada con el guion visual y el flujo nativo. Ejecuta `./reel armar <proyecto> --simular` antes del borrador. El taller no escribe en proyectos ni renderiza. Las funciones de portada de Claude requieren una versión del editor que las incluya.
5. En Resultados registra métricas manuales y pulsa Actualizar métricas. Usa Guardar para conservarlas. El sistema compara por pilar, audiencia, formato y ventana con al menos seis fichas más. Las notas se quedan en la ficha hasta que Alfonso decida convertirlas en criterios de marca.

## Datos y pruebas
Las fichas viven en ~/.reels-studio/aop.sqlite, fuera del repositorio. Para respaldarlas copia esa base con el servidor cerrado. El JSON descargable sirve para consulta. El navegador recibe las transcripciones locales al cargar. Evita usar máquinas compartidas y no subas fichas con datos sensibles a GitHub.

Desde creativo/aop, ejecuta `python pruebas.py` para las pruebas con Python y Playwright con Chromium instalado. `node pruebas.js` verifica la lógica por separado. Las pruebas usan datos ficticios. El módulo en uso normal solo requiere Python y navegador.
