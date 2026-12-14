import bpy
from bpy.app.handlers import persistent

from ...core import TzModule, get_settings

# last mode we saw, and which particle modifiers pose mode hid as (object, modifier) names
_pose_state = {"mode": None, "hidden": []}


def fur_modifiers(scene):
    for obj in scene.objects:
        if obj.library is not None:
            continue
        for mod in obj.modifiers:
            if mod.type == 'PARTICLE_SYSTEM':
                yield mod


def fur_is_on(scene):
    for mod in fur_modifiers(scene):
        if mod.show_render and mod.show_viewport:
            return True
    return False


def set_fur(scene, turning_on):
    count = 0
    for mod in fur_modifiers(scene):
        if turning_on:
            if mod.show_render and not mod.show_viewport:
                mod.show_viewport = True
                count += 1
        else:
            if mod.show_viewport:
                mod.show_viewport = False
                count += 1
    return count


def get_fur_amount(self):
    return self.render.simplify_child_particles * 100.0


def set_fur_amount(self, value):
    self.render.simplify_child_particles = value / 100.0


class TZUTILS_OT_performance_toggle_fur(bpy.types.Operator):
    bl_idname = "tzutils.performance_toggle_fur"
    bl_label = "Fur In Viewport"
    bl_description = "show every particle system that renders in the viewport too, or hide them all"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        turning_on = not fur_is_on(scene)
        count = set_fur(scene, turning_on)

        if turning_on:
            self.report({'INFO'}, f"fur on, {count} particle system(s) shown")
        else:
            self.report({'INFO'}, f"fur off, {count} particle system(s) hidden")
        return {'FINISHED'}


class TZUTILS_PG_performance_settings(bpy.types.PropertyGroup):
    hide_fur_when_posing: bpy.props.BoolProperty(
        name="Hide Fur When Posing",
        description="hide the fur on everything the posed armature deforms, and bring it back when you leave pose mode",
        default=False,
    )


def is_deformed_by(obj, armature):
    if obj.parent == armature:
        return True
    for mod in obj.modifiers:
        if mod.type == 'ARMATURE' and mod.object == armature:
            return True
    return False


def hide_fur_for_armature(scene, armature):
    hidden = []
    for obj in scene.objects:
        if obj.library is not None:
            continue
        if not is_deformed_by(obj, armature):
            continue
        for mod in obj.modifiers:
            if mod.type == 'PARTICLE_SYSTEM' and mod.show_viewport:
                mod.show_viewport = False
                hidden.append((obj.name, mod.name))
    return hidden


def restore_fur(hidden):
    for obj_name, mod_name in hidden:
        obj = bpy.data.objects.get(obj_name)
        if obj is None:
            continue
        mod = obj.modifiers.get(mod_name)
        if mod is not None:
            mod.show_viewport = True


@persistent
def on_depsgraph_update(scene, depsgraph):
    mode = bpy.context.mode
    if mode == _pose_state["mode"]:
        return
    previous = _pose_state["mode"]
    _pose_state["mode"] = mode

    settings = get_settings("performance")
    if settings is None or not settings.hide_fur_when_posing:
        return

    if mode == 'POSE':
        armature = bpy.context.active_object
        if armature is not None and armature.type == 'ARMATURE':
            _pose_state["hidden"] = hide_fur_for_armature(scene, armature)
    elif previous == 'POSE':
        restore_fur(_pose_state["hidden"])
        _pose_state["hidden"] = []


@persistent
def on_load_post(dummy):
    _pose_state["mode"] = None
    _pose_state["hidden"] = []


class TZUTILS_PT_performance(bpy.types.Panel):
    bl_label = "Performance"
    bl_idname = "TZUTILS_PT_performance"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    bl_order = 0
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED'}

    def draw_header(self, context):
        # simplify has to be on for subdivisions, fur amount and texture size to do anything
        self.layout.prop(context.scene.render, "use_simplify", text="")

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        render = scene.render
        fur_on = fur_is_on(scene)

        col = layout.column()
        col.enabled = render.use_simplify
        col.prop(render, "simplify_subdivision", text="Subdivisions")
        col.prop(scene, "tz_fur_amount", text="Fur Amount", slider=True)
        cycles = getattr(scene, "cycles", None)
        if cycles is not None:
            col.prop(cycles, "texture_limit", text="Texture Size")

        layout.separator()
        row = layout.row()
        row.operator(
            "tzutils.performance_toggle_fur",
            text="Fur",
            icon='HIDE_OFF' if fur_on else 'HIDE_ON',
            depress=fur_on,
        )

        settings = get_settings("performance")
        if settings is not None:
            layout.prop(settings, "hide_fur_when_posing", text="Hide While Posing")

        if fur_on and render.use_simplify and render.simplify_subdivision < 2:
            row = layout.row()
            row.alert = True
            row.label(text="Subdivisions under 2, fur won't sit right", icon='ERROR')

classes = (
    TZUTILS_OT_performance_toggle_fur,
    TZUTILS_PT_performance,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.tz_fur_amount = bpy.props.FloatProperty(
        name="Fur Amount",
        description="how many child hairs show in the viewport, same as simplify's child particles",
        subtype='PERCENTAGE',
        min=0.0,
        max=100.0,
        get=get_fur_amount,
        set=set_fur_amount,
    )
    if on_depsgraph_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(on_depsgraph_update)
    if on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(on_load_post)


def unregister():
    if on_depsgraph_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(on_depsgraph_update)
    if on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(on_load_post)
    try:
        del bpy.types.Scene.tz_fur_amount
    except AttributeError:
        pass
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass


class PerformanceModule(TzModule):
    id = "performance"
    label = "Performance"
    description = "quick viewport speed controls: subdivisions, fur, child hair amount and texture size"
    usage = (
        "sidebar > TzUtils > Performance, at the top of the tab",
        "Fur On/Off flips every render-enabled particle system at once, pose with it off then check with it on",
        "Hide Fur When Posing hides fur on whatever the posed armature deforms, until you leave pose mode",
    )
    settings = TZUTILS_PG_performance_settings

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = PerformanceModule
