extends CharacterBody3D
## vera_avatar.gd — Vera's body in Godot.
##
## It owns three things and refuses to own a fourth. It owns the model (the
## wardrobe rig, extended with jaw, eye, brow, lip and finger bones), the
## physics capsule that keeps her on the floor and out of walls, and the
## application of the frame Vera sends. It does **not** own her motion policy:
## no state machine, no animation clip, no "if walking then play walk". Every
## angle in a frame was computed by her own motor program and checked against
## her own anatomy before it was sent.
##
## Frame shape (protocol v2):
##   "bones": { "Neck": [rx, ry, rz], ... }        degrees, bone-local
##   "face":  { "Jaw": {"r":[..], "t":[..], "s":[..]}, ... }
## Rotations are applied in XYZ order, translations are metres added to the
## bone's rest origin, and scale is the blink (an eye that squashes shut).
##
## If the model cannot be loaded — a fresh clone before Godot has imported the
## GLB, or a missing asset — she still exists: a capsule appears, the bridge
## keeps working, and the console says why. A renderer failure must not look
## like a Vera failure.

signal arrived

const MODEL_PATH := "res://assets/characters/vera_sorceress.glb"
const GRAVITY := 9.8
const ARRIVAL_RADIUS := 0.18
const FADE := 0.35

@export var walk_speed_multiplier: float = 1.0

var skeleton: Skeleton3D
var model: Node3D
var using_fallback: bool = false

var _bones := {}
var _target := Vector3.ZERO
var _has_target := false
var _speed := 1.35
var _facing := 0.0
var _arrival_reported := true
var _face_names := ["Jaw", "Mouth_L", "Mouth_R", "Eye_L", "Eye_R", "Brow_L", "Brow_R"]


func _ready() -> void:
	_ensure_collider()
	_load_model()
	_arrival_reported = true


func _ensure_collider() -> void:
	# The body is solid whether or not the model loaded: a renderer asset is not
	# allowed to be the reason she falls through the floor.
	var shape := CollisionShape3D.new()
	shape.name = "Body"
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.3
	capsule.height = 1.7
	shape.shape = capsule
	shape.position = Vector3(0, 0.85, 0)
	add_child(shape)


func _load_model() -> void:
	var packed := load(MODEL_PATH) as PackedScene
	if packed == null:
		_build_fallback("could not load " + MODEL_PATH)
		return
	var instance := packed.instantiate()
	if instance == null:
		_build_fallback("could not instantiate " + MODEL_PATH)
		return
	add_child(instance)
	model = instance
	# The GLB is authored Z-up (trimesh metadata: "z-up; model facing -Y"),
	# while glTF and Godot are Y-up. Without this correction the whole rig
	# renders lying on the floor, even though its bones are intact.
	model.rotation_degrees = Vector3(-90, 0, 0)
	skeleton = _find_skeleton(instance)
	if skeleton == null:
		_build_fallback("model has no Skeleton3D")
		return
	for bone_name in _bone_names():
		_bones[bone_name] = skeleton.find_bone(bone_name)
	print("VERA_AVATAR bones=%d face=%s" % [_bones.size(), _has_face()])


func _bone_names() -> Array:
	var names := []
	for index in skeleton.get_bone_count():
		names.append(skeleton.get_bone_name(index))
	return names


func _find_skeleton(node: Node) -> Skeleton3D:
	if node is Skeleton3D:
		return node
	for child in node.get_children():
		var found := _find_skeleton(child)
		if found != null:
			return found
	return null


func _has_face() -> bool:
	for name in _face_names:
		if _bones.has(name):
			return true
	return false


func _build_fallback(reason: String) -> void:
	using_fallback = true
	push_warning("vera_avatar: %s — using the capsule body" % reason)
	var mesh := MeshInstance3D.new()
	var capsule_mesh := CapsuleMesh.new()
	capsule_mesh.radius = 0.32
	capsule_mesh.height = 1.65
	mesh.mesh = capsule_mesh
	mesh.position = Vector3(0, 0.85, 0)
	add_child(mesh)


