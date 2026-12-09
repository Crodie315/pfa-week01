# pfa-week01 — Maya Random Object Tool

A Python tool for Autodesk Maya that finds every mesh in the scene, or spawns new primitives, and randomizes each object's **size, colour and shape**. You can drive it from a GUI window inside Maya or from the terminal. A fixed seed makes every result reproducible.

**Demo video:** https://youtu.be/oC36d3C6u4M
**Environment report:** see [`env-report.md`](env-report.md)

## Files

| File | What it is |
|---|---|
| `yourtool.py` | The tool, which is the file you run |
| `yourtool_annotated.py` | The same code with a NOTE block after every section explaining what it does and why |
| `env-report.md` | Agent path, what I installed, what broke and how I fixed it |

## Requirements

- Autodesk Maya 2022–2026 (Windows, macOS or Linux)
- Python 3 on your PATH, but **only** for the `python3 yourtool.py` route. The tool itself runs on Maya's bundled Python and uses only the standard library, so you don't need to `pip install` anything.
- If Maya is installed somewhere non-standard, set `MAYA_LOCATION` to the Maya install folder, for example `C:\Program Files\Autodesk\Maya2025`.

## How to run

### Option A: inside Maya (easiest)

1. Open Maya.
2. Open **Windows → General Editors → Script Editor**, then the **Python** tab.
3. **File → Load Script…**, choose `yourtool.py`, then press **Ctrl+Enter** to execute.
4. The **PFA Randomizer** window opens. Set the sliders and click **Spawn + Randomize**, or click **Randomize objects already in the scene**.
5. Press **5** in the viewport to see the colours.

### Option B: from a terminal, with the GUI

PowerShell on Windows, or Terminal on macOS/Linux. Run these from the repo folder:

```powershell
cd path\to\pfa-week01
python3 yourtool.py --gui
```

This finds and launches Maya and opens the tool window automatically once Maya has loaded. On Windows, use `python` or `py` if `python3` isn't recognised.

### Option C: from a terminal, with no GUI (headless)

```powershell
python3 yourtool.py --count 10 --seed 42 --random-color
```

Plain `python3` can't import Maya, so the script detects this and **re-launches itself under Maya's own `mayapy`** (the bootstrap). It then runs the randomizer and saves the result as `randomized_output.ma`. Open that file in Maya to see it.

To randomize an existing scene instead of spawning new objects:

```powershell
python3 yourtool.py --scene myScene.ma --existing --method deformer --save myScene_random.ma
```

## Options

| Flag | Default | Meaning |
|---|---|---|
| `--gui` | off | Launch Maya and open the tool window |
| `--seed N` | `1234` | Random seed. The same seed gives the same result. `0` means truly random |
| `--count N` | `6` | How many objects to spawn |
| `--radius R` | `12.0` | Spawn objects within this radius |
| `--size MIN MAX` | `0.4 2.2` | Per-axis scale range |
| `--color R G B` | `0.9 0.35 0.2` | Base colour (0–1) used when random colour is off |
| `--random-color` | off | Give every object its own random colour |
| `--method` | `deformer` | Shape change: `deformer` (random bend, twist, squash, wave or flare), `noise` (vertex jitter) or `none` |
| `--scene FILE` | none | Open this `.ma`/`.mb` before randomizing |
| `--existing` | off | Randomize meshes already in the scene instead of spawning |
| `--save FILE` | `randomized_output.ma` when headless | Where to save the result |

## What you should see

Each run prints a log line per object. The format looks like this, but the values below are only illustrative:

```
[config] seed=1234  count=6  scale=(0.4, 2.2)  radius=12.0  method=deformer
[spawn] created 6 object(s) within radius 12.0
[scan] processing 6 object(s)
  pCube1    scale=(1.73, 0.62, 1.10)  rgb=(0.95, 0.40, 0.24)  shape=twist.endAngle=88.12
  ...
[done] randomized 6 object(s)
```

Running again with the same seed gives exactly the same numbers. To undo, click **Delete objects this tool made**. It removes only the `pfa_spawned` group and leaves the rest of your scene alone.

## Troubleshooting

| Message | Fix |
|---|---|
| `could not find Maya's Python (mayapy)` | Set `MAYA_LOCATION` to your Maya folder, or use Option A |
| `python3` is not recognised (Windows) | Use `python yourtool.py` or `py yourtool.py` |
| Objects look grey | Press **5** in the viewport to turn on shaded/colour display |
