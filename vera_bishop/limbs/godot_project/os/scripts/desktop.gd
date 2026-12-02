extends Control
## The desktop is a view of the Python window list. It creates one window per
## state entry and removes windows the server has closed.

signal terminal_requested
signal qaz_requested
signal qaz_scope_requested(window: String)
signal qaz_pathway_requested(window: String)
signal qaz_state_requested(window: String)
signal qaz_hint_requested(window: String)
signal qaz_complete_requested(window: String, lesson: String)
signal qaz_mastery_requested(window: String, fields: Dictionary)
signal vera_requested
signal vera_status_requested(window: String)
signal vera_ask_requested(window: String, query: String)
signal vera_disable_requested(window: String)
signal close_requested(window: String)
signal input_received(window: String, data: PackedByteArray)
signal move_received(window: String, x: int, y: int)
signal resize_received(window: String, x: int, y: int, w: int, h: int)
signal terminal_grid_resized(window: String, rows: int, cols: int)
signal logout_requested

@onready var dock = $Dock
@onready var layer = $WindowLayer

var _windows: Dictionary = {}
var _vera_available := false
var _active_window := ""


func _ready() -> void:
	dock.terminal_pressed.connect(func() -> void: terminal_requested.emit())
	dock.qaz_pressed.connect(func() -> void: qaz_requested.emit())
	dock.vera_pressed.connect(func() -> void: vera_requested.emit())
	_vera_available = OS.get_environment("STITCHREAPEROS_VERA") == "1"
	dock.set_vera_available(_vera_available)
	var logout := Button.new()
	logout.text = "Log out"
	logout.position = Vector2(1160, 18)
	logout.size = Vector2(92, 30)
	logout.add_theme_color_override("font_color", Color(0.76, 0.72, 0.82))
	logout.add_theme_stylebox_override("normal", _button_style(Color(0.08, 0.07, 0.10)))
	logout.add_theme_stylebox_override("hover", _button_style(Color(0.16, 0.14, 0.20)))
	logout.pressed.connect(func() -> void: logout_requested.emit())
	add_child(logout)


func apply_state(state: Dictionary) -> void:
	var live: Dictionary = {}
	for entry in state.get("windows", []):
		if typeof(entry) != TYPE_DICTIONARY:
			continue
		var app := str(entry.get("app", ""))
		var window_id := str(entry.get("id", ""))
		if window_id.is_empty():
			continue
		if app != "terminal" and app != "qaz" and app != "vera":
			continue
		live[window_id] = true
		var node = _windows.get(window_id)
		if node == null:
			node = _create_window(app, window_id)
			_windows[window_id] = node
			layer.add_child(node)
		node.position = Vector2(
			float(entry.get("x", 244)),
			float(entry.get("y", 92))
		)
		node.size = Vector2(
			float(entry.get("w", 960)),
			float(entry.get("h", 600))
		)
		if app == "terminal":
			node.set_window_title("StitchRIP")
		elif app == "qaz":
			node.set_window_title("QAZ Academy")
			if not node.has_scope():
				qaz_scope_requested.emit(window_id)
			if not node.has_pathway():
				qaz_pathway_requested.emit(window_id)
			if not node.has_state():
				qaz_state_requested.emit(window_id)
		else:
			node.set_window_title("Vera")
			node.apply_summary(state.get("vera", {}))
			if not node.has_status():
				vera_status_requested.emit(window_id)
	for window_id in _windows.keys():
		if not live.has(window_id):
			_windows[window_id].queue_free()
			_windows.erase(window_id)
	if state.has("vera"):
		_vera_available = true
		dock.set_vera_available(true)
	dock.set_running(not _windows.is_empty())
	_refresh_active()


func _create_window(app: String, window_id: String) -> Node:
	var node
	if app == "terminal":
		node = load("res://os/scenes/terminal_window.tscn").instantiate()
		node.window_id = window_id
		node.closed.connect(_on_closed)
		node.input_sent.connect(_on_input)
		node.moved.connect(_on_moved)
		var view = node.get_node("TerminalView")
		view.focused.connect(_on_focused.bind(window_id))
		node.grid_resized.connect(_on_terminal_grid_resized)
	elif app == "qaz":
		node = load("res://os/scenes/qaz_window.tscn").instantiate()
		node.window_id = window_id
		node.closed.connect(_on_closed)
		node.moved.connect(_on_moved)
		node.scope_requested.connect(_on_qaz_scope_requested)
		node.state_requested.connect(_on_qaz_state_requested)
		node.hint_requested.connect(_on_qaz_hint_requested)
		node.complete_requested.connect(_on_qaz_complete_requested)
		node.mastery_requested.connect(_on_qaz_mastery_requested)
	else:
		node = load("res://os/scenes/vera_window.tscn").instantiate()
		node.window_id = window_id
		node.closed.connect(_on_closed)
		node.moved.connect(_on_moved)
		node.status_requested.connect(_on_vera_status_requested)
		node.ask_requested.connect(_on_vera_ask_requested)
		node.disable_requested.connect(_on_vera_disable_requested)
	var frame = node.get_node("WindowFrame")
	frame.focused.connect(_on_focused.bind(window_id))
	frame.geometry_changed.connect(_on_geometry_changed.bind(window_id))
	return node


