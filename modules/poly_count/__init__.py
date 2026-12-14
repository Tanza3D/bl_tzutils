# lists every visible mesh's face and tri count, after modifiers, so heavy objects stand out

import bpy
import numpy as np
from bpy.app.handlers import persistent

from ...core import TzModule, get_settings, frame_selected, live_objects


# object name -> (faces, tris), cleared when its geometry changes so the panel doesn't re-count every redraw
_counts = {}

# object names in the order they were last sorted, so the list doesn't jump while editing
_order = []


def mesh_counts(obj, depsgraph):
    """faces and tris of the evaluated mesh, modifiers included."""
    cached = _counts.get(obj.name)
    if cached is not None:
        return cached

    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    faces = len(mesh.polygons)

    totals = np.empty(faces, dtype=np.int32)
    mesh.polygons.foreach_get("loop_total", totals)
    # an n-gon splits into n - 2 tris
    tris = int(totals.sum()) - 2 * faces

    evaluated.to_mesh_clear()

    _counts[obj.name] = (faces, tris)
    return faces, tris


def counted_objects(context):
    objects = []
    for obj in live_objects(context):
        if obj.type != 'MESH':
            continue
        if not obj.visible_get():
            continue
        objects.append(obj)
    return objects


def short_number(value):
    if value >= 1000000:
        return "%.1fM" % (value / 1000000)
    if value >= 1000:
        return "%.1fk" % (value / 1000)
    return str(value)


def sorted_objects(objects, sort_mode, depsgraph):
    if sort_mode == 'TRIS':
        return sorted(objects, key=lambda o: (-mesh_counts(o, depsgraph)[1], o.name))
    return sorted(objects, key=lambda o: o.name)


def resort(self=None, context=None):
    _order.clear()


class TZUTILS_PG_poly_count(bpy.types.PropertyGroup):
    sort_mode: bpy.props.EnumProperty(
        name="Sort",
        items=[
            ('NAME', "Name", "sort objects by name"),
            ('TRIS', "Tris", "heaviest objects first"),
        ],
        default='TRIS',
        update=resort,
    )


class TZUTILS_OT_poly_count_select(bpy.types.Operator):
    bl_idname = "tzutils.poly_count_select"
    bl_label = "Select Object"
    bl_description = "select this object and frame it in the viewport"
    bl_options = {'REGISTER', 'UNDO'}

    obj_name: bpy.props.StringProperty()

    def execute(self, context):
        obj = bpy.data.objects.get(self.obj_name)
        if obj is None:
            return {'CANCELLED'}
        for o in context.view_layer.objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        frame_selected(context)
        return {'FINISHED'}


class TZUTILS_OT_poly_count_resort(bpy.types.Operator):
    bl_idname = "tzutils.poly_count_resort"
    bl_label = "Resort"
    bl_description = "count everything again and sort the list with the new numbers"

    def execute(self, context):
        _counts.clear()
        resort()
        return {'FINISHED'}


class TZUTILS_PT_poly_count(bpy.types.Panel):
    bl_label = "Poly Count"
    bl_idname = "TZUTILS_PT_poly_count"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED'}
    section_icon = 'MESH_DATA'

    def draw(self, context):
        layout = self.layout
        poly_settings = get_settings("poly_count")
        depsgraph = context.evaluated_depsgraph_get()

        objects = counted_objects(context)
        if not objects:
            layout.label(text="No visible meshes", icon='INFO')
            return

        total_faces = 0
        total_tris = 0
        for obj in objects:
            faces, tris = mesh_counts(obj, depsgraph)
            total_faces += faces
            total_tris += tris
        layout.label(
            text="Faces: " + short_number(total_faces) + "   Tris: " + short_number(total_tris),
            icon='MESH_DATA',
        )

        sort_mode = 'TRIS'
        row = layout.row(align=True)
        if poly_settings is not None:
            row.prop(poly_settings, "sort_mode", expand=True)
            sort_mode = poly_settings.sort_mode
        row.operator("tzutils.poly_count_resort", text="", icon='FILE_REFRESH')

        if not _order:
            for obj in sorted_objects(objects, sort_mode, depsgraph):
                _order.append(obj.name)

        by_name = {}
        for obj in objects:
            by_name[obj.name] = obj

        ordered = []
        for name in _order:
            if name in by_name:
                ordered.append(by_name.pop(name))

        # anything new since the last sort goes at the bottom until resorted
        for obj in sorted_objects(by_name.values(), sort_mode, depsgraph):
            _order.append(obj.name)
            ordered.append(obj)

        col = layout.column(align=True)
        for obj in ordered:
            faces, tris = mesh_counts(obj, depsgraph)
            row = col.row(align=True)
            row.scale_y = 0.9
            split = row.split(factor=0.6, align=True)

            is_selected = obj.select_get()
            op = split.operator(
                "tzutils.poly_count_select",
                text=obj.name,
                icon='OBJECT_DATA',
                emboss=is_selected,
                depress=is_selected,
            )
            op.obj_name = obj.name

            numbers = split.row(align=True)
            numbers.alignment = 'RIGHT'
            face_label = numbers.row(align=True)
            face_label.active = False
            face_label.label(text=short_number(faces))
            numbers.label(text=short_number(tris))


@persistent
def _on_depsgraph_update(scene, depsgraph):
    for update in depsgraph.updates:
        if not isinstance(update.id, bpy.types.Object):
            continue
        if not update.is_updated_geometry:
            continue
        _counts.pop(update.id.name, None)


classes = (
    TZUTILS_OT_poly_count_select,
    TZUTILS_OT_poly_count_resort,
    TZUTILS_PT_poly_count,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)

    if _on_depsgraph_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update)


def unregister():
    if _on_depsgraph_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update)

    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass


class PolyCountModule(TzModule):
    id = "poly_count"
    label = "Poly Count"
    description = "lists the face and tri count of every visible mesh, modifiers included"
    usage = (
        "sidebar > TzUtils > Geometry, faces in grey then tris",
        "click an object to select and frame it, hit the refresh button to resort",
    )
    settings = TZUTILS_PG_poly_count

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = PolyCountModule
