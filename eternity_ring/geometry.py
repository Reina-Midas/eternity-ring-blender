# SPDX-License-Identifier: GPL-3.0-or-later
"""Ring geometry in plain Python, without Blender. All lengths in millimetres.

The ring lies in the XZ plane around the Y axis. Positions are described by
  u: angle around the ring, v: across the band (Y), h: height above the finger.

The metal is one closed mesh made of quads only. It is not joined from parts:
a grid of cells is laid around the ring, some cells are filled with metal, and
only their outer faces are kept. A Subdivision modifier rounds the result.
"""
from dataclasses import dataclass
from math import asin, atan, ceil, cos, floor, pi, radians, sin, sqrt, tan

RECTANGLE = "RECTANGLE"
OVAL = "OVAL"

# Styles of the band.
CLASSIC = "CLASSIC"
GALLERY = "GALLERY"          # two thin rails with windows between them; the upper one is the seat

# How the stones rest in the classic style.
NATURAL = "NATURAL"          # directly on the band, which is as high as needed and hollowed to fit
BARS = "BARS"                # on bars between the stones
NONE = "NONE"                # held by the prongs only

# Usual sizes for each kind of stone, in mm. Corners need thicker prongs than round edges,
# and oval stones must stand closer, so that a shared prong reaches both of them.
SIZES = {
    RECTANGLE: {"prong_width": 0.95, "min_gap": 0.2, "max_gap": 0.33, "seat": BARS},
    OVAL: {"prong_width": 0.80, "min_gap": 0.1, "max_gap": 0.2, "seat": BARS},
}
PRONG_WIDTHS = {RECTANGLE: (0.95, 1.00, 1.10, 1.20), OVAL: (0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.00, 1.10, 1.20)}

# Prong shapes.
ROUND = "ROUND"
V_SHAPE = "V"
SQUARE = "SQUARE"

# Stone proportions: usual height relative to the shorter side, and its parts.
HEIGHT = 0.60
CROWN, GIRDLE, PAVILION = 14 / 60, 3 / 60, 43 / 60
TABLE = 0.60

NOTCH_RANGE = (0.15, 0.25)  # depth of a notch that holds a stone in daily wear
MIN_WINDOW = 0.1       # least height of the windows when the stones are lowered
MARGIN = 0.05          # air between stone and the metal below it
MIN_TIP = 0.42         # least prong height above the girdle, for flat stones
PRONG_FOOT = 0.12      # height in which a prong changes from the square foot to its own shape
DOME = radians(63)     # last ring of points on the domed tip
ROUND_CAGE = 3 / (2 + cos(pi / 6))  # a cage of 12 points shrinks by this when it is subdivided
SEAT_TOP = 0.4         # width of the seat bars at the top, enough for casting
WAVE_ROUND = 0.8       # shape of the wave on a fine grid: 1 is a sine, less is fuller
MARK_HALF = 0.08       # half height of the setting marks
MARK_GAIN = {ROUND: 1.9, V_SHAPE: 1.8, SQUARE: 1.9}   # subdivision makes the marks shallower
MAX_STEP = radians(4)  # keeps the inside round after subdivision


@dataclass(frozen=True)
class Params:
    inner_diameter: float = 18.0
    shape: str = RECTANGLE
    stone_along: float = 3.0     # stone size along the ring
    stone_across: float = 3.0    # stone size across the band
    stone_height: float = 0.0    # table to tip; 0 = usual proportions
    min_gap: float = 0.2
    max_gap: float = 0.33
    count: int = 0               # 0 = as many as fit
    style: str = CLASSIC
    band_thickness: float = 1.0
    gallery_rail: float = 0.6    # open gallery: height of the upper rail
    window: float = 0.65         # open gallery: height of the windows
    rail_width: float = 0.8      # each of the two rails, across the band
    side_metal: float = 0.35     # square stones: metal outside the edge of the stone
    prong_width: float = 0.95    # diameter of round prongs
    prong_shape: str = ROUND
    prong_over_table: float = 0.0  # finished prong, measured from the table of the stone
    for_setting: bool = False    # leave the prongs longer, for the stone setter
    setting_extra: float = 0.4
    notch: float = 0.3           # oval stones: how deep each goes into a prong, as part of its width
    corner_notch: float = 0.5    # square stones: the same; 0.5 = the whole prong
    stick: float = 0.45          # open gallery, square stones: how far round prongs stand out of the rails
    seat: str = BARS
    wave: float = 0.0            # hollows the outer edge between the prongs
    softness: float = 0.3        # rounding of the metal edges
    sink: float = 0.0            # stones lowered by this much; the metal below them is hollowed to fit
    marks: bool = False          # shallow grooves in the prongs, only where the stones go in
    mark_depth: float = 0.05
    culet_clearance: float = 0.3 # between stone tip and finger


