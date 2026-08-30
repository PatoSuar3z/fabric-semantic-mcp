# Modelo de demostración

Un modelo semántico chico y autocontenido para probar `fabric-semantic-mcp` sin
usar datos reales.

Los datos se generan dentro de Power Query de forma determinista: no hay origen
externo, no hay archivos que subir, y cada despliegue produce exactamente los
mismos números. Eso permite escribir pruebas cuyo resultado esperado es fijo.

## Desplegarlo

```bash
python scripts/deploy_demo.py --list
python scripts/deploy_demo.py --workspace "Mi Sandbox"
```

El script **escribe** en tu tenant: crea un modelo semántico. No forma parte del
servidor MCP, que sigue siendo de solo lectura y no puede invocarlo. Usalo contra
un área de trabajo donde te resulte cómodo crear elementos.

## Cómo está armado

Esquema estrella con 5.000 filas de hechos y dos años de calendario:

| Tabla | Rol | Filas |
|-------|-----|-------|
| Ventas | Hechos | 5.000 |
| Producto | Dimensión | 20 |
| Cliente | Dimensión | 50 |
| Region | Dimensión | 6 |
| Calendario | Dimensión de fecha | 730 |
| Medidas | Contenedor de medidas | 1 |
| Metas | Desconectada | 4 |

Medidas: `Ventas`, `Unidades Vendidas`, `Ticket Promedio`, `Ventas Anio Anterior`
y `Crecimiento %`.

## Las dos trampas, puestas a propósito

Un modelo de demostración que solo tuviera el caso feliz no serviría para probar
nada. Este incluye las dos cosas que rompen a un lector de esquemas ingenuo:

**Una relación definida al revés.** `Region` se conecta con `Ventas` mediante una
relación cuyo origen es la dimensión y no el hecho (`toCardinality: many`). Leerla
asumiendo que el origen siempre es el lado *muchos* invierte los roles y convierte
al hecho en dimensión. Este caso ya causó un error real en la herramienta.

**Una tabla sin relaciones.** `Metas` no se conecta con nada. Filtrar por ella no
cambia ningún número, y el análisis del modelo tiene que advertirlo.

## Sirve también como fixture de pruebas

`tests/test_demo_model.py` construye este modelo en memoria y lo lee con el mismo
parser que usa la herramienta, sin red y sin tenant. Así la suite valida contra un
modelo realista en vez de un fragmento inventado, y de paso verifica que el modelo
desplegado tenga la forma que esta documentación promete.

## Preguntas para probar

> ¿cómo está armado este modelo?

> ¿cuánto vendimos por categoría en 2026?

> ¿cómo se calcula el ticket promedio?

> ¿cuáles son los cinco clientes que más compraron?

> ¿por qué no puedo cruzar las metas con las ventas?
