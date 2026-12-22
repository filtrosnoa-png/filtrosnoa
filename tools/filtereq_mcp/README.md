# Servidor MCP de FilterEQ

Le da a Claude herramientas fijas para consultar y editar `filterEQ_data.json`
con las reglas de la base. No usa IA ni consume tokens: solo lee y escribe el archivo.
Los tokens se gastan unicamente cuando le pedis algo a Claude.

## Herramientas

| Herramienta | Que hace |
|---|---|
| `buscar` | Busca por cualquier codigo (ignora guiones/espacios) o texto de aplicacion |
| `ver_registro` | Muestra un registro completo (por # o por codigo) |
| `buscar_por_medidas` | Medidas en mm + tolerancia, rosca y tipo opcionales |
| `buscar_duplicados` | Codigos repetidos en registros distintos de la misma marca |
| `agregar_codigo` | Agrega un codigo. LANSS sin guion; WIX con `reemplaza_a` pone el nuevo primero. Rechaza duplicados de la misma marca salvo `forzar=True` |
| `quitar_codigo` | Quita un codigo y limpia los tokens de busqueda |
| `mover_codigo` | Mueve un codigo de un registro a otro (todo o nada) |
| `unificar_registros` | Une dos registros del mismo filtro. Primero muestra como quedaria; frena si medidas, rosca o codigos no coinciden |
| `fijar_campo` | Medidas (`d1`, `d2`, `h`), `rosca`, `descripcion`, `tipo` |
| `agregar_aplicacion` | Agrega el texto de vehiculos que se ve bajo el filtro |
| `crear_registro` | Crea un registro nuevo con su primer codigo |
| `estado` | Cantidad de registros y si hay cambios sin publicar |
| `publicar` | Valida, hace commit y push a `main` (la pagina se actualiza en 1-2 min) |
| `descartar_cambios` | Vuelve a la ultima version publicada |

Los cambios se guardan en el archivo al instante, pero **no salen a la pagina hasta usar `publicar`**.

## Instalacion en Windows

1. Instalar [Python 3.10 o superior](https://www.python.org/downloads/) (tildar "Add Python to PATH") y [Git](https://git-scm.com/download/win).
2. Clonar el repositorio (una sola vez), por ejemplo en `C:\filtrosnoa`:
   `git clone https://github.com/filtrosnoa-png/filtrosnoa C:\filtrosnoa`
   Git va a pedir iniciar sesion en GitHub la primera vez que se publique.
   Configurar nombre y mail (sin esto no se puede publicar):
   `git config --global user.name "Filtros NOA"` y `git config --global user.email "TU-MAIL"`
   Iniciar sesion en GitHub: `git -C C:\filtrosnoa push origin main` (tiene que decir "Everything up-to-date").
3. Instalar la dependencia: `pip install -r C:\filtrosnoa\tools\filtereq_mcp\requirements.txt`
4. En Claude (app de escritorio): Configuracion > Desarrollador > Editar configuracion, y agregar:

```json
{
  "mcpServers": {
    "filtereq": {
      "command": "python",
      "args": ["C:\\filtrosnoa\\tools\\filtereq_mcp\\server.py"],
      "env": { "FILTEREQ_REPO": "C:\\filtrosnoa" }
    }
  }
}
```

5. Reiniciar Claude. La copia local se actualiza sola antes de cada consulta o cambio.

## Notas

- El servidor trabaja sobre la copia local del repositorio. Si dos personas editan a la vez, cada una publica desde su copia: `publicar` hace `pull` antes del push, pero si tocaron el mismo registro hay que revisar a mano.
- Las imagenes (`filterEQ_imgs.json`) no se editan desde aca.
- Este codigo no contiene claves ni datos privados.
