# SPDX-License-Identifier: GPL-3.0-or-later
"""Eternity rings with square, rectangular and oval stones. One Blender unit is one millimetre."""
import json
from pathlib import Path
from textwrap import wrap

import bmesh
import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from . import geometry

# Grams per cubic centimetre, typical values; alloys differ by manufacturer.
METALS = (
    ("AU999", "Fine gold 999.9", "", 19.3),
    ("AU750", "Yellow gold 750", "", 15.5),
    ("AU585", "Yellow gold 585", "", 13.5),
    ("PT950", "Platinum 950", "", 20.7),
    ("AG925", "Silver 925", "", 10.4),
    # Add new ones only here at the end: files store the position.
    ("OTHER", "Other material", "Any other alloy, steel or resin. Enter its density below", None),
)
DIAMOND = 3.52


def _params(settings):
    """The settings of the panel as parameters for the geometry."""
    separate = {"prong_width", "notch", "min_gap", "max_gap", "seat", "corner_notch"}   # named differently in the panel
    values = {name: getattr(settings, name) for name in geometry.Params.__dataclass_fields__ if name not in separate}
    if settings.style == geometry.GALLERY:
        values.update(band_thickness=settings.gallery_band, wave=0)
    if settings.shape == geometry.OVAL:
        values.update(
            prong_width=int(settings.prong_size) / 100,
            min_gap=settings.oval_min_gap,
            max_gap=settings.oval_max_gap,
            seat=settings.oval_seat or geometry.BARS)
    else:
        values.update(
            prong_width=int(settings.corner_prong_size) / 100,
            min_gap=settings.min_gap,
            max_gap=settings.max_gap,
            seat=settings.corner_seat or geometry.BARS)
    values["prong_shape"] = settings.prong_shape or geometry.ROUND
    values.update(notch=settings.notch_percent / 100, corner_notch=settings.corner_notch_percent / 100)
    return geometry.Params(**values)


def _fill(mesh, verts, faces):
    mesh.clear_geometry()
    mesh.from_pydata(verts, [], faces)
    mesh.update()


def _density(settings):
    """Of the chosen metal, or the value entered for any other material."""
    return next(m[3] for m in METALS if m[0] == settings.metal) or settings.density


def _weight(settings):
    """Grams of metal; the volume is in cubic millimetres."""
    return settings.metal_volume / 1000 * _density(settings)


def _rebuild(settings, _context=None):
    metal = settings.id_data
    if not settings.is_ring or metal.mode != "OBJECT":
        return
    for name in ("oval_seat", "corner_seat"):
        if not getattr(settings, name):   # a seat that no longer exists
            setattr(settings, name, geometry.BARS)
    settings.metal_volume = 0
    params = _params(settings)
    try:
        ring = geometry.layout(params)
    except ValueError as error:
        settings.message = str(error)
        return
    settings.message = "\n".join(geometry.warnings(params, ring))
    cover = geometry.tip_cover(params, ring)
    settings.result = "\n".join((
        f"{ring.count} stones, {ring.gap:.2f} mm apart",
        f"Band thickness {ring.base_top:.2f} mm",
        f"Stone height {ring.stone_height:.2f} mm",
        f"Total height {ring.prong_top:.2f} mm",
        f"Total width {geometry.total_width(params, ring):.2f} mm",
        f"Notch depth {ring.notch:.2f} mm",
        *(("Ideal {:.2f} to {:.2f} mm".format(*geometry.NOTCH_RANGE),) if params.shape == geometry.OVAL else ()),
        *((f"Window {ring.gallery_bottom - ring.base_top:.2f} mm",) if params.style == geometry.GALLERY else ()),
        f"Tip to finger {round(geometry.tip_height(params, ring), 2) + 0.0:.2f} mm",
        f"Tip {'covered' if cover >= 0 else 'visible'} {abs(cover):.2f} mm",
        f"Lower it with {geometry.height_limit(params, ring)}"))
    _fill(metal.data, *geometry.metal(params, ring))
    metal.data.polygons.foreach_set("use_smooth", [True] * len(metal.data.polygons))
    if settings.stones:
        verts, faces = geometry.stones(params, ring)
        _fill(settings.stones.data, verts, faces)
        settings.stone_carat = geometry.volume(*geometry.stone(params)) / 1000 * DIAMOND / 0.2


def _length(name, default, low, high, text):
    return FloatProperty(name=name, default=default, min=low, max=high, precision=2, step=5,
                         description=text, update=_rebuild)


