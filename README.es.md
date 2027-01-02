# Godot Voxel Forge

Facilita que un agente de IA diseñe objetos 3D en Godot 4.8 y vea lo que hace:

- **El estudio** fotografía cada cambio en cerca de 0,1 s, con reglas, y dice qué está mal y dónde. Sirve para cualquier estilo: voxel, low poly, liso o modelos importados.
- **El kit** construye con código máquinas, herramientas, personas y animales de voxels, con articulaciones que cierran y se mueven.
- **Las imágenes de referencia** se convierten en medidas, y el estudio dice cuánto le falta a tu pieza para parecerse.

Es una **skill** y un **servidor MCP**: dáselo a Claude Code, Hermes u otro agente y pídele «un generador oxidado».

*[Read me in English](README.md)*

![Rincón de un taller: un generador verde, tuberías oxidadas, un banco con herramientas, lámparas y dos personas, todo hecho con código](docs/demo.jpg)

Todo lo de la imagen lo construye GDScript, sin programa de modelado ni archivos de imagen. La sala completa tiene unos 28.000 triángulos.

| | |
|---|---|
| ![Las dos personas y el banco de trabajo, de cerca](docs/people.jpg) | ![El generador y las tuberías, de cerca](docs/machine.jpg) |

## Un personaje, tres estilos

![La misma minera tres veces: hecha de cubos, en low poly con caras planas y como dibujo animado con línea de tinta](docs/styles.jpg)

La misma minera, cada vez a partir de un juego de láminas. Un agente de IA la escribió en código, la miró con el estudio y la corrigió, con las observaciones de una persona.

| | Cubos | Low poly | Dibujo animado |
|---|---|---|---|
| Aspecto | Cubos gastados, con manchas y óxido | Caras planas, de un tono cada una | Línea de tinta, color plano y un tono de sombra |
| Hecha con | Este kit, en Godot | Python en Blender al principio, `soft` ahora | Python en Blender |
| Triángulos | 10.364 | 10.954 | 29.938, cerca de la mitad de la línea de tinta |
| Animaciones | 12 | 15 | 15 |

![Las tres mineras de espaldas, con sus mochilas](docs/styles-back.jpg)

Las dos imágenes salen del visor de este proyecto (`view`). Los modelos no están en este repositorio. Las dos últimas se hicieron con scripts sueltos, y de ellos salió `soft`, que hace ambos estilos desde un solo archivo. Este gnomo sí viene incluido, en [examples/gnome.py](examples/gnome.py):

![Un gnomo con un farol, como dibujo animado y en low poly, desde el mismo archivo](docs/soft.jpg)

Cómo elegir estilo: [references/styles.md](references/styles.md). Cómo hacer uno de estos: [references/soft.md](references/soft.md).

## El estudio

![Lámina de un generador: vistas de frente, izquierda, atrás y 3/4, con reglas en metros](docs/studio.jpg)

El agente edita un archivo, pide verlo y recibe esta imagen con un informe:

```
post a: 2 TO FIX
0.30 x 1.50 x 0.30 m (wide, tall, deep), 24 triangles, 2 meshes, built in 1 ms
FIX 1: two faces flicker, 2250 cm2 at (0.064, 1.194, 0.150), facing (0, 0, 1). Move one 2 mm or bury it
FIX: it should stand on the ground, and its lowest point is at 0.200 m
```

Cada `FIX` con número aparece rodeado en la imagen. Los errores de código traen archivo y línea. También muestra la malla, primeros planos, la versión anterior junto a la nueva, una imagen de referencia y momentos de una animación.

### De una imagen a una pieza

