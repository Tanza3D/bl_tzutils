# only runs if the blend file is inside the folder set in the module settings
# moves referenced/packed textures into a "textures" folder next to the blend,
# and dumps a viewport screenshot next to the file on save

import bpy
import os
import shutil
from bpy.app.handlers import persistent

from ...core import TzModule, get_settings

class TZUTILS_PG_auto_tex_settings(bpy.types.PropertyGroup):
    folder_name: bpy.props.StringProperty(
        name="Folder Name",
        description="only runs on blend files inside a folder whose name contains this",
        default="chars_g",
    )
    make_thumbnail: bpy.props.BoolProperty(
        name="Save Thumbnail",
        description="save a viewport screenshot next to the blend as blend_thumb.png",
        default=True,
    )
    delete_unused: bpy.props.BoolProperty(
        name="Delete Unused Textures",
        description="remove files in the textures folder that nothing in the blend uses anymore",
        default=True,
    )
    show_in_header: bpy.props.BoolProperty(
        name="Show In Header",
        description="show the gather textures button in the 3d viewport header",
        default=True,
    )


def is_in_watched_folder(blend_filepath):
    folder_name = get_settings("auto_tex_thumb").folder_name
    if not folder_name:
        return False

    folder_path = os.path.dirname(blend_filepath)
    while True:
        base = os.path.basename(folder_path)
        if folder_name in base:
            return True
        parent = os.path.dirname(folder_path)
        if parent == folder_path:
            return False
        folder_path = parent


def is_in_textures_keep(filepath):
    normalized = os.path.normpath(filepath)
    return "textures_keep" in normalized.split(os.sep)


def tz_copy_textures():
    blend = bpy.data.filepath
    if not blend or not is_in_watched_folder(blend):
        return

    folder = os.path.dirname(blend)
    tex_folder = os.path.join(folder, "textures")
    os.makedirs(tex_folder, exist_ok=True)

    temp_folder = os.path.join(folder, "__tz_unpack_temp__")
    os.makedirs(temp_folder, exist_ok=True)

    for img in bpy.data.images:
        if img.packed_file:
            try:
                img.unpack(method='WRITE_LOCAL')
            except:
                pass

    for img in bpy.data.images:
        if img.source != 'FILE':
            continue

        src = bpy.path.abspath(img.filepath)
        if is_in_textures_keep(src):
            continue

        if not os.path.exists(src):
            try:
                src = os.path.join(temp_folder, img.name + ".png")
                img.save_render(src)
            except:
                continue

        dst = os.path.join(tex_folder, os.path.basename(src))
        if not os.path.exists(dst):
            try:
                shutil.copy2(src, dst)
            except:
                continue

        img.filepath = bpy.path.relpath(dst)

    try:
        for f in os.listdir(temp_folder):
            os.remove(os.path.join(temp_folder, f))
        os.rmdir(temp_folder)
    except:
        pass


def tz_delete_unused_textures():
    blend = bpy.data.filepath
    if not blend or not is_in_watched_folder(blend):
        return

    folder = os.path.join(os.path.dirname(blend), "textures")
    if not os.path.exists(folder):
        return

    used_paths = set()
    for img in bpy.data.images:
        path = bpy.path.abspath(img.filepath)
        if path:
            used_paths.add(os.path.normpath(path))

    for f in os.listdir(folder):
        fpath = os.path.normpath(os.path.join(folder, f))
        if fpath not in used_paths and os.path.isfile(fpath):
            try:
                os.remove(fpath)
            except:
                pass

    for img in list(bpy.data.images):
        if img.users == 0:
            try:
                bpy.data.images.remove(img)
            except:
                pass


def tz_make_thumb():
    blend = bpy.data.filepath
    if not blend or not is_in_watched_folder(blend):
        return

    win = bpy.context.window
    if not win:
        return

    scr = win.screen
    area = next((a for a in scr.areas if a.type == 'VIEW_3D'), None)
    if not area:
        return
    region = next((r for r in area.regions if r.type == 'WINDOW'), None)
    if not region:
        return

    folder = os.path.dirname(blend)
    out = os.path.join(folder, "blend_thumb.png")

    with bpy.context.temp_override(window=win, screen=scr, area=area, region=region):
        bpy.ops.screen.screenshot(filepath=out)


class TZUTILS_OT_auto_tex_gather(bpy.types.Operator):
    bl_idname = "tzutils.auto_tex_gather"
    bl_label = "Gather Textures"
    bl_description = "gather textures into the textures folder now, same as what happens on save"

    def execute(self, context):
        settings = get_settings("auto_tex_thumb")
        if settings.delete_unused:
            tz_delete_unused_textures()
        tz_copy_textures()
        if settings.make_thumbnail:
            tz_make_thumb()
        return {'FINISHED'}


@persistent
def tz_save_handler(dummy):
    blend = bpy.data.filepath
    if not blend or not is_in_watched_folder(blend):
        return
    settings = get_settings("auto_tex_thumb")
    if settings.delete_unused:
        tz_delete_unused_textures()
    tz_copy_textures()
    if settings.make_thumbnail:
        tz_make_thumb()


def tz_draw_header(self, context):
    if not get_settings("auto_tex_thumb").show_in_header:
        return

    layout = self.layout
    layout.separator()
    layout.operator("tzutils.auto_tex_gather", text="", icon="FILE_REFRESH")


classes = (TZUTILS_OT_auto_tex_gather,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.app.handlers.save_post.append(tz_save_handler)
    bpy.types.VIEW3D_HT_header.append(tz_draw_header)


def unregister():
    try:
        bpy.types.VIEW3D_HT_header.remove(tz_draw_header)
        bpy.app.handlers.save_post.remove(tz_save_handler)
    except:
        print("eh")
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except:
            print("eh")



class AutoTexThumbModule(TzModule):
    id = "auto_tex_thumb"
    label = "Auto Texture Folder"
    description = "on save, gathers textures into a textures folder and saves a viewport thumbnail"
    usage = (
        "only runs on blends inside a folder whose name contains the folder name below",
        "anything inside a textures_keep folder is left alone",
    )
    default_enabled = False
    settings = TZUTILS_PG_auto_tex_settings

    def register(self):
        register()

    def unregister(self):
        unregister()


tz_module = AutoTexThumbModule
