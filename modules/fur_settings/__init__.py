# lists every render-enabled particle system's display and render amount in one place

import bpy

from ...core import TzModule, get_settings, frame_selected, live_objects


def render_particle_systems(obj):
    """the particle systems on obj whose modifier is enabled in render."""
    systems = []
    for modifier in obj.modifiers:
        if modifier.type != 'PARTICLE_SYSTEM':
            continue
        if not modifier.show_render:
            continue
        systems.append(modifier.particle_system)
    return systems


def parent_count(system):
    """the real number of parent strands. once hair is groomed, Number goes stale
    (it can even read 0), so count the strands that are actually there."""
    if system.is_edited:
        return len(system.particles)
    return system.settings.count


def system_density(system, view_mode):
    """how much this system costs at render time, by whatever the list is showing."""
    settings = system.settings
    count = parent_count(system)
    if settings.child_type != 'NONE':
        count = count * settings.rendered_child_count

    # every strand, children included, gets 2^steps segments
    if view_mode == 'STEPS':
        return count * 2 ** settings.render_step
    return count


def object_density(obj, view_mode):
    total = 0
    for system in render_particle_systems(obj):
        total += system_density(system, view_mode)
    return total


# rough cycles cost per curve key: position + radius, the curve segment record and its share of the bvh
BYTES_PER_KEY = 100


def system_vram(system):
    """a rough guess at the render memory of one system's strands."""
    return system_density(system, 'STEPS') * BYTES_PER_KEY


def short_bytes(value):
    if value >= 1024 ** 3:
        return "%.2f GB" % (value / 1024 ** 3)
    if value >= 1024 ** 2:
        return "%.0f MB" % (value / 1024 ** 2)
    return "%.0f KB" % (value / 1024)


def short_number(value):
    if value >= 1000000:
        return "%.1fM" % (value / 1000000)
    if value >= 1000:
        return "%.1fk" % (value / 1000)
    return str(value)


# object names in the order they were last sorted, so the list doesn't jump while editing
_order = []


def sorted_objects(objects, sort_mode, view_mode):
    if sort_mode == 'DENSITY':
        return sorted(objects, key=lambda o: (-object_density(o, view_mode), o.name))
    return sorted(objects, key=lambda o: o.name)


def resort(self=None, context=None):
    _order.clear()


class TZUTILS_PG_fur_settings(bpy.types.PropertyGroup):
    view_mode: bpy.props.EnumProperty(
        name="Show",
        items=[
            ('CHILDREN', "Children Density", "edit the display and render amount"),
            ('STEPS', "Strand Steps", "edit the viewport and render strand steps"),
        ],
        default='CHILDREN',
        update=resort,
    )
    sort_mode: bpy.props.EnumProperty(
        name="Sort",
        items=[
            ('NAME', "Name", "sort objects by name"),
            ('DENSITY', "Density", "densest fur first (rendered strands, times segments per strand when showing strand steps)"),
        ],
        default='NAME',
        update=resort,
    )


class TZUTILS_OT_fur_settings_select(bpy.types.Operator):
    bl_idname = "tzutils.fur_settings_select"
    bl_label = "Select Particle System"
    bl_description = "select this object, make the particle system its active one and frame it in the viewport"
    bl_options = {'REGISTER', 'UNDO'}

    obj_name: bpy.props.StringProperty()
    system_name: bpy.props.StringProperty()

    def execute(self, context):
        obj = bpy.data.objects.get(self.obj_name)
        if obj is None:
            return {'CANCELLED'}
        for o in context.view_layer.objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        index = obj.particle_systems.find(self.system_name)
        if index != -1:
            obj.particle_systems.active_index = index

        frame_selected(context)
        return {'FINISHED'}


class TZUTILS_OT_fur_settings_resort(bpy.types.Operator):
    bl_idname = "tzutils.fur_settings_resort"
    bl_label = "Resort"
    bl_description = "sort the list again with the current numbers"

    def execute(self, context):
        resort()
        return {'FINISHED'}


