import bpy

from ...core import TzModule

def draw_interpolation_dropdown(self, context):
    layout = self.layout
    layout.label(text="Interp:")
    layout.prop(context.preferences.edit, "keyframe_new_interpolation_type", text="")

def register():
    for header in (
        bpy.types.DOPESHEET_HT_header,
        bpy.types.GRAPH_HT_header,
        bpy.types.NLA_HT_header,
    ):
        header.append(draw_interpolation_dropdown)

def unregister():
    try: 
        for header in (
            bpy.types.DOPESHEET_HT_header,
            bpy.types.GRAPH_HT_header,
            bpy.types.NLA_HT_header,
        ):
            header.remove(draw_interpolation_dropdown)
    except:
        print("eh")



class InterpolationToggleModule(TzModule):
    id = "interpolation_toggle"
    label = "Interpolation Toggle"
    description = "default keyframe interpolation switch above the timeline"
    usage = (
        "dropdown in the dope sheet, graph editor and nla headers",
        "sets blender's default interpolation for new keyframes",
    )

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = InterpolationToggleModule
