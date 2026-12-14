# small dot at each light's position tinted to its actual color
# blender doesn't expose light color on the built-in gizmo, so this fakes it
# area lights get their real shape (rect/square/disk/ellipse) + a direction line instead

import bpy
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
import math

from ...core import TzModule

_handler = None

def _circle_verts(segments=24):
    verts = []
    for i in range(segments):
        angle = 2 * math.pi * i / segments
        verts.append((math.cos(angle), math.sin(angle)))
    return verts

_CIRCLE = _circle_verts()

def _light_rgb(light):
    col = light.color
    # normalize so dim/bright lights still show a clear hue
    max_c = max(col[0], col[1], col[2], 0.0001)
    return col[0] / max_c, col[1] / max_c, col[2] / max_c

def _draw_dot(shader, origin, right, up, radius, color):
    coords = [origin + right * x * radius + up * y * radius for x, y in _CIRCLE]
    batch = batch_for_shader(shader, 'TRI_FAN', {"pos": coords})
    shader.uniform_float("color", color)
    batch.draw(shader)

def _area_shape_local_verts(light):
    shape = light.shape
    sx = light.size
    sy = light.size_y if shape in ('RECTANGLE', 'ELLIPSE') else light.size

    if shape in ('SQUARE', 'RECTANGLE'):
        hx, hy = sx / 2, sy / 2
        return [
            Vector((-hx, -hy, 0)), Vector((hx, -hy, 0)),
            Vector((hx, hy, 0)), Vector((-hx, hy, 0)),
        ]
    else:  # DISK, ELLIPSE
        rx, ry = sx / 2, sy / 2
        return [Vector((math.cos(a) * rx, math.sin(a) * ry, 0)) for a in
                (2 * math.pi * i / 32 for i in range(32))]

def _draw():
    space = bpy.context.space_data
    if space is None or not space.overlay.show_overlays:
        return

    region = bpy.context.region
    region_data = bpy.context.region_data
    if region_data is None or region is None:
        return

    view_inv = region_data.view_matrix.inverted()
    view_rot = region_data.view_matrix.to_3x3().inverted()
    right = view_rot @ Vector((1, 0, 0))
    up = view_rot @ Vector((0, 1, 0))
    cam_pos = view_inv.translation

    from bpy_extras.view3d_utils import region_2d_to_location_3d

    def world_units_per_pixel(world_pos):
        # distance between two points 1px apart on screen, at world_pos's depth
        p1 = region_2d_to_location_3d(region, region_data, (region.width / 2, region.height / 2), world_pos)
        p2 = region_2d_to_location_3d(region, region_data, (region.width / 2 + 1, region.height / 2), world_pos)
        return (p2 - p1).length

    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('LESS_EQUAL')

    for obj in bpy.context.view_layer.objects:
        if obj.type != 'LIGHT':
            continue
        if not obj.visible_get():
            continue

        light = obj.data
        r, g, b = _light_rgb(light)
        origin = obj.matrix_world.translation
        # push a touch toward the camera so it doesn't z-fight with the real icon
        push = (cam_pos - origin).normalized() * 0.01

        if light.type == 'AREA':
            local_verts = _area_shape_local_verts(light)
            world_verts = [obj.matrix_world @ v + push for v in local_verts]

            gpu.state.line_width_set(2)
            loop = world_verts + [world_verts[0]]
            batch = batch_for_shader(shader, 'LINE_STRIP', {"pos": loop})
            shader.uniform_float("color", (r, g, b, 0.9))
            batch.draw(shader)

            # direction line along local -Z, sized off the smaller side
            sx = light.size
            sy = light.size_y if light.shape in ('RECTANGLE', 'ELLIPSE') else light.size
            line_len = min(sx, sy)
            start = obj.matrix_world @ Vector((0, 0, 0)) + push
            end = obj.matrix_world @ Vector((0, 0, -line_len)) + push
            batch = batch_for_shader(shader, 'LINES', {"pos": [start, end]})
            shader.uniform_float("color", (r, g, b, 0.9))
            batch.draw(shader)
        else:
            px_radius = 5
            radius = px_radius * world_units_per_pixel(origin)
            _draw_dot(shader, origin + push, right, up, radius, (r, g, b, 0.9))

    gpu.state.line_width_set(1)
    gpu.state.blend_set('NONE')
    gpu.state.depth_test_set('NONE')

# --- lights list panel, since blender's outliner icons can't be tinted ---

class TZUTILS_OT_lights_select(bpy.types.Operator):
    bl_idname = "tzutils.lights_select"
    bl_label = "Select Light"
    bl_description = "select this light and make it active"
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
        return {'FINISHED'}

class TZUTILS_PT_lights(bpy.types.Panel):
    bl_label = "Lights"
    bl_idname = "TZUTILS_PT_lights"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    bl_order = 1
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED'}

    def draw_header(self, context):
        self.layout.label(text="", icon='LIGHT')

    def draw(self, context):
        layout = self.layout
        lights = [o for o in context.view_layer.objects if o.type == 'LIGHT']

        if not lights:
            layout.label(text="No lights in scene", icon='INFO')
            return

        col = layout.column(align=True)
        for obj in sorted(lights, key=lambda o: o.name):
            split = col.split(factor=0.15, align=True)
            split.prop(obj.data, "color", text="")
            op = split.operator("tzutils.lights_select", text=obj.name, icon='LIGHT_%s' % obj.data.type, emboss=(obj == context.active_object))
            op.obj_name = obj.name

classes = (
    TZUTILS_OT_lights_select,
    TZUTILS_PT_lights,
)

def register():
    global _handler
    for cls in classes:
        bpy.utils.register_class(cls)
    _handler = bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_VIEW')


def unregister():
    global _handler
    if _handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handler, 'WINDOW')
        _handler = None
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass



class LightColorOverlayModule(TzModule):
    id = "light_color_overlay"
    label = "Light Colour Overlay"
    description = "draws each light in the viewport tinted to its real colour"
    usage = (
        "draws in the viewport automatically",
        "sidebar > TzUtils > Lights lists every light, click one to select it",
    )

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = LightColorOverlayModule