@dataclass(frozen=True)
class Layout:
    count: int
    gap: float            # real gap between two girdles, at the narrowest point
    girdle_radius: float  # upper edge of the girdle
    base_top: float       # height of rails and bridges
    prong_top: float
    prong_half: float     # half width of prong and bridge along the ring
    v_inner: float
    v_outer: float
    stone_height: float
    lift: float           # stones raised by this much to keep the gap in range
    rail_inner: float
    rail_outer: float
    rail_edge: float      # real inner edge of the rails between the prongs
    notch: float          # real depth of the notch, in mm
    bridge_half: float    # half width of the bridges between the two prongs
    scoop: float          # inner edge of the rails, hollowed by this much below each stone
    seat_top: float       # height of the seat bars; the band thickness if there are none
    gallery_bottom: float # lower edge of the upper rail; 0 without gallery
    seat_line: tuple      # (distance from the middle of the gap, height) at the girdle, widening per mm of depth


def _short(p):
    return min(p.stone_along, p.stone_across)


def stone_parts(p):
    """Heights of crown, girdle and pavilion."""
    total = p.stone_height or HEIGHT * _short(p)
    return CROWN * total, GIRDLE * total, PAVILION * total


def _opening(p, gap, v):
    """Half the space between two oval stones at distance v from the middle."""
    return gap / 2 + p.stone_along / 2 * (1 - sqrt(max(0.0, 1 - (2 * v / p.stone_across) ** 2)))


def _oval_distance(p, gap, v):
    """Distance from a point in the middle of the gap to the next oval stone."""
    a, b, x = p.stone_along / 2, p.stone_across / 2, gap / 2 + p.stone_along / 2
    return min(sqrt((x - a * cos(t)) ** 2 + (v - b * sin(t)) ** 2) for t in (pi / 2 * i / 60 for i in range(61)))


def bridge_half(p, gap, half):
    """Below square stones the bridges are slimmer than the prongs, so the stones can sit lower."""
    return half if p.shape == OVAL else min(half, max(0.325, gap / 2 + 0.15))


def _prongs(p, gap):
    """Half width of a prong, its range across the band, the range of the rail and the notch."""
    radius, side = p.prong_width / 2, p.stone_across / 2
    reach = radius - p.notch * p.prong_width   # wanted distance from the prong axis to the stone
    nearest = radius + 0.1                     # keeps the two prongs of a gap apart
    half = radius * 1.05
    round_wire = p.prong_shape == ROUND
    if p.shape == RECTANGLE:
        # The outside of the ring follows the stone; the prongs reach inwards over its corners.
        outer = side + p.side_metal
        if p.style == GALLERY and round_wire:
            outer = side + 0.02 + p.stick
        if round_wire:
            centre = outer - half
            if p.style == CLASSIC:   # as far out as the notch allows, like on oval stones
                reach = radius - p.corner_notch * p.prong_width
                if reach > abs(gap) / 2:   # beside the stone the notch is always deep; it gets smaller outside the corner
                    centre = max(centre, side + sqrt(reach ** 2 - (gap / 2) ** 2))
            centre = max(nearest, centre)
            v0, v1 = centre - half, centre + half
            notch = radius - sqrt((gap / 2) ** 2 + max(0.0, centre - side) ** 2)
        else:
            # As square as possible without covering the table.
            cover = max(0.25, 0.75 * (1 - TABLE) / 2 * _short(p))
            v0, v1 = max(0.1, outer - p.prong_width, side - cover), outer
            notch = radius - gap / 2
            if p.prong_shape == V_SHAPE:
                notch = min(notch, p.corner_notch * p.prong_width)
        outer = max(outer, v1)
    else:
        # The space between ovals opens towards the sides: go out as far as the notch allows.
        low, high = nearest, max(nearest, side)
        for _ in range(25):
            middle = (low + high) / 2
            low, high = (middle, high) if _oval_distance(p, gap, middle) < reach else (low, middle)
        centre = low
        notch = radius - _oval_distance(p, gap, centre)
        across = half if round_wire else radius
        v0, v1 = centre - across, centre + across
        outer = max(v1, 0.92 * side)
    if p.prong_shape == V_SHAPE:
        half = max(half, gap / 2 + 0.2)
    if p.style == GALLERY:   # both rails join the prongs directly and follow the stone between them
        return half, v0, v1, v0, v1, notch, bridge_half(p, gap, half), v0
    # The prongs stand on the bridges, so the rails can have their own width.
    outer = v1 if outer - v1 < 0.1 else outer
    inner = edge = max(0.1, outer - p.rail_width)
    if p.shape == RECTANGLE and outer > side + p.side_metal + 0.01:
        inner = edge = max(0.1, min(inner, side - 0.2))   # prongs far outside: the rails still reach below the stones
    if v0 - 0.1 < inner < v1 + 0.1:
        # The cage keeps its lines at the prong; between the prongs the edge of the rail is moved.
        inner, edge = v0, v0 if inner < v0 + 0.05 else min(inner, v1 - 0.15)
    return half, v0, v1, inner, outer, notch, bridge_half(p, gap, half), edge


def max_count(p, radius):
    """Stones that fit when the girdle touches the given radius."""
    return floor(pi / atan((p.stone_along + p.min_gap) / (2 * radius)) + 1e-9)


