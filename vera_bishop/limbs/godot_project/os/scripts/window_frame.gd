extends Panel
## A quiet frame, not a window manager: one title bar, one close control, drag
## clamped to the 1280x720 desktop. Resize and stacking are deliberately absent.

signal closed
signal moved(x: int, y: int)

@export var title: String = "StitchRIP"

var _dragging := false
var _drag_started := false
var _label: Label


func _ready() -> void:
	add_theme_stylebox_override("panel", _panel_style())
	_label = Label.new()
	_label.text = title
	_label.position = Vector2(12, 7)
	_label.size = Vector2(760, 22)
	_label.mouse_filter = 2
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


func set_title(value: String) -> void:
	title = value
	if _label != null:
		_label.text = value


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		var mouse := event as InputEventMouseButton
		if mouse.button_index == MOUSE_BUTTON_LEFT and mouse.position.y < 34.0:
			_dragging = mouse.pressed
			if mouse.pressed:
				_drag_started = true
			elif _drag_started:
				_drag_started = false
				var parent := get_parent() as Control
				if parent != null:
					moved.emit(int(parent.position.x), int(parent.position.y))
			accept_event()
	elif event is InputEventMouseMotion and _dragging:
		var motion := event as InputEventMouseMotion
		var parent := get_parent() as Control
		if parent == null:
			return
		parent.position += motion.relative
		parent.position.x = clampf(parent.position.x, 0.0, maxf(0.0, 1280.0 - parent.size.x))
		parent.position.y = clampf(parent.position.y, 0.0, maxf(0.0, 720.0 - parent.size.y))
		accept_event()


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
