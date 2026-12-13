import bpy
import importlib
import sys

def _do_reload():
    modname = __package__.split(".")[0]
    if modname not in sys.modules:
        print("TzUtils module not found.")
        return
    mod = sys.modules[modname]
    try:
        mod.unregister()
        importlib.reload(mod)
        mod.register()
        print("TzUtils reloaded.")
    except Exception as e:
        print(f"Failed to reload TzUtils: {e}")

class TZUTILS_OT_dev_reload(bpy.types.Operator):
    bl_idname = "tzutils.dev_reload"
    bl_label = "Reload TzUtils"
    bl_description = "reload the addon!"

    def execute(self, context):
        # deferred so this operator (defined inside the module being
        # reloaded) isn't unregistered while it's still executing
        bpy.app.timers.register(_do_reload, first_interval=0.0)
        return {'FINISHED'}


classes = (
    TZUTILS_OT_dev_reload,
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
