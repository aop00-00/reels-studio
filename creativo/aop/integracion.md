# Integración con Reels Studio sin interferir con Claude Code

## Estado observado al abrir esta rama
- Base: main en c45455996469a76760961fa6c75d4acf4634ae3b.
- Rama concurrente: claude/great-volta-pim828, 5 commits por delante de main al consultar. Añade editor local, operaciones de edición, tipografías y pruebas; toca scripts, marca y skill editar-reel. GitHub solo refleja lo subido, no la sesión local ni cambios todavía sin push.
- Nuestra rama codex/aop-direccion-creativa añade únicamente creativo/aop/. Sin cambios al motor, dependencias, esquema, reglas compartidas o proyectos. No mezclar automáticamente ni ejecutar comandos de edición/renders.
- El repositorio es público: mantener aquí metodología y guiones generales autorizados, nunca información privada ni material confidencial.

## Uso editorial manual ya disponible
1. Leer creativo/aop/README.md + marca/estilo.md de la rama actual.
2. Elegir plantilla narrativa y formato con el usuario. Crear brief: pilar, idea, hipótesis, gancho, tensión, prueba, giro, cierre; portada; tomas disponibles y faltantes.
3. Preparar guion oral y tabla visual por frase con motivo, razón y sonido. Pedir aprobación de preproducción. Grabar el material real; no fabricar voz ni imágenes.
4. Usar flujo normal: ./reel nuevo y ./reel transcribir, inspeccionar cuadros, validar que las frases existen. Proponer guion visual definitivo y esperar visto bueno.
5. Traducir a plan.json nativo, sin agregar claves creativas no reconocidas. El catálogo plantillas.json no es plan.json y no puede importarse directamente. Mantener el brief por separado en los documentos del proyecto (locales, no subir tomas).
6. ./reel armar <proyecto> --simular; corregir errores/explicar avisos; luego borrador, revisar hojas y sonido, render solo con aprobación y limitación de recursos.
7. En rama Claude, ./reel editor <proyecto> permite notas y cambios sobre el plan existente. Consultar el plan y notas vigentes antes de editar; no sobrescribir cambios manuales.
8. Incorporar las correcciones siguiendo memoria-de-estilo; promociones a marca/estilo.md y marca.json solo con aprobación explícita.

| Brief | Destino en editor actual |
|---|---|
| Formato vertical / horizontal | formato |
| Selección de palabras reales de voz | cortes (tiempos de origen, no los del brief) |
| Evidencia visual | broll (archivo autorizado, desde, inicio/hasta, motivo, razon) |
| Título, fecha, concepto necesario | textos o gancho si realmente aporta |
| Ambiente | sonido/adelanto_sonido/cola_sonido de B-roll según material |
| Toma que falta | faltantes si rama lo admite; si no, tabla de pendientes separada |
| Tipografía alternativa | tipografia solo si la rama la admite y Alfonso la aprueba |
| Portada | archivo separado tras revisar composición; no es gancho |
| Collage sobre rostro | propuesta de capa transparente mediante flujo HyperFrames local, si aporta y se valida; no afirmar soporte nativo de collage |
| CTA / hipótesis / métricas | brief separado, no claves inventadas en plan.json |

Los porcentajes de beats son guías de escritura, no segundos del Reel final ni coordenadas de corte. Resolver sobre transcripción real y tiempos del motor. No renderizar ejemplos sin clips.

## Eventual integración técnica (separada de este PR)
Tras que Claude termine y Alfonso autorice, revisar si el editor ya ofrece un módulo de preproducción. Si no, proponer: selector de plantilla que lee catálogo versionado, brief por proyecto, guion/shot list editable, pasar a transcripción y tabla visual sin generar plan inválido, estado de aprobación. No duplicar el editor ni sustituir sus operaciones. Añadir pruebas de validación del catálogo (IDs únicos, formatos válidos, beats ordenados 0–100), compatibilidad con plan existente y preservación de ediciones manuales. Cualquier cambio en scripts/web requiere coordinación, rama separada y pruebas del motor.
