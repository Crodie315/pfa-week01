#!/usr/bin/env python3
"""pfa-week01 - spawn random objects in Maya and randomize their colour, size and shape, with a GUI."""

# NOTE - The shebang line tells Mac/Linux "run me with python3" so the file can be executed
# directly. Windows ignores it, but it costs nothing and is the conventional first line of a
# runnable script. The docstring below it is the file's one-sentence summary: anyone who opens
# the file, or calls help() on it, learns what it does without reading any code.

# --- Imports: standard library only, because Maya cannot pip-install extra packages by default ---
import os
import sys
import random
import colorsys
import platform
import argparse
import subprocess

# NOTE - Every one of these ships with Python itself, which is the whole point. Maya bundles its
# own Python interpreter and installing extra packages into it is awkward and often blocked on
# lab machines, so a tool that imports nothing external will run on any Maya, anywhere, with no
# setup. os/sys/platform find files and tell me which OS I'm on, random does the randomizing,
# colorsys converts colours, argparse reads command-line flags, subprocess launches Maya.

# ----------------------------------------------------------------------------
# CONFIG - defaults; the GUI sliders override these at runtime
# ----------------------------------------------------------------------------

SEED = 1234                    # fixed seed: same seed -> exact same result every run (0 = truly random)
OBJECT_COUNT = 6               # how many objects to spawn
SCALE_RANGE = (0.4, 2.2)       # each axis gets its own random multiplier inside this range
SPREAD_RADIUS = 12.0           # objects spawn at random positions inside this radius
BASE_COLOR = (0.9, 0.35, 0.2)  # colour used when "random colour per object" is switched off
RANDOM_COLOR = True            # give every object its own random colour instead of BASE_COLOR
SHAPE_METHOD = "deformer"      # "deformer" = random nonLinear deformer, "noise" = jitter vertices, "none" = size only
NOISE_AMOUNT = 0.12            # max per-vertex offset in scene units when the method is "noise"
NOISE_VERT_LIMIT = 2000        # skip vertex noise on meshes denser than this so the tool stays fast
SPAWN_GROUP = "pfa_spawned"    # everything the tool creates goes under this group so it is easy to delete
WINDOW_NAME = "pfaRandomizerWin"
MAYA_YEARS = ("2026", "2025", "2024", "2023", "2022")   # newest first, used to locate maya / mayapy

# NOTE - Every number a human might want to change lives here, at the top, instead of being
# buried inside a function. This is the single most useful habit in tool-writing: someone can
# retune the tool without understanding any of the code below. SEED is the important one for this
# assignment - a fixed seed makes the "random" result repeatable, which is what lets me prove
# reproducibility on camera. SPAWN_GROUP matters too: naming the group means the tool can clean up
# exactly what it made and never touch the artist's own objects.

# one deformer type -> (driving attribute, min value, max value)
DEFORMERS = {
    "bend":   ("curvature", -90.0, 90.0),
    "twist":  ("endAngle", -180.0, 180.0),
    "squash": ("factor", -0.6, 0.9),
    "wave":   ("amplitude", -0.35, 0.35),
    "flare":  ("curve", -1.0, 1.0),
}

# NOTE - Each Maya deformer has a differently-named attribute that controls its strength (bend
# uses "curvature", twist uses "endAngle", and so on). Rather than writing five separate if-blocks,
# I store that knowledge as data. The code that uses it stays one generic function, and adding a
# sixth deformer later means adding one line here and changing nothing else. Table-driven code
# like this is shorter, easier to read, and much easier to extend.

cmds = None      # filled in by start_maya() once Maya is actually available
UI = {}          # maps a control nickname -> the control name Maya gives back

# NOTE - cmds starts as None on purpose. Importing maya.cmds at the top of the file would crash
# the moment plain Python opened it, and I need this file to survive being run by a non-Maya
# interpreter so it can relaunch itself. So the import is deferred until Maya is confirmed present.
# UI is a dictionary because Maya returns a generated name string for every control you create;
# storing them under readable keys ("count", "radius") keeps the rest of the code legible.


# ----------------------------------------------------------------------------
# BOOTSTRAP - makes `python3 yourtool.py` work even though plain python3 has no Maya
# ----------------------------------------------------------------------------