def _contact(p, edge, outer):
    """Depth below the girdle at which a stone touches the band, in the middle of its side."""
    _, _, pavilion = stone_parts(p)
    side = p.stone_across / 2
    slope = pavilion / (_short(p) / 2 if p.shape == RECTANGLE else side)
    inner = max(0.0, side - edge)
    strip = min(p.softness, (outer - edge) / 3)      # as wide as the inner rounding of the rail
    return slope * max(inner - strip, 0.6 * inner)


def _settle(p, fixed_count, height):
    """Height, number of stones and gap depend on each other; this settles quickly."""
    inner = p.inner_diameter / 2
    short = _short(p)
    _, girdle, pavilion = stone_parts(p)
    height = max(height, p.culet_clearance + pavilion + girdle)
    deepest = p.band_thickness / 4
    for _ in range(30):
        low = inner + height - girdle   # the lower girdle edge is where neighbours meet first
        count = fixed_count or max_count(p, low)
        if count < 3:
            raise ValueError("The stones are too large for this ring size.")
        gap = 2 * low * tan(pi / count) - p.stone_along
        prongs = _prongs(p, gap)
        half, rail, bridge = prongs[0], prongs[7], prongs[6]
        if p.shape == RECTANGLE:
            rail_drop = max(0.0, (p.stone_across / 2 - rail) * pavilion / (short / 2))
            run = (short / 2) / pavilion
        else:
            rail_drop = max(0.0, pavilion * (1 - rail / (p.stone_across / 2)))
            run = (p.stone_along / 2) / pavilion
        rail_drop = min(rail_drop, pavilion)
        inset = bridge - gap / 2
        if p.shape == RECTANGLE:   # below the corner the prong is wider, but the stone is higher
            inset = max(inset, min(half - gap / 2, p.stone_across / 2 - min(rail, prongs[1])))
        bridge_drop = min(pavilion, max(0.0, inset / max(run - tan(pi / count), 0.1)))
        base = p.band_thickness + girdle + MARGIN
        need = base + max(rail_drop - deepest - p.wave, bridge_drop)
        if p.style == CLASSIC and p.seat == NATURAL:
            need = p.band_thickness - p.wave + girdle + _contact(p, rail, prongs[4])
        if p.style == GALLERY:
            need = max(p.band_thickness + p.window + p.gallery_rail + 0.14 + girdle, base + bridge_drop)
        need -= p.sink
        if p.style == GALLERY:
            need = max(need, p.band_thickness + MIN_WINDOW + p.gallery_rail + 0.14 + girdle)
        if need <= height + 1e-9:
            break
        height = need
    scoop = min(deepest, max(0.0, base + rail_drop - p.wave - height))   # only as much as the stone needs
    return height, count, gap, prongs, scoop


def layout(p):
    inner = p.inner_diameter / 2
    crown, girdle, pavilion = stone_parts(p)
    height, count, gap, prongs, scoop = _settle(p, p.count, 0)
    lift = 0.0
    if not p.count and gap > p.max_gap + 1e-9:
        # One more stone, raised until the smallest gap is reached.
        low = (p.stone_along + p.min_gap) / (2 * tan(pi / (count + 1)))
        before = height
        height, count, gap, prongs, scoop = _settle(p, count + 1, low - inner + girdle)
        lift = height - before
    half, v0, v1, rail_inner, rail_outer, notch, bridge, edge = prongs
    # The ring is curved and the stones are flat: at the prongs, a stone is further from the finger.
    side = p.stone_along / 2 * (1 if p.shape == RECTANGLE else 0.8)
    # Up to 3 mm the finished prongs end at the table, on larger stones a little below it.
    tip = crown if _short(p) <= 3.05 else 0.85 * crown
    table = sqrt((inner + height + max(tip, MIN_TIP)) ** 2 + side ** 2) - inner
    top = max(table + p.prong_over_table, height + 0.25) + (p.setting_extra if p.for_setting else 0)
    # Side view of the gap: the line on which the lower part of the next stone lies.
    turn, low = pi / count, inner + height - girdle
    run = _short(p) / 2 if p.shape == RECTANGLE else p.stone_along / 2
    ends = [(z * sin(turn) - x * cos(turn), z * cos(turn) + x * sin(turn) - inner)
            for x, z in ((p.stone_along / 2, low), (p.stone_along / 2 - run, low - pavilion))]
    line = (*ends[0], (ends[1][0] - ends[0][0]) / (ends[0][1] - ends[1][1]))
    seat = line[1] - (max(SEAT_TOP / 2, line[0] + 0.03) - line[0]) / line[2]
    seat = min(seat, top - (p.prong_width / 2 if p.prong_shape == ROUND else 0) - 0.1)
    bottom = 0.0
    if p.style == GALLERY:
        scoop, bottom = 0.0, seat - p.gallery_rail
    elif p.seat != BARS or seat < p.band_thickness + 0.12:
        seat = p.band_thickness
    band = p.band_thickness
    if p.style == CLASSIC and p.seat == NATURAL:
        band = seat = max(p.band_thickness, height - girdle - _contact(p, edge, rail_outer) + p.wave)
    return Layout(count, gap, inner + height, band, top, half, v0, v1,
                  crown + girdle + pavilion, lift, rail_inner, rail_outer, edge, notch, bridge, scoop, seat, bottom, line)


