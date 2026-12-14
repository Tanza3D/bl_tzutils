bl_info = {
    "name": "TzUtils",
    "author": "Tanza",
    "version": (2, 0, 0),
    "blender": (4, 0, 0),
    "location": "Edit > Preferences > Add-ons > TzUtils",
    "description": ":3",
    "category": "Object",
}

import bpy
import sys


# drop every submodule so a reload picks up all of them fresh, not just this file
for name in list(sys.modules):
    if name.startswith(__name__ + "."):
        del sys.modules[name]

from .core import groups
from .core import registry
from .core import reload
from .core import sidebar


def register():
    reload.register()
    groups.register()
    registry.register()
    sidebar.register()

def unregister():
    sidebar.unregister()
    registry.unregister()
    groups.unregister()
    reload.unregister()