| Pide | Cuándo |
|---|---|
| `blueprint` | La imagen tiene vistas rectas (frente, lado, arriba). Mide los cubos y da el volumen que encaja en todas |
| `voxelize` | Tienes una malla (`.glb`, `.obj`, una escena) de Blender, Tripo u otro sitio. Se convierte en cubos con sus colores: un boceto de volumen |
| `export` | Está terminada y va a Roblox, Unity, Unreal, Blender, la web o Godot, como `.glb` con esqueleto y animaciones. Una pieza escrita en JSON no necesita Godot |
| `view` | La persona quiere verla: una página que abre en cualquier navegador. Se gira, se anima, se separan sus partes y se va a cada fallo |
| `soft` | Tiene piel, ropa o una cara redonda: un archivo de Python se convierte en un personaje low poly o de dibujo animado, con esqueleto, animaciones y expresiones, en menos de un segundo |
| `simplify` | Una pieza de cubos ya terminada, convertida en pocas cajas con un dibujo pequeño, para multitudes y distancia. Conserva esqueleto y animaciones |
| `measure` | Una imagen de tres cuartos. Señalas esquinas; encuentra la cámara y las da en metros |
| `trace`, `camera` | Una vista recta, o varios ángulos y fotos hechas de cerca |
| `compare` | Las formas grandes, en centímetros |
| `critique` | Los detalles. Encuentra el mismo encuadre y la misma luz, y dice en qué difiere la tuya: forma, color, luz y detalle. Tras cada cambio: más cerca o más lejos, y un número por parte, para que un ojo sin pupila no se pierda en la media |

Se ajustó con el criterio de una persona sobre tres piezas: ayuda a mirar, no es un juez. [Cómo se probó](references/compare.md).

Otros estilos no necesitan el kit:

![Dos pinos, una roca y una cabaña en low poly](docs/lowpoly.jpg)

## Desde la línea de comandos

Algunas herramientas necesitan un programa en Rust, que se compila una vez con `cargo build --release` en `native/NOMBRE`. Desde la carpeta del kit (GAME: la carpeta de tu proyecto de Godot):

| Herramienta | Programa de `native/` | Línea de comandos |
|---|---|---|
| `show` de una pieza de Godot | ninguno | `python3 studio/studio.py show kit/pieces.gd lamp on --project GAME` |
| `show` de una pieza en JSON | `forge` | `python3 studio/studio.py show examples/robot.json` |
| `show` de un `.glb`, desde cualquier carpeta | `glance`. Sin él, o con `--engine godot` (o `VOXEL_FORGE_ENGINE=godot`), Godot | `python3 studio/studio.py show model.glb --clip walk` |
| `show --view lighter` | `lighten` | `python3 studio/studio.py show kit/pieces.gd lamp on --view lighter --project GAME` |
| `view` | `forge` (no para un `.glb`) | `python3 studio/studio.py view examples/robot.json` |
| `export` | `forge` | `python3 studio/studio.py export examples/robot.json --to roblox` |
| `export --levels` | `forge` y `simplify` | `python3 studio/studio.py export examples/robot.json --levels 40 14` |
| `simplify` | `simplify`, o `uv` sin él | `python3 studio/studio.py simplify kit/pieces.gd lamp on --boxes 40 --project GAME` |
| `voxelize` | `voxelize` | `python3 studio/studio.py voxelize models/bag.glb --cubes 24 --project GAME` |
| `blueprint` | ninguno (`uv`) | `python3 studio/studio.py blueprint --reference sheet.png --views front=10,10,110,110 left=130,10,230,110 --project GAME` |
| `trace` | `sight`, o Godot sin él | `python3 studio/studio.py trace sheet.png` |
| `look` | `sight`, o Godot sin él | `python3 studio/studio.py look sheet.png` |
| `measure` | `sight`, o Godot sin él | `python3 studio/studio.py measure marks.json` |
| `camera` | `sight`, o Godot sin él | `python3 studio/studio.py camera marks.json` |
| `compare` | ninguno | `python3 studio/studio.py compare kit/pieces.gd lamp on --reference sheet.png --view front --project GAME` |
| `critique` | ninguno (`uv`); `forge` para JSON, `glance` para un `.glb` (o `--engine godot`) | `python3 studio/studio.py critique kit/pieces.gd lamp on --reference sheet.png --from -40 20 --project GAME` |
| `soft` | `soft` | `python3 studio/studio.py soft examples/gnome.py --save gnome.glb` |
| `weigh` | ninguno | `python3 studio/studio.py weigh res://room.tscn --project GAME` |
| `guide` | ninguno | `python3 studio/studio.py guide export` |

`export`, `simplify`, `voxelize` y `blueprint` (con `--save`) dejan `NOMBRE.made` junto a lo que escriben: con él pueden volver a escribir ese archivo, y sin él no tocan uno que ya existe. `view` no deja marca: solo escribe encima de una página que hizo él.

