#!/usr/bin/env python3
"""pfa-week01 - spawn random objects in Maya and randomize their colour, size and shape, with a GUI."""


# --- Imports: standard library only, because Maya cannot pip-install extra packages by default ---
import os
import sys
import random
import colorsys
import platform
import argparse
import subprocess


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


# one deformer type -> (driving attribute, min value, max value)
DEFORMERS = {
    "bend":   ("curvature", -90.0, 90.0),
    "twist":  ("endAngle", -180.0, 180.0),
    "squash": ("factor", -0.6, 0.9),
    "wave":   ("amplitude", -0.35, 0.35),
    "flare":  ("curve", -1.0, 1.0),
}


cmds = None      # filled in by start_maya() once Maya is actually available
UI = {}          # maps a control nickname -> the control name Maya gives back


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


# True only when Maya's interface is on screen, which is the only place windows and sliders can exist.
def in_maya_gui():
    try:
        return not cmds.about(batch=True)
    except Exception:
        return False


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


# Delete everything this tool has spawned, leaving the rest of the scene untouched.
def delete_spawned():
    if cmds.objExists(SPAWN_GROUP):
        cmds.delete(SPAWN_GROUP)
        print("[clean] deleted the '%s' group" % SPAWN_GROUP)
    else:
        print("[clean] nothing to delete")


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


# Make a fresh lambert material of the given colour and assign it to just this one object.
def apply_color(obj, rgb):
    shader = cmds.shadingNode("lambert", asShader=True, name="pfaMat#")
    cmds.setAttr(shader + ".color", rgb[0], rgb[1], rgb[2], type="double3")
    shading_group = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=shader + "SG")
    cmds.connectAttr(shader + ".outColor", shading_group + ".surfaceShader", force=True)
    cmds.sets(obj, edit=True, forceElement=shading_group)
    return rgb


# Pick a bright, well-separated colour by randomizing hue only, which looks better than three random channels.
def random_color(rng):
    return colorsys.hsv_to_rgb(rng.random(), 0.75, 0.95)


# Attach one randomly chosen nonLinear deformer and dial its main attribute to a random value.
def randomize_shape_deformer(obj, rng):
    kind = rng.choice(sorted(DEFORMERS))
    attribute, low, high = DEFORMERS[kind]
    value = rng.uniform(low, high)
    deformer_node = cmds.nonLinear(obj, type=kind)[0]
    cmds.setAttr("%s.%s" % (deformer_node, attribute), value)
    return "%s.%s=%.2f" % (kind, attribute, value)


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


# Run whichever shape method was chosen in the GUI or on the command line.
def randomize_shape(obj, rng, method):
    if method == "noise":
        return randomize_shape_noise(obj, rng)
    if method == "none":
        return "unchanged"
    return randomize_shape_deformer(obj, rng)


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


# "Spawn + Randomize" button: make new objects with the slider settings, then randomize only those.
def on_spawn():
    opts = read_ui()
    rng = random.Random(opts["seed"]) if opts["seed"] else random.Random()
    print("[config] seed=%s  count=%d  scale=%s  radius=%.1f  method=%s"
          % (opts["seed"] or "random", opts["count"], opts["scale_range"], opts["radius"], opts["method"]))
    objects = spawn_objects(opts["count"], opts["radius"], rng)
    randomize_objects(objects, rng, opts["scale_range"], opts["method"], opts["color"], opts["random_color"])


# "Randomize existing" button: leave the scene contents alone but re-randomize everything already in it.
def on_randomize_existing():
    opts = read_ui()
    rng = random.Random(opts["seed"]) if opts["seed"] else random.Random()
    randomize_objects(list_mesh_transforms(), rng, opts["scale_range"],
                      opts["method"], opts["color"], opts["random_color"])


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


# Entry point: launch the GUI if asked, show the window when Maya is on screen, otherwise run headless.
if __name__ == "__main__":
    if "--gui" in sys.argv:
        launch_maya_gui()
    relaunch_under_mayapy()
    start_maya()
    show_ui() if in_maya_gui() else main()

