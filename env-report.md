# Environment Report — pfa-week01

## Agent path

**Claude** (Claude Pro, chat). I used it to generate and iterate on the Python code, then tested every version myself in Maya.

## My setup

|||
|-|-|
|OS|Windows 11|
|Machine|ASUS ROG laptop (i9-14900HX, 16 GB RAM, RTX 4060)|
|Maya|Maya **2025**|
|Python (system)|Python 3.14.8|
|Shell|PowerShell|

## What I installed

* **Autodesk Maya 2025**, which also provides `mayapy`, Maya's bundled Python interpreter
* **Python 3** for Windows, so that `python3 yourtool.py` works from PowerShell
* No pip packages. The tool uses only the Python standard library, so it runs on any Maya without extra setup.

## Workflow

1. I described the tool to Claude: spawn random objects and randomize their colour, size and shape, with a GUI to adjust the parameters.
2. I tested each generated version in Maya's Script Editor and fed errors and changes back to Claude.
3. I added the command-line path and the bootstrap so the tool also runs from PowerShell.
4. I recorded the demo (see the README).

## What broke

**I couldn't get PowerShell to drive Maya.** Generating the Python itself went smoothly, but I wanted to run the script from PowerShell, the way we did in class, and have it act inside Maya. I kept revising my prompts and the PowerShell commands, and every attempt failed.

**Why it failed:** the `python` that PowerShell runs is ordinary system Python, and it has no `maya` module. Maya's Python API only exists inside Maya's own interpreter (`mayapy`) or inside the running Maya application. So no PowerShell command that calls plain `python` can reach Maya, however the prompt is worded. I was asking the wrong interpreter to do the job.

## How I fixed it

I built the fix into the script itself, so PowerShell only ever needs one command:

1. **Bootstrap to `mayapy`.** The script tries `import maya.cmds`. If that fails, it knows it's running under plain Python. It then finds `mayapy` (checking `MAYA\_LOCATION`, then the standard install paths for Maya 2022–2026) and re-runs itself there with the same arguments. An environment variable (`PFA\_BOOTSTRAPPED`) stops it from relaunching forever if something goes wrong.
2. **Headless mode.** Under `mayapy`, the script calls `maya.standalone.initialize()`, does the work, and saves a `.ma` file that I can open in Maya.
3. **GUI mode (`--gui`).** The script launches the full Maya application with `maya -command "python(...)"`, which opens the tool window as soon as Maya finishes loading.
4. **Windows path bug (found during revision).** The first `--gui` version would break on Windows because the folder path `C:\\Users\\...` was inserted into a Python string, where `\\U` is read as an escape code. It also hard-coded the module name. I now convert the path to forward slashes and read the module name from the file name.

Result: `python3 yourtool.py --gui` from PowerShell opens Maya with the tool window, and `python3 yourtool.py` with no flags runs headless and saves the result.

## What I learned

* Maya's Python is separate from system Python, and that explains almost every "it works in the Script Editor but not in the terminal" problem.
* When prompting doesn't fix something after several tries, the problem is usually the setup, not the wording. Asking *why* something fails got me further than rewording the request.
* Keeping every tunable value at the top of the file, and grouping everything the tool creates, makes it safe for other people to use.