def total_width(p, ring):
    """Width of the metal across the band."""
    half = max(ring.v_outer, ring.rail_outer)
    if p.style == GALLERY and p.shape == OVAL:   # here the rails follow the stones
        half = max(half, p.stone_across / 2 - 0.05)
    elif p.style == GALLERY and p.prong_shape == ROUND:   # the wire itself, without the cage around it
        half = max(p.stone_across / 2 + 0.02, (ring.v_inner + ring.v_outer + p.prong_width) / 2)
    return 2 * half


def tip_height(p, ring):
    """Distance between the tip of a stone and the finger."""
    _, girdle, pavilion = stone_parts(p)
    return ring.girdle_radius - p.inner_diameter / 2 - girdle - pavilion


def tip_cover(p, ring):
    """How far the tip is hidden behind the band at the finger, seen from the side; below zero it is visible."""
    return ring.base_top - p.wave - tip_height(p, ring)


def height_limit(p, ring):
    """The setting that keeps the stones from sitting lower."""
    if ring.lift > 0.005:
        return "Max gap"
    if tip_height(p, ring) < p.culet_clearance + 0.005:
        return "Finger gap"
    if p.style == GALLERY and ring.gallery_bottom - ring.base_top < MIN_WINDOW + 0.12:
        return "Seat rail"
    return "Lower stones"


def warnings(p, ring):
    found = []
    if ring.gap < 0:
        found.append("The stones overlap. Use fewer or smaller stones.")
    elif ring.gap < 0.1:
        found.append("The gap between the stones is very small.")
    elif p.max_gap < p.min_gap - 1e-6:
        found.append("Max gap is smaller than min gap. This lifts the stones.")
    elif ring.gap > p.max_gap + 1e-6:
        found.append("The gap between the stones is larger than your limit.")
    if ring.lift > 0.5:
        found.append(f"Stones raised {ring.lift:.2f} mm to keep the gap. Compare with one stone less.")
    if not 0.4 <= ring.stone_height / _short(p) <= 0.9:
        found.append("Unusual stone height. Please check the measurement.")
    if _short(p) >= 4 and p.prong_width < 0.8:
        found.append("Stones from 4 mm need stronger prongs, 0.80 mm or more.")
    if p.prong_shape != V_SHAPE and ring.notch < 0.08:
        found.append("The prongs hardly hold the stones. Use thicker prongs or a smaller gap.")
    elif ring.notch < NOTCH_RANGE[0] - 0.005:
        found.append("Notches below 0.15 mm are too shallow for daily wear.")
    if p.shape == OVAL and p.prong_width - 2 * ring.notch < 0.25:
        found.append("Two notches leave less than 0.25 mm of metal in each prong.")
    if p.style == CLASSIC and p.seat == BARS and ring.seat_top == p.band_thickness and ring.girdle_radius - p.inner_diameter / 2 > p.band_thickness + 0.4:
        found.append("There is no room for the seat bars.")
    if p.style == GALLERY and min(ring.gallery_bottom - ring.base_top, p.gallery_rail) < 0.395:
        found.append("Rails or windows below 0.4 mm are hard to cast and polish.")
    if p.culet_clearance < 0 and ring.girdle_radius + stone_parts(p)[0] - ring.stone_height < p.inner_diameter / 2:
        found.append("The tips of the stones reach into the finger.")
    if p.sink:
        sector, inner = 2 * pi / ring.count, p.inner_diameter / 2
        left = min(pavilion_height(p, ring, 0, ring.rail_edge), pavilion_height(p, ring, sector / 2 - ring.bridge_half / inner, 0))
        if min(left, ring.base_top - p.wave) < 0.5:
            found.append("Less than 0.5 mm of metal is left below the stones.")
    elif tip_height(p, ring) < 0.1 - 1e-6:
        found.append("The tips of the stones almost touch the finger.")
    if p.wave and ring.base_top - p.wave < 0.7:
        found.append("The wave leaves less than 0.7 mm of band.")
    if ring.prong_top > 3.8:
        found.append("Higher than usual for an eternity ring.")
    if p.band_thickness < 0.8:
        found.append("A band below 0.8 mm may be too weak.")
    window = 2 * pi / ring.count - 2 * atan(ring.prong_half / ring.girdle_radius)
    if window * p.inner_diameter / 2 < 0.4:
        found.append("The openings below the stones are very small.")
    return found


def _lines(edges, softness, step):
    """Grid lines: every edge gets a support line on both sides, long parts are divided."""
    lines = {round(e, 9) for e in edges}
    for a, b in zip(edges, edges[1:]):
        c = min(softness, (b - a) / 3)
        lines |= {round(a + c, 9), round(b - c, 9)}
    lines = sorted(lines)
    result = [lines[0]]
    for a, b in zip(lines, lines[1:]):
        parts = max(1, ceil((b - a) / step - 1e-9))
        result += [a + (b - a) * i / parts for i in range(1, parts + 1)]
    return result


