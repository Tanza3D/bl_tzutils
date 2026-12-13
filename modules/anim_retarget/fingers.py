import re
from math import pi

import bpy
from mathutils import Vector, Quaternion, Euler, Matrix

from . import action_fcurves, source_bone_keys, rig_settings


FINGERS = ("Thumb", "Index", "Middle", "Ring", "Pinky")
SOURCE_PATTERN = re.compile(r"^(.*:)?(Left|Right)Hand(Thumb|Index|Middle|Ring|Pinky)([123])$")
PALM_DIRECTION = Vector((0.0, 0.0, -1.0))
UP = Vector((0.0, 0.0, 1.0))


def find_source_fingers(source):
    """{(side, finger): [joint 1, 2, 3 bone names]} for a mixamo armature."""
    found = {}
    for bone in source.data.bones:
        match = SOURCE_PATTERN.match(bone.name)
        if not match:
            continue
        side = "L" if match.group(2) == "Left" else "R"
        joints = found.setdefault((side, match.group(3)), [None, None, None])
        joints[int(match.group(4)) - 1] = bone.name

    complete = {}
    for key, joints in found.items():
        if None not in joints:
            complete[key] = joints
    return complete


def find_target_fingers(target):
    """{(side, finger): info} for the rigify finger masters on the target.
    info has the master, the two fk bones, and which way each axis goes."""
    found = {}
    drivers = {}
    if target.animation_data:
        for fc in target.animation_data.drivers:
            drivers[fc.data_path] = fc

    for (side, finger) in [(s, f) for s in ("L", "R") for f in FINGERS]:
        token = finger.lower()
        master = None
        for pbone in target.pose.bones:
            name = pbone.name
            if name.startswith(("ORG", "DEF", "MCH")):
                continue
            if name.endswith(f"{token}.01_master.{side}"):
                master = name
                break
        if master is None:
            continue

        fk_two = master.replace("01_master", "02")
        fk_three = master.replace("01_master", "03")
        if fk_two not in target.pose.bones or fk_three not in target.pose.bones:
            continue

        axis_index = 0
        sign = 1.0
        mch_name = "MCH-" + master.replace("01_master", "02_drv")
        driver = drivers.get(f'pose.bones["{mch_name}"].rotation_euler')
        if driver is not None:
            axis_index = driver.array_index
            if driver.driver.expression.strip().startswith("-"):
                sign = -1.0

        spread_index = None
        if axis_index == 0:
            spread_index = 2
        if axis_index == 2:
            spread_index = 0

        spread_sign = 1.0
        if spread_index is not None:
            rest = (target.matrix_world @ target.data.bones[master].matrix_local).to_3x3().normalized()
            if rest.col[spread_index].dot(UP) < 0.0:
                spread_sign = -1.0

        found[(side, finger)] = {
            "master": master,
            "fk": [fk_two, fk_three],
            "axis_index": axis_index,
            "sign": sign,
            "spread_index": spread_index,
            "spread_sign": spread_sign,
        }
    return found


def unit_axis(index):
    axis = Vector((0.0, 0.0, 0.0))
    axis[index] = 1.0
    return axis


