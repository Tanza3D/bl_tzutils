import bpy


# sidebar panel class -> its copy for the properties tool tab
twins = {}


def all_panel_classes(base):
    for cls in base.__subclasses__():
        yield cls
        yield from all_panel_classes(cls)


def is_sidebar_panel(cls):
    if cls in twins.values() or cls.__name__.endswith("_tool"):
        return False
    if 'INSTANCED' in getattr(cls, "bl_options", set()):
        return False
    if getattr(cls, "bl_space_type", "") != 'VIEW_3D':
        return False
    if getattr(cls, "bl_region_type", "") != 'UI':
        return False
    return getattr(cls, "bl_category", "") == "TzUtils"


def make_twin(cls):
    # built fresh off Panel rather than subclassing, blender doesn't like
    # registering a subclass of a class that's already registered
    attrs = {}
    for base in reversed(cls.__mro__):
        # mixins count too (the group panels keep poll/draw on one), blender's own classes don't
        if base is object or base.__module__ == "bpy.types" or base is bpy.types.Panel:
            continue
        for key, value in vars(base).items():
            if key.startswith("__") or key == "bl_rna":
                continue
            attrs[key] = value

    # the properties editor's tool tab shows the sidebar's "Tool" category,
    # so the copy goes there and its poll keeps it out of the actual sidebar
    original_poll = getattr(cls, "poll", None)

    def poll(twin_cls, context):
        space = context.space_data
        if space is None or space.type != 'PROPERTIES':
            return False
        if original_poll is None:
            return True
        return original_poll(context)

    parent = getattr(cls, "bl_parent_id", "")
    if parent.startswith("TZUTILS_PT_"):
        attrs["bl_parent_id"] = parent + "_tool"

    attrs["bl_idname"] = cls.bl_idname + "_tool"
    attrs["bl_category"] = "Tool"
    attrs["bl_order"] = getattr(cls, "bl_order", 0) - 1000
    attrs["poll"] = classmethod(poll)
    return type(cls.__name__ + "_tool", (bpy.types.Panel,), attrs)


def sync():
    """mirrors every registered tzutils sidebar panel into the properties tool
    tab, and drops copies whose panel went away. safe to call any time."""
    live = set()
    for cls in all_panel_classes(bpy.types.Panel):
        if is_sidebar_panel(cls) and cls.is_registered:
            live.add(cls)

    for cls in list(twins):
        if cls in live:
            continue
        twin = twins.pop(cls)
        try:
            bpy.utils.unregister_class(twin)
        except RuntimeError:
            pass

    # the tool tab ignores bl_order, panels show in the order they register
    by_idname = {c.bl_idname: c for c in live}

    def depth(c):
        count = 0
        parent = getattr(c, "bl_parent_id", "")
        while parent in by_idname:
            count += 1
            parent = getattr(by_idname[parent], "bl_parent_id", "")
        return count

    # parents before their subpanels, so the subpanel copies have something to attach to
    for cls in sorted(live, key=lambda c: (depth(c), getattr(c, "bl_order", 0))):
        if cls in twins:
            continue
        twin = make_twin(cls)
        try:
            bpy.utils.register_class(twin)
        except Exception as e:
            print(f"TzUtils: couldn't mirror {cls.__name__}: {e}")
            continue
        twins[cls] = twin


def clear():
    for twin in twins.values():
        try:
            bpy.utils.unregister_class(twin)
        except RuntimeError:
            pass
    twins.clear()
