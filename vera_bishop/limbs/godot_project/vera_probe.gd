extends Node
## vera_probe.gd — demo-only observer, not part of the bridge.
##
## It exists so a run leaves a transcript: where she is, which bones moved,
## whether a face arrived, and what the subtitle says. It never commands her;
## it only reports what vera_bridge.gd delivered, so a headless session can be
## read afterwards without a debugger.

@export var bridge_path: NodePath
@export var avatar_path: NodePath
@export var interval: float = 0.5

# Untyped on purpose: it calls describe() and is_travelling(), which belong to
# the avatar script rather than to Node3D.
var _avatar: Variant
var _bridge: Variant
var _label: Label
var _elapsed := 0.0
var _start := Vector3.ZERO
var _have_start := false
var _last_pose := ""
var _last_subtitle := ""
var _frames_at_last_report := 0


func _ready() -> void:
	_avatar = get_node_or_null(avatar_path)
	_bridge = get_node_or_null(bridge_path)
	_label = get_tree().get_first_node_in_group("vera_subtitle") as Label
	var bones := 0
	var fallback := true
	if _avatar != null and _avatar.has_method("describe"):
		var info: Dictionary = _avatar.describe()
		bones = int(info.get("bones", 0))
		fallback = bool(info.get("fallback", true))
	print("PROBE_READY avatar=%s bones=%d fallback=%s bridge=%s label=%s" % [
		_avatar != null, bones, fallback, _bridge != null, _label != null])


func _process(delta: float) -> void:
	_elapsed += delta
	if _elapsed < interval or _avatar == null:
		return
	_elapsed = 0.0
	if not _have_start:
		# Recorded on the first report, not in _ready: the world places her after
		# the children are ready, so reading her position here would count the
		# spawn offset as movement.
		_start = _avatar.position
		_have_start = true
	var pose := ""
	var travelling := false
	var frames := 0
	var selfmood := ""
	var primary := ""
	if _bridge != null and _bridge.has_method("describe"):
		var info: Dictionary = _bridge.describe()
		pose = str(info.get("pose", ""))
		frames = int(info.get("frames", 0))
		var spec: Dictionary = info.get("self_image", {})
		selfmood = str(spec.get("mood", ""))
		primary = str(spec.get("primary", ""))
	var light := get_tree().get_first_node_in_group("vera_palette_light") as DirectionalLight3D
	var light_hex := "-"
	if light != null:
		light_hex = light.light_color.to_html(false)
	if _avatar.has_method("is_travelling"):
		travelling = _avatar.is_travelling()
	var subtitle := ""
	if _label != null:
		subtitle = _label.text
	var moved: float = _avatar.position.distance_to(_start)
	# Read a bone back out of the skeleton: this is the proof that a frame did
	# more than arrive, it changed her body.
	var chest := 0.0
	var jaw := 0.0
	if _avatar.skeleton != null:
		var chest_index: int = _avatar.skeleton.find_bone("Chest")
		if chest_index >= 0:
			chest = rad_to_deg(_avatar.skeleton.get_bone_pose_rotation(chest_index).get_euler().x)
		var jaw_index: int = _avatar.skeleton.find_bone("Jaw")
		if jaw_index >= 0:
			jaw = rad_to_deg(_avatar.skeleton.get_bone_pose_rotation(jaw_index).get_euler().x)
	print("PROBE pos=%.2f,%.2f moved=%.2f pose=%s travelling=%s frames=%d chest=%.1f jaw=%.1f subtitle=%s selfmood=%s primary=%s light=%s" % [
		_avatar.position.x, _avatar.position.z, moved, pose, travelling, frames, chest, jaw, subtitle,
		selfmood, primary, light_hex])
	if pose != _last_pose:
		print("PROBE_POSE %s -> %s" % [_last_pose, pose])
		_last_pose = pose
	if subtitle != _last_subtitle:
		print("PROBE_SUBTITLE %s" % subtitle)
		_last_subtitle = subtitle
	if frames != _frames_at_last_report:
		_frames_at_last_report = frames
