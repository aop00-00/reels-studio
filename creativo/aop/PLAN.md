# Plan de implementación · AOP

Objetivo: pasar de una idea a un guion visual aprobado y verificable, con continuidad entre grabación, edición y evaluación.

| Fase | Entrega | Criterio de aceptación |
|---|---|---|
| 1 · Aislamiento | Aplicación local en creativo/aop | Solo leer catálogos, referencias y transcripciones. Cero escrituras en proyectos, marca y motor. |
| 2 · Datos | Cinco narrativas, seis pilares, dos formatos y tres borradores | Validar IDs, formatos, intervalos y versiones. Guardar por proyecto, detectar cambios simultáneos. |
| 3 · Taller | Panel de proyectos, brief, variantes de gancho, guion por escenas, lista de tomas, guía de portada y referencias | Editar y reabrir, indicar pendientes, imprimir y descargar ficha. |
| 4 · Montaje | Lectura de transcripciones y selección de tramos reales, aprobación y exportación separada | Ningún corte nace de porcentajes. No sobrescribir plan.json. Invalidar aprobación si cambia contenido. |
| 5 · Seguimiento | Mediciones manuales por ventana, tasas, mediana comparable y notas | Distinguir dato ausente de cero. Exigir seis piezas comparables para la referencia. |
| 6 · Entrega | Pruebas locales, documentación, revisión de diferencias y PR en borrador | Validar flujo en navegador con material ficticio. Revisar cambios simultáneos antes de fusionar. |

El módulo funciona sin servicios externos ni credenciales. Para aprobar un montaje usa ffprobe, que ya instala el editor. La integración se hace por archivos para evitar dependencias de la sesión del editor. Si se retira el módulo, los proyectos del motor siguen intactos. Los datos personales se conservan fuera del repositorio. La simulación y la revisión audiovisual final corresponden al proyecto grabado.
