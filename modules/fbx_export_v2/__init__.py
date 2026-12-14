import bpy
import os
import re
import numpy as np
from bpy.app.handlers import persistent

from .. import lightmap_uvs
from ..custom_fbx_exporter import _mesh_surface_area

from ...core import TzModule
from ...core.groups import draw_sections


OVERRIDE_ITEMS = [
    ('SCENE', "Scene", "use the scene-wide setting"),
    ('ON', "On", "always on for this object"),
    ('OFF', "Off", "always off for this object"),
]

OVERRIDE_FIELDS = ("apply_modifiers", "rebake_lightmap", "wipe_materials", "strip_uvs")


def mark_initialized(self, context):
    self.initialized = True


class TZUTILS_PG_fbx2_scene_settings(bpy.types.PropertyGroup):
    wipe_materials: bpy.props.BoolProperty(
        name="Wipe Materials",
        description="remove every material except KP_ ones",
        default=False,
    )
    strip_uvs: bpy.props.BoolProperty(
        name="Strip UV Maps",
        description="remove every uv map whose name doesn't match the keep pattern",
        default=False,
    )
    keep_uv_pattern: bpy.props.StringProperty(
        name="Keep UV Maps",
        description="regex, uv maps whose whole name matches this survive stripping",
        default="Oven|automap|KP_.*",
    )
    apply_modifiers: bpy.props.BoolProperty(
        name="Apply Modifiers",
        description="apply modifiers before exporting, so booleans can still use objects that get skipped",
        default=True,
    )
    rebake_lightmap: bpy.props.BoolProperty(
        name="Rebake Lightmap",
        description="regenerate lightmap uvs on objects whose surface area changed when their modifiers were applied",
        default=True,
    )
    collections_as_empties: bpy.props.BoolProperty(
        name="Collections As Empties",
        description="turn each collection into an empty in the fbx, with its objects parented under it",
        default=True,
    )
    output_folder: bpy.props.StringProperty(
        name="Output Folder",
        description="where the fbx goes, empty means next to the blend file",
        default="",
        subtype='DIR_PATH',
    )


class TZUTILS_PG_fbx2_object_settings(bpy.types.PropertyGroup):
    initialized: bpy.props.BoolProperty(default=False)
    skip_export: bpy.props.BoolProperty(
        name="Skip Export",
        description="leave this object out of the fbx. it's removed after modifiers are applied, so booleans can still use it",
        default=False,
        update=mark_initialized,
    )
    wipe_materials: bpy.props.EnumProperty(name="Wipe Materials", items=OVERRIDE_ITEMS, default='SCENE', update=mark_initialized)
    strip_uvs: bpy.props.EnumProperty(name="Strip UV Maps", items=OVERRIDE_ITEMS, default='SCENE', update=mark_initialized)
    apply_modifiers: bpy.props.EnumProperty(name="Apply Modifiers", items=OVERRIDE_ITEMS, default='SCENE', update=mark_initialized)
    rebake_lightmap: bpy.props.EnumProperty(name="Rebake Lightmap", items=OVERRIDE_ITEMS, default='SCENE', update=mark_initialized)


class TZUTILS_PG_fbx2_collection_settings(bpy.types.PropertyGroup):
    initialized: bpy.props.BoolProperty(default=False)
    skip_export: bpy.props.BoolProperty(
        name="Skip Export",
        description="leave everything in this collection, and the collections inside it, out of the fbx",
        default=False,
        update=mark_initialized,
    )
    flatten: bpy.props.BoolProperty(
        name="Flatten",
        description="don't make an empty for this collection, its objects go straight into the parent one",
        default=False,
    )