# Look in the usual install locations (and $MAYA_LOCATION) for one of Maya's executables.
def find_maya_binary(name="mayapy"):
    candidates = []
    location = os.environ.get("MAYA_LOCATION")
    if location:
        candidates += [os.path.join(location, "bin", name),
                       os.path.join(location, "bin", name + ".exe")]
    system = platform.system()
    for year in MAYA_YEARS:
        if system == "Darwin":
            candidates.append("/Applications/Autodesk/maya%s/Maya.app/Contents/bin/%s" % (year, name))
        elif system == "Windows":
            candidates.append(r"C:\Program Files\Autodesk\Maya%s\bin\%s.exe" % (year, name))
        else:
            candidates.append("/usr/autodesk/maya%s/bin/%s" % (year, name))
    return next((path for path in candidates if os.path.isfile(path)), None)

# NOTE - Maya installs to a different place on every operating system and every version year, so
# the tool has to go looking. It checks the MAYA_LOCATION environment variable first (that's the
# official override, and the escape hatch for anyone with a non-standard install), then walks the
# standard paths newest-version-first. The point is that the user never has to type a path. The
# same function finds either executable - "mayapy" (Python only) or "maya" (the full application) -
# because the paths are identical apart from the filename.


# Start the full Maya application and tell it to open this tool's window as soon as it finishes loading.
def launch_maya_gui():
    maya_app = find_maya_binary("maya")
    if not maya_app:
        sys.exit("ERROR: could not find the Maya application. Set MAYA_LOCATION, or open Maya yourself "
                 "and paste this file into the Script Editor.")
    # forward slashes: a Windows path like C:\Users would otherwise break the Python string below
    folder = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
    module = os.path.splitext(os.path.basename(__file__))[0]    # works whatever this file is named
    startup = "python(\"import sys; sys.path.insert(0, '%s'); import %s; %s.show_ui()\")" % (folder, module, module)
    print("[gui] launching %s (this takes a moment)" % maya_app)
    sys.exit(subprocess.call([maya_app, "-command", startup]))

# NOTE - Maya accepts a "-command" flag that runs a MEL command at startup, and MEL has a python()
# function, so I can nest a line of Python inside a line of MEL and have Maya open my window the
# moment it finishes loading. This is the one-command "give me the tool" path. The error message
# is deliberately actionable: it tells the user the two ways to fix it rather than just failing.
# Note the failure is sys.exit with a message, not a raised exception - a user running this from a
# terminal wants a sentence, not a traceback. The module name is read from __file__ instead of being
# hard-coded, so the same code works as yourtool.py or yourtool_annotated.py, and the folder path is
# converted to forward slashes because "C:\Users\..." inside a Python string is an escape-code error.


# If `maya` cannot be imported we are running under plain python3, so re-run this same file under mayapy.
def relaunch_under_mayapy():
    if os.environ.get("PFA_BOOTSTRAPPED"):          # already relaunched once, do not loop forever
        return
    try:
        import maya.cmds  # noqa: F401
        return                                      # Maya is importable, nothing to do
    except ImportError:
        pass
    mayapy = find_maya_binary("mayapy")
    if not mayapy:
        sys.exit("ERROR: could not find Maya's Python (mayapy). Set MAYA_LOCATION, or run this file "
                 "from Maya's Script Editor instead.")
    print("[bootstrap] no Maya in this interpreter - relaunching with: %s" % mayapy)
    env = dict(os.environ, PFA_BOOTSTRAPPED="1")
    sys.exit(subprocess.call([mayapy, os.path.abspath(__file__)] + sys.argv[1:], env=env))

# NOTE - This function exists for one reason: the assignment says the tool must run with
# `python3 yourtool.py`, but ordinary Python cannot import Maya. So the script detects that it is
# in the wrong interpreter and restarts itself in the right one, passing along every argument it
# was given. The PFA_BOOTSTRAPPED environment variable is the safety catch - without it, a broken
# mayapy could relaunch the script forever in an infinite loop. Trying the import and catching
# ImportError is the honest test: it asks "can I actually use Maya?" rather than guessing from the
# interpreter's filename.


# Start Maya headlessly when we are inside mayapy; do nothing when we are already inside the Maya GUI.
def start_maya():
    global cmds
    if cmds is not None:                            # already started, don't initialize twice
        return cmds
    if "mayapy" in os.path.basename(sys.executable).lower():
        import maya.standalone
        maya.standalone.initialize(name="python")
        print("[maya] standalone session initialized")
    import maya.cmds as maya_cmds
    cmds = maya_cmds
    return cmds

