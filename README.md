# rhino3d.lineart

Clean, minimal vector line art for instruction manuals, generated from 3D models
in Rhino (STEP imports included). Thick outer outlines, a few thin interior
edges, no hidden lines, no tiny fragments, and no manual cleanup.

| Model (Rhino, ghosted) | Output (`LineArt::Outline` + `LineArt::Detail`) |
|---|---|
| ![model](docs/example_model.png) | ![line art](docs/example_lineart.png) |

`manual_lineart.py` is a single Rhino Python 3 script built on RhinoCommon's
`HiddenLineDrawing`, the engine behind Make2D. It has no other dependencies.

## Requirements

- Rhino 8 or 9 (CPython 3 script engine). Tested on Rhino 9.1 with a STEP model.
- Input: Breps, extrusions, meshes, SubD and block instances, including nested blocks.

## Usage

1. Open your model and set up a view, or save named views whose names start
   with `MAN_` (one drawing is made per `MAN_*` view, laid out side by side).
2. Optionally select the objects to draw. With nothing selected, every visible
   model object is used.
3. Run the script: **ScriptEditor → open `manual_lineart.py` → Run**, or
   `_RunPythonScript` and pick the file.
4. The curves land on `LineArt::Outline` (0.70 mm print width) and
   `LineArt::Detail` (0.25 mm), grouped per view. Select them and use
   **File → Export Selected** to save as `.svg`, `.ai`, `.pdf` or `.dxf`.

The script never modifies your model. It only adds to (and, with
`CLEAR_PREVIOUS`, clears) the `LineArt::*` layers. The drawing is placed on
the world XY plane starting at the origin.

## Settings

All settings are at the top of the script.

| Setting | Default | Meaning |
|---|---|---|
| `MIN_LENGTH` | `0.003` | Drop curves shorter than this **fraction of the drawing's diagonal** (unit-independent). |
| `KEEP_CREASES` | `True` | `False` draws outlines only. |
| `TANGENT_EDGES` | `False` | Also draw smooth edges (fillet meets flat face) as detail lines. |
| `MIN_CREASE_LEN` | `0.003` | Minimum detail-line length, as a fraction of the diagonal. Raise it (e.g. `0.02`) to hide small features. |
| `OUTLINE_WEIGHT` / `DETAIL_WEIGHT` | `0.70` / `0.25` | Print widths in mm. |
| `VIEW_PREFIX` | `"MAN_"` | Named views with this prefix are batch-processed. |
| `SPACING` | `1.2` | Gap between drawings, as a multiple of drawing width. |
| `AUTO_SELECT` | `True` | With nothing selected, use all model objects instead of prompting. |
| `CLEAR_PREVIOUS` | `True` | Delete objects on `LineArt::*` layers before drawing. |
| `DEBUG` | `False` | Print segment counts per type and bake discarded lines to `LineArt::Debug_Discarded`. |

## How lines are chosen

Make2D labels each visible segment with a silhouette type. The script maps them as follows:

| Make2D type | Meaning | Drawn as |
|---|---|---|
| `Tangent`, `Projecting`, `TangentProjects` | Outline of a curved surface (e.g. the sides of a cylinder) | Outline |
| `Crease` | Sharp edge on the silhouette | Outline |
| `Boundary` | Naked edge of an open surface | Outline |
| `NonSilhouetteCrease` | Sharp edge inside the shape | Detail |
| `NonSilhouetteTangent` | Smooth edge | Detail if `TANGENT_EDGES`, else dropped |
| `NonSilhouetteSeam`, `SectionCut` | Surface seams, clipping | Never drawn |

The script then joins the segments into curves and drops fragments below the
length thresholds. It also removes curves that lie along a longer curve, which
happens where two touching parts share an edge. The view frustum is widened to
fit the whole selection, so a small Rhino window never clips the drawing; the
camera position and direction are kept.

Turn on `DEBUG` to see what was dropped and why. The type counts go to the
command line, and the discarded lines appear on `LineArt::Debug_Discarded`.

## Development tools (`tools/`)

These are helpers for running scripts in a live Rhino from WSL or a terminal
via the `rhinocode` CLI. In Rhino, run `StartScriptServer` first.

| Tool | Purpose |
|---|---|
| `rhino_run.sh <script.py>` | Run a script in the live Rhino and print its output and any traceback. |
| `model_info.py` | Units, tolerances, objects per layer, named views and blocks. |
| `rasterize.py` | Render the `LineArt::*` curves to PNG without touching any viewport. In `la_debug.png`, discarded lines are colored by reason. |
| `dupcheck.py` | Report overlapping or duplicate output curves. |
| `blocktest.py` | Regression test: the same geometry, drawn flat and as rotated nested blocks in a headless document, must give the same drawing. |

Typical loop:

```sh
tools/rhino_run.sh manual_lineart.py   # draw (set DEBUG = True for counts)
tools/rhino_run.sh tools/rasterize.py  # PNGs in the work folder
tools/rhino_run.sh tools/dupcheck.py
```

Two Rhino 9.1 quirks that `rhino_run.sh` works around:
- `rhinocode script <path>` exits 0 but runs nothing, so the tool uses
  `rhinocode command "_-RunPythonScript ..."` instead.
- `print` output only appears in Rhino's command history, so a small runner
  captures it to a log file.

Environment overrides:
- `RHINOCODE`: path to `RhinoCode.exe`.
- `LINEART_WORKDIR`: Windows-side work folder. The default is `%TEMP%\rhino3d_lineart`.

## Roadmap

- Export each `MAN_*` view to its own SVG/PDF in `out/`.
- Exploded views: offset parts along a vector before computing.
- Package as a Rhino plugin command (`ManualLineArt`).

## License

[MIT](LICENSE)