def _seat(default):
    return EnumProperty(name="Seat", update=_rebuild, default=default, items=(
        # The numbers are saved in files, so they must never change. 3 and 4 were used by older seats.
        (geometry.NATURAL, "On the band", "The stones rest directly on the band. It becomes as high as needed", 0),
        (geometry.BARS, "Bars", "The stones rest on bars between them", 1),
        (geometry.NONE, "Prongs only", "Nothing carries the stones but the prongs", 2)))


class EternityRingSettings(bpy.types.PropertyGroup):
    is_ring: bpy.props.BoolProperty()
    stones: PointerProperty(type=bpy.types.Object)
    message: StringProperty()
    result: StringProperty()
    metal_volume: FloatProperty()
    stone_carat: FloatProperty()

    inner_diameter: _length("Inner diameter", 18, 12, 26, "Ring size as inner diameter in mm")
    shape: EnumProperty(name="Stone", update=_rebuild, items=(
        (geometry.RECTANGLE, "Square / rectangle", "Step cut with sharp corners"),
        (geometry.OVAL, "Oval", "Oval brilliant with 57 facets")))
    stone_along: _length("Along ring", 3, 1.2, 10, "Stone size in the direction of the ring, in mm")
    stone_across: _length("Across band", 3, 1.2, 12, "Stone size across the band, in mm")
    stone_height: _length("Height (0 auto)", 0, 0, 10,
                          "Measured height of the stone from table to tip, in mm. The ring height follows it. "
                          "For uneven stones enter the highest one. 0 uses usual proportions")
    min_gap: _length("Min gap", 0.2, 0, 3, "Smallest distance between two stones, in mm")
    max_gap: _length("Max gap", 0.33, 0, 3,
                     "If the gap is larger, one more stone is added and the setting is raised a little")
    oval_min_gap: _length("Min gap", 0.1, 0, 3, "Smallest distance between two oval stones, in mm")
    oval_max_gap: _length("Max gap", 0.2, 0, 3,
                          "If the gap is larger, one more stone is added and the setting is raised a little")
    count: IntProperty(name="Count (0 auto)", default=0, min=0, max=120, update=_rebuild,
                       description="0 uses as many stones as fit")
    band_thickness: _length("Thickness", 1.0, 0.5, 3, "Metal between finger and stones, in mm")
    style: EnumProperty(name="Style", update=_rebuild, items=(
        (geometry.CLASSIC, "Classic", "One solid band below the stones", 0),
        (geometry.GALLERY, "Open gallery",
         "Two rails with windows between them. The upper rail is the seat of the stones", 1)))
    gallery_band: _length("Finger rail", 0.95, 0.5, 3, "Height of the rail at the finger, in mm")
    gallery_rail: _length("Seat rail", 0.6, 0.4, 2, "Height of the upper rail that carries the stones, in mm")
    window: _length("Window", 0.65, 0.1, 3,
                    "Smallest height of the openings between the two rails, in mm. "
                    "Less brings the stones closer to the finger")
    oval_seat: _seat(geometry.BARS)
    corner_seat: _seat(geometry.BARS)
    stick: _length("Prongs out", 0.45, 0, 0.8, "How far the round prongs stand out of the rails, in mm")
    wave: _length("Wave", 0, 0, 0.6, "Hollow the outer edge between the prongs, in mm. 0 keeps the ring round")
    rail_width: _length("Rail width", 0.8, 0.5, 2.5, "Width of each of the two rails below the stones, in mm")
    prong_size: EnumProperty(name="Prong width", update=_rebuild, default="80", items=[
        (str(n), f"{n / 100:.2f} mm", text) for n, text in (
            (65, "Small stones"), (70, ""), (75, ""), (80, "Stones of 4 to 6 mm"),
            (85, ""), (90, ""), (95, ""), (100, ""),
            # Add new ones only here at the end: files store the position.
            (110, "Strong prongs, best from 3 mm stones"), (120, "Strong prongs, best from 3 mm stones"))])
    corner_prong_size: EnumProperty(name="Prong width", update=_rebuild, default="95", items=[
        (str(n), f"{n / 100:.2f} mm", "Prongs that hold the corners of square and rectangular stones")
        for n in (95, 100, 110, 120)])
    prong_shape: EnumProperty(name="Prongs", update=_rebuild, default=geometry.ROUND, items=(
        # The numbers are saved in files, so they must never change. 1 was used by an older shape.
        (geometry.ROUND, "Round", "Round wire with a half-ball tip", 0),
        (geometry.V_SHAPE, "V", "Pointed between the stones; protects the corners of square stones", 2),
        (geometry.SQUARE, "Square", "Straight block prongs", 3)))
    side_metal: _length("Outer edge", 0.35, 0.1, 1.5, "Metal outside the edge of square and rectangular stones, in mm")
    prong_over_table: _length("Tip height", 0, -0.5, 2,
                              "Finished prong tip compared with the table of the stone, in mm")
    for_setting: bpy.props.BoolProperty(name="Longer for setting", default=False, update=_rebuild,
                                        description="Leave the prongs longer for casting, so the stone setter can work them")
    setting_extra: _length("Extra length", 0.4, 0, 2, "Additional prong length for the stone setter, in mm")
    notch_percent: IntProperty(name="Notch (%)", default=30, min=5, max=33, update=_rebuild,
                               description="How deep each stone goes into a prong, as part of the prong width. "
                                           "A shared prong gets two notches")
    corner_notch_percent: IntProperty(name="Notch (%)", default=50, min=5, max=50, update=_rebuild,
                                      description="How deep each stone goes into a prong, as part of the prong width. "
                                                  "50 lets the whole prong reach over the stones; less moves round prongs outwards")
    softness: _length("Rounding", 0.3, 0.03, 0.3, "Rounding of the metal edges, in mm")
    culet_clearance: _length("Finger gap", 0.3, -0.1, 2,
                             "Smallest distance between the tip of the stone and the finger, in mm. "
                             "The metal below the stones can keep them higher")
    sink: _length("Lower stones", 0, 0, 1.5,
                  "Lower the stones by this much, in mm. The metal below them is hollowed to fit")
    marks: bpy.props.BoolProperty(name="Setting marks", default=False, update=_rebuild,
                                  description="Shallow grooves in the prongs, only where the stones go in. They guide the stone setter")
    mark_depth: _length("Mark depth", 0.05, 0.02, 0.2, "Depth of the marks, in mm. Never deeper than the notch")
    metal: EnumProperty(name="Metal", items=[m[:3] for m in METALS], default="AU750")
    density: FloatProperty(name="Density (g/cm³)", default=10, min=0.5, max=25, precision=2, step=10,
                           description="Weight of one cubic centimetre of your material. Ask your caster or supplier for the value")


