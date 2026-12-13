import bpy

from .registry import ADDON_ID


class TZUTILS_OT_open_settings(bpy.types.Operator):
    bl_idname = "tzutils.open_settings"
    bl_label = "Open Settings"
    bl_description = "open the tzutils preferences, where modules can be turned on and off"

    def execute(self, context):
        bpy.ops.preferences.addon_show(module=ADDON_ID)
        return {'FINISHED'}


class TZUTILS_PT_settings(bpy.types.Panel):
    bl_label = "TzUtils"
    bl_idname = "TZUTILS_PT_settings"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    bl_order = 99

    def draw_header(self, context):
        self.layout.label(text="", icon='PREFERENCES')

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        row.operator("tzutils.open_settings", icon='PREFERENCES')
        row.operator("tzutils.dev_reload", text="", icon='FILE_REFRESH')


classes = (
    TZUTILS_OT_open_settings,
    TZUTILS_PT_settings,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
