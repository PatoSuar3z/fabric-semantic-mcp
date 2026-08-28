# Politica de seguridad

## Modelo de seguridad

`fabric-semantic-mcp` esta disenado para no poder danar tu tenant:

- **Solo lectura.** No expone ninguna operacion de escritura. Toda consulta DAX
  que no empiece con `EVALUATE` o `DEFINE` se rechaza antes de salir del equipo.
- **Autenticacion delegada.** Usa el token de tu sesion de Azure CLI. El
  servidor actua como vos y con tus permisos. No hay service principals ni
  credenciales compartidas, y el token nunca se escribe a disco.
- **Solo modelos semanticos.** No accede a lakehouses ni warehouses, por lo que
  no puede eludir el Row Level Security que tu organizacion definio.
- **Sin telemetria.** No se envia informacion a ningun servidor mas alla de las
  APIs de Microsoft.

## Que se guarda en tu equipo

En `~/.fabric-semantic-mcp/`:

- `session.json` — que area de trabajo y que modelo elegiste.
- `models/*.json` — el esquema del modelo y los valores de sus columnas de baja
  cardinalidad, para no volver a consultarlos.

Ese cache **contiene datos de tu modelo**. Si trabajas con informacion
sensible, borralo cuando termines: `rm -rf ~/.fabric-semantic-mcp`.

## Reportar una vulnerabilidad

No abras un issue publico. Usa la funcion *Report a vulnerability* en la
pestaña Security del repositorio, o contacta en privado a los mantenedores.
Vas a recibir respuesta dentro de los 7 dias.
