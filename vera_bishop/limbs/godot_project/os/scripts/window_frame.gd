extends Panel
## A quiet frame, not a window manager: one title bar, one close control, drag,
## resize and focus raising, all clamped to the desktop viewport.

signal closed
signal moved(x: int, y: int)
signal geometry_changed(x: int, y: int, w: int, h: int)
signal focused

@export var title: String = "StitchRIP"

var _dragging := false
var _resizing := false
var _label: Label


func _ready() -> void:
	focus_mode = Control.FOCUS_ALL
	add_theme_stylebox_override("panel", _panel_style())
	_label = Label.new()
	_label.text = title
	_label.set_anchors_preset(Control.PRESET_TOP_WIDE)
	_label.offset_left = 12.0
	_label.offset_top = 7.0
	_label.offset_right = -44.0
	_label.offset_bottom = 29.0
	_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_label.add_theme_color_override("font_color", Color(0.74, 0.70, 0.82))
	_label.add_theme_font_size_override("font_size", 13)
	add_child(_label)

	var close := Button.new()
	close.text = "X"
	close.focus_mode = Control.FOCUS_NONE
	close.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	close.offset_left = -36.0
	close.offset_top = 6.0
	close.offset_right = -8.0
	close.offset_bottom = 30.0
	close.add_theme_color_override("font_color", Color(0.70, 0.62, 0.72))
	close.add_theme_stylebox_override("normal", _button_style(Color(0.10, 0.09, 0.13)))
	close.add_theme_stylebox_override("hover", _button_style(Color(0.23, 0.15, 0.19)))
	close.pressed.connect(func() -> void: closed.emit())
	add_child(close)
	_install_resize_grip()


func set_title(value: String) -> void:
	title = value
	if _label != null:
		_label.text = value


func focus_window() -> void:
	grab_focus()
	focused.emit()


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		var mouse := event as InputEventMouseButton
		if mouse.button_index != MOUSE_BUTTON_LEFT:
			return
		if mouse.pressed:
			focus_window()
			if mouse.position.y < 34.0:
				_dragging = true
				accept_event()
		elif _dragging:
			_dragging = false
			_emit_moved()
			accept_event()
	elif event is InputEventMouseMotion and _dragging:
		var motion := event as InputEventMouseMotion
		var parent := get_parent() as Control
		if parent == null:
			return
		parent.position += motion.relative
		var desktop := get_viewport_rect().size
		parent.position.x = clampf(
			parent.position.x, 0.0, maxf(0.0, desktop.x - parent.size.x))
		parent.position.y = clampf(
			parent.position.y, 0.0, maxf(0.0, desktop.y - parent.size.y))
		accept_event()


func _install_resize_grip() -> void:
	var parent := get_parent() as Control
	if parent == null:
		return
	var grip := ColorRect.new()
	grip.color = Color(0.34, 0.30, 0.42, 0.72)
	grip.mouse_filter = Control.MOUSE_FILTER_STOP
	grip.mouse_default_cursor_shape = Control.CURSOR_FDIAGSIZE
	grip.anchor_left = 1.0
	grip.anchor_top = 1.0
	grip.anchor_right = 1.0
	grip.anchor_bottom = 1.0
	grip.offset_left = -18.0
	grip.offset_top = -18.0
	grip.offset_right = -2.0
	grip.offset_bottom = -2.0
	grip.z_index = 20
	grip.gui_input.connect(_on_grip_input)
	parent.add_child.call_deferred(grip)


func _on_grip_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		var mouse := event as InputEventMouseButton
		if mouse.button_index != MOUSE_BUTTON_LEFT:
			return
		if mouse.pressed:
			focus_window()
			_resizing = true
		else:
			_resizing = false
			_emit_geometry()
		accept_event()
	elif event is InputEventMouseMotion and _resizing:
		var motion := event as InputEventMouseMotion
		var parent := get_parent() as Control
		if parent == null:
			return
		var minimum := parent.get_combined_minimum_size()
		var desired := parent.size + motion.relative
		var desktop := get_viewport_rect().size
		var max_width := maxf(minimum.x, desktop.x - parent.position.x)
		var max_height := maxf(minimum.y, desktop.y - parent.position.y)
		parent.size = Vector2(
			clampf(desired.x, minimum.x, max_width),
			clampf(desired.y, minimum.y, max_height)
		)
		accept_event()


func _emit_moved() -> void:
	var parent := get_parent() as Control
	if parent != null:
		moved.emit(int(parent.position.x), int(parent.position.y))


func _emit_geometry() -> void:
	var parent := get_parent() as Control
	if parent != null:
		geometry_changed.emit(
			int(parent.position.x), int(parent.position.y),
			int(parent.size.x), int(parent.size.y)
		)


func _panel_style() -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.043, 0.040, 0.057, 0.98)
	style.border_color = Color(0.27, 0.24, 0.34, 0.96)
	style.set_border_width_all(1)
	style.set_corner_radius_all(2)
	return style


func _button_style(colour: Color) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = colour
	style.set_corner_radius_all(2)
	return style