def _material(name, **values):
    material = bpy.data.materials.get(name)
    if material is None:
        material = bpy.data.materials.new(name)
        material.use_nodes = True
        shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        for key, value in values.items():
            shader.inputs[key].default_value = value
    return material


def _active_ring(context):
    obj = context.object
    if obj is None:
        return None
    if obj.eternity_ring.is_ring:
        return obj
    parent = obj.parent
    return parent if parent and parent.eternity_ring.is_ring else None


class ETERNITY_OT_add(bpy.types.Operator):
    bl_idname = "mesh.eternity_ring_add"
    bl_label = "Eternity Ring"
    bl_description = "Add an eternity ring that stays editable in the sidebar"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        metal = bpy.data.objects.new("Eternity Ring", bpy.data.meshes.new("Eternity Ring"))
        stones = bpy.data.objects.new("Eternity Stones", bpy.data.meshes.new("Eternity Stones"))
        for obj in (metal, stones):
            context.collection.objects.link(obj)
        stones.parent = metal
        metal.location = context.scene.cursor.location
        metal.data.materials.append(_material(
            "Eternity Metal", **{"Base Color": (0.95, 0.70, 0.33, 1), "Metallic": 1.0, "Roughness": 0.12}))
        stones.data.materials.append(_material(
            "Eternity Stone",
            **{"Base Color": (1, 1, 1, 1), "Roughness": 0.0, "IOR": 2.417, "Transmission Weight": 1.0}))
        rounding = metal.modifiers.new("Rounding", "SUBSURF")
        rounding.levels, rounding.render_levels = 2, 3
        metal.eternity_ring.stones = stones
        metal.eternity_ring.is_ring = True
        _rebuild(metal.eternity_ring)
        for obj in context.selected_objects:
            obj.select_set(False)
        metal.select_set(True)
        context.view_layer.objects.active = metal
        return {"FINISHED"}