def adopt_v1_settings(obj):
    # first time we see an object, carry over whatever v1 had set on it,
    # including what its old EXCLUDE_ / KP_ name prefix meant
    s = obj.tz_fbx2
    if s.initialized:
        return

    changed = False
    if obj.name.startswith("EXCLUDE_"):
        s.skip_export = True
        changed = True
    if obj.name.startswith("KP_"):
        for field in OVERRIDE_FIELDS:
            setattr(s, field, 'OFF')
        changed = True

    v1 = getattr(obj, "tz_export", None)
    if v1 is None:
        if changed:
            s.initialized = True
        return

    if v1.skip_export:
        s.skip_export = True
        changed = True
    if v1.skip_material_destruction:
        s.wipe_materials = 'OFF'
        s.strip_uvs = 'OFF'
        changed = True
    if v1.skip_lightmap_rebake:
        s.rebake_lightmap = 'OFF'
        changed = True

    if changed:
        s.initialized = True


def adopt_v1_collection(col):
    s = col.tz_fbx2
    if s.initialized:
        return
    if col.name.startswith("EXCLUDE_"):
        s.skip_export = True
        s.initialized = True


def migrate_file():
    for obj in bpy.data.objects:
        if obj.library is None:
            adopt_v1_settings(obj)
    for col in bpy.data.collections:
        if col.library is None:
            adopt_v1_collection(col)


def skipped_collections(scene):
    # a skipped collection takes everything nested inside it along with it
    names = set()

    def walk(col, parent_skipped):
        skipped = parent_skipped or col.tz_fbx2.skip_export
        if skipped:
            names.add(col.name)
        for child in col.children:
            walk(child, skipped)

    for child in scene.collection.children:
        walk(child, False)
    return names


def resolve(obj, scene, field):
    value = getattr(obj.tz_fbx2, field)
    if value == 'ON':
        return True
    if value == 'OFF':
        return False
    return getattr(scene.tz_fbx2, field)


def layer_excluded_objects(view_layer):
    # objects whose only collections are switched off in the view layer
    visible = set()

    def walk(lc):
        if lc.exclude:
            return
        for obj in lc.collection.objects:
            visible.add(obj.name)
        for child in lc.children:
            walk(child)

    walk(view_layer.layer_collection)
    return visible


def is_skipped(obj, excluded_collections):
    for col in obj.users_collection:
        if col.name in excluded_collections:
            return True
    return obj.tz_fbx2.skip_export


def wipe_materials(mesh):
    kp_slots = {
        i: mat for i, mat in enumerate(mesh.materials)
        if mat and mat.name.startswith("KP_")
    }
    kp_mats = [kp_slots[i] for i in sorted(kp_slots.keys())]
    old_to_new = {
        old_i: new_i
        for new_i, old_i in enumerate(sorted(kp_slots.keys()))
    }

    n_polys = len(mesh.polygons)
    if n_polys > 0:
        indices = np.empty(n_polys, dtype=np.int32)
        mesh.polygons.foreach_get("material_index", indices)
        remapped = np.vectorize(lambda x: old_to_new.get(x, 0))(indices)
        mesh.polygons.foreach_set("material_index", remapped)

    for new_i, mat in enumerate(kp_mats):
        if new_i < len(mesh.materials):
            mesh.materials[new_i] = mat
        else:
            mesh.materials.append(mat)

    while len(mesh.materials) > len(kp_mats):
        mesh.materials.pop(index=len(mesh.materials) - 1)


def strip_uvs(mesh, keep_pattern):
    to_remove = [uv.name for uv in mesh.uv_layers if keep_pattern.fullmatch(uv.name) is None]
    for name in to_remove:
        mesh.uv_layers.remove(mesh.uv_layers[name])

    if "Oven" in mesh.uv_layers:
        mesh.uv_layers.active = mesh.uv_layers["Oven"]


def build_collection_empties(scene, view_layer, keep_names):
    placed = set()

    def place(obj, parent_empty):
        if obj.name in placed or obj.name not in keep_names:
            return
        placed.add(obj.name)
        if obj.parent is not None or parent_empty is None:
            return
        world = obj.matrix_world.copy()
        obj.parent = parent_empty
        obj.matrix_world = world

    def walk(lc, parent_empty):
        for child in lc.children:
            if child.exclude:
                continue
            col = child.collection
            empty = parent_empty
            if not col.tz_fbx2.flatten:
                empty = bpy.data.objects.new(col.name, None)
                scene.collection.objects.link(empty)
                empty.parent = parent_empty
            for obj in col.objects:
                place(obj, empty)
            walk(child, empty)

    walk(view_layer.layer_collection, None)