class SourceSampler:
    """reads a mixamo finger joint's bend straight from the action curves."""

    def __init__(self, source):
        self.source = source
        self.curves = {}
        for fc in action_fcurves(source.animation_data.action):
            if not fc.data_path.startswith('pose.bones["'):
                continue
            bone = fc.data_path.split('"')[1]
            channel = fc.data_path.rsplit(".", 1)[1]
            self.curves[(bone, channel, fc.array_index)] = fc

    def basis_rotation(self, bone, frame):
        pbone = self.source.pose.bones[bone]
        if pbone.rotation_mode == "QUATERNION":
            values = [1.0, 0.0, 0.0, 0.0]
            for i in range(4):
                fc = self.curves.get((bone, "rotation_quaternion", i))
                if fc:
                    values[i] = fc.evaluate(frame)
            quat = Quaternion(values)
            if quat.magnitude < 1e-8:
                return Quaternion()
            quat.normalize()
            return quat

        values = [0.0, 0.0, 0.0]
        for i in range(3):
            fc = self.curves.get((bone, "rotation_euler", i))
            if fc:
                values[i] = fc.evaluate(frame)
        return Euler(values, pbone.rotation_mode).to_quaternion()

    def joint_bend(self, bone, frame):
        """(curl, spread) in radians. curl is toward the palm, spread is
        about world up."""
        rest_bone = self.source.data.bones[bone]
        rest = (self.source.matrix_world @ rest_bone.matrix_local).to_3x3().normalized()
        rest_quat = rest.to_quaternion()

        quat = self.basis_rotation(bone, frame)
        if quat.w < 0.0:
            quat = Quaternion((-quat.w, -quat.x, -quat.y, -quat.z))

        twist = Quaternion((quat.w, 0.0, quat.y, 0.0))
        if twist.magnitude < 1e-8:
            twist = Quaternion()
        else:
            twist.normalize()
        swing = quat @ twist.inverted()
        if swing.w < 0.0:
            swing = Quaternion((-swing.w, -swing.x, -swing.y, -swing.z))

        local_vector = swing.axis * swing.angle
        world_vector = rest_quat @ local_vector

        direction = rest_quat @ Vector((0.0, 1.0, 0.0))
        curl_axis = direction.cross(PALM_DIRECTION)
        if curl_axis.length < 1e-6:
            return 0.0, 0.0
        curl_axis.normalize()

        return world_vector.dot(curl_axis), world_vector.dot(UP)


def record_rotation(series, pbone, quat, frame):
    if pbone.rotation_mode == "QUATERNION":
        values = list(quat)
        path = "rotation_quaternion"
    else:
        values = list(quat.to_euler(pbone.rotation_mode))
        path = "rotation_euler"
    for index, value in enumerate(values):
        series.setdefault((pbone.name, path, index), []).append((frame, value))


def write_series(target, series):
    """write the collected values straight into the target's action curves,
    keyframe_insert drops quaternion channels on rigify's 4d-locked bones."""
    action = target.animation_data.action
    slot = target.animation_data.action_slot
    if len(action.layers) == 0:
        action.layers.new("Layer")
    layer = action.layers[0]
    if len(layer.strips) == 0:
        layer.strips.new(type="KEYFRAME")
    channelbag = layer.strips[0].channelbag(slot, ensure=True)

    for (bone, path, index), points in series.items():
        data_path = f'pose.bones["{bone}"].{path}'
        fc = channelbag.fcurves.find(data_path, index=index)
        if fc is None:
            fc = channelbag.fcurves.new(data_path, index=index, group_name=bone)
        keys = fc.keyframe_points
        keys.add(len(points))
        flat = []
        for frame, value in points:
            flat.extend((float(frame), value))
        keys.foreach_set("co", flat)
        fc.update()


def finger_frames(art, source, mapping, frame_start, frame_end):
    if not art.key_source_frames:
        return list(range(frame_start, frame_end + 1))

    keys = source_bone_keys(source.animation_data.action)
    frames = {frame_start, frame_end}
    for joints in mapping.values():
        for bone in joints:
            for frame in keys.get(bone, {}):
                if frame_start <= frame <= frame_end:
                    frames.add(frame)
    return sorted(frames)


