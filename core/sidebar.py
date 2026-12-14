import bpy

from .registry import ADDON_ID, get_prefs
from . import twins


class TZUTILS_OT_open_settings(bpy.types.Operator):
    bl_idname = "tzutils.open_settings"
    bl_label = "Open Settings"
    bl_description = "open the tzutils preferences, where modules can be turned on and off"

    def execute(self, context):
        bpy.ops.preferences.addon_show(module=ADDON_ID)
        return {'FINISHED'}


def find_tzutils_area(screen):
    # our panel area is a properties editor sitting on the tool tab
    for area in screen.areas:
        if area.type != 'PROPERTIES':
            continue
        if area.spaces.active.context == 'TOOL':
            return area
    return None


class TZUTILS_OT_toggle_panel(bpy.types.Operator):
    bl_idname = "tzutils.toggle_panel"
    bl_label = "TzUtils Panel"
    bl_description = "open or close the tzutils panel to the left of this viewport"

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'VIEW_3D'

    def execute(self, context):
        screen = context.screen
        existing = find_tzutils_area(screen)
        if existing is not None:
            with context.temp_override(area=existing):
                bpy.ops.screen.area_close()
            return {'FINISHED'}

        viewport = context.area
        before = set(a.as_pointer() for a in screen.areas)
        with context.temp_override(area=viewport):
            bpy.ops.screen.area_split(direction='VERTICAL', factor=0.2)

        new_area = None
        for area in screen.areas:
            if area.as_pointer() not in before:
                new_area = area

        if new_area is None:
            self.report({'ERROR'}, "couldn't split the viewport")
            return {'CANCELLED'}

        # whichever half ended up on the left becomes the panel
        left = new_area
        if viewport.x < new_area.x:
            left = viewport

        left.type = 'PROPERTIES'
        left.spaces.active.context = 'TOOL'
        return {'FINISHED'}


def draw_header_button(self, context):
    prefs = get_prefs()
    if prefs is None or not prefs.show_panel_button:
        return

    is_open = find_tzutils_area(context.screen) is not None
    self.layout.operator("tzutils.toggle_panel", text="", icon='PREFERENCES', depress=is_open)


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
    TZUTILS_OT_toggle_panel,
    TZUTILS_OT_open_settings,
    TZUTILS_PT_settings,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.VIEW3D_HT_header.prepend(draw_header_button)
    twins.sync()


def unregister():
    bpy.types.VIEW3D_HT_header.remove(draw_header_button)
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