# NOTE - mayapy gives you Maya's Python but not a running Maya - commands would fail until
# maya.standalone.initialize() boots the engine. Inside the real Maya application that engine is
# already running and calling initialize() again would be wrong, so the function checks which
# interpreter it is in and only initializes when needed. The "if cmds is not None" guard at the top
# makes the function safe to call repeatedly, which matters because several entry points call it
# and none of them should have to know whether another one already did.


# True only when Maya's interface is on screen, which is the only place windows and sliders can exist.
def in_maya_gui():
    try:
        return not cmds.about(batch=True)
    except Exception:
        return False

# NOTE - This single line decides the whole shape of the run: window, or text log. Maya reports
# batch mode through cmds.about(batch=True), and "not batch" means the interface is on screen.
# It matters because cmds.window() throws an error in batch mode - building a GUI where no GUI can
# exist is the most common way a Maya tool crashes when someone runs it from a terminal. The
# try/except returns False on any failure, so an unexpected problem produces the text path rather
# than an exception.


# ----------------------------------------------------------------------------
# SCENE HELPERS
# ----------------------------------------------------------------------------

# Find every renderable mesh in the scene and return its transform node, sorted so runs are reproducible.
def list_mesh_transforms():
    shapes = cmds.ls(type="mesh", long=True, noIntermediate=True) or []
    transforms = set()
    for shape in shapes:
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        transforms.update(parents)
    return sorted(transforms)

# NOTE - Three details do real work here. Maya splits every object into a shape node (the geometry)
# and a transform node (its position/rotation/scale), and you scale the transform, not the shape -
# so I find the meshes and then step up to their parents. "noIntermediate=True" skips the hidden
# history shapes Maya leaves behind after modelling operations, which would otherwise be counted
# and randomized as if they were real objects. And sorted() is what makes the fixed seed actually
# work: Maya returns objects in no guaranteed order, so without sorting the same seed would hand
# different random values to different objects on each run, and nothing would be reproducible.


# Create `count` primitives at random positions inside `radius` and park them under one group.
def spawn_objects(count, radius, rng):
    makers = [cmds.polyCube, cmds.polySphere, cmds.polyCylinder,
              cmds.polyCone, cmds.polyTorus, cmds.polyPyramid]
    if not cmds.objExists(SPAWN_GROUP):
        cmds.group(empty=True, name=SPAWN_GROUP)
    made = []
    for _ in range(count):
        node = rng.choice(makers)()[0]
        cmds.move(rng.uniform(-radius, radius), rng.uniform(0.0, radius * 0.4),
                  rng.uniform(-radius, radius), node)
        cmds.rotate(rng.uniform(0, 360), rng.uniform(0, 360), rng.uniform(0, 360), node)
        made.append(node)
    parented = cmds.parent(made, SPAWN_GROUP)       # returns the new (possibly renamed) node names
    print("[spawn] created %d object(s) within radius %.1f" % (count, radius))
    return cmds.ls(parented, long=True)

# NOTE - "makers" is a list of functions, not a list of names, so rng.choice() picks a creation
# command and the "()" right after it calls the one that was picked. That gives variety in object
# type for free. Placement is random in X and Z but only upward in Y (radius * 0.4), so objects
# scatter across the ground instead of floating below it. Everything goes into one named group so
# the delete button later can remove exactly what this tool made and nothing else - that is the
# difference between a tool an artist will trust and one they won't. The function returns the names
# that cmds.parent() hands back rather than the originals, because parenting can rename a node if
# there is a name clash, and using a stale name afterwards would fail.


# Delete everything this tool has spawned, leaving the rest of the scene untouched.
def delete_spawned():
    if cmds.objExists(SPAWN_GROUP):
        cmds.delete(SPAWN_GROUP)
        print("[clean] deleted the '%s' group" % SPAWN_GROUP)
    else:
        print("[clean] nothing to delete")

# NOTE - The payoff for having grouped everything. Deleting one group removes all its children,
# so undoing a messy experiment is one click. The objExists() check means pressing the button
# twice prints a harmless message instead of raising an error - a tool should never punish a
# user for clicking something that has nothing to do.


# ----------------------------------------------------------------------------
# RANDOMIZERS
# ----------------------------------------------------------------------------