def count_export(context):
    scene = context.scene
    excluded = skipped_collections(scene)
    visible = layer_excluded_objects(context.view_layer)
    kept = 0
    skipped = 0
    for obj in scene.objects:
        if obj.name not in visible:
            continue
        if is_skipped(obj, excluded):
            skipped += 1
        else:
            kept += 1
    return kept, skipped


class TZUTILS_OT_fbx2_export(bpy.types.Operator):
    bl_idname = "tzutils.fbx2_export"
    bl_label = "Export FBX"
    bl_description = "save, apply the export settings to the scene, export an fbx, then reopen the saved file"

    def execute(self, context):
        blend_path = bpy.data.filepath
        if not blend_path:
            self.report({'ERROR'}, "save the blend file first")
            return {'CANCELLED'}

        scene = context.scene
        settings = scene.tz_fbx2

        try:
            keep_pattern = re.compile(settings.keep_uv_pattern)
        except re.error:
            self.report({'ERROR'}, "Invalid keep uv regex")
            return {'CANCELLED'}

        folder = os.path.dirname(blend_path)
        if settings.output_folder:
            folder = bpy.path.abspath(settings.output_folder)
        filename = os.path.splitext(os.path.basename(blend_path))[0]
        fbx_path = os.path.join(folder, filename + ".fbx")

        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        bpy.ops.wm.save_mainfile()

        try:
            view_layer = context.view_layer
            migrate_file()
            excluded = skipped_collections(scene)
            visible = layer_excluded_objects(view_layer)

            objects = [o for o in scene.objects if o.name in visible]

            skipped = [o for o in objects if is_skipped(o, excluded)]
            kept = [o for o in objects if not is_skipped(o, excluded)]
            kept_meshes = [o for o in kept if o.type == 'MESH']

            # apply modifiers first, skipped objects might be boolean cutters etc
            to_apply = []
            for obj in kept_meshes:
                if not obj.modifiers:
                    continue
                if not obj.visible_get():
                    continue
                if resolve(obj, scene, "apply_modifiers"):
                    to_apply.append(obj)

            area_before = {}
            for obj in to_apply:
                if resolve(obj, scene, "rebake_lightmap"):
                    area_before[obj.name] = _mesh_surface_area(obj)

            if to_apply:
                bpy.ops.object.select_all(action='DESELECT')
                for obj in to_apply:
                    obj.hide_select = False
                    obj.select_set(True)
                view_layer.objects.active = to_apply[0]
                bpy.ops.object.convert(target='MESH')
                bpy.ops.object.select_all(action='DESELECT')

            # only now is it safe to drop the skipped ones
            for obj in skipped:
                bpy.data.objects.remove(obj)
            bpy.ops.outliner.orphans_purge(do_recursive=True)

            lightmap_uvs._updating = True
            try:
                for obj_name, before in area_before.items():
                    obj = bpy.data.objects.get(obj_name)
                    if obj is None:
                        continue
                    area_now = _mesh_surface_area(obj)
                    if before > 0 and abs(area_now - before) / before <= 0.001:
                        continue
                    try:
                        lightmap_uvs.generate_lightmap_uv(obj)
                        lightmap_uvs.mark_clean(obj)
                    except Exception as e:
                        self.report({'WARNING'}, f"lightmap UV failed on {obj.name}: {e}")
            finally:
                lightmap_uvs._updating = False

            done_meshes = set()
            for obj in kept_meshes:
                if obj.data.name in done_meshes:
                    continue
                done_meshes.add(obj.data.name)
                if resolve(obj, scene, "wipe_materials"):
                    wipe_materials(obj.data)
                if resolve(obj, scene, "strip_uvs"):
                    strip_uvs(obj.data, keep_pattern)

            if settings.collections_as_empties:
                keep_names = {o.name for o in kept}
                build_collection_empties(scene, view_layer, keep_names)

            bpy.ops.export_scene.fbx(
                filepath=fbx_path,
                use_selection=False,
                apply_scale_options='FBX_SCALE_ALL',
                add_leaf_bones=False,
            )

        except Exception as e:
            self.report({'ERROR'}, f"export failed: {str(e)}")
            bpy.ops.wm.open_mainfile(filepath=blend_path)
            return {'CANCELLED'}

        bpy.ops.wm.open_mainfile(filepath=blend_path)
        self.report({'INFO'}, f"exported to {fbx_path}")
        return {'FINISHED'}


