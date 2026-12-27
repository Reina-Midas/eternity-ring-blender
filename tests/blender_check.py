# blender --background --factory-startup --python tests/blender_check.py -- STYLE PART(0 or 1) PRONG_SHAPE OUTPUT_FOLDER
import os
import sys
from math import cos, hypot, pi, sin
from pathlib import Path
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

root, out = Path(__file__).parents[1], Path(sys.argv[-1])
sys.path.insert(0, str(root))
import eternity_ring as addon
addon.register()
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
bpy.ops.scene.eternity_ring_units()
bpy.ops.mesh.eternity_ring_add()
ring = bpy.context.object
ring.modifiers["Rounding"].render_levels = 2
s = ring.eternity_ring
prong = s.prong_shape = sys.argv[-2]
recipe = sys.argv[-4] == "RECIPE"
s.style = "CLASSIC" if recipe else sys.argv[-4]
gallery = s.style == "GALLERY"

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 10
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 480, 360
scene.world = scene.world or bpy.data.worlds.new("World")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.55, .6, .68, 1)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.location = (6, -17, 27)
cam.rotation_euler = (Vector((0, 0, 9.5)) - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 75
for loc, e, size in (((20, -20, 30), 9000, 12), ((-25, -15, 15), 5000, 6), ((0, 25, 25), 6000, 8)):
    l = bpy.data.lights.new("L", "AREA")
    l.energy, l.size = e, size
    o = bpy.data.objects.new("L", l)
    o.location = loc
    o.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(o)

cache = {}


def surface():
    """The rounded metal for measuring, built once for each set of parameters."""
    key = addon._params(s)
    if key not in cache:
        cache.clear()
        cache[key] = BVHTree.FromObject(ring, bpy.context.evaluated_depsgraph_get())
    return cache[key]


def prong_width():
    """Smallest and largest width of one prong, twice the distance from its axis just below the domed tip or at the girdle."""
    lay = addon.geometry.layout(addon._params(s))
    tree = surface()
    o = Vector((0, (lay.v_inner + lay.v_outer) / 2,
                min(9e9 if gallery else lay.girdle_radius,
                    s.inner_diameter / 2 + lay.prong_top - addon._params(s).prong_width / 2 - (.02 if gallery else .08))))
    found = []
    for i in range(9, 28) if gallery else range(-2, 39):   # not where bars and rails join the prong
        d = Vector((cos(pi * i / 36), sin(pi * i / 36), 0))
        found.append(2 * tree.ray_cast(o, d)[3])
    return min(found), max(found)


def seat():
    """Space between a stone and its seat bar in the middle of the ring: smallest and largest; below zero they overlap."""
    lay = addon.geometry.layout(addon._params(s))
    tree = surface()
    if lay.seat_top <= lay.base_top:
        return 0, 0
    x, level, widening = lay.seat_line
    top = lay.seat_top
    found = []
    bottom = max(lay.base_top, level - (lay.bridge_half - x) / widening)
    for i in range(3, 8):
        h = top + (bottom - top) * i / 10
        o = Vector((x + (level - h) * widening, 0, s.inner_diameter / 2 + h))
        place, normal, _, _ = tree.find_nearest(o)
        found.append((o - place).dot(normal))
    return round(min(found), 3), round(max(found), 3)


def rest():
    """Open gallery: space between a stone and the upper rail along both sides of the stone."""
    p = addon._params(s)
    g = addon.geometry
    lay = g.layout(p)
    found = []
    middle = []
    tree = surface()
    step = 2 * pi / lay.count
    natural = not gallery
    free = step / 2 - (lay.prong_half + .3) / lay.girdle_radius   # next to a prong the setter cuts the notch
    for i in range(-8, 9):
        t = free * i / 8
        best = []
        for j in range(24):
            v = .3 + (s.stone_across / 2 - .3) * j / 24
            x = lay.girdle_radius * sin(abs(t)) / (s.stone_along / 2)
            if s.shape == "OVAL" and x * x + (2 * v / s.stone_across) ** 2 > .95:
                continue
            r = s.inner_diameter / 2 + g.pavilion_height(p, lay, t, v)
            a = step / 2 + t
            o = Vector((r * sin(a), v, r * cos(a)))
            place, normal, _, _ = tree.find_nearest(o)
            best.append((o - place).dot(normal))
        found.append(min(best))
        middle.append(min(best)) if abs(i) < 2 else None
    return round(min(found), 3), round(max(middle if natural else found), 3)


def cover():
    """Metal above the edge of the first stone: the best spot at each of its four prongs, then the weakest prong."""
    p = addon._params(s)
    lay = addon.geometry.layout(p)
    crown = addon.geometry.stone_parts(p)[0]
    tree = surface()
    t = pi / lay.count
    out, along = Vector((sin(t), 0, cos(t))), Vector((cos(t), 0, -sin(t)))
    best = {}
    for i in range(240):
        w = 2 * pi * (i + .5) / 240
        c, d = cos(w), sin(w)
        if s.shape == "RECTANGLE":
            m = max(abs(c), abs(d))
            c, d = c / m, d / m
        o = out * (lay.girdle_radius + crown * .05) + along * (c * s.stone_along * .4925) + Vector((0, d * s.stone_across * .4925, 0))
        _, normal, _, dist = tree.ray_cast(o, out)
        inside = normal is not None and normal.dot(out) > 0
        q = (c > 0, d > 0)
        best[q] = max(best.get(q, 0), dist if inside else 0)
    return min(best.values())


# Three proven rings, as a jeweller set them.
STYLES = {
    "SQUARE_CLASSIC": dict(shape="RECTANGLE", stone_along=3, stone_across=3, min_gap=0.2, max_gap=0.33,
                           style="CLASSIC", band_thickness=1.25, wave=0.15,
                    corner_seat="BARS", rail_width=1.0, prong_shape="V", corner_prong_size="100", prong_over_table=0,
                    culet_clearance=0),
    "OVAL_CLASSIC": dict(shape="OVAL", stone_along=2.9, stone_across=3.85, oval_min_gap=0.1, oval_max_gap=0.2,
                         style="CLASSIC", band_thickness=1.15, wave=0.4,
                         oval_seat="BARS", rail_width=0.8, prong_shape="ROUND", prong_size="90", prong_over_table=0.15,
                         notch_percent=20, culet_clearance=0.15),
    "OVAL_GALLERY": dict(shape="OVAL", stone_along=2.9, stone_across=3.85, oval_min_gap=0.1, oval_max_gap=0.3,
                         style="GALLERY", gallery_band=0.8, window=0.3,
                            gallery_rail=0.55, rail_width=1.0, prong_shape="ROUND", prong_size="100",
                            prong_over_table=0, notch_percent=19, culet_clearance=0),
}
OVAL_WAVE, SQUARE_WAVE, LOW = STYLES["OVAL_CLASSIC"], STYLES["SQUARE_CLASSIC"], STYLES["OVAL_GALLERY"]
STYLES.update({
    "BAND_WAVE": {**OVAL_WAVE, "oval_seat": "NATURAL", "band_thickness": 1.05, "wave": .35, "prong_shape": "SQUARE",
                  "culet_clearance": 0},
    "SINK_OVAL": {**OVAL_WAVE, "sink": .3, "oval_max_gap": .33},
    "SINK_NONE": {**OVAL_WAVE, "sink": .3, "oval_max_gap": .33, "oval_seat": "NONE"},
    "SINK_SQUARE": {**SQUARE_WAVE, "sink": .3, "prong_shape": "SQUARE", "corner_notch_percent": 20},
    "SINK_GALLERY": {**LOW, "window": .65, "sink": .4},
    "MARKS_OVAL": {**OVAL_WAVE, "marks": True}, "MARKS_SQUARE": {**SQUARE_WAVE, "marks": True},
    "MARKS_GALLERY": {**LOW, "marks": True},
})


def overlap():
    """Smallest space between a stone and all metal, except next to the prongs, where the setter cuts the notch."""
    p = addon._params(s)
    g = addon.geometry
    lay = g.layout(p)
    tree = surface()
    step = 2 * pi / lay.count
    found = []
    for i in range(25):
        t = step / 2 * i / 24
        x = lay.girdle_radius * sin(t)
        beside = (step / 2 - t) * lay.girdle_radius
        for j in range(30):
            y = (p.stone_across / 2 - .03) * j / 29
            if (2 * x / p.stone_along) ** 2 + (2 * y / p.stone_across) ** 2 > .97 if s.shape == "OVAL" else x > p.stone_along / 2 - .03:
                continue
            if beside < lay.prong_half + .25 and lay.v_inner - .25 < y < lay.v_outer + .25:
                continue
            r = s.inner_diameter / 2 + g.pavilion_height(p, lay, t, y)
            o = Vector((r * sin(step / 2 - t), y, r * cos(step / 2 - t)))
            place, normal, _, _ = tree.find_nearest(o)
            found.append((o - place).dot(normal))
    return round(min(found), 3)


# name, style or prong shape, ring size
RECIPES = (
    ("20", "SQUARE_CLASSIC", 20), ("16", "SQUARE_CLASSIC", 16),
    ("oval-18", "OVAL_CLASSIC", 18), ("oval-21", "OVAL_CLASSIC", 21),
    ("file07", "V", 18), ("file10", "ROUND", 18), ("file09", "V", 18), ("round09", "ROUND", 18),
    ("low1.00-0.5", "ROUND", 18), ("low0-0.5", "ROUND", 18), ("low0-0.3", "ROUND", 18), ("low0-0.1", "ROUND", 18),
    ("lowsquare0-0.1", "ROUND", 18), ("lowV0-0.1", "V", 18),
    ("gallery-18", "OVAL_GALLERY", 18), ("gallery-16", "OVAL_GALLERY", 16), ("gallery-21", "OVAL_GALLERY", 21),
    *((key.lower(), key, 18) for key in STYLES if key[:4] in ("BAND", "SINK", "MARK")),
)
# name, stone, size along the ring and across the band, height
SHAPES = (
    ("square", "RECTANGLE", 3, 3, 0), ("across", "RECTANGLE", 2, 4, 0), ("along", "RECTANGLE", 4, 2, 0),
    ("oval", "OVAL", 3, 4, 0), ("deep", "RECTANGLE", 3, 3, 2.4), ("setting", "RECTANGLE", 3, 3, 0),
    ("hers", "RECTANGLE", 2.8, 3.8, 0), ("hers-oval", "OVAL", 2.8, 3.8, 0),
)
CASES = RECIPES if recipe else SHAPES
for case in CASES[int(sys.argv[-3])::8 if recipe else 2]:
    name = case[0]
    if recipe:
        own = case[1] in ("V", "ROUND")   # thick band, strong wave and high stones, from the jeweller's own files
        s.sink, s.marks, s.corner_notch_percent = 0, False, 50
        for key, value in STYLES["OVAL_CLASSIC" if own else case[1]].items():
            setattr(s, key, value)
        if own:
            s.shape = "RECTANGLE" if "09" in name else "OVAL"
            s.stone_along, s.stone_across, s.band_thickness, s.wave, s.culet_clearance, s.prong_shape = 2.9, 3.85, 1.5, .55, 1, case[1]
            s.prong_size = "100"
            s.corner_prong_size = "120"
            s.notch_percent = s.corner_notch_percent = 20
            s.oval_min_gap = s.min_gap = 0
            s.max_gap = .5
            gallery = name.startswith("low")
            s.style = "GALLERY" if gallery else "CLASSIC"
            if gallery:   # from high and airy down to a covered tip
                if "square" in name:
                    s.shape = "RECTANGLE"
                s.gallery_band, s.gallery_rail, s.rail_width, s.oval_max_gap, s.corner_notch_percent = .7, .55, 1, .3, 50
                s.culet_clearance, s.window = (float(x) for x in name.lstrip("lowsquareV").split("-"))
            assert s.style == ("GALLERY" if gallery else "CLASSIC")
        else:
            assert s.style == STYLES[case[1]]["style"]
        gallery = s.style == "GALLERY"
        s.inner_diameter = case[2]
        prong = s.prong_shape
    else:
        shape, a, b, h = case[1:]
        s.shape, s.stone_along, s.stone_across, s.stone_height, s.for_setting = shape, a, b, h, name == "setting"
        s.inner_diameter = 20 if "hers" in name else 18
        s.corner_prong_size = "120" if name == "deep" else "95"
    assert bpy.ops.object.eternity_ring_check() == {"FINISHED"}
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ring.evaluated_get(dg)
    me = ev.data
    inside = 2 * min(hypot(v.co.x, v.co.z) for v in me.vertices)
    name = f"{sys.argv[-4]}-{prong}-{name}"
    path = out / f"{name}.stl"
    assert bpy.ops.export_mesh.eternity_ring_stl(filepath=str(path)) == {"FINISHED"}
    before = set(bpy.data.objects)
    bpy.ops.wm.stl_import(filepath=str(path))
    stl = (set(bpy.data.objects) - before).pop()
    # Measured on the points themselves: the dimensions Blender shows for a subdivided object are estimates.
    size = lambda points: [max(c) - min(c) for c in zip(*points)]
    bad = [d for d,
           e in zip(size([v.co for v in me.vertices]), size([v.co for v in stl.data.vertices])) if abs(d - e) > .005]
    bpy.data.objects.remove(stl)
    bpy.context.view_layer.objects.active = ring
    ring.select_set(True)
    covered, seated, wire = cover(), seat(), prong_width()   # measured once
    print("RESULT", name, s.result.replace("\n", "; "), "| cover", round(covered, 2), "| seat", seated, "| prong",
          [round(w, 3) for w in wire], "| faces", len(me.polygons), "quads",
          all(len(p.vertices) == 4 for p in me.polygons),
          "| inner", round(inside, 3), "| width", round(ring.dimensions.y, 2), "| mm3", round(s.metal_volume, 1),
          "| ct", round(s.stone_carat, 3),
          "| STL ok", not bad, "|", s.message)
    if recipe:
        free = overlap()
        print("FREE", name, free, "tip",
              round(addon.geometry.tip_height(addon._params(s), addon.geometry.layout(addon._params(s))), 2))
        assert free > -.04, "The stone is inside the metal"
    assert prong != "ROUND" or s.marks or all(abs(w - addon._params(s).prong_width) < 0.01
                                              for w in wire), "The prong is not round"
    if gallery or addon._params(s).seat == "NATURAL":
        rests = rest()
        print("REST", name, rests)
        assert -0.03 < rests[0] and rests[1] < 0.03, "The stone does not rest on the upper rail"
    assert -0.03 < seated[0] and seated[1] < 0.03, "The stone does not rest on its seat"
    width = max(v.co.y for v in me.vertices) - min(v.co.y for v in me.vertices)
    assert abs(width - addon.geometry.total_width(addon._params(s),
                                                  addon.geometry.layout(addon._params(s)))) < .04, width
    assert not bad and covered >= 0.12, "The prongs do not cover the stone"
    if name.startswith("RECIPE-ROUND-gallery"):   # this style is meant to be low
        q = addon._params(s)
        assert addon.geometry.tip_cover(q, addon.geometry.layout(q)) > .2
    if prong != "ROUND" and not recipe:
        continue
    if "hers" in name:
        cam.location = (0, 0, 60)
    elif gallery:
        cam.location = (9, -34, 12)
    else:
        cam.location = (7, -28, 20) if s.shape == "OVAL" else (6, -17, 27)
    cam.data.lens = 150 if "hers" in name else 75
    cam.rotation_euler = (Vector((0, 0, 9.5)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    s.stones.hide_render = name.endswith("setting") and not gallery   # shows the seat bars
    if "NO_RENDER" not in os.environ:   # pictures are for looking, all measurements are done above
        scene.render.filepath = str(out / f"{name}.png")
        bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{sys.argv[-4]}-{prong}-{sys.argv[-3]}.blend"))
addon.unregister()
