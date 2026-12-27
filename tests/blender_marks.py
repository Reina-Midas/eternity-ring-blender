# blender --background --factory-startup --python-exit-code 1 --python tests/blender_marks.py -- PART(0 to 11) [PICTURE_FOLDER [DEPTH]]
# The marks must keep the mesh closed and all quads, lie only where the stones go in, and have the wanted depth.
import sys, time
from math import atan2, hypot, pi
from pathlib import Path
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

args = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, str(Path(__file__).parents[1]))
import eternity_ring as addon
g = addon.geometry
addon._styles_file = lambda: Path("/nonexistent/styles.json")
addon.register()
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
bpy.ops.mesh.eternity_ring_add()
ring = bpy.context.object
s = ring.eternity_ring
sc = bpy.context.scene
if len(args) > 1:
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x, sc.render.resolution_y = 480, 360
    sc.display.shading.show_cavity = True
    sc.display.shading.color_type = "SINGLE"
    sc.display.shading.single_color = (.8, .62, .3)
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 6
    view = Vector((-.9, -1, .5)).normalized()
    cam.rotation_euler = (-view).to_track_quat("-Z", "Y").to_euler()


def tree():
    return BVHTree.FromObject(ring, bpy.context.evaluated_depsgraph_get())


DEPTH = float(args[2]) if len(args) > 2 else .05
SEATS = ("BARS", "NONE", "NATURAL")
CASES = [(shape, style, prong, seat, a, b, sink) for shape in ("OVAL", "RECTANGLE") for style in ("CLASSIC", "GALLERY")
         for prong in ("ROUND", "V", "SQUARE")
         for seat, a, b,
         sink in ((("BARS", 2, 2, 0), ("NONE", 3, 4, 0), ("NATURAL", 2.9, 3.85, 0), ("BARS", 3, 3, .3))
                  if style == "CLASSIC" else (("BARS", 3, 4, 0), ("BARS", 2.5, 2.5, .3)))]
for n, (shape, style, prong, seat, a, b, sink) in list(enumerate(CASES))[int(args[0])::12]:
    s.marks = False
    s.mark_depth = DEPTH
    s.shape, s.style, s.prong_shape, s.stone_along, s.stone_across, s.sink = shape, style, prong, a, b, sink
    s.oval_seat = s.corner_seat = seat
    s.wave = .3 if style == "CLASSIC" else 0
    s.prong_size = "65" if a == 2 else "90"
    s.notch_percent = 25
    assert bpy.ops.object.eternity_ring_check() == {"FINISHED"}
    plain, volume = tree(), s.metal_volume
    start = time.time()
    s.marks = True
    tree()
    seconds = time.time() - start
    assert bpy.ops.object.eternity_ring_check() == {"FINISHED"}, "open mesh"
    p = addon._params(s)
    lay = g.layout(p)
    step = 2 * pi / lay.count
    deepest = 0
    touched = set()
    far = 0
    me = ring.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    quads = all(len(f.vertices) == 4 for f in me.polygons)
    for v in me.vertices:
        x, y, z = v.co
        place, normal, _, dist = plain.find_nearest(v.co)
        if dist < .008 or (v.co - place).dot(normal) > 0:
            continue   # new grid lines alone move the surface by less
        turn = atan2(x, z) / step
        near = round(turn)
        along = (turn - near) * step * lay.girdle_radius
        deepest = max(deepest, dist)
        if dist > .3 * DEPTH:
            touched.add((near % lay.count, along > 0, y > 0))
            if g._bite(p, lay, along, abs(y)) < -.05:
                far = max(far, dist)   # the rounding next to a mark changes a little
    print("MARK", n, shape, style, prong, seat, a, b, sink, "| marks", len(touched), "of", 4 * lay.count, "| deepest",
          round(deepest, 3), "notch", round(lay.notch, 3),
          "| change beside the stone", round(far, 3), "| removed", round(volume - s.metal_volume, 2), "mm3 | quads",
          quads, "| s", round(seconds, 2), flush=True)
    assert quads and len(touched) == 4 * lay.count and far < .04 and .3 * DEPTH < deepest < 1.3 * DEPTH and s.metal_volume < volume
    if len(args) > 1:
        cam.location = Vector((0, 0, 10.4)) + view * 50
        s.stones.hide_render = True
        sc.render.filepath = f"{args[1]}/mark-{n:02}.png"
        bpy.ops.render.render(write_still=True)
