extends Control
## A profile gate, not an authentication boundary. The real image uses greetd;
## 0.1 deliberately does not imply a password it does not have.

signal continue_pressed
signal retry_pressed

var _continue: Button
var _retry: Button
var _error: Label


func _ready() -> void:
	var card := Panel.new()
	card.custom_minimum_size = Vector2(420, 300)
	card.size = Vector2(420, 300)
	var view := get_viewport_rect().size
	card.position = Vector2(
		maxf(24.0, view.x * 0.08),
		maxf(24.0, (view.y - card.size.y) * 0.5)
	)
	card.add_theme_stylebox_override("panel", _panel_style())
	add_child(card)

	var box := VBoxContainer.new()
	box.position = Vector2(32, 28)
	box.size = Vector2(356, 244)
	box.add_theme_constant_override("separation", 10)
	card.add_child(box)

	var title := Label.new()
	title.text = "STITCHREAPEROS"
	title.add_theme_color_override("font_color", Color(0.91, 0.88, 0.95))
	title.add_theme_font_size_override("font_size", 28)
	box.add_child(title)

	var caption := Label.new()
	caption.text = "SESSION / PROFILE"
	caption.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	caption.add_theme_font_size_override("font_size", 11)
	box.add_child(caption)

	var rule := ColorRect.new()
	rule.custom_minimum_size = Vector2(356, 1)
	rule.color = Color(0.30, 0.27, 0.37)
	box.add_child(rule)

	var profile := Label.new()
	profile.text = "default"
	profile.add_theme_color_override("font_color", Color(0.80, 0.75, 0.88))
	profile.add_theme_font_size_override("font_size", 22)
	box.add_child(profile)

	var note := Label.new()
	note.text = "A local profile. No password is claimed here."
	note.add_theme_color_override("font_color", Color(0.52, 0.49, 0.59))
	note.add_theme_font_size_override("font_size", 12)
	box.add_child(note)

	var actions := HBoxContainer.new()
	actions.add_theme_constant_override("separation", 8)
	box.add_child(actions)

	_continue = Button.new()
	_continue.text = "Continue"
	_continue.custom_minimum_size = Vector2(0, 40)
	_continue.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_continue.add_theme_color_override("font_color", Color(0.08, 0.07, 0.10))
	_continue.add_theme_color_override("font_hover_color", Color(0.04, 0.03, 0.06))
	_continue.add_theme_stylebox_override("normal", _button_style(Color(0.78, 0.71, 0.86)))
	_continue.add_theme_stylebox_override("hover", _button_style(Color(0.88, 0.82, 0.95)))
	_continue.add_theme_stylebox_override("pressed", _button_style(Color(0.66, 0.60, 0.75)))
	_continue.pressed.connect(func() -> void: continue_pressed.emit())
	actions.add_child(_continue)

	_retry = Button.new()
	_retry.text = "Retry"
	_retry.custom_minimum_size = Vector2(92, 40)
	_retry.visible = false
	_retry.add_theme_color_override("font_color", Color(0.86, 0.80, 0.93))
	_retry.add_theme_color_override("font_hover_color", Color(0.96, 0.91, 1.0))
	_retry.add_theme_stylebox_override("normal", _outline_style())
	_retry.add_theme_stylebox_override("hover", _button_style(Color(0.20, 0.17, 0.26)))
	_retry.add_theme_stylebox_override("pressed", _button_style(Color(0.14, 0.12, 0.19)))
	_retry.pressed.connect(func() -> void: retry_pressed.emit())
	actions.add_child(_retry)

	_error = Label.new()
	_error.visible = false
	_error.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_error.add_theme_color_override("font_color", Color(0.93, 0.56, 0.55))
	_error.add_theme_font_size_override("font_size", 12)
	box.add_child(_error)


func show_error(message: String) -> void:
	if _error == null:
		return
	_error.add_theme_color_override("font_color", Color(0.93, 0.56, 0.55))
	_error.text = message
	_error.visible = true
	_continue.disabled = true
	_retry.visible = true
	_retry.disabled = false


func show_connecting() -> void:
	if _error == null:
		return
	_error.add_theme_color_override("font_color", Color(0.68, 0.63, 0.78))
	_error.text = "Connecting to the session service..."
	_error.visible = true
	_continue.disabled = true
	_retry.visible = true
	_retry.disabled = true


func clear_error() -> void:
	if _error == null:
		return
	_error.visible = false
	_error.text = ""
	_continue.disabled = false
	_retry.visible = false
	_retry.disabled = false


func retry_visible() -> bool:
	return _retry != null and _retry.visible


func continue_enabled() -> bool:
	return _continue != null and not _continue.disabled


func _panel_style() -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.052, 0.048, 0.073, 0.97)
	style.border_color = Color(0.34, 0.30, 0.42, 0.95)
	style.set_border_width_all(1)
	style.set_corner_radius_all(2)
	return style


func _button_style(colour: Color) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = colour
	style.set_corner_radius_all(2)
	return style


func _outline_style() -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.10, 0.09, 0.13)
	style.border_color = Color(0.34, 0.30, 0.42)
	style.set_border_width_all(1)
	style.set_corner_radius_all(2)
	return style
