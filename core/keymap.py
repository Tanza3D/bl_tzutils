import bpy
import rna_keymap_ui


def draw_keymap_items(layout, addon_keymaps):
    """draws the user's copy of each addon hotkey, so it can be rebound or
    switched off right from the module's settings."""
    kc = bpy.context.window_manager.keyconfigs.user
    for km, kmi in addon_keymaps:
        user_km = kc.keymaps.get(km.name)
        if user_km is None:
            continue
        for user_kmi in user_km.keymap_items:
            if user_kmi.idname == kmi.idname:
                rna_keymap_ui.draw_kmi(["ADDON", "USER", "DEFAULT"], kc, user_km, user_kmi, layout, 0)
                break
