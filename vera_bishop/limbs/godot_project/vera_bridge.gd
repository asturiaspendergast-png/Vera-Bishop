extends Node
## vera_bridge.gd — the Godot half of the Vera avatar link.
##
## Attach this to a Node in the ArcaneWardrobeRPG main scene, point
## `character_path` at the player CharacterBody3D (or Node3D), and run Vera with
##   python -m vera_bishop.limbs.godot_bridge --ticks 200
## Vera decides; this script only carries out the frames she sends.
##
## Protocol: newline-delimited JSON over TCP 127.0.0.1:8765.
##   {"v":1,"op":"move","tx":3.1,"ty":2.0,"speed":1.35,"x":..,"y":..,"facing":..,"pose":"walk"}
##   {"v":1,"op":"look","facing":180.0,"pose":"look"}
##   {"v":1,"op":"speak","text":"...","pose":"talk"}
##   {"v":1,"op":"rest","pose":"rest"}
## Replies (one line per command, so Vera can confirm arrival):
##   {"ok":true,"x":3.05,"y":1.98,"arrived":true}
##
## World mapping: Vera's sandbox is 2-D (x, y); Godot is 3-D, so her y becomes
## Godot's z. Change WORLD_SCALE if the room is modelled at a different size.

const WORLD_SCALE := 1.0
const ARRIVAL_EPSILON := 0.15

@export var host: String = "127.0.0.1"
@export var port: int = 8765
@export var character_path: NodePath
@export var auto_connect: bool = true
@export var walk_speed_multiplier: float = 1.0

var _peer := StreamPeerTCP.new()
var _connected := false
var _buffer := ""
var _character: Node3D
var _target := Vector3.ZERO
var _has_target := false
var _speed := 1.35
var _last_pose := "idle"
var _anim: AnimationTree


func _ready() -> void:
	if character_path:
		_character = get_node_or_null(character_path)
	if _character:
		_anim = _find_animation_tree(_character)
		_start_idle()
	if auto_connect:
		connect_to_vera()


func _start_idle() -> void:
	# A state machine begins parked on Start. Without this the rig would never
	# play a pose until the first frame arrived, so she would stand unanimated
	# while the socket was still connecting.
	if _anim == null:
		return
	var playback: Variant = _anim.get("parameters/playback")
	if playback != null and playback.has_method("start"):
		playback.start("idle")


func _find_animation_tree(node: Node) -> AnimationTree:
	for child in node.get_children():
		if child is AnimationTree:
			return child
		var found := _find_animation_tree(child)
		if found:
			return found
	return null


func connect_to_vera() -> void:
	var err := _peer.connect_to_host(host, port)
	if err != OK:
		push_warning("vera_bridge: could not connect to %s:%d (%s)" % [host, port, err])
		return
	_connected = true


func _process(delta: float) -> void:
	if _connected:
		_poll_socket()
	_travel(delta)


func _poll_socket() -> void:
	_peer.poll()
	var status := _peer.get_status()
	if status != StreamPeerTCP.STATUS_CONNECTED:
		_connected = false
		return
	var available := _peer.get_available_bytes()
	if available <= 0:
		return
	var chunk := _peer.get_utf8_string(available)
	_buffer += chunk
	while _buffer.find("\n") != -1:
		var index := _buffer.find("\n")
		var line := _buffer.substr(0, index).strip_edges()
		_buffer = _buffer.substr(index + 1)
		if line.length() > 0:
			_handle_frame(line)


func _handle_frame(line: String) -> void:
	var parsed: Variant = JSON.parse_string(line)
	if typeof(parsed) != TYPE_DICTIONARY:
		push_warning("vera_bridge: bad frame: %s" % line)
		return
	var op: String = parsed.get("op", "")
	_last_pose = parsed.get("pose", _last_pose)
	_apply_pose(_last_pose)

	match op:
		"move":
			_target = Vector3(
				float(parsed.get("tx", 0.0)) * WORLD_SCALE,
				_character.position.y if _character else 0.0,
				float(parsed.get("ty", 0.0)) * WORLD_SCALE
			)
			_speed = float(parsed.get("speed", 1.35)) * walk_speed_multiplier
			_has_target = true
		"look":
			_has_target = false
			if _character:
				_character.rotation_degrees.y = -float(parsed.get("facing", 0.0))
			_reply(true, true)
		"speak":
			_has_target = false
			_speak(str(parsed.get("text", "")))
			_reply(true, true)
		"explore":
			# Vera emits seven ops; explore is a look from a walk-and-see intent.
			_has_target = false
			if _character:
				_character.rotation_degrees.y = -float(parsed.get("facing", 0.0))
			_reply(true, true)
		"touch", "consume":
			# The pose field already carries reach/drink; the op only ends travel.
			_has_target = false
			_reply(true, true)
		"rest":
			_has_target = false
			_reply(true, true)
		_:
			_reply(false, false)


func _travel(delta: float) -> void:
	if not _has_target or _character == null:
		return
	var flat := Vector3(_target.x - _character.position.x, 0.0, _target.z - _character.position.z)
	var distance := flat.length()
	if distance <= ARRIVAL_EPSILON:
		_has_target = false
		_apply_pose("idle")
		_reply(true, true)
		return
	var step: float = min(_speed * delta, distance)
	_character.position += flat.normalized() * step
	if flat.length() > 0.001:
		# Face the direction of travel, smoothly.
		var desired := atan2(flat.x, flat.z)
		_character.rotation.y = lerp_angle(_character.rotation.y, desired, 0.25)


func _apply_pose(pose: String) -> void:
	if _anim == null:
		return
	var conditions := {
		"walk": "parameters/conditions/walk",
		"idle": "parameters/conditions/idle",
		"talk": "parameters/conditions/talk",
		"look": "parameters/conditions/look",
		"reach": "parameters/conditions/reach",
		"drink": "parameters/conditions/drink",
		"rest": "parameters/conditions/rest",
	}
	for name in conditions:
		var path: String = conditions[name]
		if _anim.get(path) != null:
			_anim.set(path, name == pose)


func _speak(text: String) -> void:
	if text.strip_edges().length() == 0:
		return
	# Prefer a Label in the HUD; fall back to the console.
	var label := get_tree().get_first_node_in_group("vera_subtitle")
	if label and label is Label:
		label.text = text
	else:
		print("Vera: ", text)


func _reply(ok: bool, arrived: bool) -> void:
	if not _connected:
		return
	var payload := {
		"ok": ok,
		"x": _character.position.x if _character else 0.0,
		"y": _character.position.z if _character else 0.0,
		"arrived": arrived,
	}
	_peer.put_data((JSON.stringify(payload) + "\n").to_utf8_buffer())
