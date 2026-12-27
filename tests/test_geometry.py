import sys, unittest
from collections import Counter
from itertools import product
from dataclasses import replace
from math import hypot, pi, tan
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "eternity_ring"))
from geometry import *  # noqa: F403
import geometry as g

def ring(shape, **values):
    return g.Params(shape=shape, **{**g.SIZES[shape], **values})


CASES = [ring(s, inner_diameter=d, stone_along=a, stone_across=b)
         for d, s, (a, b) in product((15, 18, 21), (g.RECTANGLE, g.OVAL), ((3, 3), (2, 4), (4, 2), (3, 4), (2.5, 3.5)))]
CASES += [ring(s, stone_along=a, stone_across=b, prong_shape=k, for_setting=f, stone_height=h)
          for s, (a, b), k, f, h in product((g.RECTANGLE, g.OVAL), ((3, 3), (2, 4), (4, 2)),
                                            (g.V_SHAPE, g.SQUARE), (False, True), (0, 2.4))]
CASES += [ring(s, inner_diameter=d, style=g.GALLERY, band_thickness=.95, stone_along=a, stone_across=b, prong_shape=k)
          for d, s, (a, b),
          k in product((16, 20), g.SIZES, ((3, 3), (2, 4), (4, 2.5), (2.8, 3.8)), (g.ROUND, g.V_SHAPE, g.SQUARE))]


def edges(faces):
    return Counter((f[i], f[(i + 1) % len(f)]) for f in faces for i in range(len(f)))