SLOTS = 3
# Internal values, and what belongs to one ring and not to a style.
NOT_IN_STYLES = {"rna_type", "name", "is_ring", "stones", "message", "result", "metal_volume", "stone_carat",
                 "inner_diameter", "metal", "density"}
_styles = {}   # slot number as text: {"name": ..., "values": {...}}


def _styles_file():
    """Lives in the user's own folder, so it survives updates of the add-on."""
    return Path(bpy.utils.extension_path_user(__package__, create=True)) / "styles.json"


def _read_styles():
    _styles.clear()
    try:
        found = json.loads(_styles_file().read_text(encoding="utf-8"))
        _styles.update({k: v for k, v in found.items() if isinstance(v["name"], str) and isinstance(v["values"], dict)})
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        _styles.clear()


def _write_styles():
    path = _styles_file()
    new = path.with_suffix(".tmp")   # a crash while writing never damages the old file
    new.write_text(json.dumps(_styles, indent=1), encoding="utf-8")
    new.replace(path)


class _StyleOperator:
    slot: IntProperty(min=1, max=SLOTS, default=1, options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _active_ring(context) is not None


class ETERNITY_OT_style_save(_StyleOperator, bpy.types.Operator):
    bl_idname = "object.eternity_ring_style_save"
    bl_label = "Save style"
    bl_description = "Save stones and setting of this ring, without the ring size"

    title: StringProperty(name="Name", default="", maxlen=40)

    def invoke(self, context, _event):
        old = _styles.get(str(self.slot))
        self.title = old["name"] if old else f"Style {self.slot}"
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, _context):
        self.layout.prop(self, "title")
        if str(self.slot) in _styles:
            self.layout.label(text="Replaces the saved style.", icon="ERROR")

    def execute(self, context):
        settings = _active_ring(context).eternity_ring
        names = [p.identifier for p in settings.bl_rna.properties if p.identifier not in NOT_IN_STYLES]
        before = dict(_styles)
        _styles[str(self.slot)] = {
            "name": self.title.strip() or f"Style {self.slot}",
            "values": {name: getattr(settings, name) for name in names}}
        try:
            _write_styles()
        except OSError as error:
            _styles.clear()
            _styles.update(before)
            self.report({"ERROR"}, f"The style could not be saved: {error}")
            return {"CANCELLED"}
        return {"FINISHED"}


class ETERNITY_OT_style_load(_StyleOperator, bpy.types.Operator):
    bl_idname = "object.eternity_ring_style_load"
    bl_label = "Use style"
    bl_description = "Use this style for the ring. The ring size stays"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        style = _styles.get(str(self.slot))
        if style is None:
            return {"CANCELLED"}
        settings = _active_ring(context).eternity_ring
        settings.is_ring = False   # build once, not after every value
        try:
            for name, value in style["values"].items():
                if name in settings.bl_rna.properties and name not in NOT_IN_STYLES:
                    try:
                        setattr(settings, name, value)
                    except (TypeError, ValueError):
                        pass   # saved by another version
        finally:
            settings.is_ring = True
        _rebuild(settings)
        return {"FINISHED"}


# Reset keeps the size, the stone, the style and the metal: they are decisions, not fine tuning.
KEPT_BY_RESET = NOT_IN_STYLES | {"shape", "stone_along", "stone_across", "stone_height", "style"}


class ETERNITY_OT_reset(bpy.types.Operator):
    bl_idname = "object.eternity_ring_reset"
    bl_label = "Reset settings"
    bl_description = ("Back to the starting values. Ring size, stone, style, metal and your saved styles stay. "
                      "Ctrl+Z brings the settings back")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _active_ring(context) is not None

    def execute(self, context):
        settings = _active_ring(context).eternity_ring
        for prop in settings.bl_rna.properties:
            if prop.identifier not in KEPT_BY_RESET:
                settings.property_unset(prop.identifier)   # does not rebuild
        _rebuild(settings)
        return {"FINISHED"}


def _loose_stones(scene):
    """Stones that stayed behind when their ring was deleted. They can be hidden and still be rendered."""
    used = {obj.eternity_ring.stones for obj in bpy.data.objects if obj.eternity_ring.is_ring}
    return [obj for obj in scene.objects
            if obj.type == "MESH" and obj.name.startswith("Eternity Stones") and obj.parent is None and obj not in used]