# Set an absolute random scale on each axis (absolute, not relative, so the same seed always gives the same size).
def randomize_size(obj, rng, scale_range):
    low, high = scale_range
    values = (rng.uniform(low, high), rng.uniform(low, high), rng.uniform(low, high))
    for axis, value in zip("XYZ", values):
        cmds.setAttr("%s.scale%s" % (obj, axis), value)
    return values

# NOTE - Three separate uniform() calls, one per axis, is what makes objects stretch and squash
# instead of just growing uniformly - it is the difference between "bigger" and "different shape".
# setAttr writes an absolute value rather than multiplying the existing one, which is deliberate:
# running the tool twice with the same seed gives the same sizes, whereas relative scaling would
# compound and drift further every run. The function returns the values so the caller can log them.


# Make a fresh lambert material of the given colour and assign it to just this one object.
def apply_color(obj, rgb):
    shader = cmds.shadingNode("lambert", asShader=True, name="pfaMat#")
    cmds.setAttr(shader + ".color", rgb[0], rgb[1], rgb[2], type="double3")
    shading_group = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=shader + "SG")
    cmds.connectAttr(shader + ".outColor", shading_group + ".surfaceShader", force=True)
    cmds.sets(obj, edit=True, forceElement=shading_group)
    return rgb

# NOTE - Colour in Maya is not a property of the object; it comes from a material, and a material
# reaches an object through a shading group. So colouring one cube takes four steps: make a lambert
# shader, set its colour, make a shading group, wire the shader into it, then put the object in that
# group. The "#" in the name "pfaMat#" tells Maya to auto-number it (pfaMat1, pfaMat2, ...) so
# nothing collides. This is also the weakest part of the tool and worth saying so: one material per
# object means fifty objects leave fifty shaders in the Hypershade. A production version would
# reuse one material per colour.


# Pick a bright, well-separated colour by randomizing hue only, which looks better than three random channels.
def random_color(rng):
    return colorsys.hsv_to_rgb(rng.random(), 0.75, 0.95)

# NOTE - A deliberate design decision, not just convenience. Randomizing red, green and blue
# independently produces muddy browns and greys roughly half the time, because most random RGB
# triples are desaturated. Randomizing only the hue while holding saturation and value fixed walks
# around the colour wheel, so every result is bright and clearly distinct from the others. One line,
# but it is the difference between a screenshot that reads well and one that looks like mud.


# Attach one randomly chosen nonLinear deformer and dial its main attribute to a random value.
def randomize_shape_deformer(obj, rng):
    kind = rng.choice(sorted(DEFORMERS))
    attribute, low, high = DEFORMERS[kind]
    value = rng.uniform(low, high)
    deformer_node = cmds.nonLinear(obj, type=kind)[0]
    cmds.setAttr("%s.%s" % (deformer_node, attribute), value)
    return "%s.%s=%.2f" % (kind, attribute, value)

# NOTE - This is the tool's answer to "randomize the shape", and the reason I chose deformers over
# the alternatives: replacing objects with different primitives would destroy the artist's models
# and their materials, and moving vertices is destructive and slow on dense meshes, whereas a
# deformer works on any mesh regardless of its topology, is non-destructive, and can be deleted or
# dialled back afterwards. sorted(DEFORMERS) matters for the same reason sorting mattered earlier -
# Python dictionaries would otherwise let the choice depend on insertion order, which would quietly
# break reproducibility. The returned string is what appears in the log.


# Push every vertex a small random distance so the silhouette gets lumpy without changing topology.
def randomize_shape_noise(obj, rng):
    vertex_count = cmds.polyEvaluate(obj, vertex=True)
    if not isinstance(vertex_count, int) or vertex_count > NOISE_VERT_LIMIT:
        return "noise skipped (%s verts, limit %d)" % (vertex_count, NOISE_VERT_LIMIT)
    for index in range(vertex_count):
        offset = [rng.uniform(-NOISE_AMOUNT, NOISE_AMOUNT) for _ in range(3)]
        cmds.move(offset[0], offset[1], offset[2], "%s.vtx[%d]" % (obj, index),
                  relative=True, objectSpace=True)
    return "noise on %d verts (+/-%.3f)" % (vertex_count, NOISE_AMOUNT)

