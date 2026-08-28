<h1 align="center">fabric-semantic-mcp</h1>

<p align="center">
  <strong>Preguntale en lenguaje natural a tus modelos semanticos de Microsoft Fabric.</strong><br>
  Sin escribir DAX. Sin tocar Power BI Desktop. Sin permisos nuevos.
</p>

<p align="center">
  <a href="https://github.com/PatoSuar3z/fabric-semantic-mcp/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/PatoSuar3z/fabric-semantic-mcp/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green.svg"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue.svg">
  <img alt="Solo lectura" src="https://img.shields.io/badge/acceso-solo%20lectura-brightgreen.svg">
</p>

---

```
Vos     ¿cuanto vendimos por categoria el trimestre pasado?

Claude  Busco los conceptos en el modelo... encontre la medida [Ventas Netas]
        Verifico los valores reales de la columna Categoria...
        Ejecuto la consulta.

        Categoria A    1.240.500
        Categoria B      880.300
        Categoria C      415.900

        DAX usado:
        EVALUATE SUMMARIZECOLUMNS(
            Producto[Categoria],
            KEEPFILTERS(TREATAS({"Q3 2026"}, Calendario[Trimestre])),
            "Ventas", [Ventas Netas]
        )
```

El DAX siempre queda a la vista: la respuesta es auditable, no un numero que hay
que creer.

## Por que existe

Todos los meses alguien pregunta *"¿cuanto vendimos de X?"* y la respuesta vive
en un modelo semantico que solo tres personas saben consultar. Este MCP le da a
Claude la capacidad de responder esa pregunta directamente contra el modelo
oficial de la empresa, usando **las mismas medidas que alimentan los tableros**.

No reemplaza a Power BI: usa lo que Power BI ya tiene.

## Solo lectura, y solo modelos semanticos

Estas dos restricciones son el corazon del diseño, no una version reducida.

**No puede modificar nada.** No expone ninguna operacion de escritura, refresco
ni borrado. Toda consulta DAX que no empiece con `EVALUATE` o `DEFINE` se
rechaza antes de salir de tu equipo.

**No accede a lakehouses ni warehouses.** Y esa es la parte importante:

> El modelo semantico aplica **Row Level Security**. El SQL endpoint de un
> lakehouse **no**. Una herramienta que consulta lakehouses puede devolverle a
> una persona filas que su propio tablero le oculta.
>
> Al limitarse al modelo semantico, `fabric-semantic-mcp` hereda exactamente los
> permisos que tu organizacion ya definio, y **no puede exponer un solo dato que
> el usuario no pudiera ver ya**.

La autenticacion es siempre delegada: el servidor actua **como vos**, con tus
permisos. No hay service principals ni credenciales compartidas, y el token
nunca se escribe a disco.

## Instalacion

Necesitas Python 3.10+ y [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli).

```bash
az login
```

<details open>
<summary><strong>Claude Code</strong></summary>

```bash
claude mcp add fabric-semantic -- uvx fabric-semantic-mcp
```
</details>

<details>
<summary><strong>Claude Desktop</strong></summary>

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
</details>

<details>
<summary><strong>Cualquier otro cliente MCP</strong></summary>

```bash
uvx fabric-semantic-mcp     # transporte stdio
```
</details>

**No hay que registrar ninguna aplicacion en Azure AD ni pedirle permisos a TI.**
Se reutiliza la sesion de Azure CLI que ya tenes en tu equipo. Si podes abrir el
modelo en Power BI, podes consultarlo con esta herramienta.

## Primeros pasos

Decile a Claude **"conectate a Fabric"** y te lleva de la mano:

```
  0  ¿Tenes sesion de Azure?          →  si no, te explica como iniciarla
  1  Estas son tus areas de trabajo   →  lista numerada
  2  ¿Cual queres?                    →  elegis por numero, nombre o ID
  3  Estos son sus modelos semanticos →  lista numerada
  4  ¿Cual queres?                    →  elegis
  5  Estudiando el modelo...          →  tablas, medidas, relaciones, valores
  ▶  Listo. Preguntá.
```

El paso 5 se paga **una sola vez por modelo**: lo aprendido queda cacheado en
`~/.fabric-semantic-mcp/`.

## Que aprende del modelo

`learn_model` no se limita a leer nombres de columnas. Extrae:

- **Tablas, columnas y tipos**, descartando las tablas de fecha automaticas que
  Power BI crea por detras y que solo son ruido.
- **Cada medida con su expresion DAX completa**. Esto habilita responder
  *"¿como se calcula este indicador?"* sin abrir Power BI Desktop — y evita el
  error clasico de reproducir una medida a mano y obtener un numero distinto al
  del tablero.
- **Las relaciones** entre tablas.
- **Los valores reales** de las columnas de corte de baja cardinalidad.

Ese ultimo punto es el que mas cambia la calidad de las respuestas. El usuario
dice *"exportacion"*, el dato dice `EX`. Sin ese perfilado, el filtro devuelve
cero filas y la respuesta es incorrecta.

## Herramientas