## Qué trae

`studio/` es el estudio: `studio.py`, el servidor MCP y comando, y `studio.gd`, lo que se ejecuta dentro de Godot.

| Archivo en `project/voxel_forge/` | Qué hace |
|---|---|
| `forge.gd` | Cajas, barras redondas, codos, cables, láminas perforadas y formas libres |
| `carve.gd`, `bake.gd` | Talla objetos pequeños y los convierte en mallas livianas que comparten textura |
| `figure.gd` | Personas que caminan, cada una descrita con una fila de datos |
| `rig.gd` | Personajes de partes rígidas sobre un esqueleto humanoide estándar: reposo, caminar con varios ánimos, correr, saltar, saludar, agacharse, golpear, recibir un golpe |
| `face.gd` | Caras que parpadean solas y cambian de expresión |
| `feel.gd` | Efectos de un golpe: pausa, destello, polvo, sacudida, aplastamiento |
| `beast.gd`, `cubes.gd` | Animales con cualquier número de patas y sus pasos, hechos de cubos |
| `shelf.gd`, `tidy.gd` | Guarda las piezas terminadas y une caras. Solo se rehace lo que cambias |
| `lighten.gd`, `native/lighten` | Une caras planas que se ven casi igual, en Rust, y muestra las dos versiones lado a lado en el estudio (`--view lighter`). En las 15 piezas de la demo, 17 % menos de triángulos: desde nada hasta 34 % |
| `native/simplify` | El trabajo de `simplify`, en Rust: unas diez veces más rápido. Sin él, Python hace lo mismo |
| `native/voxelize` | El trabajo de `voxelize`, en Rust: una malla de 22.000 triángulos en una décima de segundo. Sin él, `voxelize` no funciona |
| `native/forge`, `studio/forge.py` | Piezas sin ningún motor: las construye desde un JSON, encuentra sus fallos, las dibuja con el procesador y escribe `.glb`. Hace falta para `export` y `view` |
| `soft/`, `native/soft` | Personajes con piel: formas, línea de tinta, pintura y movimiento. Python describe y Rust construye |
| `toon.gd` | El aspecto de dibujo animado en Godot, con una llamada |
| `*.gdshader` | Metal gastado, hormigón, madera, chapa de suelo, vidrio y rejilla, dibujados sin texturas |
| `check.gd` | Encuentra caras que parpadean, triángulos de más y piezas que flotan |
| `heavy_check.gd` | Encuentra lo que vuelve lenta **cualquier** escena de Godot sin que se note |

## Instalar

