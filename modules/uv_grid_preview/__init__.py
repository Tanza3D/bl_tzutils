import re

import bpy

from ...core import TzModule, get_settings

MARK = "tz_uv_grid_preview_link"  # per-material: "nodename|socketname" it used to feed the output
NODE_NAMES = ("UVGridPreview_Image", "UVGridPreview_UVMap", "UVGridPreview_Missing")
GRID_IMAGE_NAME = "TzUtils UV Grid"


def _get_grid_image():
    img = bpy.data.images.get(GRID_IMAGE_NAME)
    if img is None:
        img = bpy.data.images.new(GRID_IMAGE_NAME, 1024, 1024)
        img.generated_type = 'UV_GRID'
    return img


class TZUTILS_PG_uv_grid_preview_settings(bpy.types.PropertyGroup):
    mode: bpy.props.EnumProperty(
        name="Find UV Map By",
        items=[
            ('SLOT', "Slot", "use the uv map in a fixed slot"),
            ('REGEX', "Name Regex", "use the first uv map whose name matches a regex"),
        ],
        default='SLOT',
    )
    slot: bpy.props.IntProperty(
        name="Slot",
        description="which uv map to preview, counting from 1",
        default=2,
        min=1,
    )
    name_pattern: bpy.props.StringProperty(
        name="Name Regex",
        description="the whole uv map name has to match this",
        default="Lightmap",
    )


def find_uv_map(obj, settings):
    uv_layers = obj.data.uv_layers

    if settings.mode == 'SLOT':
        index = settings.slot - 1
        if index < len(uv_layers):
            return uv_layers[index]
        return None

    pattern = re.compile(settings.name_pattern)
    for uv in uv_layers:
        if pattern.fullmatch(uv.name) is not None:
            return uv
    return None


def pattern_is_valid(settings):
    if settings.mode != 'REGEX':
        return True
    try:
        re.compile(settings.name_pattern)
    except re.error:
        return False
    return True


def _enable_material(mat, obj, settings):
    if mat.get(MARK):
        return

    nt = mat.node_tree
    out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
    if out is None:
        return

    surf = out.inputs["Surface"]
    if not surf.is_linked:
        return

    link = surf.links[0]
    mat[MARK] = f"{link.from_node.name}|{link.from_socket.name}"

    uv_map = find_uv_map(obj, settings)
    if uv_map is None:
        red = nt.nodes.new("ShaderNodeEmission")
        red.name = NODE_NAMES[2]
        red.inputs["Color"].default_value = (1, 0, 0, 1)
        nt.links.new(red.outputs["Emission"], surf)
        return

    uv_node = nt.nodes.new("ShaderNodeUVMap")
    uv_node.name = NODE_NAMES[1]
    uv_node.uv_map = uv_map.name

    img_node = nt.nodes.new("ShaderNodeTexImage")
    img_node.name = NODE_NAMES[0]
    img_node.image = _get_grid_image()

    nt.links.new(uv_node.outputs["UV"], img_node.inputs["Vector"])
    nt.links.new(img_node.outputs["Color"], surf)


def _disable_material(mat):
    nt = mat.node_tree
    stored = mat.get(MARK)
    if not stored:
        return

    node_name, socket_name = stored.split("|", 1)

    for name in NODE_NAMES:
        node = nt.nodes.get(name)
        if node:
            nt.nodes.remove(node)

    out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
    src = nt.nodes.get(node_name)
    if out and src and socket_name in src.outputs:
        nt.links.new(src.outputs[socket_name], out.inputs["Surface"])

    del mat[MARK]


class TZUTILS_OT_uv_grid_preview_toggle(bpy.types.Operator):
    bl_idname = "tzutils.uv_grid_preview_toggle"
    bl_label = "Toggle UV Grid Preview"
    bl_description = "preview a uv map as a checker grid on every object's material, red where an object doesn't have it"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        turning_on = not scene.get("tz_uv_grid_preview_active", False)

        settings = get_settings("uv_grid_preview")
        if turning_on and not pattern_is_valid(settings):
            self.report({'ERROR'}, "Invalid regex pattern")
            return {'CANCELLED'}

        touched = set()
        for obj in bpy.data.objects:
            if obj.type != 'MESH':
                continue
            for slot in obj.material_slots:
                mat = slot.material
                if not mat or not mat.use_nodes or mat.name in touched:
                    continue
                touched.add(mat.name)
                if turning_on:
                    _enable_material(mat, obj, settings)
                else:
                    _disable_material(mat)

        scene["tz_uv_grid_preview_active"] = turning_on
        self.report({'INFO'}, "UV grid preview " + ("enabled" if turning_on else "disabled"))
        return {'FINISHED'}


class TZUTILS_PT_uv_grid_preview(bpy.types.Panel):
    bl_label = "UV Grid Preview"
    bl_idname = "TZUTILS_PT_uv_grid_preview"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    bl_order = 2
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text="", icon='TEXTURE')

    def draw(self, context):
        layout = self.layout
        active = context.scene.get("tz_uv_grid_preview_active", False)
        layout.operator(
            "tzutils.uv_grid_preview_toggle",
            text="Disable Preview" if active else "Enable Preview",
            icon='UV' if not active else 'CANCEL',
            depress=active,
        )
        settings = get_settings("uv_grid_preview")

        col = layout.column()
        col.enabled = not active
        col.row().prop(settings, "mode", expand=True)
        if settings.mode == 'SLOT':
            col.prop(settings, "slot")
        else:
            row = col.row()
            row.alert = not pattern_is_valid(settings)
            row.prop(settings, "name_pattern", text="")

        layout.label(text="red = object doesn't have that uv map", icon='INFO')


classes = (
    TZUTILS_OT_uv_grid_preview_toggle,
    TZUTILS_PT_uv_grid_preview,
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



class UvGridPreviewModule(TzModule):
    id = "uv_grid_preview"
    label = "UV Grid Preview"
    description = "previews a uv map as a checker grid on every material"
    usage = (
        "sidebar > TzUtils > UV Grid Preview to toggle it on and off",
        "pick the uv map by slot or by a name regex, red means an object doesn't have it",
    )
    settings = TZUTILS_PG_uv_grid_preview_settings

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = UvGridPreviewModule
