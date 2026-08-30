# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).
Este proyecto sigue [Versionado Semantico](https://semver.org/lang/es/).

## [Sin publicar]

### Agregado
- Modelo de demostracion desplegable (`demo/`, `scripts/deploy_demo.py`): esquema
  estrella con datos generados de forma determinista en Power Query, sin origen
  externo. Incluye a proposito una relacion definida al reves y una tabla sin
  relaciones, para ejercitar los casos que rompen un lector de esquemas ingenuo.
- El modelo de demostracion funciona ademas como fixture de pruebas: la suite lo
  construye en memoria y lo lee con el mismo parser, sin red ni tenant.

## [0.2.0] - 2026-08-30

### Agregado
- Analisis de arquitectura del modelo: clasifica cada tabla como hecho,
  dimension, dimension de fecha, intermedia, contenedor de medidas, tabla de
  parametro o desconectada, a partir de la topologia de relaciones y del tamano
  real de cada tabla.
- `explain_model`: explica como esta conformado el modelo, que forma tiene el
  esquema y que problemas de modelado pueden afectar las respuestas.
- `describe_table`: explica una tabla, su rol y sus conexiones.
- Conteo de filas por tabla durante el analisis.
- El resumen posterior a `learn_model` ahora presenta el modelo en vez de
  limitarse a listar su contenido.

### Corregido
- Las relaciones definidas en direccion inversa (`toCardinality: many`) se leian
  al reves, lo que hacia que una tabla de hechos se clasificara como dimension y
  tablas de busqueda como hechos.

## [0.1.0] - 2026-08-28

Primera version publicada en PyPI.

### Agregado
- Flujo de conexion guiado paso a paso, con estado persistente: verificar sesion
  de Azure, listar areas de trabajo, elegir una, listar modelos semanticos,
  elegir uno y estudiar el modelo.
- Lectura del esquema desde el TMDL del modelo, incluyendo la expresion DAX de
  cada medida.
- Perfilado de columnas de texto: cantidad de valores distintos, y los valores
  reales de las columnas de baja cardinalidad.
- Once herramientas MCP, todas declaradas como de solo lectura.
- Skill y comando para clientes que los soporten.
- Suite de tests que corre sin red ni acceso a un tenant de Fabric.
