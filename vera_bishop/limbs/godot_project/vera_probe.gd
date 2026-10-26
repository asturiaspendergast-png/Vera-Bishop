extends Node
## vera_probe.gd — demo-only observer, not part of the bridge.
##
## It exists so a headless run leaves a transcript: position, the pose
## condition that is currently true, the state-machine node, and the subtitle
## text. It never commands the avatar; it only reports what vera_bridge.gd did.

@export var bridge_path: NodePath
@export var avatar_path: NodePath
@export var interval: float = 0.25

const POSES := ["idle", "walk", "talk", "look", "reach", "drink", "rest"]

var _avatar: Node3D
var _tree: AnimationTree
var _label: Label
var _elapsed := 0.0
var _start := Vector3.ZERO
var _last_pose := ""
var _last_state := ""
var _last_subtitle := ""


func _ready() -> void:
	_avatar = get_node_or_null(avatar_path) as Node3D
	_label = get_tree().get_first_node_in_group("vera_subtitle") as Label
	if _avatar:
		_start = _avatar.position
		_tree = _find_tree(_avatar)
	print("PROBE_READY avatar=%s tree=%s label=%s" % [_avatar != null, _tree != null, _label != null])
	if _tree:
		var seen := []
		for pose in POSES:
			seen.append("%s=%s" % [pose, _tree.get("parameters/conditions/" + pose) != null])
		print("PROBE_CONDITIONS %s" % " ".join(seen))


func _find_tree(node: Node) -> AnimationTree:
	for child in node.get_children():
		if child is AnimationTree:
			return child
		var found := _find_tree(child)
		if found:
			return found
	return null


func _true_pose() -> String:
	if _tree == null:
		return ""
	for pose in POSES:
		if _tree.get("parameters/conditions/" + pose) == true:
			return pose
	return ""


func _current_state() -> String:
	if _tree == null:
		return ""
	var playback = _tree.get("parameters/playback")
	if playback == null:
		return ""
	return str(playback.get_current_node())


func _process(delta: float) -> void:
	_elapsed += delta
	if _elapsed < interval:
		return
	_elapsed = 0.0
	if _avatar == null:
		return
	var pose := _true_pose()
	var state := _current_state()
	var subtitle := ""
	if _label != null:
		subtitle = _label.text
	var moved := _avatar.position.distance_to(_start)
	print("PROBE pos=%.2f,%.2f moved=%.2f pose=%s state=%s subtitle=%s" % [
		_avatar.position.x, _avatar.position.z, moved, pose, state, subtitle])
	if pose != _last_pose:
		print("PROBE_POSE %s -> %s" % [_last_pose, pose])
		_last_pose = pose
	if state != _last_state:
		print("PROBE_STATE %s -> %s" % [_last_state, state])
		_last_state = state
	if subtitle != _last_subtitle:
		print("PROBE_SUBTITLE %s" % subtitle)
		_last_subtitle = subtitle