class TZUTILS_OT_fbx2_preset(bpy.types.Operator):
    bl_idname = "tzutils.fbx2_preset"
    bl_label = "Load Preset"
    bl_description = "set the scene settings to match one of the old exporters"
    bl_options = {'REGISTER', 'UNDO'}

    preset: bpy.props.EnumProperty(
        items=[
            ('WORLD', "World", "apply modifiers and rebake lightmaps, keep materials and uv maps"),
            ('AVATAR', "Avatar", "wipe materials and extra uv maps, leave modifiers live"),
        ],
    )

    def execute(self, context):
        s = context.scene.tz_fbx2
        if self.preset == 'WORLD':
            s.wipe_materials = False
            s.strip_uvs = False
            s.apply_modifiers = True
            s.rebake_lightmap = True
        else:
            s.wipe_materials = True
            s.strip_uvs = True
            s.apply_modifiers = False
            s.rebake_lightmap = False
        return {'FINISHED'}


class TZUTILS_OT_fbx2_apply_to_selected(bpy.types.Operator):
    bl_idname = "tzutils.fbx2_apply_to_selected"
    bl_label = "Apply To Selected"
    bl_description = "copy the active object's export settings onto every selected object"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.object is not None and len(context.selected_objects) > 1

    def execute(self, context):
        src = context.object.tz_fbx2
        count = 0
        for obj in context.selected_objects:
            if obj == context.object:
                continue
            dst = obj.tz_fbx2
            dst.skip_export = src.skip_export
            for field in OVERRIDE_FIELDS:
                setattr(dst, field, getattr(src, field))
            dst.initialized = True
            count += 1
        self.report({'INFO'}, f"copied export settings to {count} object(s)")
        return {'FINISHED'}


class TZUTILS_PT_fbx2_export(bpy.types.Panel):
    bl_label = "FBX Export V2"
    bl_idname = "TZUTILS_PT_fbx2_export"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    bl_order = 0
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED', 'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text="", icon='EXPORT')

    def draw(self, context):
        layout = self.layout
        kept, skipped = count_export(context)
        layout.label(text=f"{kept} object(s) out, {skipped} skipped")
        layout.operator("tzutils.fbx2_export", icon='EXPORT')

        draw_sections(layout, context, (
            "TZUTILS_PT_fbx2_scene",
            "TZUTILS_PT_fbx2_object",
            "TZUTILS_PT_fbx2_collection",
        ), boxed=False)


class TZUTILS_PT_fbx2_scene(bpy.types.Panel):
    bl_label = "Scene Settings"
    bl_idname = "TZUTILS_PT_fbx2_scene"
    section_icon = 'SCENE_DATA'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED', 'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        s = context.scene.tz_fbx2

        row = layout.row(align=True)
        row.operator("tzutils.fbx2_preset", text="World").preset = 'WORLD'
        row.operator("tzutils.fbx2_preset", text="Avatar").preset = 'AVATAR'

        col = layout.column(align=True)
        col.prop(s, "apply_modifiers")
        col.prop(s, "rebake_lightmap")
        col.prop(s, "wipe_materials")
        col.prop(s, "strip_uvs")

        row = layout.row()
        row.enabled = s.strip_uvs
        try:
            re.compile(s.keep_uv_pattern)
        except re.error:
            row.alert = True
        row.prop(s, "keep_uv_pattern", text="Keep UVs")

        layout.prop(s, "collections_as_empties", text="Collection Empties")
        layout.prop(s, "output_folder", text="Output")


