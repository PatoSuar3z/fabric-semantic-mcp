# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).
Este proyecto sigue [Versionado Semantico](https://semver.org/lang/es/).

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
