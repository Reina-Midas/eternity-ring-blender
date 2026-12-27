# Saved styles, tested with the installed extension in a separate Blender folder:
# BLENDER_USER_RESOURCES=/some/empty/folder blender --background --python tests/blender_styles.py -- FIRST|SECOND
import sys
import bpy

part = sys.argv[-1]
addon = next(m for n, m in sys.modules.items() if n.startswith("bl_ext.") and n.endswith(".eternity_ring"))
assert "test" in str(addon._styles_file()), "Do not run this in your own Blender folder"
bpy.ops.mesh.eternity_ring_add()
s = bpy.context.object.eternity_ring
if part == "FIRST":
    s.metal, s.density = "OTHER", 1.15
    s.shape, s.style, s.wave, s.marks, s.sink, s.rail_width, s.oval_seat = "OVAL", "CLASSIC", .35, True, .2, 1, "NONE"
    assert bpy.ops.object.eternity_ring_style_save(slot=2, title="Mine") == {"FINISHED"}
    assert bpy.ops.object.eternity_ring_style_save(slot=3, title="  ") == {"FINISHED"}
else:   # Blender was closed in between
    s.inner_diameter, s.metal, s.density = 21, "OTHER", 7.9
    assert {k: v["name"] for k, v in addon._styles.items()} == {"2": "Mine", "3": "Style 3"}
    assert bpy.ops.object.eternity_ring_style_load(slot=1) == {"CANCELLED"}   # empty
    assert bpy.ops.object.eternity_ring_style_load(slot=2) == {"FINISHED"}
    assert (s.shape, s.marks, s.oval_seat, round(s.wave, 2), round(s.sink, 2),
            s.inner_diameter) == ("OVAL", True, "NONE", .35, .2, 21)
    assert (s.metal, round(s.density, 2)) == ("OTHER", 7.9)   # like the ring size, not part of a style
    assert bpy.ops.object.eternity_ring_check() == {"FINISHED"}
    for metal, density in [(m[0], m[3] or 7.9) for m in addon.METALS]:
        s.metal = metal
        assert abs(addon._weight(s) - s.metal_volume / 1000 * density) < 1e-4, metal
        print("WEIGHT", metal, round(addon._density(s), 2), round(addon._weight(s), 2))
    addon._styles["1"] = {"name": "x", "values": {"unknown": 3, "shape": "NOPE", "wave": .1}}   # from another version
    assert bpy.ops.object.eternity_ring_style_load(slot=1) == {"FINISHED"} and round(s.wave, 2) == .1
    addon._styles_file().write_text("{broken")
    addon._read_styles()
    assert not addon._styles
print("STYLES OK", part, addon._styles_file())
