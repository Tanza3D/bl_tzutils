import bpy


def frame_selected(context):
    """numpad dot, in this viewport or the first one on screen when clicked from the properties editor."""
    area = context.area
    if area is None or area.type != 'VIEW_3D':
        area = None
        for candidate in context.screen.areas:
            if candidate.type == 'VIEW_3D':
                area = candidate
                break
    if area is None:
        return

    region = None
    for candidate in area.regions:
        if candidate.type == 'WINDOW':
            region = candidate
            break

    with context.temp_override(area=area, region=region):
        bpy.ops.view3d.view_selected()


def collect_live(layer_collection, found):
    """objects whose collections are all shown, enabled and rendering, walking down from layer_collection."""
    if layer_collection.exclude or layer_collection.hide_viewport:
        return
    collection = layer_collection.collection
    if collection.hide_viewport or collection.hide_render:
        return
    for obj in collection.objects:
        found.add(obj)
    for child in layer_collection.children:
        collect_live(child, found)


def live_objects(context):
    """objects not tucked away in a hidden or disabled collection."""
    found = set()
    collect_live(context.view_layer.layer_collection, found)
    return found
