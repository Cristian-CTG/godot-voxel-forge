# Godot Voxel Forge

Máquinas, herramientas y personas de voxels hechas con código, para Godot 4.8. También es una **skill**: dásela a Claude Code, Hermes u otro agente y pídele «un generador oxidado».

*[Read me in English](README.md)*

![Rincón de un taller: un generador verde, tuberías oxidadas, un banco con herramientas, lámparas y dos personas, todo hecho con código](docs/demo.jpg)

Todo lo de la imagen lo construye GDScript, sin programa de modelado ni archivos de imagen. La sala completa tiene unos 28.000 triángulos.

| | |
|---|---|
| ![Las dos personas y el banco de trabajo, de cerca](docs/people.jpg) | ![El generador y las tuberías, de cerca](docs/machine.jpg) |

## Qué trae

| Archivo en `project/voxel_forge/` | Qué hace |
|---|---|
| `forge.gd` | Cajas, barras redondas, codos, cables, láminas perforadas y formas libres |
| `carve.gd`, `bake.gd` | Talla objetos pequeños y los convierte en mallas livianas que comparten textura |
| `figure.gd` | Personas que caminan, cada una descrita con una fila de datos |
| `shelf.gd`, `tidy.gd` | Guarda las piezas terminadas y une caras. Solo se rehace lo que cambias |
| `*.gdshader` | Metal gastado, hormigón, madera, chapa de suelo, vidrio y rejilla, dibujados sin texturas |
| `check.gd` | Encuentra caras que parpadean, triángulos de más y piezas que flotan |
| `shoot.gd` | Fotografía cada pieza para que tu agente pueda mirarla |
| `heavy_check.gd` | Encuentra lo que vuelve lenta **cualquier** escena de Godot sin que se note |

## Instalar como skill

Claude Code:

```sh
git clone https://github.com/Cristian-CTG/godot-voxel-forge ~/.claude/skills/godot-voxel-forge
```

Hermes:

```sh
git clone https://github.com/Cristian-CTG/godot-voxel-forge ~/.hermes/skills/godot-voxel-forge
```

Abre una sesión nueva en tu proyecto de Godot y pide, por ejemplo:

> Hazme un barril de aceite oxidado con la tapa abollada y muéstrame las fotos.

Con otros agentes, diles que lean `SKILL.md`.

## Usarlo sin agente

Copia `project/voxel_forge/` a `res://voxel_forge/` en tu proyecto.

```gdscript
const Forge := preload("res://voxel_forge/forge.gd")

func _ready() -> void:
	var f := Forge.new()
	f.rod(Vector3.ZERO, Vector3(0, 1, 0), .1, Forge.STEEL, .4)   # desde, hasta, radio, color, óxido
	f.put(self)
```

Para ver la sala de ejemplo:

```sh
godot --path project
```

El primer arranque talla todo y tarda unos segundos; los siguientes lo leen del disco. Arrastra para girar, usa la rueda para acercar y pulsa F para ver los triángulos.

## Requisitos

- Godot 4.8 o posterior, con el renderizador Forward+. Probado en Linux con 4.8; no se ha probado en otros sistemas ni renderizadores.
- `shoot.gd` necesita pantalla. En Linux con KWin, `sh voxel_forge/shoot.sh` usa una virtual sin abrir ninguna ventana. Las revisiones no la necesitan.

## Límites

- Las personas están de pie y caminan. No sostienen objetos y sus manos son un bloque con pulgar.
- Si una forma libre usa una función de otro archivo y solo cambia ese archivo, borra `voxel_forge/cache/`.

## Licencia

[MIT](LICENSE): úsalo, cámbialo y vende lo que hagas, conservando el aviso de autoría en las copias de este código.
