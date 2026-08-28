# fabric-semantic-mcp

**Preguntale en lenguaje natural a tus modelos semanticos de Microsoft Fabric.**

Un servidor MCP que conecta Claude (o cualquier cliente MCP) a los modelos
semanticos de tus areas de trabajo de Fabric, para hacer preguntas de negocio
sin escribir DAX.

```
Vos:    ¿cuanto vendimos por categoria el trimestre pasado?
Claude: [inspecciona el modelo, resuelve los valores reales, genera DAX, ejecuta]

        Categoria A    1.240.500
        Categoria B      880.300
        Categoria C      415.900

        DAX usado: EVALUATE SUMMARIZECOLUMNS(...)
```

## Solo lectura, por diseño

Este servidor **no puede modificar nada** en tu tenant. No expone ninguna
operacion de escritura, refresco o borrado, y toda consulta DAX que no empiece
con `EVALUATE` o `DEFINE` es rechazada antes de salir de tu equipo.

Consulta **unicamente modelos semanticos** — nunca lakehouses ni warehouses.
Esto es deliberado y es la principal garantia de seguridad de la herramienta:

> El modelo semantico aplica Row Level Security. El SQL endpoint de un lakehouse
> no. Una herramienta que consulta lakehouses puede devolverle a una persona
> filas que su propio tablero le oculta. Al limitarse al modelo semantico,
> `fabric-semantic-mcp` hereda exactamente los permisos que tu organizacion ya
> definio, y no puede exponer un solo dato nuevo.

La autenticacion es siempre delegada: el servidor actua **como vos**, con tus
permisos. No hay service principals ni credenciales compartidas.

## Instalacion

Requiere Python 3.10+ y [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli).

```bash
az login
```

### Claude Code

```bash
claude mcp add fabric-semantic -- uvx fabric-semantic-mcp
```

### Claude Desktop

En `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "fabric-semantic": {
      "command": "uvx",
      "args": ["fabric-semantic-mcp"]
    }
  }
}
```

No hay que registrar ninguna aplicacion en Azure AD ni pedirle permisos a TI:
se reutiliza la sesion de Azure CLI que ya tenes en tu equipo.

## Como se usa

La configuracion es un flujo guiado paso a paso. Decile a Claude
*"conectate a Fabric"* y te va a llevar de la mano:

| Paso | Que pasa |
|------|----------|
| 0 | Verifica tu sesion de Azure. Si no la tenes, te explica como iniciarla |
| 1 | Lista tus areas de trabajo de Fabric |
| 2 | Elegis una — por numero, nombre o ID |
| 3 | Lista los modelos semanticos de esa area |
| 4 | Elegis uno |
| 5 | Estudia el modelo: tablas, medidas con su DAX, relaciones, y perfila los valores reales de las columnas de corte |
| ▶ | Listo. Preguntá lo que quieras |

Lo aprendido queda cacheado en `~/.fabric-semantic-mcp/`, asi que el paso 5 se
paga una sola vez por modelo.

## Herramientas

| Tool | Que hace |
|------|----------|
| `check_azure_login` | Verifica la sesion y guia el login |
| `list_workspaces` / `select_workspace` | Descubrir y elegir area de trabajo |
| `list_models` / `select_model` | Descubrir y elegir modelo semantico |
| `learn_model` | Lee el TMDL y perfila el modelo |
| `setup_status` | En que paso del flujo estas |
| `get_model_schema` | Esquema completo o de una tabla |
| `search_model` | Busqueda difusa en modelos grandes |
| `get_measure_definition` | El DAX de una medida: *"¿como se calcula esto?"* |
| `resolve_values` | Valores reales de una columna |
| `run_dax` | Ejecuta la consulta, solo lectura |
| `reset_session` | Volver a empezar |

## Como funciona por dentro

Dos APIs de Microsoft, cada una para lo que sabe hacer:

- **Fabric API** (`api.fabric.microsoft.com`) — descubre areas de trabajo,
  modelos, y devuelve la definicion TMDL completa.
- **Power BI API** (`api.powerbi.com`) — ejecuta el DAX via `executeQueries`.

> **Nota tecnica.** `executeQueries` bloquea las funciones de metadata
> (`INFO.TABLES()`, `INFO.MEASURES()`, DMVs) con el error `3239575574`. Por eso
> el esquema se lee del TMDL via `getDefinition`. Sale mejor: el TMDL trae
> ademas la **expresion DAX de cada medida**, que las funciones `INFO.*` no dan.

No se necesita capacidad Premium ni XMLA: funciona con Power BI Pro.

## Limitaciones conocidas

- La precision depende de que el modelo este documentado. Un modelo sin
  descripciones en sus medidas da respuestas menos confiables.
- `executeQueries` limita a una consulta por request y a 100.000 filas. Esta
  herramienta esta pensada para agregaciones, no para extraer detalle.
- Modelos con cientos de medidas: usa `search_model` en vez de volcar el esquema.

## Contribuir

Las mejoras son bienvenidas. Mira [CONTRIBUTING.md](CONTRIBUTING.md).

## Licencia

MIT — ver [LICENSE](LICENSE).
