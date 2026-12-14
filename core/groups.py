import bpy


class LayoutProxy:
    # stands in for a panel so a section's draw() can run into any layout
    def __init__(self, layout):
        self.layout = layout


def draw_sections(layout, context, idnames, boxed=True):
    """draws each registered section panel as a box with its title on top and
    its contents underneath. sections don't collapse: layout panels pile their
    own padding and backgrounds on top of the box, which made it unreadable."""
    for idname in idnames:
        cls = getattr(bpy.types, idname, None)
        if cls is None:
            continue
        poll = getattr(cls, "poll", None)
        if poll is not None and not poll(context):
            continue

        if boxed:
            target = layout.box()
        else:
            target = layout.column()
            target.separator(type='LINE')

        title = cls.bl_label
        if hasattr(cls, "section_title"):
            title = cls.section_title(context)

        row = target.row(align=True)
        if hasattr(cls, "draw_header"):
            cls.draw_header(LayoutProxy(row), context)
            row.label(text=title)
        else:
            row.label(text=title, icon=getattr(cls, "section_icon", 'NONE'))

        cls.draw(LayoutProxy(target), context)


class TzGroupPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'

    # sidebar panels that sit inside this group, by bl_idname
    children = ()

    @classmethod
    def poll(cls, context):
        # hide the group when every module inside it is turned off
        for idname in cls.children:
            if hasattr(bpy.types, idname):
                return True
        return False

    def draw(self, context):
        draw_sections(self.layout, context, self.children)


class TZUTILS_PT_group_viewport(TzGroupPanel, bpy.types.Panel):
    bl_label = "Viewport"
    bl_idname = "TZUTILS_PT_group_viewport"
    bl_order = 0
    children = ("TZUTILS_PT_performance", "TZUTILS_PT_lights")

    def draw_header(self, context):
        self.layout.label(text="", icon='VIEW3D')


class TZUTILS_PT_group_uvs(TzGroupPanel, bpy.types.Panel):
    bl_label = "UVs"
    bl_idname = "TZUTILS_PT_group_uvs"
    bl_order = 1
    bl_options = {'DEFAULT_CLOSED'}
    children = ("TZUTILS_PT_uv_grid_preview", "TZUTILS_PT_lightmap_uvs")

    def draw_header(self, context):
        self.layout.label(text="", icon='UV')


class TZUTILS_PT_group_export(TzGroupPanel, bpy.types.Panel):
    bl_label = "Export"
    bl_idname = "TZUTILS_PT_group_export"
    bl_order = 2
    bl_options = {'DEFAULT_CLOSED'}
    children = ("TZUTILS_PT_fbx2_export", "TZUTILS_PT_stl_export")

    def draw_header(self, context):
        self.layout.label(text="", icon='EXPORT')


class TZUTILS_PT_group_fur(TzGroupPanel, bpy.types.Panel):
    bl_label = "Fur"
    bl_idname = "TZUTILS_PT_group_fur"
    bl_order = 3
    bl_options = {'DEFAULT_CLOSED'}
    children = ("TZUTILS_PT_fur_settings",)

    def draw_header(self, context):
        self.layout.label(text="", icon='CURVES')


class TZUTILS_PT_group_geometry(TzGroupPanel, bpy.types.Panel):
    bl_label = "Geometry"
    bl_idname = "TZUTILS_PT_group_geometry"
    bl_order = 4
    bl_options = {'DEFAULT_CLOSED'}
    children = ("TZUTILS_PT_poly_count", "TZUTILS_PT_duplicate_meshes")

    def draw_header(self, context):
        self.layout.label(text="", icon='MESH_DATA')


class TZUTILS_PT_group_render_doctor(TzGroupPanel, bpy.types.Panel):
    bl_label = "Render Doctor"
    bl_idname = "TZUTILS_PT_group_render_doctor"
    bl_order = 5
    bl_options = {'DEFAULT_CLOSED'}
    children = ("TZUTILS_PT_render_doctor_levels", "TZUTILS_PT_render_doctor_hidden")

    def draw_header(self, context):
        self.layout.label(text="", icon='RENDER_STILL')


class TZUTILS_PT_group_legacy(TzGroupPanel, bpy.types.Panel):
    bl_label = "Legacy"
    bl_idname = "TZUTILS_PT_group_legacy"
    bl_order = 6
    bl_options = {'DEFAULT_CLOSED'}
    children = ("TZUTILS_PT_fbx_export",)

    def draw_header(self, context):
        self.layout.label(text="", icon='FILE_BACKUP')


classes = (
    TZUTILS_PT_group_viewport,
    TZUTILS_PT_group_uvs,
    TZUTILS_PT_group_export,
    TZUTILS_PT_group_fur,
    TZUTILS_PT_group_geometry,
    TZUTILS_PT_group_render_doctor,
    TZUTILS_PT_group_legacy,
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