def _corner_width(p, ring, v, full):
    """Half width of a V prong between square stones: the notch over the stone, the whole prong outside."""
    side = p.stone_across / 2
    held = min(full, ring.gap / 2 + p.corner_notch * p.prong_width)
    return held + (full - held) * min(1.0, max(0.0, (v - side) / max(0.05, ring.v_outer - side)))


def _shape_prong(p, ring, x, y, h):
    """Place a point of the square cage on the final shape of the prong.

    x and y run from -1 to 1 along the ring and from the stone side outwards.
    Returns the position along the ring, across the band and the height, in mm.
    Only positions change, never the faces, so the mesh stays closed.
    """
    middle, depth = (ring.v_inner + ring.v_outer) / 2, (ring.v_outer - ring.v_inner) / 2
    if p.prong_shape == SQUARE:
        return x * p.prong_width / 2, middle + y * depth, h
    if p.prong_shape == V_SHAPE:
        v = middle + y * depth
        if p.shape == RECTANGLE:
            narrow = ring.gap / 2 + 0.08
            reach = min(1.0, (v - ring.v_inner) / (p.stone_across / 2 - ring.v_inner))
            width = min(narrow + (ring.prong_half - narrow) * reach, _corner_width(p, ring, v, ring.prong_half))
        else:
            width = _opening(p, ring.gap, min(v, p.stone_across / 2)) + p.notch * p.prong_width
        end = 1 - 0.15 * max(0.0, (h - ring.prong_top + 0.1) / 0.1)
        return x * min(ring.prong_half, width) * end, middle + y * depth * end, h
    # Round wire. The four lines of the cage in each direction become 12 even points on a circle.
    x, y = (t if abs(t) > 0.999 else (1 / 3 if t > 0 else -1 / 3) for t in (x, y))
    ring_part = max(abs(x), abs(y))
    if abs(x) >= abs(y):
        turn = pi / 4 * y / x + (0 if x > 0 else pi)
    else:
        turn = pi / 2 - pi / 4 * x / y + (0 if y > 0 else pi)
    size = radius = p.prong_width / 2
    start = ring.prong_top - radius            # the tip is half a ball
    if h > start + 1e-9:
        size = radius * cos(asin(min(1.0, (h - start) / radius))) * ring_part
        h = start + sqrt(radius ** 2 - size ** 2)
    else:
        size *= ring_part
    size *= ROUND_CAGE
    return size * cos(turn), middle + size * sin(turn), h


def pavilion_height(p, ring, turn, v):
    """Height above the finger of the lower side of a stone, seen from the ring at an angle from its middle."""
    crown, girdle, pavilion = stone_parts(p)
    low = ring.girdle_radius - girdle
    a, b, radius = p.stone_along / 2, p.stone_across / 2, low
    for _ in range(4):
        x = radius * sin(abs(turn))
        if p.shape == RECTANGLE:
            drop = min(a - x, b - abs(v)) * pavilion / min(a, b)
        else:
            drop = pavilion * (1 - sqrt((x / a) ** 2 + (v / b) ** 2))
        radius = (low - min(pavilion, max(0.0, drop))) / cos(turn)
    return radius - p.inner_diameter / 2


def _gallery(p, ring, turn, v, h):
    """Place a point of the two rails: across the band they follow the stone, the upper one also carries it."""
    a, side = p.stone_along / 2, p.stone_across / 2
    upper = h > ring.base_top + 1e-9
    if p.shape == RECTANGLE:
        outer = middle = side + 0.02 if p.prong_shape == ROUND else ring.v_outer
    else:
        middle = side - 0.05
        x = min(0.98, ring.girdle_radius * sin(abs(turn)) / a)
        outer = side * sqrt(1 - x * x) - 0.05
    width = p.rail_width
    if upper:
        # Short enough to have a straight lower side: nothing hangs down into the windows.
        _, girdle, pavilion = stone_parts(p)
        slope = pavilion / (_short(p) / 2 if p.shape == RECTANGLE else side)
        room = ring.girdle_radius - girdle - p.inner_diameter / 2 - ring.gallery_bottom - min(0.3, p.gallery_rail / 2)
        width = max(0.35, min(width, middle - side + room / slope))
    edge = max(0.1, outer - width)
    soft = min(p.softness, (outer - edge) / 4)
    lines = (edge, edge + soft, side if upper and outer > side + 0.1 else outer - soft, outer)
    share = (abs(v) - ring.v_inner) / (ring.v_outer - ring.v_inner)
    line = 0 if share < 1e-6 else 3 if share > 1 - 1e-6 else 1 if share < 0.5 else 2
    across = lines[line]
    if upper:
        top = pavilion_height(p, ring, turn, across) - (0.08 if line == 3 else 0)
        bottom = min(ring.gallery_bottom, top - 0.2)
        h = bottom + (top - bottom) * (h - ring.gallery_bottom) / (ring.seat_top - ring.gallery_bottom)
    else:   # low stones dip between the finger rails, which are hollowed to make room
        h *= min(1.0, (pavilion_height(p, ring, turn, across) - MARGIN) / ring.base_top)
    return h, across if v > 0 else -across