func apply_qaz_scope(message: Dictionary) -> void:
	var window_id := str(message.get("window", ""))
	var node = _windows.get(window_id)
	if node != null and node.has_method("apply_scope"):
		node.apply_scope(message.get("scope", {}))


func apply_qaz_pathway(message: Dictionary) -> void:
	var window_id := str(message.get("window", ""))
	var node = _windows.get(window_id)
	if node != null and node.has_method("apply_pathway"):
		node.apply_pathway(message)


func apply_qaz_state(message: Dictionary) -> void:
	var window_id := str(message.get("window", ""))
	var node = _windows.get(window_id)
	if node != null and node.has_method("apply_state"):
		node.apply_state(message)


func apply_vera_status(message: Dictionary) -> void:
	var window_id := str(message.get("window", ""))
	var node = _windows.get(window_id)
	if node != null and node.has_method("apply_status"):
		node.apply_status(message.get("status", {}))


func apply_vera_answer(message: Dictionary) -> void:
	var window_id := str(message.get("window", ""))
	var node = _windows.get(window_id)
	if node != null and node.has_method("apply_answer"):
		node.apply_answer(message)


func apply_vera_disabled(message: Dictionary) -> void:
	var window_id := str(message.get("window", ""))
	var node = _windows.get(window_id)
	if node != null:
		node.queue_free()
		_windows.erase(window_id)
	_vera_available = false
	dock.set_vera_available(false)
	dock.set_running(not _windows.is_empty())
	_refresh_active()


func show_vera_error(message: String) -> void:
	for node in _windows.values():
		if node != null and node.has_method("has_status") and node.has_method("show_error"):
			node.show_error(message)


func show_qaz_error(code: String, message: String, preferred_window: String = "") -> void:
	var target = _windows.get(preferred_window)
	if target == null or not target.has_method("show_server_error"):
		target = null
		# The dictionary preserves insertion order; the last visible QAZ window
		# is the active one when the request did not name a window.
		for node in _windows.values():
			if node != null and node.is_visible_in_tree() and node.has_method("show_server_error"):
				target = node
	if target != null:
		target.show_server_error(code, message)


func vera_available() -> bool:
	return _vera_available


func active_window() -> String:
	return _active_window


func reset() -> void:
	for window_id in _windows.keys():
		_windows[window_id].queue_free()
	_windows.clear()
	_active_window = ""
	dock.set_running(false)


func _on_qaz_scope_requested(window: String) -> void:
	qaz_scope_requested.emit(window)


func _on_qaz_state_requested(window: String) -> void:
	qaz_state_requested.emit(window)


func _on_qaz_hint_requested(window: String) -> void:
	qaz_hint_requested.emit(window)


func _on_qaz_complete_requested(window: String, lesson: String) -> void:
	qaz_complete_requested.emit(window, lesson)


func _on_qaz_mastery_requested(window: String, fields: Dictionary) -> void:
	qaz_mastery_requested.emit(window, fields)


func _on_vera_status_requested(window: String) -> void:
	vera_status_requested.emit(window)


func _on_vera_ask_requested(window: String, query: String) -> void:
	vera_ask_requested.emit(window, query)


func _on_vera_disable_requested(window: String) -> void:
	vera_disable_requested.emit(window)


func apply_frame(frame: Dictionary) -> void:
	var window_id := str(frame.get("window", ""))
	var node = _windows.get(window_id)
	if node != null:
		node.apply_frame(frame)


func _on_closed(window: String) -> void:
	var node = _windows.get(window)
	if node != null and node.has_method("has_status"):
		_vera_available = false
		dock.set_vera_available(false)
	close_requested.emit(window)


func _on_input(window: String, data: PackedByteArray) -> void:
	input_received.emit(window, data)


func _on_moved(window: String, x: int, y: int) -> void:
	move_received.emit(window, x, y)


func _on_geometry_changed(x: int, y: int, w: int, h: int, window: String) -> void:
	resize_received.emit(window, x, y, w, h)


func _on_terminal_grid_resized(window: String, rows: int, cols: int) -> void:
	terminal_grid_resized.emit(window, rows, cols)


func _on_focused(window: String) -> void:
	var node = _windows.get(window)
	if node == null:
		return
	layer.move_child(node, layer.get_child_count() - 1)
	_active_window = window


func _refresh_active() -> void:
	if _windows.has(_active_window):
		return
	var ids := _windows.keys()
	_active_window = str(ids.back()) if not ids.is_empty() else ""


func _button_style(colour: Color) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = colour
	style.set_corner_radius_all(2)
	return style