# NOTE - The alternative shape method, kept as an option so I can show both approaches. It moves
# every vertex a little, which roughens the surface without adding or removing any geometry. The
# guard at the top is the important line: this is one Maya command per vertex, so a 50,000-vertex
# mesh would mean 50,000 commands and a frozen Maya. Rather than hang, it skips and says why.
# Knowing the slow path and refusing to take it is part of writing a tool other people can use.
# "objectSpace=True" means the offsets follow the object's own orientation rather than the world's.


# Run whichever shape method was chosen in the GUI or on the command line.
def randomize_shape(obj, rng, method):
    if method == "noise":
        return randomize_shape_noise(obj, rng)
    if method == "none":
        return "unchanged"
    return randomize_shape_deformer(obj, rng)

# NOTE - A dispatcher: it turns a word from a slider or a command-line flag into the right function
# call. Its value is that every caller says randomize_shape(...) and no caller needs to know the
# methods exist. Adding a fourth method later means one line here and nothing else changes.


# The one function that does the real work: size + colour + shape for every object, with a log line each.
def randomize_objects(objects, rng, scale_range, method, color, use_random_color):
    print("[scan] processing %d object(s)" % len(objects))
    for obj in objects:
        scale = randomize_size(obj, rng, scale_range)
        rgb = apply_color(obj, random_color(rng) if use_random_color else color)
        shape = randomize_shape(obj, rng, method)
        print("  %-26s scale=(%.2f, %.2f, %.2f)  rgb=(%.2f, %.2f, %.2f)  shape=%s"
              % (obj.split("|")[-1], scale[0], scale[1], scale[2], rgb[0], rgb[1], rgb[2], shape))
    print("[done] randomized %d object(s)" % len(objects))

# NOTE - The heart of the tool, and notice it is six lines, because all the difficulty was pushed
# into the small functions above. It takes a list of objects and settings and does not care where
# they came from - the GUI buttons and the command line both call this same function, so there is
# only one copy of the actual behaviour to get right or to debug. The per-object print is required
# by the assignment ("print a clear log of what changed"), and the "%-26s" pads names to a fixed
# width so the columns line up and the log is readable on camera. Passing rng in, rather than
# creating one inside, is what keeps the whole sequence reproducible from a single seed.


# ----------------------------------------------------------------------------
# GUI - only usable inside the Maya interface, since batch Maya has no windows
# ----------------------------------------------------------------------------

# Build and show the tool window with sliders for quantity, size, spread and colour.
def show_ui():
    start_maya()
    if not in_maya_gui():
        print("[gui] no Maya interface available - running the command-line path instead")
        return main()
    if cmds.window(WINDOW_NAME, exists=True):       # close an older copy so we never stack windows
        cmds.deleteUI(WINDOW_NAME, window=True)
    cmds.window(WINDOW_NAME, title="PFA Randomizer", widthHeight=(430, 360), sizeable=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=5, columnOffset=("both", 10))
    cmds.separator(height=8, style="none")
    cmds.text(label="Spawn objects and randomize colour, size and shape", align="left")
    cmds.separator(height=10, style="in")
    UI["count"] = cmds.intSliderGrp(label="Quantity", field=True, minValue=1, maxValue=60, value=OBJECT_COUNT)
    UI["smin"] = cmds.floatSliderGrp(label="Min size", field=True, precision=2, minValue=0.05, maxValue=5.0, value=SCALE_RANGE[0])
    UI["smax"] = cmds.floatSliderGrp(label="Max size", field=True, precision=2, minValue=0.05, maxValue=5.0, value=SCALE_RANGE[1])
    UI["radius"] = cmds.floatSliderGrp(label="Spread radius", field=True, precision=1, minValue=0.0, maxValue=60.0, value=SPREAD_RADIUS)
    cmds.separator(height=10, style="in")
    UI["color"] = cmds.colorSliderGrp(label="Colour", rgb=BASE_COLOR)
    UI["randcolor"] = cmds.checkBox(label="Random colour per object (ignores the swatch above)", value=RANDOM_COLOR)
    cmds.separator(height=10, style="in")
    UI["method"] = cmds.radioButtonGrp(label="Shape", numberOfRadioButtons=3,
                                       labelArray3=("deformer", "noise", "none"), select=1)
    UI["fixed"] = cmds.checkBox(label="Use fixed seed (reproducible)", value=True)
    UI["seed"] = cmds.intFieldGrp(label="Seed", value1=SEED)
    cmds.separator(height=12, style="in")
    cmds.button(label="Spawn + Randomize", height=38, command=lambda *_: on_spawn())
    cmds.button(label="Randomize objects already in the scene", height=28, command=lambda *_: on_randomize_existing())
    cmds.button(label="Delete objects this tool made", height=28, command=lambda *_: delete_spawned())
    cmds.separator(height=8, style="none")
    cmds.showWindow(WINDOW_NAME)
    print("[gui] window opened - press 5 in the viewport to see the colours")