class ETERNITY_OT_loose(bpy.types.Operator):
    bl_idname = "scene.eternity_ring_loose_stones"
    bl_label = "Remove loose stones"
    bl_description = "Remove stones whose ring was deleted. They show up in renders, even when hidden with the eye"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        loose = _loose_stones(context.scene)
        for obj in loose:
            bpy.data.objects.remove(obj)
        self.report({"INFO"}, f"Removed: {len(loose)}")
        return {"FINISHED"}


class ETERNITY_OT_units(bpy.types.Operator):
    bl_idname = "scene.eternity_ring_units"
    bl_label = "Use millimetres in this scene"
    bl_description = "Show one Blender unit as one millimetre. Objects do not change their size in units"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        units = context.scene.unit_settings
        units.system, units.scale_length, units.length_unit = "METRIC", 0.001, "MILLIMETERS"
        return {"FINISHED"}


def _print_mesh(context, ring):
    """The rounded metal as it will be printed, as a new BMesh."""
    evaluated = ring.evaluated_get(context.evaluated_depsgraph_get())
    result = bmesh.new()
    result.from_mesh(evaluated.data)
    return result


def _is_printable(mesh):
    return all(e.is_manifold and e.is_contiguous for e in mesh.edges) and all(v.is_manifold for v in mesh.verts)


class ETERNITY_OT_check(bpy.types.Operator):
    bl_idname = "object.eternity_ring_check"
    bl_label = "Check and weigh"
    bl_description = "Check that the metal is one closed mesh and calculate its weight"

    @classmethod
    def poll(cls, context):
        return _active_ring(context) is not None

    def execute(self, context):
        ring = _active_ring(context)
        mesh = _print_mesh(context, ring)
        closed, volume = _is_printable(mesh), mesh.calc_volume(signed=True)
        mesh.free()
        if not closed or volume <= 0:
            self.report({"ERROR"}, "The metal is not a closed mesh.")
            return {"CANCELLED"}
        ring.eternity_ring.metal_volume = volume
        self.report({"INFO"}, "The metal is one closed mesh.")
        return {"FINISHED"}


class ETERNITY_OT_export(bpy.types.Operator, ExportHelper):
    bl_idname = "export_mesh.eternity_ring_stl"
    bl_label = "Export metal as STL"
    bl_description = "Export the metal without stones, in millimetres"
    filename_ext = ".stl"
    filter_glob: StringProperty(default="*.stl", options={"HIDDEN"})
    shrinkage: FloatProperty(name="Casting allowance (%)", default=0, min=0, max=10, precision=2,
                             description="Enlarge the model to make up for shrinkage. Ask your caster for the value")

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _active_ring(context) is not None

    def execute(self, context):
        ring = _active_ring(context)
        mesh = _print_mesh(context, ring)
        closed = _is_printable(mesh)
        mesh.free()
        if not closed:
            self.report({"ERROR"}, "The metal is not a closed mesh; nothing was exported.")
            return {"CANCELLED"}
        if any(abs(s - 1) > 1e-4 for s in ring.matrix_world.to_scale()):
            self.report({"ERROR"}, "The ring is scaled. Set its scale to 1 and change the size in the panel.")
            return {"CANCELLED"}
        active, selected = context.view_layer.objects.active, list(context.selected_objects)
        for obj in selected:
            obj.select_set(False)
        ring.select_set(True)
        context.view_layer.objects.active = ring
        try:
            bpy.ops.wm.stl_export(filepath=self.filepath, export_selected_objects=True, apply_modifiers=True,
                                  global_scale=1 + self.shrinkage / 100, use_scene_unit=False)
        finally:
            ring.select_set(False)
            for obj in selected:
                obj.select_set(True)
            context.view_layer.objects.active = active
        return {"FINISHED"}


def _setting_names(settings):
    """Settings of the box "Setting", in order. Only those that matter for the chosen style, stone and prongs."""
    oval = settings.shape == geometry.OVAL
    gallery = settings.style == geometry.GALLERY
    names = ["style"]
    if gallery:
        names += ["gallery_band", "window", "gallery_rail"]
    else:
        names += ["band_thickness", "wave", "oval_seat" if oval else "corner_seat"]
    names += ["rail_width", "prong_shape", "prong_size" if oval else "corner_prong_size", "prong_over_table",
              "for_setting"]
    if settings.for_setting:
        names.append("setting_extra")
    if oval:
        names.append("notch_percent")
    elif gallery and settings.prong_shape == geometry.ROUND:
        names.append("stick")
    else:
        if settings.prong_shape != geometry.SQUARE:
            names.append("corner_notch_percent")
        names.append("side_metal")
    names += ["softness", "marks"]
    if settings.marks:
        names.append("mark_depth")
    return names + ["sink", "culet_clearance"]