def retarget_fingers(context, art, frame_start, frame_end):
    """add finger curl and spread keys to the target's current action.
    returns how many fingers were driven."""
    source = art.source
    target = art.target

    source_fingers = find_source_fingers(source)
    target_fingers = find_target_fingers(target)

    pairs = []
    for key, joints in source_fingers.items():
        info = target_fingers.get(key)
        if info is not None:
            pairs.append((joints, info))
    if not pairs:
        return 0

    sampler = SourceSampler(source)
    mapping = {}
    for joints, info in pairs:
        mapping[info["master"]] = joints

    series = {}
    for frame in finger_frames(art, source, mapping, frame_start, frame_end):
        for joints, info in pairs:
            bends = [sampler.joint_bend(bone, frame) for bone in joints]
            curls = [bend[0] for bend in bends]
            average = (curls[1] + curls[2]) / 2.0

            sign = info["sign"]
            bend_axis = unit_axis(info["axis_index"])

            master = target.pose.bones[info["master"]]
            rotation = Quaternion(bend_axis, sign * curls[0])
            if info["spread_index"] is not None:
                spread_axis = unit_axis(info["spread_index"])
                spread = bends[0][1] * info["spread_sign"]
                rotation = Quaternion(spread_axis, spread) @ rotation
            record_rotation(series, master, rotation, frame)

            scale_key = (master.name, "scale", 1)
            series.setdefault(scale_key, []).append((frame, 1.0 - average / pi))

            for fk_name, curl in zip(info["fk"], curls[1:]):
                fk = target.pose.bones[fk_name]
                residual = Quaternion(bend_axis, sign * (curl - average))
                record_rotation(series, fk, residual, frame)

    write_series(target, series)

    return len(pairs)


def hand_rows(art):
    rows = []
    for item in art.bone_map:
        if item.role == "IK_TARGET" and "Hand" in item.source_bone and item.target_bone:
            rows.append(item)
    return rows


def hand_roll_offset(target, hand_bone, finger_info):
    """euler offset that lines the hand control's palm up with mixamo's.
    the palm side is worked out from which way the rigify fingers curl, so
    it doesn't depend on how the hand bone happens to be rolled."""
    hand_rest = (target.matrix_world @ target.data.bones[hand_bone].matrix_local).to_3x3().normalized()
    master_bone = target.data.bones[finger_info["master"]]
    master_rest = (target.matrix_world @ master_bone.matrix_local).to_3x3().normalized()

    curl_axis = master_rest.col[finger_info["axis_index"]] * finger_info["sign"]
    palm_world = curl_axis.cross(master_rest.col[1])
    palm_local = hand_rest.inverted() @ palm_world
    palm_local.y = 0.0
    if palm_local.length < 1e-6:
        return None
    palm_local.normalize()

    along = Vector((0.0, 1.0, 0.0))
    across = along.cross(palm_local)
    frame = Matrix((across, along, palm_local)).transposed()
    return frame.inverted().to_euler("XYZ")


class TZUTILS_OT_retarget_fit_hand_roll(bpy.types.Operator):
    bl_idname = "tzutils.retarget_fit_hand_roll"
    bl_label = "Auto-Fit Hand Rolls"
    bl_description = "switch both hands to Match World and set their rotation offsets so the palms line up with mixamo's, using which way the rig's fingers curl"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        art = rig_settings(context)
        if art is None:
            return False
        return len(hand_rows(art)) > 0

    def execute(self, context):
        art = rig_settings(context)
        target = art.target
        fingers = find_target_fingers(target)

        fitted = 0
        for item in hand_rows(art):
            side = "L" if "Left" in item.source_bone else "R"
            finger_info = None
            for name in ("Index", "Middle", "Ring", "Pinky"):
                if (side, name) in fingers:
                    finger_info = fingers[(side, name)]
                    break
            if finger_info is None or item.target_bone not in target.data.bones:
                continue

            offset = hand_roll_offset(target, item.target_bone, finger_info)
            if offset is None:
                continue

            item.rot_mode = "ABSOLUTE"
            item.rotation_offset = (offset.x, offset.y, offset.z)
            fitted += 1

        if fitted == 0:
            self.report({"ERROR"}, "couldn't find rigify finger masters to read the palm side from")
            return {"CANCELLED"}
        self.report({"INFO"}, f"fitted {fitted} hand(s)")
        return {"FINISHED"}


def register():
    bpy.utils.register_class(TZUTILS_OT_retarget_fit_hand_roll)


def unregister():
    bpy.utils.unregister_class(TZUTILS_OT_retarget_fit_hand_roll)
