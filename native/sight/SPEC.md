# sight

Reads a picture and answers what the studio answers about it, without Godot: `trace`, `look`, `camera` and `measure`.

    cargo build --release
    sight ask.json        # or the question on standard input

It writes one line, `{"ok": true, "text": "...", "image": "out.png"}`, and ends with 0. If it cannot, `ok` is false, `text` says why, `image` is null and it ends with 1.

## Questions

Paths are whole or from the current folder (`res://` is turned into a path by `studio.py`).

| `op` | Keys |
|---|---|
| `trace` | `reference`, `out` (PNG to write); optional `tall`, `wide` (metres), `figure` (from the left, from 1), `crop` [left, top, right, bottom] from 0 to 1, `limit` (9) |
| `look` | `out`, `refs`: 1 to 16 of `{path, zone?, name?, marks?, found?, lines?}`; optional `say`, which comes back as `text`. `camera` and `measure` are solved in Python and end here |
| `figure` | `reference`, `out` (file to write); optional `crop`, `limit`, `figure` |
| `sheet` | `reference`; optional `rows` (200), `white` (238) |

## The file of `figure`

1. One line of JSON ending in `\n`: `{"w", "h", "box": [left, top, width, height], "count", "holes"}`. The same line is the `text` of the answer.
2. `w * h` bytes, the mask by rows from the top: 1 is figure, 0 is not.
3. `w * h * 4` bytes, the small picture (RGBA) in which it was found.

`w` and `h` are of the picture after `crop`, made small: at most 420 high, or 630 wide. `box` is in those pixels, its right and bottom edges not included. `count` is how many figures there are; the mask has only the one asked for.

    head, rest = data.split(b"\n", 1); d = json.loads(head); n = d["w"] * d["h"]
    mask, rgba = rest[:n], rest[n:]

## The answer of `sheet`

`text` is JSON: `{"w", "h", "figures": [{"box": [left, right, top, bottom], "rows": [...]}]}`, figures from left to right, in pixels of the picture as it is (nothing is made small). `right` is not inside; `bottom` is the last line with ink. `rows` has `rows + 1` lists of stretches `[from, to]`, from the top of the figure to its bottom at equal distance.

Ink is a pixel with some channel under `white` and not clear. A figure is a run of columns with ink, and in it the tallest block of lines; what is less than half as tall as the tallest figure is not one. It does not use the reading of `figure.rs`, and `studio.gd` has nothing like it.

## The same as `studio.gd`

`figure.rs` is a port of `_figure`, `_profile`, `_bands` and `_tones`, and `pic.rs` has the Lanczos and cubic resizing of Godot. A change in one side has to be made in the other; `studio/test_sight.py` compares them.

What is not the same:

- The drawing is painted here, not by Godot: same layout and colours, but letters and thin lines can differ by a pixel.
- A picture is known by its first bytes, so one with the wrong extension is read. Only PNG, JPG and WebP; Godot also takes others (BMP, TGA, SVG...).
- The errors say more. A `zone` outside the picture is refused with its size.
- Limits: 100 million pixels, 32768 a side, 512 MB a file. A sheet of one very tall picture is at most 8000 pixels high.

## Letters

`font/OpenSans-SemiBold-latin.ttf` is Open Sans SemiBold, the one Godot draws with, cut down to Latin, under the SIL Open Font License 1.1 (`font/OFL.txt`). It is inside the program; nothing is read from the system. Other alphabets in a file name or a mark show as empty boxes.