# ------------------------------------------------------------------- physics
func set_target(point: Vector3, speed: float) -> void:
	_target = point
	_speed = maxf(0.1, speed) * walk_speed_multiplier
	_has_target = true
	_arrival_reported = false


func stop() -> void:
	_has_target = false


func set_facing(degrees: float) -> void:
	_facing = degrees
	_has_target = false
	rotation.y = lerp_angle(rotation.y, _yaw_for(degrees), FADE)


func _yaw_for(degrees: float) -> float:
	# Her map is 2-D with y as depth; the model's face points down +z after the
	# explicit Z-up correction above, so a map bearing becomes atan2(x, z).
	var radians := deg_to_rad(degrees)
	return atan2(cos(radians), sin(radians))


func is_travelling() -> bool:
	return _has_target


func _physics_process(delta: float) -> void:
	if is_on_floor():
		velocity.y = 0.0
	else:
		velocity.y -= GRAVITY * delta

	var horizontal := Vector3.ZERO
	if _has_target:
		var flat := Vector3(_target.x - position.x, 0.0, _target.z - position.z)
		if flat.length() <= ARRIVAL_RADIUS:
			_has_target = false
			if not _arrival_reported:
				_arrival_reported = true
				arrived.emit()
		else:
			horizontal = flat.normalized() * _speed
			_facing = rad_to_deg(atan2(flat.x, flat.z))
			rotation.y = lerp_angle(rotation.y, atan2(flat.x, flat.z), 0.25)

	velocity.x = horizontal.x
	velocity.z = horizontal.z
	move_and_slide()


# --------------------------------------------------------------------- frames
func apply_frame(frame: Dictionary) -> void:
	if skeleton == null:
		return
	if frame.has("bones") and typeof(frame["bones"]) == TYPE_DICTIONARY:
		_apply_bones(frame["bones"])
	if frame.has("face") and typeof(frame["face"]) == TYPE_DICTIONARY:
		_apply_face(frame["face"])


func _apply_bones(bones: Dictionary) -> void:
	for bone_name in bones:
		if not _bones.has(bone_name):
			continue
		var angles: Variant = bones[bone_name]
		if typeof(angles) != TYPE_ARRAY or angles.size() < 3:
			continue
		skeleton.set_bone_pose_rotation(_bones[bone_name], _euler_quat(angles))


func _apply_face(face: Dictionary) -> void:
	for bone_name in face:
		if not _bones.has(bone_name):
			continue
		var index: int = _bones[bone_name]
		var channels: Variant = face[bone_name]
		if typeof(channels) != TYPE_DICTIONARY:
			continue
		var rest := skeleton.get_bone_rest(index)
		if channels.has("r"):
			skeleton.set_bone_pose_rotation(index, _euler_quat(channels["r"]))
		if channels.has("t"):
			var offset: Array = channels["t"]
			skeleton.set_bone_pose_position(index, rest.origin + Vector3(
				float(offset[0]), float(offset[1]), float(offset[2])))
		if channels.has("s"):
			var scale_values: Array = channels["s"]
			skeleton.set_bone_pose_scale(index, Vector3(
				float(scale_values[0]), float(scale_values[1]), float(scale_values[2])))


func _euler_quat(angles: Array) -> Quaternion:
	# Explicit XYZ order. Godot's Quaternion.from_euler uses YXZ, and a head that
	# nods before it turns is not the same head.
	var x := deg_to_rad(float(angles[0]))
	var y := deg_to_rad(float(angles[1]))
	var z := deg_to_rad(float(angles[2]))
	return Quaternion(Vector3(0, 0, 1), z) * Quaternion(Vector3(0, 1, 0), y) * Quaternion(Vector3(1, 0, 0), x)


func speak(text: String) -> void:
	var label := get_tree().get_first_node_in_group("vera_subtitle") as Label
	if label != null and text.strip_edges() != "":
		label.text = text
	print("Vera: ", text)


func describe() -> Dictionary:
	return {
		"fallback": using_fallback,
		"bones": _bones.size(),
		"travelling": _has_target,
		"position": {"x": position.x, "z": position.z},
	}
