# finds objects that carry their own copy of identical mesh data, so they can share one mesh

import hashlib

import bpy
import numpy as np

from ...core import TzModule, frame_selected, live_objects


# lists of object names that share identical geometry, filled by the scan
_groups = []


def array_hash(collection, attribute, size, dtype):
    values = np.empty(len(collection) * size, dtype=dtype)
    collection.foreach_get(attribute, values)
    if dtype == np.float32:
        # tiny float noise from copies shouldn't split a group
        values = np.round(values, 4)
    return hashlib.blake2b(values.tobytes(), digest_size=16).hexdigest()


def mesh_signature(mesh):
    """everything that would change the look if two objects swapped mesh data."""
    parts = [
        len(mesh.vertices),
        len(mesh.edges),
        len(mesh.polygons),
        array_hash(mesh.vertices, "co", 3, np.float32),
        array_hash(mesh.polygons, "loop_total", 1, np.int32),
        array_hash(mesh.loops, "vertex_index", 1, np.int32),
    ]

    for layer in mesh.uv_layers:
        parts.append(layer.name)
        parts.append(array_hash(layer.uv, "vector", 2, np.float32))

    for material in mesh.materials:
        if material is None:
            parts.append("")
        else:
            parts.append(material.name)

    if mesh.shape_keys is not None:
        for block in mesh.shape_keys.key_blocks:
            parts.append(block.name)
            parts.append(array_hash(block.data, "co", 3, np.float32))

    return tuple(parts)


def wasted_faces(group):
    first = bpy.data.objects.get(group[0])
    if first is None:
        return 0
    return len(first.data.polygons) * (len(group) - 1)


def short_number(value):
    if value >= 1000000:
        return "%.1fM" % (value / 1000000)
    if value >= 1000:
        return "%.1fk" % (value / 1000)
    return str(value)


def bone_shapes():
    """objects used as custom bone shapes, they never render so there's nothing to save."""
    shapes = set()
    for obj in bpy.data.objects:
        if obj.type != 'ARMATURE' or obj.pose is None:
            continue
        for bone in obj.pose.bones:
            if bone.custom_shape is not None:
                shapes.add(bone.custom_shape)
    return shapes


class TZUTILS_OT_duplicate_meshes_scan(bpy.types.Operator):
    bl_idname = "tzutils.duplicate_meshes_scan"
    bl_label = "Scan"
    bl_description = "find objects in the scene with identical but separate mesh data"

    def execute(self, context):
        by_signature = {}
        seen_meshes = set()
        shapes = bone_shapes()

        for obj in sorted(live_objects(context), key=lambda o: o.name):
            if obj.type != 'MESH':
                continue
            if obj in shapes:
                continue
            if obj.data.library is not None:
                continue
            # objects already sharing a mesh only need checking once
            if obj.data.name in seen_meshes:
                continue
            seen_meshes.add(obj.data.name)

            signature = mesh_signature(obj.data)
            by_signature.setdefault(signature, []).append(obj.name)

        _groups.clear()
        for names in by_signature.values():
            if len(names) > 1:
                _groups.append(names)
        _groups.sort(key=lambda g: -wasted_faces(g))

        self.report({'INFO'}, "found %d set(s) of duplicate meshes" % len(_groups))
        return {'FINISHED'}


class TZUTILS_OT_duplicate_meshes_link(bpy.types.Operator):
    bl_idname = "tzutils.duplicate_meshes_link"
    bl_label = "Link"
    bl_description = "make every object in this set use the first one's mesh. modifiers stay per object"
    bl_options = {'REGISTER', 'UNDO'}

    index: bpy.props.IntProperty()

    def execute(self, context):
        if self.index >= len(_groups):
            return {'CANCELLED'}

        group = _groups[self.index]
        first = bpy.data.objects.get(group[0])
        if first is None:
            return {'CANCELLED'}

        # every object sharing a duplicate mesh follows along, not just the one scanned
        old_meshes = set()
        for name in group[1:]:
            obj = bpy.data.objects.get(name)
            if obj is not None:
                old_meshes.add(obj.data)

        linked = 0
        for obj in context.scene.objects:
            if obj.type != 'MESH':
                continue
            if obj.data not in old_meshes:
                continue
            obj.data = first.data
            linked += 1

        _groups.pop(self.index)
        self.report({'INFO'}, "linked %d object(s) to '%s'" % (linked, first.data.name))
        return {'FINISHED'}


class TZUTILS_OT_duplicate_meshes_select(bpy.types.Operator):
    bl_idname = "tzutils.duplicate_meshes_select"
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


class TZUTILS_PT_duplicate_meshes(bpy.types.Panel):
    bl_label = "Duplicate Meshes"
    bl_idname = "TZUTILS_PT_duplicate_meshes"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED'}
    section_icon = 'DUPLICATE'

    def draw(self, context):
        layout = self.layout
        layout.operator("tzutils.duplicate_meshes_scan", icon='VIEWZOOM')

        if not _groups:
            layout.label(text="Nothing found, or not scanned yet", icon='INFO')
            return

        for index, group in enumerate(_groups):
            col = layout.column(align=True)
            header = col.row(align=True)
            header.label(text="%d copies, %s faces spare" % (len(group), short_number(wasted_faces(group))))
            op = header.operator("tzutils.duplicate_meshes_link", text="Link", icon='LINKED')
            op.index = index

            for name in group:
                obj = bpy.data.objects.get(name)
                if obj is None:
                    continue
                row = col.row(align=True)
                row.scale_y = 0.9
                is_selected = obj.select_get()
                op = row.operator(
                    "tzutils.duplicate_meshes_select",
                    text=name,
                    icon='OBJECT_DATA',
                    emboss=is_selected,
                    depress=is_selected,
                )
                op.obj_name = name


classes = (
    TZUTILS_OT_duplicate_meshes_scan,
    TZUTILS_OT_duplicate_meshes_link,
    TZUTILS_OT_duplicate_meshes_select,
    TZUTILS_PT_duplicate_meshes,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    _groups.clear()
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass


class DuplicateMeshesModule(TzModule):
    id = "duplicate_meshes"
    label = "Duplicate Meshes"
    description = "finds objects with identical but separate mesh data and links them to one shared mesh"
    usage = (
        "sidebar > TzUtils > Geometry > Duplicate Meshes, hit Scan",
        "Link makes a set share the first object's mesh, modifiers stay per object",
    )

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = DuplicateMeshesModule