| Tool | Que hace |
|------|----------|
| `check_azure_login` | Verifica la sesion y guia el login paso a paso |
| `list_workspaces` · `select_workspace` | Descubrir y elegir area de trabajo |
| `list_models` · `select_model` | Descubrir y elegir modelo semantico |
| `learn_model` | Lee el TMDL y perfila el modelo |
| `setup_status` | En que paso del flujo estas |
| `get_model_schema` | Esquema completo o de una tabla |
| `search_model` | Busqueda difusa, para modelos con cientos de medidas |
| `get_measure_definition` | El DAX de una medida: *"¿como se calcula esto?"* |
| `resolve_values` | Valores reales de una columna |
| `run_dax` | Ejecuta la consulta, solo lectura |
| `reset_session` | Volver a empezar |

Todas declaran `readOnlyHint`, asi que tu cliente MCP puede mostrarte que este
servidor no modifica nada.

## Como funciona por dentro

Dos APIs de Microsoft, cada una para lo que sabe hacer:

```
                    ┌──────────────────────────────┐
   descubrir  ─────►│  Fabric API                  │
   y entender       │  api.fabric.microsoft.com    │
                    │  workspaces · items · TMDL   │
                    └──────────────────────────────┘
                    ┌──────────────────────────────┐
   ejecutar   ─────►│  Power BI API                │
                    │  api.powerbi.com             │
                    │  executeQueries (DAX)        │
                    └──────────────────────────────┘
```

> ### Nota tecnica: por que el esquema no se lee con DAX
>
> Lo intuitivo seria pedir la metadata con `INFO.TABLES()` e `INFO.MEASURES()`.
> **No funciona:** `executeQueries` bloquea las funciones de metadata y las DMVs,
> y devuelve el error opaco `3239575574`.
>
> La ruta que si funciona es `getDefinition` de la Fabric API, que devuelve el
> **TMDL completo** del modelo. Sale mejor que la idea original: el TMDL trae
> ademas la expresion DAX de cada medida, que `INFO.*` nunca hubiera dado.
>
> Es una operacion asincrona (202 + polling) y viene en partes base64, asi que la
> herramienta la resuelve y la cachea por vos.

No se necesita capacidad Premium ni XMLA habilitado: **funciona con Power BI Pro**.

## Que se guarda en tu equipo

En `~/.fabric-semantic-mcp/`:

- `session.json` — que area de trabajo y que modelo elegiste.
- `models/*.json` — el esquema del modelo y los valores de sus columnas de baja
  cardinalidad.

Ese cache **contiene metadata y valores de tu modelo**. Si trabajas con
informacion sensible, borralo al terminar:

```bash
rm -rf ~/.fabric-semantic-mcp
```

No hay telemetria: nada sale de tu equipo mas alla de las APIs de Microsoft.

## Limitaciones conocidas

| Limitacion | Detalle |
|---|---|
| Calidad de la documentacion | Un modelo sin descripciones en sus medidas da respuestas menos confiables. El perfilado ayuda, pero no reemplaza documentar |
| Pensado para agregaciones | `executeQueries` permite una consulta por request y hasta 100.000 filas. No es una herramienta de extraccion masiva |
| Modelos muy grandes | Con cientos de medidas, usa `search_model` en vez de volcar el esquema entero |
| Perfilado inicial | En un modelo grande, `learn_model` puede tardar cerca de un minuto. Es una sola vez |

## Preguntas frecuentes

<details>
<summary><strong>¿Puede borrar o modificar mis datos?</strong></summary>

No. No existe ninguna tool de escritura en el servidor, y hay una validacion que
rechaza cualquier consulta que no sea de lectura antes de enviarla. La API que se
usa para consultar es de solo lectura del lado de Microsoft tambien.
</details>

<details>
<summary><strong>¿Ve datos que yo no deberia ver?</strong></summary>

No. Actua con tu identidad y el modelo semantico aplica su Row Level Security
igual que cuando abris un informe. Por eso la herramienta no accede a lakehouses
ni warehouses, donde esa proteccion no existe.
</details>

<details>
<summary><strong>¿Necesito capacidad Premium o Fabric?</strong></summary>

No. Funciona con Power BI Pro, porque no usa XMLA.
</details>

<details>
<summary><strong>¿Tengo que pedirle algo a mi area de TI?</strong></summary>

En general no: se usa la sesion de Azure CLI existente. Solo vas a necesitar
ayuda si tu organizacion bloquea el acceso a las APIs de Fabric por politica, o
si no tenes permiso de lectura sobre el area de trabajo.
</details>

<details>
<summary><strong>¿Y si quiero escribir en Fabric?</strong></summary>

Este proyecto nunca lo va a hacer — es su garantia de seguridad. Existen otros
MCP de Fabric con capacidades de escritura; la combinacion correcta es instalar
los dos por separado, para que cada uno declare honestamente lo que puede hacer.
</details>

## Contribuir

Las mejoras son bienvenidas: codigo, documentacion, o simplemente contar como te
fue contra tu propio tenant. Los tests corren sin red y sin acceso a Fabric, asi
que podes contribuir aunque no tengas un entorno a mano.

```bash
git clone git@github.com:PatoSuar3z/fabric-semantic-mcp.git
cd fabric-semantic-mcp
uv venv && uv pip install -e ".[dev]"
uv run pytest
```

Mira [CONTRIBUTING.md](CONTRIBUTING.md) antes de abrir un PR — sobre todo la
seccion de alcance.

## Licencia

MIT — ver [LICENSE](LICENSE).
