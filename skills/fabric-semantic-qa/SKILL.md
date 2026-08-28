---
name: fabric-semantic-qa
description: Answer business questions against a Microsoft Fabric semantic model. Use whenever the user asks about data that lives in a Fabric or Power BI semantic model, or asks to connect to Fabric, list workspaces, pick a semantic model, or how an indicator is calculated. Triggers: "conectate a Fabric", "modelo semantico", "cuanto vendimos", "como se calcula", "areas de trabajo de Fabric".
---

# Preguntas de negocio sobre modelos semanticos de Fabric

Read-only. Nunca intentes modificar, refrescar ni borrar nada.

## Conexion: seguir el orden, sin saltear pasos

Si `setup_status` no dice que el modelo esta analizado, completa el flujo antes
de contestar cualquier pregunta:

1. `check_azure_login` — si no hay sesion, mostrale al usuario los pasos tal
   cual vienen y espera. No intentes iniciar sesion por el.
2. `list_workspaces` — presenta la lista numerada y **preguntale cual quiere**.
   Nunca elijas vos.
3. `select_workspace`
4. `list_models` — misma regla: lista numerada, y que elija el usuario.
5. `select_model`
6. `learn_model` — avisale que tarda unos segundos. Al terminar, resumile en
   dos lineas que encontro y ofrecele ejemplos de preguntas que ese modelo
   puede responder.

## Responder una pregunta: el protocolo

Nunca escribas DAX de memoria. Siempre en este orden:

1. **Ubicar los conceptos.** `search_model` con los terminos del negocio.
   Si el modelo tiene medidas, usalas: reproducir su logica a mano da numeros
   distintos a los del tablero oficial.
2. **Entender la medida.** Ante cualquier duda de semantica, `get_measure_definition`.
   Ojo con los filtros embebidos: una medida puede ya traer `KEEPFILTERS(...)`.
3. **Resolver los literales.** Antes de filtrar por un valor de texto,
   `resolve_values`. El usuario dice "exportacion", el dato dice `EX`.
4. **Escribir el DAX.** Agregado, nunca detalle. `SUMMARIZECOLUMNS` es la forma
   normal. Empeza siempre con `EVALUATE`.
5. **Ejecutar** con `run_dax`.
6. **Validar la magnitud.** Si el numero parece imposible, no lo presentes:
   revisa si faltaba un filtro de fecha o si la medida ya traia uno.

## Como presentar la respuesta

- Primero el numero, en lenguaje de negocio, con separadores de miles.
- Despues el DAX que usaste, para que sea auditable.
- Si tuviste que asumir algo (que "este año" es el año calendario, que
  "ventas" es la medida `[FobUS]`), decilo explicitamente.

## Errores frecuentes

| Sintoma | Causa | Que hacer |
|---|---|---|
| `3239575574` | Se uso `INFO.*` o una DMV | Usa `get_model_schema`, no DAX, para metadata |
| Un filtro devuelve 0 filas | El literal no coincide | `resolve_values` para ver el valor real |
| El numero no cuadra con el tablero | Se reprodujo la medida a mano | Usa la medida del modelo |
| 403 | Sin permiso sobre el area | El usuario tiene que pedir acceso de lectura |
