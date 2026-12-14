import importlib
import os
import pkgutil

import bpy
from bpy.props import BoolProperty, PointerProperty

from . import twins


ADDON_ID = __package__.split(".")[0]

modules = []
active = set()
prefs_class = None


def discover():
    modules.clear()
    modules_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "modules")
    for info in pkgutil.iter_modules([modules_path]):
        if not info.ispkg:
            continue
        mod = importlib.import_module(f"{ADDON_ID}.modules.{info.name}")
        tz_module = getattr(mod, "tz_module", None)
        if tz_module is None:
            print(f"TzUtils: {info.name} has no tz_module, skipping")
            continue
        modules.append(tz_module())
    modules.sort(key=lambda m: m.label.lower())


def get_module(module_id):
    for mod in modules:
        if mod.id == module_id:
            return mod
    return None


def get_prefs():
    addon = bpy.context.preferences.addons.get(ADDON_ID)
    if addon is None:
        return None
    return addon.preferences


def get_settings(module_id):
    prefs = get_prefs()
    if prefs is None:
        return None
    return getattr(prefs, "settings_" + module_id, None)


def is_enabled(module_id):
    prefs = get_prefs()
    if prefs is None:
        return False
    return getattr(prefs, "enable_" + module_id, False)


def enable_module(mod):
    if mod.id in active:
        return
    try:
        mod.register()
        active.add(mod.id)
    except Exception as e:
        print(f"TzUtils: failed to enable {mod.id}: {e}")
        # undo whatever got registered before it failed
        try:
            mod.unregister()
        except Exception:
            pass


def disable_module(mod):
    if mod.id not in active:
        return
    try:
        mod.unregister()
    except Exception as e:
        print(f"TzUtils: failed to disable {mod.id}: {e}")
    active.discard(mod.id)


def sync_module(mod):
    if is_enabled(mod.id):
        enable_module(mod)
    else:
        disable_module(mod)
    twins.sync()


def make_toggle(mod):
    def update(self, context):
        # deferred so modules aren't (un)registering from inside the prefs ui
        def run():
            sync_module(mod)
            return None
        bpy.app.timers.register(run, first_interval=0.0)
    return update


def draw_prefs(self, context):
    layout = self.layout
    layout.prop(self, "show_panel_button")
    layout.separator()
    for mod in modules:
        col = layout.column(align=True)
        header = col.box()
        header.prop(self, "enable_" + mod.id)

        info = header.column(align=True)
        info.active = False
        info.label(text=mod.description)
        for line in mod.usage:
            info.label(text=line)

        if not mod.has_settings_ui():
            continue
        if not getattr(self, "enable_" + mod.id):
            continue

        box = col.box()
        mod.draw_settings(box, getattr(self, "settings_" + mod.id, None))


def build_prefs():
    fields = {}
    fields["show_panel_button"] = BoolProperty(
        name="Show Panel Button In Header",
        description="add a button to the 3d viewport header that opens tzutils as its own panel down the left side",
        default=False,
    )
    for mod in modules:
        fields["enable_" + mod.id] = BoolProperty(
            name=mod.label,
            description=mod.description,
            default=mod.default_enabled,
            update=make_toggle(mod),
        )
        if mod.settings is not None:
            fields["settings_" + mod.id] = PointerProperty(type=mod.settings)

    return type("TzUtilsPreferences", (bpy.types.AddonPreferences,), {
        "bl_idname": ADDON_ID,
        "__annotations__": fields,
        "draw": draw_prefs,
    })


def register():
    global prefs_class
    discover()

    # settings always exist, even for disabled modules, so their values survive
    for mod in modules:
        if mod.settings is not None:
            bpy.utils.register_class(mod.settings)

    prefs_class = build_prefs()
    bpy.utils.register_class(prefs_class)

    for mod in modules:
        if is_enabled(mod.id):
            enable_module(mod)


def unregister():
    global prefs_class
    twins.clear()
    for mod in reversed(modules):
        disable_module(mod)

    if prefs_class is not None:
        bpy.utils.unregister_class(prefs_class)
        prefs_class = None

    for mod in reversed(modules):
        if mod.settings is not None:
            bpy.utils.unregister_class(mod.settings)