class TZUTILS_PT_fbx2_object(bpy.types.Panel):
    bl_label = "Object"
    bl_idname = "TZUTILS_PT_fbx2_object"
    section_icon = 'OBJECT_DATA'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED'}

    @classmethod
    def poll(cls, context):
        return context.object is not None

    @classmethod
    def section_title(cls, context):
        return f"Object: {context.object.name}"

    def draw(self, context):
        layout = self.layout
        o = context.object.tz_fbx2

        layout.prop(o, "skip_export")
        col = layout.column(align=True)
        col.enabled = not o.skip_export
        for field in OVERRIDE_FIELDS:
            split = col.split(factor=0.45, align=True)
            split.label(text=o.bl_rna.properties[field].name)
            split.row(align=True).prop(o, field, expand=True)
        layout.operator("tzutils.fbx2_apply_to_selected", icon='DUPLICATE')


class TZUTILS_PT_fbx2_collection(bpy.types.Panel):
    bl_label = "Collection"
    bl_idname = "TZUTILS_PT_fbx2_collection"
    section_icon = 'OUTLINER_COLLECTION'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED', 'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        lc = context.view_layer.active_layer_collection
        return lc is not None and lc.collection != context.scene.collection

    @classmethod
    def section_title(cls, context):
        return f"Collection: {context.view_layer.active_layer_collection.collection.name}"

    def draw(self, context):
        layout = self.layout
        collection = context.view_layer.active_layer_collection.collection
        col_settings = collection.tz_fbx2
        layout.prop(col_settings, "skip_export")
        row = layout.row()
        row.enabled = context.scene.tz_fbx2.collections_as_empties and not col_settings.skip_export
        row.prop(col_settings, "flatten")

@persistent
def adopt_on_load(dummy):
    migrate_file()


def migrate_now():
    # the file that's already open when the module turns on
    migrate_file()
    return None


classes = (
    TZUTILS_PG_fbx2_scene_settings,
    TZUTILS_PG_fbx2_object_settings,
    TZUTILS_PG_fbx2_collection_settings,
    TZUTILS_OT_fbx2_export,
    TZUTILS_OT_fbx2_preset,
    TZUTILS_OT_fbx2_apply_to_selected,
    TZUTILS_PT_fbx2_export,
    TZUTILS_PT_fbx2_scene,
    TZUTILS_PT_fbx2_object,
    TZUTILS_PT_fbx2_collection,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.tz_fbx2 = bpy.props.PointerProperty(type=TZUTILS_PG_fbx2_scene_settings)
    bpy.types.Object.tz_fbx2 = bpy.props.PointerProperty(type=TZUTILS_PG_fbx2_object_settings)
    bpy.types.Collection.tz_fbx2 = bpy.props.PointerProperty(type=TZUTILS_PG_fbx2_collection_settings)
    bpy.app.handlers.load_post.append(adopt_on_load)
    bpy.app.timers.register(migrate_now, first_interval=0.0)


def unregister():
    if adopt_on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(adopt_on_load)
    for name in ("tz_fbx2",):
        for owner in (bpy.types.Scene, bpy.types.Object, bpy.types.Collection):
            try:
                delattr(owner, name)
            except AttributeError:
                pass
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass


class FbxExportV2Module(TzModule):
    id = "fbx_export_v2"
    label = "FBX Export V2"
    description = "fbx export with collections as empties and per-object settings that fall back to scene ones"
    usage = (
        "sidebar > TzUtils > FBX Export V2, World and Avatar load the old exporters' behaviour",
        "per object: Scene, On or Off for each option, v1 flags carry over the first time",
        "collections can be skipped or flattened. old EXCLUDE_ / KP_ names are migrated to settings on load",
    )

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = FbxExportV2Module
