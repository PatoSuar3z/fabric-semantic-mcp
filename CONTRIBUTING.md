# Contribuir

Gracias por querer mejorar esta herramienta. Toda contribucion es bienvenida:
codigo, documentacion, reportes de bugs o simplemente contar como te fue
usandola contra tu propio tenant.

## Arrancar

```bash
git clone https://github.com/PatoSuar3z/fabric-semantic-mcp
cd fabric-semantic-mcp
uv venv && uv pip install -e ".[dev]"
uv run pytest
```

Los tests no tocan la red ni requieren un tenant de Fabric: el parser de TMDL y
los guardarrailes se prueban con fixtures. Si tu cambio necesita una llamada
real a la API, aisla esa parte detras de una funcion y testea el resto.

## La regla que no se negocia

**Este servidor es de solo lectura.** No se aceptan PRs que agreguen
operaciones de escritura, refresco o borrado, ni que amplien el alcance a
lakehouses o warehouses. No es una limitacion tecnica pendiente de resolver: es
la garantia de seguridad del proyecto. El modelo semantico aplica RLS; el SQL
endpoint de un lakehouse no.

Si necesitas escritura sobre Fabric, hay otros MCP que la ofrecen, y la
combinacion correcta es instalar los dos por separado.

## Estilo

- Python 3.10+, sin dependencias mas alla de `mcp` y `httpx`.
- Los mensajes que ve el usuario van en español, sin acentos en el codigo
  fuente (evita problemas de encoding en Windows).
- Los docstrings de las tools son el prompt que lee el modelo: escribilos
  pensando en que va a leerlos una IA, no una persona.
- Todo cambio en `tmdl.py` necesita un test con un fragmento TMDL real.

## Publicar una version

Las versiones las publican los mantenedores. El proceso es crear un tag:

```bash
git tag v0.2.0 && git push origin v0.2.0
```

GitHub Actions corre los tests, construye el paquete y lo publica en PyPI. No
hay pasos manuales ni tokens que rotar: usa trusted publishing.

## Reportar un bug

Lo mas util es el TMDL que rompio el parser, con los nombres cambiados si son
sensibles. Con eso se escribe el test que evita la regresion.

Si el problema se puede reproducir sobre el modelo de demostracion
(`scripts/deploy_demo.py`), decilo: eso lo vuelve verificable para cualquiera.

## Aportar compatibilidad

Si probaste la herramienta contra un tipo de modelo que no esta cubierto
(Direct Lake, composite, con RLS, con traducciones), contalo en un issue aunque
funcione. Saber que funciona vale tanto como saber que falla.