class Geometry(unittest.TestCase):
    def closed(self, faces):
        e = edges(faces)
        self.assertTrue(all(n == 1 and e[(b, a)] == 1 for (a, b), n in list(e.items())))

    def test_metal_is_one_closed_quad_mesh(self):
        for p in CASES:
            with self.subTest(p):
                verts, faces = g.metal(p)
                self.assertTrue(all(len(set(f)) == 4 for f in faces))
                self.closed(faces)
                self.assertGreater(g.volume(verts, faces), 0)
                parent = list(range(len(verts)))
                def root(i):
                    while parent[i] != i:
                        parent[i] = parent[parent[i]]
                        i = parent[i]
                    return i
                for f in faces:
                    for i in f[1:]:
                        parent[root(i)] = root(f[0])
                self.assertEqual(len({root(i) for i in range(len(verts))}), 1)
                self.assertAlmostEqual(min(hypot(x, z) for x, _, z in verts), p.inner_diameter / 2)

    def test_stones_are_closed_and_flat(self):
        for p in CASES:
            verts, faces = g.stone(p)
            self.closed(faces)
            self.assertGreater(g.volume(verts, faces), 0)
            for f in faces:
                o, a, b = (verts[i] for i in f[:3])
                u, v = [a[i] - o[i] for i in range(3)], [b[i] - o[i] for i in range(3)]
                n = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
                size = hypot(*n)
                for i in f[3:]:
                    self.assertLess(abs(sum(n[k] * (verts[i][k] - o[k]) for k in range(3))) / size, 1e-6)

    def test_gap_stays_in_the_wanted_range(self):
        for d in range(140, 230, 5):
            for shape, (a, b) in product((g.RECTANGLE, g.OVAL), ((2, 2), (3, 3), (2, 4), (4, 2), (3, 4))):
                p = ring(shape, inner_diameter=d / 10, stone_along=a, stone_across=b)
                with self.subTest(p):
                    lay = g.layout(p)
                    self.assertGreaterEqual(lay.gap, p.min_gap - 1e-6)
                    self.assertLessEqual(lay.gap, p.max_gap + 1e-6)

    def test_ring_height_follows_the_stone_height(self):
        for h in (1.6, 2.1, 2.6):
            p = g.Params(stone_height=h, count=20)
            verts, _ = g.stone(p)
            z = [v[2] for v in verts]
            self.assertAlmostEqual(max(z) - min(z), h)
            # clearance + whole stone, a little more because the ring is curved
            self.assertGreater(g.layout(p).prong_top, 0.3 + h)
            self.assertLess(g.layout(p).prong_top, 0.3 + h + 0.2)
        self.assertAlmostEqual(g.layout(g.Params(count=20, for_setting=True)).prong_top,
                               g.layout(g.Params(count=20)).prong_top + 0.4)

    def test_prongs_of_every_width_hold_the_stones(self):
        for (w, shape), (a, b) in product([(w, k) for k in g.SIZES for w in g.PRONG_WIDTHS[k]],
                                          ((2, 2), (3, 3), (2, 4), (4, 2), (3, 4), (4, 5))):
            p = ring(shape, prong_width=w, stone_along=a, stone_across=b)
            with self.subTest(p):
                lay = g.layout(p)
                self.assertGreaterEqual(lay.notch, 0.08)
                self.assertAlmostEqual(lay.gap, min(max(lay.gap, p.min_gap), p.max_gap))
                self.assertLess(lay.notch, w / 2 if shape == g.RECTANGLE else w * 0.3 + 1e-3)
                self.assertGreater(lay.v_inner, 0.05)
                self.assertGreaterEqual(lay.rail_outer - lay.rail_edge, 0.7)

    def test_square_stones_get_a_slim_edge(self):
        for w, k, (a, b) in product(g.PRONG_WIDTHS[g.RECTANGLE], (g.ROUND, g.V_SHAPE, g.SQUARE),
                                    ((3, 3), (2.8, 3.8), (4, 2.6))):
            lay = g.layout(ring(g.RECTANGLE, prong_width=w, prong_shape=k, stone_along=a, stone_across=b))
            self.assertAlmostEqual(max(lay.v_outer, lay.rail_outer), b / 2 + 0.35)

    def test_outer_edge_is_round_unless_a_wave_is_wanted(self):
        for shape, wave in product(g.SIZES, (0, .25)):
            p = ring(shape, stone_across=4, wave=wave, seat=g.BARS, softness=.15)
            lay = g.layout(p)
            edge = [hypot(x, z) - 9 for x, y, z in g.metal(p, lay)[0] if abs(y - lay.rail_outer) < 1e-6]
            top = [h for h in edge if .7 < h < 1 + 1e-6]
            self.assertAlmostEqual(1 - min(h for h in top if h > .84 or wave), wave if wave else .15,
                                   delta=.16 if wave else 1e-3)

    def test_seat_bars(self):
        for p in [replace(p, seat=g.BARS) for p in CASES]:
            with self.subTest(p):
                lay = g.layout(p)
                self.assertGreater(lay.seat_top, lay.base_top)
                if p.style == g.GALLERY:
                    self.assertGreater(lay.gallery_bottom - lay.base_top, p.window - .06)
                    continue
                without = g.metal(replace(p, seat=g.NONE))
                self.closed(without[1])
                self.assertGreater(g.volume(*g.metal(p, lay)), g.volume(*without))

    def test_natural_seat(self):
        for (a, b), w, t, gap, shape in product(((3, 3), (3, 4), (2, 3)), (.5, .8), (1, 1.6), (0, .3), g.SIZES):
            p = ring(shape, stone_along=a, stone_across=b, rail_width=w, band_thickness=t, culet_clearance=gap,
                     seat=g.NATURAL)
            with self.subTest(p):
                lay = g.layout(p)
                verts, faces = g.metal(p, lay)
                self.closed(faces)
                self.assertGreaterEqual(lay.base_top, t - 1e-6)
                self.assertLess(lay.base_top, lay.girdle_radius - 9)
                verts, _ = g.stones(p, lay)
                self.assertGreaterEqual(min(hypot(x, z) for x, _, z in verts), 9 + gap - 1e-6)

    def test_notch_moves_round_prongs_and_narrows_others(self):
        for shape in g.SIZES:
            out = [g.layout(ring(shape, stone_across=4, notch=n, corner_notch=n)) for n in (.3, .2, .1)]
            self.assertLess(out[0].v_outer, out[1].v_outer)
            self.assertLess(out[1].v_outer, out[2].v_outer)
        for k in (g.ROUND, g.V_SHAPE):
            for n in (.1, .2, .3):
                p = ring(g.RECTANGLE, prong_shape=k, corner_notch=n)
                lay = g.layout(p)
                self.closed(g.metal(p, lay)[1])
                self.assertAlmostEqual(lay.notch, n * .95)

    def test_gallery_can_be_lowered_until_the_tip_is_covered(self):
        for shape, k in product(g.SIZES, (g.ROUND, g.V_SHAPE, g.SQUARE)):
            high = ring(shape, style=g.GALLERY, stone_along=2.9, stone_across=3.85, band_thickness=.7,
                        gallery_rail=.55, window=.5,
                        rail_width=1, prong_width=1, prong_shape=k, notch=.19, min_gap=0, max_gap=.3, culet_clearance=1)
            tips = []
            for p in (high, replace(high, culet_clearance=0), replace(high, culet_clearance=0, window=.3),
                      replace(high, culet_clearance=0, window=.1)):
                lay = g.layout(p)
                self.closed(g.metal(p, lay)[1])
                tips.append(g.tip_height(p, lay))
                self.assertAlmostEqual(tips[-1], min(hypot(x, z) for x, _, z in g.stones(p, lay)[0]) - 9)
                self.assertGreater(tips[-1], 0)
            self.assertEqual(tips, sorted(tips, reverse=True))
            self.assertLess(g.tip_cover(high, g.layout(high)), 0)
            self.assertGreater(g.tip_cover(p, lay), .3)
            self.assertEqual((g.height_limit(high, g.layout(high)), g.height_limit(p, lay)),
                             ("Finger gap", "Seat rail"))

    def test_square_prongs_are_straight_blocks(self):
        for shape, style, n in product(g.SIZES, (g.CLASSIC, g.GALLERY), (.1, .2, .5)):
            p = ring(shape, style=style, prong_shape=g.SQUARE, corner_notch=n, prong_width=1)
            lay = g.layout(p)
            for y in (-1, -1 / 3, 1 / 3, 1):
                self.assertAlmostEqual(g._shape_prong(p, lay, 1, y, lay.prong_top)[0], .5)

    def test_lowered_stones(self):
        for shape, style, seat, k, wave in product(g.SIZES, (g.CLASSIC, g.GALLERY), (g.BARS, g.NONE, g.NATURAL),
                                                   (g.ROUND, g.SQUARE), (0, .3)):
            tips = []
            for sink in (0, .2, .4, 1.5):
                p = ring(shape, style=style, seat=seat, prong_shape=k, stone_along=2.9, stone_across=3.85,
                         band_thickness=1.15,
                         wave=wave if style == g.CLASSIC else 0, culet_clearance=.1, sink=sink)
                lay = g.layout(p)
                verts, faces = g.metal(p, lay)
                self.closed(faces)
                tips.append(g.tip_height(p, lay))
                self.assertGreater(tips[-1], .1 - 1e-6)
                self.assertAlmostEqual(min(hypot(x, z) for x, _, z in verts), 9)
            self.assertEqual(tips, sorted(tips, reverse=True))
            if tips[0] > .101 and not lay.lift:   # otherwise max gap holds them up, and the panel says so
                self.assertLess(tips[1], tips[0])

    def test_setting_marks(self):
        for shape, style, k, a in product(g.SIZES, (g.CLASSIC, g.GALLERY), (g.ROUND, g.V_SHAPE, g.SQUARE), (2, 3, 4)):
            p = ring(shape, style=style, prong_shape=k, stone_along=a, stone_across=a)
            marked = replace(p, marks=True)
            with self.subTest(p):
                verts, faces = g.metal(marked)
                self.closed(faces)
                self.assertTrue(all(len(set(f)) == 4 for f in faces))
                self.assertLess(g.volume(verts, faces), g.volume(*g.metal(p)))

    def test_thin_metal_outside_square_stones(self):
        text = "outside the stones. The prongs may bend."
        for style, k in product((g.CLASSIC, g.GALLERY), (g.V_SHAPE, g.SQUARE)):
            for side, expected in ((.2, True), (.29, True), (.3, False), (.35, False)):
                p = ring(g.RECTANGLE, style=style, prong_shape=k, side_metal=side)
                self.assertEqual(any(text in w for w in g.warnings(p, g.layout(p))), expected)
        for k in (g.ROUND, g.V_SHAPE, g.SQUARE):
            p = ring(g.OVAL, prong_shape=k, side_metal=.1)
            self.assertFalse(any(text in w for w in g.warnings(p, g.layout(p))))

    def test_max_gap_below_min_gap_is_explained(self):
        p = g.Params(min_gap=.1, max_gap=.08)
        self.assertIn("Max gap is smaller", g.warnings(p, g.layout(p))[0])

    def test_negative_gaps(self):
        for shape in g.SIZES:
            p = ring(shape, min_gap=-.1, max_gap=-.05, culet_clearance=-.1)
            lay = g.layout(p)
            self.closed(g.metal(p, lay)[1])
            self.assertLess(lay.gap, 0)
            self.assertIn("overlap", g.warnings(p, lay)[0])

    def test_nothing_hangs_into_the_windows(self):
        for p in CASES:
            if p.style == g.GALLERY:
                with self.subTest(p):
                    lay = g.layout(p)
                    r0 = p.inner_diameter / 2
                    inside = [hypot(x, z) - r0 for x, y, z in g.metal(p, lay)[0]
                              if abs(y) < lay.v_inner - 1e-6 or abs(y) > lay.v_outer + 1e-6]
                    self.assertFalse([h for h in inside if lay.base_top + .03 < h < lay.gallery_bottom - .03])

    def test_rail_width_has_an_effect(self):
        for shape in g.SIZES:
            wide = [g.volume(*g.metal(ring(shape, stone_across=3.8, rail_width=w))) for w in (.5, .8)]
            self.assertLess(wide[0], wide[1] * 0.97)

    def test_stones_stay_clear_of_the_finger(self):
        for p in CASES:
            verts, _ = g.stones(p)
            self.assertGreaterEqual(min(hypot(x, z) for x, _, z in verts),
                                    p.inner_diameter / 2 + p.culet_clearance - 1e-6)

    def test_too_many_stones_give_a_warning(self):
        p = g.Params(count=30)
        self.assertIn("overlap", g.warnings(p, g.layout(p))[0])


if __name__ == "__main__":
    unittest.main()