# NOTE - The window is what turns a script into a tool: someone who cannot read Python can still
# use it. Building it is just listing controls in order inside a columnLayout, since Maya stacks
# them automatically. The deleteUI check at the top is a standard Maya idiom - without it, running
# the script twice leaves two windows open and the second one's controls silently overwrite the
# first's in the UI dictionary. The slider ranges are themselves a design choice: capping Quantity
# at 60 stops anyone accidentally asking for 10,000 objects and freezing Maya. Every button's
# command is a lambda so the function is called when the button is clicked, not while the window
# is being built - passing on_spawn() directly, with brackets, would run it immediately, which is
# the single most common mistake in Maya UI code.


# Read every control once and hand back a plain dictionary, so the button callbacks stay short.
def read_ui():
    low = cmds.floatSliderGrp(UI["smin"], query=True, value=True)
    high = cmds.floatSliderGrp(UI["smax"], query=True, value=True)
    use_fixed = cmds.checkBox(UI["fixed"], query=True, value=True)
    return {
        "count": cmds.intSliderGrp(UI["count"], query=True, value=True),
        "scale_range": (min(low, high), max(low, high)),     # guard against min being dragged above max
        "radius": cmds.floatSliderGrp(UI["radius"], query=True, value=True),
        "color": tuple(cmds.colorSliderGrp(UI["color"], query=True, rgbValue=True)),
        "random_color": cmds.checkBox(UI["randcolor"], query=True, value=True),
        "method": ("deformer", "noise", "none")[cmds.radioButtonGrp(UI["method"], query=True, select=True) - 1],
        "seed": cmds.intFieldGrp(UI["seed"], query=True, value1=True) if use_fixed else 0,
    }

# NOTE - Every Maya control is read by calling the same command again with query=True, which is
# verbose. Collecting all of that in one place means the button functions below are three lines
# each instead of ten, and there is exactly one place to look when a control is read wrongly.
# The min/max line is a small but real piece of defensive design: a user can drag Min above Max,
# and without that swap the tool would ask for a random number in an impossible range. The radio
# button returns 1, 2 or 3, so subtracting 1 turns it into a list index and back into a word.


# "Spawn + Randomize" button: make new objects with the slider settings, then randomize only those.
def on_spawn():
    opts = read_ui()
    rng = random.Random(opts["seed"]) if opts["seed"] else random.Random()
    print("[config] seed=%s  count=%d  scale=%s  radius=%.1f  method=%s"
          % (opts["seed"] or "random", opts["count"], opts["scale_range"], opts["radius"], opts["method"]))
    objects = spawn_objects(opts["count"], opts["radius"], rng)
    randomize_objects(objects, rng, opts["scale_range"], opts["method"], opts["color"], opts["random_color"])

# NOTE - random.Random(seed) creates a private random generator rather than using Python's global
# one. That matters: anything else running in Maya that also uses random would otherwise interfere
# with my sequence and break reproducibility. A seed of 0 means "unchecked", so the code falls back
# to random.Random() with no seed, which seeds itself from the clock and is genuinely different
# every time. Printing the config line before doing the work means the log records exactly which
# settings produced the result - which is what makes the log evidence rather than decoration.


# "Randomize existing" button: leave the scene contents alone but re-randomize everything already in it.
def on_randomize_existing():
    opts = read_ui()
    rng = random.Random(opts["seed"]) if opts["seed"] else random.Random()
    randomize_objects(list_mesh_transforms(), rng, opts["scale_range"],
                      opts["method"], opts["color"], opts["random_color"])

# NOTE - The assignment's actual requirement is "detect all mesh objects in the current scene and
# randomize them", which is this button - the spawn button is really a convenience for testing and
# demoing. Same settings, same worker function, different source of objects: proof that separating
# "where do the objects come from" from "what do I do to them" was the right structure.