def _draw_warning(layout, text):
    """A warning in red, in as many lines as the width of the panel needs."""
    context = bpy.context
    width = context.region.width / context.preferences.system.ui_scale if context.region else 300
    column = layout.column(align=True)
    column.alert = True
    for number, line in enumerate(wrap(text, max(20, int((width - 80) / 6.5)))):
        column.label(text=line, icon="BLANK1" if number else "ERROR")


def _draw_scene_hints(layout, scene):
    if abs(scene.unit_settings.scale_length - 0.001) > 1e-6:
        layout.operator("scene.eternity_ring_units", icon="DRIVER_DISTANCE")
    if _loose_stones(scene):
        box = layout.box()
        _draw_warning(box, "Stones without a ring; they will be rendered.")
        box.operator("scene.eternity_ring_loose_stones", icon="TRASH")


def _draw_styles(layout):
    box = layout.box()
    box.label(text="My styles")
    for slot in range(1, SLOTS + 1):
        style, row = _styles.get(str(slot)), box.row(align=True)
        use = row.row(align=True)
        use.enabled = style is not None
        use.operator("object.eternity_ring_style_load", text=style["name"] if style else "Empty").slot = slot
        row.operator("object.eternity_ring_style_save", text="", icon="FILE_TICK").slot = slot
    layout.operator("object.eternity_ring_reset", icon="LOOP_BACK")


def _draw_settings(layout, settings):
    gaps = ("oval_min_gap", "oval_max_gap") if settings.shape == geometry.OVAL else ("min_gap", "max_gap")
    for title, names in (
        ("Size", ("inner_diameter",)),
        ("Stones", ("shape", "stone_along", "stone_across", "stone_height", *gaps, "count")),
        ("Setting", _setting_names(settings)),
    ):
        box = layout.box()
        box.label(text=title)
        for name in names:
            box.prop(settings, name)


def _draw_result(layout, settings):
    warnings = [line for line in settings.message.split("\n") if line]
    if settings.metal == "AU999":
        warnings.append("Fine gold is too soft for prongs like these.")
    if warnings:
        box = layout.box()
        for text in warnings:
            _draw_warning(box, text)
    box = layout.box()
    for line in settings.result.split("\n"):
        box.label(text=line, icon="INFO")
    box.label(text=f"{settings.stone_carat:.2f} ct per diamond")
    box.prop(settings, "metal")
    if settings.metal == "OTHER":
        box.prop(settings, "density")
    box.operator("object.eternity_ring_check", icon="CHECKMARK")
    if settings.metal_volume:
        box.label(text=f"Weight: {_weight(settings):.2f} g ({_density(settings):.2f} g/cm³)")


class ETERNITY_PT_panel(bpy.types.Panel):
    bl_idname = "ETERNITY_PT_panel"
    bl_label = "Eternity Ring"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Eternity"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        _draw_scene_hints(layout, context.scene)
        ring = _active_ring(context)
        if ring is None:
            layout.operator("mesh.eternity_ring_add", icon="MESH_TORUS")
            return
        if ring.mode != "OBJECT":
            _draw_warning(layout, "Leave Edit Mode (Tab) first.")
            layout = layout.column()
            layout.enabled = False
        _draw_styles(layout)
        _draw_settings(layout, ring.eternity_ring)
        _draw_result(layout, ring.eternity_ring)
        layout.operator("export_mesh.eternity_ring_stl", icon="EXPORT")


CLASSES = (
    EternityRingSettings,
    ETERNITY_OT_add,
    ETERNITY_OT_style_save,
    ETERNITY_OT_style_load,
    ETERNITY_OT_reset,
    ETERNITY_OT_loose,
    ETERNITY_OT_units,
    ETERNITY_OT_check,
    ETERNITY_OT_export,
    ETERNITY_PT_panel,
)


def _menu(self, _context):
    self.layout.operator("mesh.eternity_ring_add", icon="MESH_TORUS")


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.eternity_ring = PointerProperty(type=EternityRingSettings)
    bpy.types.VIEW3D_MT_mesh_add.append(_menu)
    _read_styles()


def unregister():
    bpy.types.VIEW3D_MT_mesh_add.remove(_menu)
    del bpy.types.Object.eternity_ring
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
