import bpy

from ..asset_visibility_handler import apply_auto_hide_layer

from ...core import TzModule


# asset id types -> the bpy.data collection they load into
DATA_ATTRS = {
    'COLLECTION': "collections",
    'OBJECT': "objects",
    'MATERIAL': "materials",
    'NODETREE': "node_groups",
    'WORLD': "worlds",
    'ACTION': "actions",
    'BRUSH': "brushes",
    'MESH': "meshes",
    'IMAGE': "images",
}


def find_layer_collection(layer_coll, collection):
    if layer_coll.collection == collection:
        return layer_coll
    for child in layer_coll.children:
        found = find_layer_collection(child, collection)
        if found:
            return found
    return None


def append_asset(asset):
    attr = DATA_ATTRS.get(asset.id_type)
    if attr is None:
        return None

    with bpy.data.libraries.load(asset.full_library_path, link=False) as (data_from, data_to):
        if asset.name in getattr(data_from, attr):
            setattr(data_to, attr, [asset.name])

    loaded = getattr(data_to, attr)
    if not loaded or loaded[0] is None:
        return None
    return loaded[0]


class TZUTILS_OT_asset_append_here(bpy.types.Operator):
    bl_idname = "tzutils.asset_append_here"
    bl_label = "Append To Current Collection"
    bl_description = "append the selected assets into the active collection at the world origin, without touching the selection"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(getattr(context, "selected_assets", None))

    def execute(self, context):
        view_layer = context.view_layer
        target = view_layer.active_layer_collection.collection

        appended = 0
        skipped = 0

        for asset in context.selected_assets:
            if asset.local_id is not None or not asset.full_library_path:
                # already in this file, nothing to append
                skipped += 1
                continue

            data = append_asset(asset)
            if data is None:
                self.report({'WARNING'}, f"couldn't append {asset.name}")
                skipped += 1
                continue

            if isinstance(data, bpy.types.Collection):
                target.children.link(data)
                layer_coll = find_layer_collection(view_layer.layer_collection, data)
                if layer_coll is not None:
                    apply_auto_hide_layer(layer_coll)
            elif isinstance(data, bpy.types.Object):
                target.objects.link(data)
                if data.parent is None:
                    data.location = (0.0, 0.0, 0.0)

            appended += 1

        if appended == 0:
            self.report({'WARNING'}, "nothing appended")
            return {'CANCELLED'}

        message = f"appended {appended} asset(s) into {target.name}"
        if skipped:
            message += f", skipped {skipped}"
        self.report({'INFO'}, message)
        return {'FINISHED'}


def draw_menu(self, context):
    self.layout.separator()
    self.layout.operator("tzutils.asset_append_here", icon='APPEND_BLEND')


classes = (
    TZUTILS_OT_asset_append_here,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.ASSETBROWSER_MT_context_menu.append(draw_menu)


def unregister():
    bpy.types.ASSETBROWSER_MT_context_menu.remove(draw_menu)
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass


class AssetAppendModule(TzModule):
    id = "asset_append"
    label = "Append To Current Collection"
    description = "right-click append for assets that drops them at the origin in the active collection"
    usage = (
        "asset browser > right-click an asset > Append To Current Collection",
        "keeps your selection, and re-applies Asset Visibility's saved hiding on collections",
    )

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = AssetAppendModule