# ----------------------------------------------------------------------------
# COMMAND LINE - the headless path, so `python3 yourtool.py` still works
# ----------------------------------------------------------------------------

# Argument parser so every GUI setting also has a terminal equivalent.
def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Spawn and randomize objects in a Maya scene.")
    parser.add_argument("--gui", action="store_true", help="launch the Maya application and open the tool window")
    parser.add_argument("--seed", type=int, default=SEED, help="random seed; 0 means truly random")
    parser.add_argument("--count", type=int, default=OBJECT_COUNT, help="how many objects to spawn")
    parser.add_argument("--radius", type=float, default=SPREAD_RADIUS, help="spawn objects within this radius")
    parser.add_argument("--size", type=float, nargs=2, default=list(SCALE_RANGE), metavar=("MIN", "MAX"), help="scale range")
    parser.add_argument("--color", type=float, nargs=3, default=list(BASE_COLOR), metavar=("R", "G", "B"), help="colour 0-1")
    parser.add_argument("--random-color", action="store_true", help="give every object its own random colour")
    parser.add_argument("--method", choices=("deformer", "noise", "none"), default=SHAPE_METHOD, help="shape method")
    parser.add_argument("--scene", default=None, help="optional .ma/.mb file to open before randomizing")
    parser.add_argument("--existing", action="store_true", help="randomize what is already in the scene instead of spawning")
    parser.add_argument("--save", default=None, help="where to save the result (headless runs default to randomized_output.ma)")
    return parser.parse_args(argv)

# NOTE - Every slider in the window has a flag here, so the tool is equally usable by a person
# clicking and by a script calling it - which is what makes it automatable, for a render farm or a
# batch job over many scene files. argparse also gives "--help" for free, and rejects bad input
# ("--method spiral") with a clear message instead of failing deep inside Maya. The "choices"
# argument is doing that validation. Every default points back at a CONFIG constant, so there is
# still only one place to change a default value.


# ----------------------------------------------------------------------------
# MAIN
# ----------------------------------------------------------------------------

# Headless run: open a scene if asked, spawn or reuse objects, randomize them, save the result.
def main(argv=None):
    args = parse_args(argv)
    start_maya()

    rng = random.Random(args.seed) if args.seed else random.Random()
    print("[config] seed=%s  count=%d  scale=%s  radius=%.1f  method=%s"
          % (args.seed or "random", args.count, tuple(args.size), args.radius, args.method))

    if args.scene:
        cmds.file(args.scene, open=True, force=True)
        print("[scene] opened %s" % args.scene)

    if args.existing:
        objects = list_mesh_transforms()
    else:
        objects = spawn_objects(args.count, args.radius, rng)

    randomize_objects(objects, rng, (min(args.size), max(args.size)),
                      args.method, tuple(args.color), args.random_color)

    headless = "mayapy" in os.path.basename(sys.executable).lower()
    save_path = args.save or ("randomized_output.ma" if headless else None)
    if save_path:
        cmds.file(rename=os.path.abspath(save_path))
        cmds.file(save=True, type="mayaAscii", force=True)
        print("[save] wrote %s  (open this in Maya to see the result)" % os.path.abspath(save_path))

# NOTE - The terminal version of on_spawn(), reading flags instead of sliders but calling the same
# worker function. The save at the end is what makes a headless run useful at all: a batch Maya has
# no window, so without writing a file the work would vanish when the process exits. It saves as
# mayaAscii (.ma) rather than binary because .ma is plain text, so it diffs in git and can be
# inspected in a text editor - a reasonable default for coursework. The save only happens
# automatically in headless mode, because overwriting a file while someone is working in the GUI
# would be rude.


# Entry point: launch the GUI if asked, show the window when Maya is on screen, otherwise run headless.
if __name__ == "__main__":
    if "--gui" in sys.argv:
        launch_maya_gui()
    relaunch_under_mayapy()
    start_maya()
    show_ui() if in_maya_gui() else main()

# NOTE - "if __name__ == '__main__'" means this block runs only when the file is executed directly,
# not when it is imported as a module - which is exactly why "import yourtool" from the Script
# Editor or over the command port loads the functions without spawning anything. The four lines are
# the whole decision tree in order: asked for the GUI, so launch Maya; wrong interpreter, so
# relaunch; connect to Maya; then window if there is a screen, text log if there isn't. Reading
# this block alone tells you every way the tool can be started, which is what an entry point is for.