def _bite(p, ring, x, v):
    """How far a point of a prong, seen from above, lies inside the outline of the next stone."""
    if p.shape == RECTANGLE:
        return min(abs(x) - ring.gap / 2, p.stone_across / 2 - v)
    a, b = p.stone_along / 2, p.stone_across / 2
    x = ring.gap / 2 + a - abs(x)
    size = sqrt((x / a) ** 2 + (v / b) ** 2)
    return (1 - size) * size / sqrt((x / a ** 2) ** 2 + (v / b ** 2) ** 2)


def metal(p, ring=None):
    """Vertices and quads of the metal cage."""
    ring = ring or layout(p)
    inner = p.inner_diameter / 2
    sector = 2 * pi / ring.count
    prong = atan(ring.prong_half / ring.girdle_radius)
    soft_angle = p.softness / ring.girdle_radius
    # A soft joint between prong and upper rail would grow into the stone.
    joint = min(p.softness, 0.15) / ring.girdle_radius if p.style == GALLERY else soft_angle

    gallery = p.style == GALLERY
    natural = p.style == CLASSIC and p.seat == NATURAL
    fitted = natural or p.sink > 0   # the band is hollowed like the stones above it
    # Four lines through each prong in both directions, see _shape_prong.
    us = _lines([-prong, prong], soft_angle, 9) + _lines([prong, sector - prong], joint if gallery or not fitted else min(joint, 0.15 / ring.girdle_radius),
                                                             MAX_STEP / 2.5 if gallery or fitted else MAX_STEP)[1:-1]
    marks = sorted({round(v, 9) for v in (ring.v_inner, ring.v_outer, ring.rail_inner, ring.rail_outer)})
    side = [marks[0]]
    for a, b in zip(marks, marks[1:]):
        side += _lines([a, b], p.softness, 9)[1:]
    vs = [-v for v in reversed(side)] + _lines([-marks[0], marks[0]], p.softness, 0.6)[1:-1] + side
    hs = _lines([0.0, ring.base_top], p.softness, 0.6)
    levels = [ring.base_top] + ([ring.gallery_bottom] if gallery else []) + ([ring.seat_top] if ring.seat_top > ring.base_top else [])
    if p.prong_shape == ROUND:
        end = p.prong_width / 2
        start = ring.prong_top - end
        hs += _lines(levels + [start], 0.12, 0.2)[1:]
        hs += [start + end * sin(DOME * i / 3) for i in (1, 2, 3)]
    else:
        hs += _lines(levels + [ring.prong_top], min(p.softness, 0.12), 0.2)[1:]
    mark, mark_push, bites = 0.0, 0.0, {}
    if p.marks:
        _, girdle, _ = stone_parts(p)
        mark = round(ring.seat_line[1] + girdle / 2, 9)   # the girdles meet the prong here
        low, high = max(mark - MARK_HALF, ring.seat_top + 0.02), mark + MARK_HALF
        last = hs[-1]
        if mark > ring.seat_top + 0.02 and high < last - 0.02:
            hs = [h for h in hs if h <= ring.seat_top + 1e-9 or h < low - 0.04 or h > high + 0.04 or h == last]
            hs = sorted(set(hs) | {mark, high} | ({low} if low < mark - 0.02 else set()))
            mark_push = MARK_GAIN[p.prong_shape] * min(p.mark_depth, 0.9 * ring.notch)
        else:
            mark = 0.0
    nu, nv, nh = len(us), len(vs) - 1, len(hs) - 1
    total = nu * ring.count
    ends = us[1:] + [sector - prong]

    outermost = max(ring.v_outer, ring.rail_outer)
    middle, depth = (ring.v_inner + ring.v_outer) / 2, (ring.v_outer - ring.v_inner) / 2
    foot = min(PRONG_FOOT, (ring.prong_top - ring.base_top) / 3)

    def filled(i, j, k):
        if not (0 <= j < nv and 0 <= k < nh):
            return False
        at_prong = (us[i % nu] + ends[i % nu]) / 2 < prong
        v = abs(vs[j] + vs[j + 1]) / 2
        if (hs[k] + hs[k + 1]) / 2 < ring.base_top:
            return (at_prong and v < outermost) or ring.rail_inner < v < ring.rail_outer   # bridges between the stones, rails on both sides
        if ring.gallery_bottom < (hs[k] + hs[k + 1]) / 2 < ring.seat_top:
            if at_prong and v < ring.v_inner:
                return True   # seat bars
            if gallery and v > ring.v_inner:
                return True   # upper rail
        return at_prong and ring.v_inner < v < ring.v_outer      # prongs

    if mark:
        # Only the points inside the outline of a stone move, the deepest ones by the whole depth.
        for u in (u for u in us if abs(u) <= prong + 1e-9):
            for v in (v for v in vs if ring.v_inner - 1e-6 < v < ring.v_outer + 1e-6):
                place = u / prong, (v - middle) / depth
                if max(map(abs, place)) > 0.999:
                    x, y, _ = _shape_prong(p, ring, *place, mark)
                    bites[u, v] = max(0.0, _bite(p, ring, x, y))
    # The outer half of each bite stays, so the marks of two neighbours do not meet.
    deepest = max(bites.values(), default=0) or 1.0
    bites = {key: max(0.0, 2 * bite / deepest - 1) for key, bite in bites.items()}

    verts, index, faces = [], {}, []
    def vertex(i, j, k):
        key = (i % total, j, k)
        if key not in index:
            offset, v, h = us[key[0] % nu], vs[j], hs[k]
            radius = inner + h
            if offset <= prong and abs(v) < marks[0] - 1e-6:
                offset *= ring.bridge_half / ring.prong_half
            elif offset > prong + 1e-6 and ring.v_inner - 1e-6 < abs(v) < ring.v_outer and ring.rail_edge > ring.rail_inner:
                v *= (ring.v_outer - (ring.v_outer - abs(v)) * (ring.v_outer - ring.rail_edge)
                      / (ring.v_outer - ring.v_inner)) / abs(v)
            along, out = radius * sin(offset), radius * cos(offset)
            if gallery and offset > prong + 1e-6:
                h, v = _gallery(p, ring, offset - sector / 2, v, h)
                along, out = (inner + h) * sin(offset), (inner + h) * cos(offset)
            elif h > ring.base_top + 1e-9 and abs(v) < ring.v_inner - 1e-6:
                # Seat bar: its sides have the slope of the stones, so both rest on a surface.
                start, level, widening = ring.seat_line
                along = us[key[0] % nu] / prong * min(ring.bridge_half, start + (level - h) * widening)
                out = radius
            elif h > ring.base_top + 1e-9:   # only prongs reach above the band
                x, y, z = _shape_prong(p, ring, offset / prong, (abs(v) - middle) / depth, h)
                if h == mark:
                    push = mark_push * bites.get((offset, abs(v)), 0) / max(1e-6, sqrt(x ** 2 + (y - middle) ** 2))
                    x, y = x * (1 - push), y - (y - middle) * push
                blend = min(1.0, (h - ring.base_top) / foot)
                if gallery and p.prong_shape == ROUND and abs(v) > middle:
                    blend = 1.0
                along += (x - along) * blend
                out += (inner + z - out) * blend
                v += ((y if v > 0 else -y) - v) * blend
            elif offset > prong + 1e-6 and h > 0:   # hollow below the stone, like a milled seat
                near = min(offset - prong, sector - prong - offset) / (0.3 * (sector - 2 * prong))
                near = min(1.0, near)
                # The seat for the stone is cut into the inner edge only; the outside stays round.
                inside = min(1.0, max(0.0, (ring.rail_outer - abs(v)) / (ring.rail_outer - ring.rail_edge)))
                near = near * near * (3 - 2 * near)
                if fitted:   # a fine grid shows every line, so the wave is one round curve
                    near = sin(pi * (offset - prong) / (sector - 2 * prong)) ** WAVE_ROUND
                out -= ((0 if fitted else ring.scoop * inside) + p.wave) * near * h / ring.base_top
                along = out * tan(offset)
            if h <= ring.base_top + 1e-9:
                footprint = offset <= prong + 1e-6 and ring.v_inner - 1e-6 < abs(v) < ring.v_outer + 1e-6
                if fitted and h > 0 and not footprint and not (gallery and offset > prong + 1e-6):
                    # The band is hollowed exactly like the lower side of the stone above it.
                    fit = pavilion_height(p, ring, sector / 2 - abs(offset), v)
                    depth_here = (radius - out / cos(offset)) * ring.base_top / h   # the wave
                    level = ring.base_top - depth_here
                    out = (inner + h * min(level, fit) / ring.base_top) * cos(offset)
                    along = out * tan(offset)
                if gallery and p.prong_shape == ROUND and footprint and abs(v) > middle:
                    # The outer half of the wire runs down to the finger.
                    along, across, _ = _shape_prong(p, ring, offset / prong, (abs(v) - middle) / depth, h)
                    v = across if v > 0 else -across
                    out = sqrt(radius ** 2 - along ** 2)
            turn = (key[0] // nu) * sector
            index[key] = len(verts)
            verts.append((along * cos(turn) + out * sin(turn), v, out * cos(turn) - along * sin(turn)))
        return index[key]

    corners = (
        ((1, 0, 0), ((1, 0, 0), (1, 0, 1), (1, 1, 1), (1, 1, 0))),
        ((-1, 0, 0), ((0, 0, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1))),
        ((0, 1, 0), ((0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1))),
        ((0, -1, 0), ((0, 0, 0), (0, 0, 1), (1, 0, 1), (1, 0, 0))),
        ((0, 0, 1), ((0, 0, 1), (0, 1, 1), (1, 1, 1), (1, 0, 1))),
        ((0, 0, -1), ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0))),
    )
    for i in range(total):
        for j in range(nv):
            for k in range(nh):
                if not filled(i, j, k):
                    continue
                for (di, dj, dk), quad in corners:
                    if not filled(i + di, j + dj, k + dk):
                        # Reversed, because (u, v, h) is left-handed: faces must point outwards.
                        faces.append(tuple(vertex(i + a, j + b, k + c) for a, b, c in reversed(quad)))
    return verts, faces