Necesita Python 3.9 o posterior y [Rust](https://rustup.rs) 1.89 o posterior. Godot 4.8, uv y node son opcionales. Desde la carpeta del kit:

```sh
python3 install.py            # en Windows: python install.py
```

Dice qué falta y cómo conseguirlo, compila los programas de `native/`, los prueba y muestra cómo conectar tu agente. No cambia la configuración de ningún agente. `--check` solo informa. Más: [references/install.md](references/install.md). Probado solo en Linux.

Sin Godot funcionan: `trace`, `look`, `camera`, `measure`, `blueprint`, `soft`, `sheet`, `ready`, `edit`, `view`, y `show`, `critique`, `compare`, `voxelize`, `simplify` y `export` para un `.glb` o una pieza escrita en JSON. La tabla de lo que aún lo necesita está en [references/studio.md](references/studio.md).

## Instalar como skill

Claude Code:

```sh
git clone https://github.com/Cristian-CTG/godot-voxel-forge ~/.claude/skills/godot-voxel-forge
```

Hermes:

```sh
git clone https://github.com/Cristian-CTG/godot-voxel-forge ~/.hermes/skills/godot-voxel-forge
```

Después conecta el estudio, para que quede abierto. En Claude Code:

```sh
claude mcp add godot-studio -- python3 ~/.claude/skills/godot-voxel-forge/studio/studio.py --project /ruta/del/juego
```

Para Hermes y otros agentes, mira [references/studio.md](references/studio.md). Sin conectarlo, el agente también puede usarlo como comando, unos segundos más lento.

Abre una sesión nueva en tu proyecto de Godot y pide, por ejemplo:

> Hazme un barril de aceite oxidado con la tapa abollada y muéstrame las fotos.

Con otros agentes, diles que lean `SKILL.md`.

## Usarlo en OhMyGame

Esta carpeta también es un plugin de OhMyGame: el estudio como comandos, un panel para ver cada pieza mientras el agente trabaja y una Skill corta para sus agentes.

```sh
omg plugin add /ruta/a/godot-voxel-forge --yes
```

En la carpeta de un proyecto de Godot:

```sh
omg voxel-forge show kit/pieces.gd lamp on    # cuatro vistas con reglas, y qué corregir
omg voxel-forge show scenes/room.tscn --view parts
omg voxel-forge weigh scenes/room.tscn        # qué hace lenta la escena
omg voxel-forge weigh scenes/room.tscn --cost # y en qué se va el tiempo de la tarjeta: píxeles o formas
omg voxel-forge kit                           # copia el kit voxel a res://voxel_forge/
omg voxel-forge --help
```

La primera mirada abre Godot fuera de pantalla (unos 2 s); las siguientes tardan 0,2 s, y el estudio se cierra solo tras 15 minutos sin uso. Las fotos quedan en `.ohmygame/voxel-forge/` del proyecto. El panel **Voxel Forge** lista las bibliotecas del proyecto, con sus piezas y estados, y muestra la última mirada, también las que pidió el agente.

Para trabajar en el plugin: `omg plugin dev .`, `node --test entries.test.mjs`, y tras cambiar las herramientas de `studio/studio.py`, `python3 studio/studio.py tools > studio/tools.json`.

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
- Python 3.9 o posterior para el estudio, sin paquetes. En Linux dibuja en una pantalla virtual con KWin o Xvfb; si no, abre una ventana pequeña. Solo se ha probado KWin.
- Solo para `blueprint`, `critique` y `simplify`: [uv](https://docs.astral.sh/uv), que trae sus librerías sin instalarlas en tu sistema. La primera `critique` descarga un modelo de visión de 88 MB. Con una tarjeta NVIDIA, `VOXEL_FORGE_GPU=1` la acelera y descarga 1,4 GB más.
- Solo para `soft`: Rust. Una vez, `cargo build --release` en `native/soft`. No necesita ni Godot ni Blender.
- Solo para `--view lighter` y `lighten.gd`: Rust (`cargo build --release` en `native/lighten`, una vez). Lo mismo en `native/simplify` acelera `simplify` y le quita la necesidad de `uv`. `voxelize` la necesita en `native/voxelize`, y `export` y `view` en `native/forge`.

## ¿Qué modelo de IA necesitas?

**Copiar una imagen no sale igual de bien con todos los modelos.** El estudio mide y avisa, pero decidir qué partes hay y leer las esquinas de una imagen lo hace el modelo.

Varios agentes que no sabían nada del proyecto recibieron la guía, una imagen de tres cuartos pequeña y borrosa, y ninguna ayuda humana:

| Modelo | Resultado |
|---|---|
| Claude Sonnet 5.6 (intermedio) | 1 de 1: una torre fiel y sin errores |
| Claude Haiku 5.5 (pequeño) | 0 de 5 fieles: cuatro torres y una cama. La mayoría se reconoce, con proporciones equivocadas o partes que faltan |

La guía y las herramientas se mejoraron entre una prueba y otra, así que no son iguales. Son pocas y solo con Claude: GPT, Gemini y otros no se han probado.

- Para copiar una imagen, usa al menos un modelo intermedio que vea imágenes y mira tú el resultado: un buen número no garantiza una buena pieza.
- Con un modelo pequeño, dale vistas rectas (frente, lado, arriba) si las tienes, o corrígelo paso a paso. No se han probado agentes sin ayuda con vistas rectas.

## Límites

- Las personas están de pie y caminan. No sostienen objetos y sus manos son un bloque con pulgar.
- Si una forma libre usa una función de otro archivo y solo cambia ese archivo, borra `voxel_forge/cache/`.

## Licencia

[MIT](LICENSE): úsalo, cámbialo y vende lo que hagas, conservando el aviso de autoría en las copias de este código.
