# catches things that make a render heavier than the viewport suggests

import bpy

from ...core import TzModule, frame_selected, live_objects


# object types that cost something at render time
RENDERED_TYPES = {'MESH', 'CURVE', 'CURVES', 'SURFACE', 'META', 'FONT', 'POINTCLOUD', 'VOLUME', 'LIGHT'}


def level_mismatches(context):
    """(object, modifier) pairs that render heavier than they show in the viewport."""
    found = []
    for obj in live_objects(context):
        for modifier in obj.modifiers:
            if not modifier.show_render:
                continue
            if not modifier.show_viewport:
                found.append((obj, modifier))
                continue
            if modifier.type == 'SUBSURF' and modifier.render_levels > modifier.levels:
                found.append((obj, modifier))
                continue
            if modifier.type == 'MULTIRES' and modifier.render_levels > modifier.levels:
                found.append((obj, modifier))
    found.sort(key=lambda pair: (pair[0].name, pair[1].name))
    return found


def render_only_objects(context):
    """objects you can't see in the viewport that still end up in the render."""
    found = []
    for obj in live_objects(context):
        if obj.type not in RENDERED_TYPES:
            continue
        if obj.hide_render:
            continue
        if obj.visible_get():
            continue
        found.append(obj)
    found.sort(key=lambda o: o.name)
    return found


class TZUTILS_OT_render_doctor_select(bpy.types.Operator):
    bl_idname = "tzutils.render_doctor_select"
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


class TZUTILS_PT_render_doctor_levels(bpy.types.Panel):
    bl_label = "Viewport vs Render"
    bl_idname = "TZUTILS_PT_render_doctor_levels"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED'}
    section_icon = 'MODIFIER'

    def draw(self, context):
        layout = self.layout
        found = level_mismatches(context)

        if not found:
            layout.label(text="Viewport matches render", icon='CHECKMARK')
            return

        col = layout.column(align=True)
        for obj, modifier in found:
            row = col.row(align=True)
            row.scale_y = 0.9
            split = row.split(factor=0.5, align=True)
            is_selected = obj.select_get()
            op = split.operator(
                "tzutils.render_doctor_select",
                text=obj.name,
                icon='OBJECT_DATA',
                emboss=is_selected,
                depress=is_selected,
            )
            op.obj_name = obj.name

            fields = split.row(align=True)
            if not modifier.show_viewport:
                # render only, so let it be turned off right here
                fields.label(text=modifier.name)
                fields.prop(modifier, "show_viewport", text="", emboss=False)
                fields.prop(modifier, "show_render", text="", emboss=False)
            else:
                fields.prop(modifier, "levels", text="")
                fields.prop(modifier, "render_levels", text="")


class TZUTILS_PT_render_doctor_hidden(bpy.types.Panel):
    bl_label = "Hidden But Rendering"
    bl_idname = "TZUTILS_PT_render_doctor_hidden"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED'}
    section_icon = 'HIDE_ON'

    def draw(self, context):
        layout = self.layout
        found = render_only_objects(context)

        if not found:
            layout.label(text="Nothing hidden is rendering", icon='CHECKMARK')
            return

        col = layout.column(align=True)
        for obj in found:
            row = col.row(align=True)
            row.scale_y = 0.9
            row.label(text=obj.name, icon='OUTLINER_OB_%s' % obj.type)
            row.prop(obj, "hide_viewport", text="", emboss=False)
            row.prop(obj, "hide_render", text="", emboss=False)


classes = (
    TZUTILS_OT_render_doctor_select,
    TZUTILS_PT_render_doctor_levels,
    TZUTILS_PT_render_doctor_hidden,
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


class RenderDoctorModule(TzModule):
    id = "render_doctor"
    label = "Render Doctor"
    description = "flags modifiers that render heavier than the viewport and hidden objects that still render"
    usage = (
        "sidebar > TzUtils > Render Doctor",
        "edit viewport/render levels or turn things off right in the list",
    )

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = RenderDoctorModule
