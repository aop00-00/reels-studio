# Historias de atletas, artistas y otras personas reales

## Datos
1. Saca de la transcripción cada afirmación comprobable: fechas, marcas, cifras, citas, causas, orden de los hechos.
2. Busca al menos **dos fuentes independientes** por afirmación. Prefiere sitios oficiales, federaciones, archivos, entrevistas completas y prensa seria. Dos páginas que copian la misma nota cuentan como una; Wikipedia sirve para encontrar la fuente original.
3. Guarda `proyectos/<nombre>/datos.json`:
```json
[{"afirmacion": "Ganó X en 1997", "fuentes": ["https://...", "https://..."], "estado": "confirmado"}]
```
4. Usa `dudoso` si las fuentes se contradicen, solo hay una o la cita no tiene origen claro. Una afirmación dudosa no llega al render: propón quitar la frase, usar otra toma o regrabarla.
5. No completes huecos. No inventes pensamientos, diálogos, motivos ni fechas. En temas de salud, delitos, familia o muerte, sube la exigencia y evita la especulación.
6. Si el usuario dijo algo incorrecto en la toma, avísale con la fuente antes de editar. No lo corrijas en silencio con subtítulos.

## Fotos
- Busca con `./reel fotos` y **abre la hoja**: el nombre del archivo no prueba quién aparece. Compara cara, época, equipo o contexto con el título y la fuente. Si dudas, no la uses. El usuario da el visto bueno.
- `verificada: true` significa que alguien miró la foto y confirmó a la persona. No lo pongas para callar el control: las fotos que solo coinciden por texto quedan sin verificar hasta repetir `fotos elegir` con `--verificada`.
- Orden **cronológico** para contar cómo llegó ahí; orden **emocional** cuando abre con el momento clave y luego explica. No mezcles épocas sin una fecha que oriente.
- Una foto de 1997 no ilustra lo que pasó en 2006. Si es de otra fecha, no des a entender lo contrario.
- Que cada foto aporte algo distinto: rostro, lugar, acción, consecuencia. Menos fotos con tiempo para verlas.
- Encuadra ojos y acción; no cortes cabezas. Si una foto horizontal pierde lo importante, usa `ajustar`.
- No coloreadas, rejuvenecidas, animadas ni ampliadas con IA.
- Guarda autor, licencia y enlace en `creditos.json`, y pasa los créditos al usuario para la descripción.
- Que sus tomas y su punto de vista pesen más que el material ajeno. Instagram deja de recomendar cuentas que publican sobre todo contenido ajeno sin aportar contexto o valor.

## Si no hay fotos utilizables
En este orden:
1. Pide al usuario las que tenga, diciendo exactamente cuál falta: «una de Lorena corriendo, de 2017 si es posible». Pregunta de dónde sale y si tiene permiso; dar crédito no equivale a tener permiso.
2. Usa sus propias tomas con una relación honesta: sus tenis en la tierra mientras habla de una carrera. No des a entender que son imágenes de la persona.
3. Una fecha o un lugar, como texto sobrio sobre una toma real.
4. Vuelve a cámara. Contarlo bien vale más que una imagen floja.

Nunca descargues ni captures clips de partidos, transmisiones, películas, series, videoclips o conciertos. Tampoco generes imágenes, videos o voces de la persona.

## Ley mexicana: lo mínimo
Orientación, no asesoría legal. Ley Federal del Derecho de Autor, texto con última reforma del 18-12-2026 (https://www.diputados.gob.mx/LeyesBiblio/pdf/LFDA.pdf):
- **Hay dos permisos distintos:** el de quien tomó la foto y el de la persona retratada. Una licencia Creative Commons normalmente resuelve solo el primero.
- **Art. 87:** la imagen y la voz de artistas intérpretes, también si se generan con IA, piden consentimiento expreso. Entre las excepciones: fines informativos o periodísticos, imagen captada en lugar público y parte menor de un conjunto.
- **Art. 148:** permite usar obras ya divulgadas sin permiso solo en casos cerrados, citando la fuente, sin alterar la obra y sin afectar su explotación normal; por ejemplo, partes de una obra para crítica o investigación. «No vendo nada» o «doy crédito» no basta por sí solo.
- El art. 87 habla de artistas intérpretes o ejecutantes; la imagen de un atleta puede estar protegida por otras normas.

Si el Reel llega a promocionar algo, la persona aparece bajo una luz dañina o alguien reclama, detente y recomienda consultar a un abogado.
