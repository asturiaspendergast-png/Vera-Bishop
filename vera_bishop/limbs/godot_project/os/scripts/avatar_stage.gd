extends SubViewportContainer
## The desktop stage is the existing Vera room, rendered into a SubViewport.
## It is the one canonical body: no .glb or main.tscn copy lives under os/.

const DEFAULT_BRIDGE_PORT := 8765

@onready var viewport: SubViewport = $Viewport

var _body_feed := false


func _ready() -> void:
	_body_feed = OS.get_environment("STITCHREAPEROS_VERA_3D") == "1"
	var stage = preload("res://main.tscn").instantiate()
	var bridge = stage.get_node_or_null("VeraBridge")
	if bridge != null:
		if _body_feed:
			bridge.set("port", _body_bridge_port())
			bridge.set("auto_connect", true)
			bridge.set_process(true)
			bridge.process_mode = Node.PROCESS_MODE_INHERIT
		else:
			bridge.set("auto_connect", false)
			bridge.set_process(false)
			bridge.process_mode = Node.PROCESS_MODE_DISABLED
	var hud = stage.get_node_or_null("HUD")
	if hud is CanvasLayer:
		hud.visible = false
	var probe = stage.get_node_or_null("VeraProbe")
	if probe != null:
		if _body_feed:
			probe.set_process(true)
			probe.process_mode = Node.PROCESS_MODE_INHERIT
		else:
			probe.set_process(false)
			probe.process_mode = Node.PROCESS_MODE_DISABLED
	# The profile card owns the left third; keep the body clear of it.
	stage.set("framing_offset", Vector3(-1.0, 0.0, 0.0))
	viewport.add_child(stage)


func body_feed_enabled() -> bool:
	return _body_feed


func bridge_status() -> Dictionary:
	var bridge = get_node_or_null("Viewport/Main/VeraBridge")
	if bridge == null or not bridge.has_method("describe"):
		return {"enabled": _body_feed, "connected": false, "frames": 0}
	var info: Dictionary = bridge.describe()
	return {
		"enabled": _body_feed,
		"connected": bool(info.get("connected", false)),
		"frames": int(info.get("frames", 0)),
	}


func _body_bridge_port() -> int:
	var raw := OS.get_environment("STITCHREAPEROS_VERA_BRIDGE_PORT")
	if raw.is_valid_int():
		var value := int(raw)
		if value > 0 and value <= 65535:
			return value
	return DEFAULT_BRIDGE_PORT