class TZUTILS_PT_fur_settings(bpy.types.Panel):
    bl_label = "Fur Settings"
    bl_idname = "TZUTILS_PT_fur_settings"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TzUtils'
    # drawn inline by its group, never as a panel of its own
    bl_options = {'INSTANCED'}
    section_icon = 'CURVES'

    def draw(self, context):
        layout = self.layout
        fur_settings = get_settings("fur_settings")

        objects = []
        for obj in live_objects(context):
            if obj.type != 'MESH':
                continue
            if obj.hide_render:
                continue
            if render_particle_systems(obj):
                objects.append(obj)

        if not objects:
            layout.label(text="No particle systems enabled in render", icon='INFO')
            return

        total_vram = 0
        for obj in objects:
            for system in render_particle_systems(obj):
                total_vram += system_vram(system)
        layout.label(text="Fur VRAM: ~" + short_bytes(total_vram), icon='MEMORY')

        sort_mode = 'NAME'
        view_mode = 'CHILDREN'
        if fur_settings is not None:
            layout.row(align=True).prop(fur_settings, "view_mode", expand=True)
            view_mode = fur_settings.view_mode

        row = layout.row(align=True)
        if fur_settings is not None:
            row.prop(fur_settings, "sort_mode", expand=True)
            sort_mode = fur_settings.sort_mode
        row.operator("tzutils.fur_settings_resort", text="", icon='FILE_REFRESH')

        if not _order:
            for obj in sorted_objects(objects, sort_mode, view_mode):
                _order.append(obj.name)

        by_name = {}
        for obj in objects:
            by_name[obj.name] = obj

        ordered = []
        for name in _order:
            if name in by_name:
                ordered.append(by_name.pop(name))

        # anything new since the last sort goes at the bottom until resorted
        for obj in sorted_objects(by_name.values(), sort_mode, view_mode):
            _order.append(obj.name)
            ordered.append(obj)

        col = layout.column(align=True)
        for obj in ordered:
            header = col.row(align=True)
            is_selected = obj.select_get()
            op = header.operator(
                "tzutils.fur_settings_select",
                text=obj.name,
                icon='OBJECT_DATA',
                emboss=is_selected,
                depress=is_selected,
            )
            op.obj_name = obj.name
            op.system_name = ""
            count = header.row(align=True)
            count.alignment = 'RIGHT'
            count.label(text=short_number(object_density(obj, view_mode)))

            for system in render_particle_systems(obj):
                settings = system.settings
                row = col.row(align=True)
                row.scale_y = 0.9
                split = row.split(factor=0.5, align=True)
                name_row = split.row(align=True)
                op = name_row.operator("tzutils.fur_settings_select", text=system.name, emboss=False)
                op.obj_name = obj.name
                op.system_name = system.name
                usage = name_row.row(align=True)
                usage.alignment = 'RIGHT'
                usage.active = False
                usage.label(text=short_number(system_density(system, view_mode)))
                fields = split.row(align=True)

                if view_mode == 'STEPS':
                    fields.prop(settings, "display_step", text="")
                    fields.prop(settings, "render_step", text="")
                # with children, the amounts that matter are the child ones
                elif settings.child_type != 'NONE':
                    fields.prop(settings, "child_percent", text="")
                    fields.prop(settings, "rendered_child_count", text="")
                else:
                    fields.prop(settings, "display_percentage", text="")
                    fields.prop(settings, "count", text="")


classes = (
    TZUTILS_OT_fur_settings_select,
    TZUTILS_OT_fur_settings_resort,
    TZUTILS_PT_fur_settings,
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


class FurSettingsModule(TzModule):
    id = "fur_settings"
    label = "Fur Settings"
    description = "lists the display and render amount of every particle system enabled in render"
    usage = (
        "sidebar > TzUtils > Fur, grouped by object",
        "switch between children density and strand steps, sort by name or by density",
        "click a particle system's name to select and frame its object",
    )
    settings = TZUTILS_PG_fur_settings

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = FurSettingsModule
