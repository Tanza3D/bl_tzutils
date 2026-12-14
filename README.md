![TzUtils for Blender](docs/banner.png)

a collection of blender tools i use, you might find these helpful, you might not!

## installing

drop the `TzUtils` folder into your blender addons folder and enable it in Preferences > Add-ons.
every tool is its own module that can be switched on or off under the addon's preferences, and any settings a module has show up underneath it once it's on.

everything lives in the 3d viewport sidebar (N) under the TzUtils tab. if you'd rather keep it open all the time, turn on Show Panel Button In Header in the preferences: a gear button then opens the same panels down the left side of the viewport.

## modules

### Append To Current Collection
right-click append for assets that drops them at the origin in the active collection

- asset browser > right-click an asset > Append To Current Collection
- keeps your selection, and re-applies Asset Visibility's saved hiding on collections

### Asset Visibility
remembers which collections are excluded so appended assets can re-apply it

- saves each collection's exclude state whenever you save
- after appending, right-click the collection in the outliner > Apply Auto Hide

### Auto Texture Folder
on save, gathers textures into a textures folder and saves a viewport thumbnail *(off by default)*

- only runs on blends inside a folder whose name contains the folder name set in its settings (chars_g by default)
- anything inside a textures_keep folder is left alone

### Clipboard Shot
copy the viewport or render straight to the clipboard

- buttons in the 3d viewport header copy the viewport or the last render
- a Copy button also shows in the image editor on render results. needs wl-copy or xclip

### Custom FBX Exporter
vrchat-style fbx export: strips extra uv maps and materials, saves next to the blend

- sidebar > TzUtils > FBX Export, per-object options in Properties > Object
- keeps only Oven, automap and KP_ uv maps. EXCLUDE_ and KP_ objects are skipped

### Edge Loop Hotkey
ctrl+shift+L selects edge loops, add alt for rings

- works in mesh edit mode, the hotkeys can be rebound or turned off in its settings

### Export Individual STLs
every visible mesh as its own stl in a timestamped folder

- File > Export > Export Individual STLs, or sidebar > TzUtils
- only visible meshes are exported

### FBX Export V2
fbx export with collections as empties and per-object settings that fall back to scene ones

- sidebar > TzUtils > FBX Export V2, World and Avatar load the old exporters' behaviour
- per object: Scene, On or Off for each option, v1 flags carry over the first time
- collections can be skipped or flattened. old EXCLUDE_ / KP_ names are migrated to settings on load

### Glass UVs
fit uv islands to 0-1 for glass panes

- UV menu in the uv editor or the 3d viewport, with faces selected

### Interpolation Toggle
default keyframe interpolation switch above the timeline

- dropdown in the dope sheet, graph editor and nla headers
- sets blender's default interpolation for new keyframes

### Lattice Weight Proxy
parent lattices to an armature with automatic weights

- select lattices then the armature, ctrl+P > Lattice Auto Weight
- or Properties > Lattice Data > Lattice Weights to paint weights on a proxy mesh and apply them back

### Light Colour Overlay
draws each light in the viewport tinted to its real colour

- draws in the viewport automatically
- sidebar > TzUtils > Lights lists every light, click one to select it

### Lightmap UVs
keeps a Lightmap uv map up to date on changed meshes

- meshes are marked dirty when their geometry changes
- sidebar > TzUtils > Lightmap UVs to regenerate the Lightmap uv map on dirty meshes

### Mixamo Retarget
retargets mixamo animations onto your own rig, fingers included

- Properties > Armature Data > Mixamo Retarget, with your rig active
- set a source rig file, guess the bone map, tweak it, then hit Retarget Animation

### Modifier Clipboard
copy and paste single modifiers between objects

- Copy and Paste buttons at the top of Properties > Modifiers

### No Seam Unwrap
unwrap that ignores existing seams

- 3d viewport > UV menu (U) in edit mode. this clears the mesh's seams

### Performance
quick viewport speed controls: subdivisions, fur, child hair amount and texture size

- sidebar > TzUtils > Performance, at the top of the tab
- Fur On/Off flips every render-enabled particle system at once, pose with it off then check with it on
- Hide Fur When Posing hides fur on whatever the posed armature deforms, until you leave pose mode

### Quick Vertex Groups
set, remove or delete vertex groups by regex

- Properties > Mesh Data > Vertex Groups > Quick Vertex Groups
- add regex patterns, then delete, set or remove weights on every matching group

### Repack Numbered Textures
unpack every texture to numbered filenames

- File > External Data > Repack Textures as Numbered

### Rigify Regenerate
one-click rig regenerate button in the viewport header

- button in the 3d viewport header while a rigify metarig is active

### UV Grid Preview
previews a uv map as a checker grid on every material

- sidebar > TzUtils > UV Grid Preview to toggle it on and off
- pick the uv map by slot or by a name regex, red means an object doesn't have it

