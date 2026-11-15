extends Panel
## One dock item in 0.1. The marker is a word, not a badge animation.

signal terminal_pressed
signal qaz_pressed
signal vera_pressed

var _running: Label
var _vera: Button


func _ready() -> void:
	add_theme_stylebox_override("panel", _panel_style())
	var box := VBoxContainer.new()
	box.position = Vector2(8, 14)
	box.size = Vector2(56, 360)
	box.add_theme_constant_override("separation", 10)
	add_child(box)

	var mark := Label.new()
	mark.text = "SR"
	mark.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	mark.add_theme_color_override("font_color", Color(0.80, 0.72, 0.90))
	mark.add_theme_font_size_override("font_size", 16)
	box.add_child(mark)

	var terminal := Button.new()
	terminal.text = ">_"
	terminal.tooltip_text = "Terminal"
	terminal.custom_minimum_size = Vector2(56, 48)
	terminal.add_theme_color_override("font_color", Color(0.84, 0.80, 0.90))
	terminal.add_theme_stylebox_override("normal", _item_style(Color(0.10, 0.09, 0.13)))
	terminal.add_theme_stylebox_override("hover", _item_style(Color(0.17, 0.15, 0.21)))
	terminal.add_theme_stylebox_override("pressed", _item_style(Color(0.22, 0.19, 0.28)))
	terminal.pressed.connect(func() -> void: terminal_pressed.emit())
	box.add_child(terminal)

	var qaz := Button.new()
	qaz.text = "QAZ"
	qaz.tooltip_text = "QAZ Academy"
	qaz.custom_minimum_size = Vector2(56, 48)
	qaz.add_theme_color_override("font_color", Color(0.84, 0.80, 0.90))
	qaz.add_theme_font_size_override("font_size", 10)
	qaz.add_theme_stylebox_override("normal", _item_style(Color(0.10, 0.09, 0.13)))
	qaz.add_theme_stylebox_override("hover", _item_style(Color(0.17, 0.15, 0.21)))
	qaz.add_theme_stylebox_override("pressed", _item_style(Color(0.22, 0.19, 0.28)))
	qaz.pressed.connect(func() -> void: qaz_pressed.emit())
	box.add_child(qaz)

	_vera = Button.new()
	_vera.text = "VERA"
	_vera.tooltip_text = "Vera panel (opt-in)"
	_vera.custom_minimum_size = Vector2(56, 48)
	_vera.visible = false
	_vera.add_theme_color_override("font_color", Color(0.84, 0.80, 0.90))
	_vera.add_theme_font_size_override("font_size", 9)
	_vera.add_theme_stylebox_override("normal", _item_style(Color(0.10, 0.09, 0.13)))
	_vera.add_theme_stylebox_override("hover", _item_style(Color(0.17, 0.15, 0.21)))
	_vera.add_theme_stylebox_override("pressed", _item_style(Color(0.22, 0.19, 0.28)))
	_vera.pressed.connect(func() -> void: vera_pressed.emit())
	box.add_child(_vera)

	_running = Label.new()
	_running.text = ""
	_running.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_running.add_theme_color_override("font_color", Color(0.56, 0.76, 0.66))
	_running.add_theme_font_size_override("font_size", 9)
	box.add_child(_running)


func set_running(value: bool) -> void:
	if _running != null:
		_running.text = "ON" if value else ""


func set_vera_available(value: bool) -> void:
	if _vera != null:
		_vera.visible = value


func vera_available() -> bool:
	return _vera != null and _vera.visible


func _panel_style() -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.035, 0.033, 0.048, 0.94)
	style.border_color = Color(0.20, 0.18, 0.25, 0.95)
	style.border_width_right = 1
	return style


func _item_style(colour: Color) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = colour
	style.set_corner_radius_all(2)
	return style