def _step_cut(x, y, crown, girdle, pavilion):
    """Square or rectangular stone; the girdle top is at height 0."""
    s = min(x, y)
    table = (1 - TABLE) / 2 * s
    # (distance from the edge, height)
    loops = [(table, crown), (table * 0.45, crown * 0.62), (0, 0), (0, -girdle),
             (s * 0.17, -girdle - pavilion * 0.34), (s * 0.34, -girdle - pavilion * 0.68)]
    verts, faces = [], []
    for inset, z in loops:
        a, b = x / 2 - inset, y / 2 - inset
        verts += [(-a, -b, z), (a, -b, z), (a, b, z), (-a, b, z)]
    faces.append((0, 1, 2, 3))
    for n in range(len(loops) - 1):
        t, l = 4 * n, 4 * n + 4
        faces += [(t + (i + 1) % 4, t + i, l + i, l + (i + 1) % 4) for i in range(4)]
    last, tip, bottom = 4 * len(loops) - 4, len(verts), -girdle - pavilion
    if abs(x - y) < 1e-6:
        verts.append((0, 0, bottom))
        faces += [(last + (i + 1) % 4, last + i, tip) for i in range(4)]
    elif x > y:
        k = (x - y) / 2
        verts += [(-k, 0, bottom), (k, 0, bottom)]
        faces += [(last + 1, last, tip, tip + 1), (last + 2, last + 1, tip + 1),
                  (last + 3, last + 2, tip + 1, tip), (last, last + 3, tip)]
    else:
        k = (y - x) / 2
        verts += [(0, -k, bottom), (0, k, bottom)]
        faces += [(last + 1, last, tip), (last + 2, last + 1, tip, tip + 1),
                  (last + 3, last + 2, tip + 1), (last, last + 3, tip + 1, tip)]
    return verts, faces


