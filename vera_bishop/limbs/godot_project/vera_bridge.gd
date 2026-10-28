extends Node
## vera_bridge.gd — the Godot half of the Vera avatar link.
##
## Vera decides; this script carries out the frames she sends and says nothing
## about what she should do. There is no animation clip here and no state
## machine: the pose arrives already solved, one bone rotation per bone, and the
## face arrives as seven small bones (jaw, lips, eyes, brows) that this script
## only forwards.
##
## Protocol: newline-delimited JSON over TCP 127.0.0.1:8765, one frame per line.
##   {"v":2,"op":"move","tx":3.1,"ty":2.0,"speed":1.35,"facing":32.1,
##    "pose":"walk","bones":{...},"face":{...},
##    "self_image":{"mood":"happy","palette":{"primary":"#F4C95D",...}}}
##   {"v":2,"op":"speak","text":"...","pose":"talk","bones":{...},"face":{...}}
## Replies (one line per command):
##   {"ok":true,"x":3.05,"y":1.98,"arrived":true}
##
## World mapping: her sandbox is 2-D (x, y); Godot is 3-D and Y-up, so her y
## becomes Godot's z, and her model's own Z-up is corrected by the importer.

const WORLD_SCALE := 1.0
const ARRIVAL_EPSILON := 0.18

# Defaults must match vera_bishop/branches/expression/self_image.py exactly:
# a frame without self_image, or one with a malformed palette, is neutral.
const PALETTE_DEFAULT_MOOD := "neutral"
const PALETTE_DEFAULT_PRIMARY := "#6C7A89"
const PALETTE_DEFAULT_ACCENT := "#BDC3C7"
const PALETTE_TINT := 0.45

@export var host: String = "127.0.0.1"
@export var port: int = 8765
@export var character_path: NodePath
@export var auto_connect: bool = true

var last_frame: Dictionary = {}
var frames_received: int = 0
var self_image: Dictionary = {}

# The room's own moonlight before any palette is applied (main.gd builds it).
var _base_light := Color(0.86, 0.88, 1.0)

var _peer := StreamPeerTCP.new()
var _connected := false
var _buffer := ""
var _retry_in := 2.0
# Deliberately untyped: the methods this calls (set_target, apply_frame, speak)
# live on the avatar script, not on CharacterBody3D, and a statically typed
# reference would refuse them at parse time.
var _avatar: Variant


func _ready() -> void:
	_avatar = get_node_or_null(character_path)
	if _avatar == null:
		push_warning("vera_bridge: character_path did not resolve; frames will still be read")
	elif _avatar.has_signal("arrived"):
		_avatar.connect("arrived", _on_arrived)
	if auto_connect:
		connect_to_vera()


func connect_to_vera() -> void:
	_peer = StreamPeerTCP.new()
	var err := _peer.connect_to_host(host, port)
	if err != OK:
		push_warning("vera_bridge: could not connect to %s:%d (%s)" % [host, port, err])
		return
	_connected = true


func _process(delta: float) -> void:
	if _connected:
		_poll_socket()
	else:
		# Start order must not matter. If Godot is opened before the Python
		# server, the first connect is refused; retry until it appears.
		_retry_in -= delta
		if _retry_in <= 0.0:
			_retry_in = 2.0
			connect_to_vera()


func _poll_socket() -> void:
	_peer.poll()
	if _peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
		_connected = false
		return
	var available := _peer.get_available_bytes()
	if available <= 0:
		return
	_buffer += _peer.get_utf8_string(available)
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
	var frame: Dictionary = parsed
	last_frame = frame
	frames_received += 1
	_apply_self_image(frame.get("self_image", {}))

	if _avatar != null:
		_avatar.apply_frame(frame)

	var op: String = frame.get("op", "")
	match op:
		"move":
			var target := Vector3(
				float(frame.get("tx", 0.0)) * WORLD_SCALE,
				_avatar.position.y if _avatar else 0.0,
				float(frame.get("ty", 0.0)) * WORLD_SCALE
			)
			if _avatar:
				_avatar.set_target(target, float(frame.get("speed", 1.35)))
		"look", "explore":
			if _avatar:
				_avatar.set_facing(float(frame.get("facing", 0.0)))
			_reply(true, true)
		"speak":
			if _avatar:
				_avatar.stop()
				_avatar.speak(str(frame.get("text", "")))
			_reply(true, true)
		"touch", "consume", "rest", "hurt":
			if _avatar:
				_avatar.stop()
			_reply(true, true)
		_:
			_reply(false, false)


func _apply_self_image(value: Variant) -> void:
	var spec: Dictionary = value if typeof(value) == TYPE_DICTIONARY else {}
	var raw_palette: Variant = spec.get("palette", {})
	var palette: Dictionary = raw_palette if typeof(raw_palette) == TYPE_DICTIONARY else {}
	var primary := _colour_from_hex(palette.get("primary", PALETTE_DEFAULT_PRIMARY),
		_colour_from_hex(PALETTE_DEFAULT_PRIMARY, Color(0.42, 0.48, 0.54)))
	var accent := _colour_from_hex(palette.get("accent", PALETTE_DEFAULT_ACCENT),
		_colour_from_hex(PALETTE_DEFAULT_ACCENT, Color(0.74, 0.76, 0.78)))
	self_image = {
		"mood": str(spec.get("mood", PALETTE_DEFAULT_MOOD)),
		"primary": primary.to_html(false),
		"accent": accent.to_html(false),
		"expression": str(palette.get("expression", "")),
		"applied": false,
	}
	# Tint the room's existing light; nothing new is drawn and the rig is not
	# touched. A blend, not a repaint, so the room stays readable.
	var light := get_tree().get_first_node_in_group("vera_palette_light") as DirectionalLight3D
	if light != null:
		light.light_color = _base_light.lerp(primary, PALETTE_TINT)
		self_image["applied"] = true


func _colour_from_hex(value: Variant, fallback: Color) -> Color:
	var text := str(value).strip_edges()
	if not text.begins_with("#"):
		text = "#" + text
	return Color.from_string(text, fallback)


func _on_arrived() -> void:
	_reply(true, true)


func _reply(ok: bool, arrived: bool) -> void:
	if not _connected:
		return
	var payload := {
		"ok": ok,
		"x": _avatar.position.x if _avatar else 0.0,
		"y": _avatar.position.z if _avatar else 0.0,
		"arrived": arrived,
		"frames": frames_received,
	}
	_peer.put_data((JSON.stringify(payload) + "\n").to_utf8_buffer())


func describe() -> Dictionary:
	return {
		"connected": _connected,
		"frames": frames_received,
		"pose": last_frame.get("pose", ""),
		"has_bones": last_frame.has("bones"),
		"has_face": last_frame.has("face"),
		"self_image": self_image,
	}
