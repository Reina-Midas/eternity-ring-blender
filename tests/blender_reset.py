# blender --background --factory-startup --python-exit-code 1 --python tests/blender_reset.py -- OVAL|RECTANGLE CLASSIC|GALLERY
# A ring with changed settings must be the same as a new one after the reset, except for what stays.
import sys
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).parents[1]))
import eternity_ring as addon
addon._styles_file = lambda: Path("/nonexistent/styles.json")
addon.register()
KEEP = dict(inner_diameter=16.5, stone_height=1.1, metal="OTHER", density=7.9)
for shape in sys.argv[-2:-1]:
    for style in sys.argv[-1:]:
        for size in (1.8, 3, 5):
            keep = dict(KEEP, shape=shape, style=style, stone_along=size, stone_across=size,
                        stone_height=0 if size > 2 else 1.1)
            rings = []
            for changed in (False, True):
                bpy.ops.mesh.eternity_ring_add()
                ring = bpy.context.object
                s = ring.eternity_ring
                s.is_ring = False   # build once, not after every value
                for name, value in keep.items():
                    setattr(s, name, value)
                if not changed:
                    s.is_ring = True
                    addon._rebuild(s)
                if changed:
                    values = dict(count=9, wave=.4, sink=.5, marks=True, mark_depth=.2, for_setting=True,
                                  setting_extra=1, prong_shape="V", prong_size="100", corner_prong_size="120",
                                  oval_seat="NONE", corner_seat="NATURAL", band_thickness=2, gallery_band=2,
                                  gallery_rail=1.5, window=2, rail_width=2, softness=.05, notch_percent=10,
                                  corner_notch_percent=10, stick=.1, side_metal=1, prong_over_table=1,
                                  culet_clearance=1, min_gap=1, max_gap=2, oval_min_gap=1, oval_max_gap=2)
                    names = {p.identifier for p in s.bl_rna.properties} - addon.KEPT_BY_RESET
                    assert names == set(values), names ^ set(values)   # a new setting must be added here
                    for name, value in values.items():
                        setattr(s, name, value)
                    s.is_ring = True
                    addon._rebuild(s)
                    assert len(ring.data.vertices) != len(rings[0].data.vertices)
                    assert bpy.ops.object.eternity_ring_reset() == {"FINISHED"}
                assert bpy.ops.object.eternity_ring_check() == {"FINISHED"}
                rings.append(ring)
            one, two = rings
            assert all(abs(getattr(two.eternity_ring, n) - v) < 1e-5
                       if isinstance(v, (int, float)) else getattr(two.eternity_ring, n) == v for n, v in keep.items())
            assert two.eternity_ring.is_ring and two.eternity_ring.stones and two.eternity_ring.stones != one.eternity_ring.stones
            assert len(one.data.vertices) == len(two.data.vertices)
            assert max((a.co - b.co).length for a, b in zip(one.data.vertices, two.data.vertices)) < 1e-5
            print("RESET", shape, style, size, two.eternity_ring.result.split("\n")[0], "|",
                  two.eternity_ring.message.replace("\n", " / "), flush=True)
            for o in list(bpy.data.objects):
                bpy.data.objects.remove(o)