def _brilliant(x, y, crown, girdle, pavilion):
    """Oval brilliant with 57 flat facets; the girdle top is at height 0."""
    c = cos(pi / 8)
    star = 0.80                                   # radius of the points between table and girdle
    star_z = crown * (1 - star * c) / (1 - TABLE)  # on the plane of the bezel facets
    low = 0.25
    low_z = -girdle - pavilion * (1 - low * c)

    def point(r, step, z):
        return (r * x / 2 * cos(step * pi / 8), r * y / 2 * sin(step * pi / 8), z)

    verts = [point(TABLE, 2 * i, crown) for i in range(8)]
    verts += [point(star, 2 * i + 1, star_z) for i in range(8)]
    verts += [point(1, i, 0) for i in range(16)]
    verts += [point(1, i, -girdle) for i in range(16)]
    verts += [point(low, 2 * i + 1, low_z) for i in range(8)]
    verts.append((0, 0, -girdle - pavilion))
    T, S, G, B, L, C = 0, 8, 16, 32, 48, 56
    faces = [tuple(range(8))]
    for i in range(8):
        n, q = (i + 1) % 8, (i - 1) % 8
        g, m, e = 2 * i, 2 * i + 1, (2 * i + 2) % 16
        faces += [(T + n, T + i, S + i),
                  (T + i, S + q, G + g, S + i),
                  (S + i, G + g, G + m), (S + i, G + m, G + e),
                  (G + m, G + g, B + g, B + m), (G + e, G + m, B + m, B + e),
                  (L + i, B + m, B + g), (L + i, B + e, B + m),
                  (C, L + i, B + g, L + q)]
    return verts, faces


def stone(p):
    """One stone: X along the ring, Y across the band, Z outwards."""
    return (_step_cut if p.shape == RECTANGLE else _brilliant)(p.stone_along, p.stone_across, *stone_parts(p))


def stones(p, ring=None):
    """All stones in place, as one list of vertices and faces."""
    ring = ring or layout(p)
    base, base_faces = stone(p)
    verts, faces = [], []
    for n in range(ring.count):
        angle = 2 * pi * (n + 0.5) / ring.count
        s, c, first = sin(angle), cos(angle), len(verts)
        for x, y, z in base:
            r = ring.girdle_radius + z
            verts.append((r * s + x * c, y, r * c - x * s))
        faces += [tuple(first + i for i in f) for f in base_faces]
    return verts, faces


def volume(verts, faces):
    """Volume of a closed mesh; positive if the faces point outwards."""
    total = 0.0
    for f in faces:
        ax, ay, az = verts[f[0]]
        for i in range(1, len(f) - 1):
            bx, by, bz = verts[f[i]]
            cx, cy, cz = verts[f[i + 1]]
            total += ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)
    return total / 6
