extends Control
## The visible half of the opt-in Vera panel. The server owns whether the
## panel is enabled, what Vera's status is, and the answer text; this window
## only sends requests and renders what came back.

signal closed(window: String)
signal moved(window: String, x: int, y: int)
signal status_requested(window: String)
signal ask_requested(window: String, query: String)
signal disable_requested(window: String)

var window_id: String = ""

@onready var frame = $WindowFrame
@onready var body = $VeraBody

var _status_label: Label
var _body_label: Label
var _detail: Label
var _answer: RichTextLabel
var _query: LineEdit
var _ask: Button
var _disable: Button
var _status_timer: Timer
var _status_data: Dictionary = {}
var _has_status := false


func _ready() -> void:
	frame.closed.connect(func() -> void: closed.emit(window_id))
	frame.moved.connect(func(x: int, y: int) -> void: moved.emit(window_id, x, y))
	_build()
	_status_timer = Timer.new()
	_status_timer.wait_time = 2.0
	_status_timer.timeout.connect(_refresh_status)
	add_child(_status_timer)
	_status_timer.start()


func set_window_title(title: String) -> void:
	frame.set_title(title)


func apply_summary(summary: Dictionary) -> void:
	_status_data = summary.duplicate(true)
	_update_status_line()


func apply_status(status: Dictionary) -> void:
	_status_data = status.duplicate(true)
	_has_status = true
	_update_status_line()
	_detail.text = str(status.get("text", ""))
	if status.has("error"):
		_answer.text = str(status.get("error", ""))


func apply_answer(message: Dictionary) -> void:
	var trace := str(message.get("trace", ""))
	var text := str(message.get("answer", ""))
	_answer.text = "trace %s\n%s" % [trace, text] if trace != "" else text
	_answer.add_theme_color_override("font_color", Color(0.86, 0.82, 0.92))
	if message.has("live"):
		_status_data["live"] = bool(message.get("live", false))
		_update_status_line()


func show_error(message: String) -> void:
	_answer.text = "Could not ask Vera: " + message
	_answer.add_theme_color_override("font_color", Color(0.93, 0.56, 0.55))
	_ask.disabled = not bool(_status_data.get("live", false))


func has_status() -> bool:
	return _has_status


func status_text() -> String:
	return _status_label.text if _status_label != null else ""


func detail_text() -> String:
	return _detail.text if _detail != null else ""


func detail_fits() -> bool:
	if _detail == null:
		return false
	return _detail.get_visible_line_count() >= _detail.get_line_count()


func detail_line_counts() -> Vector2i:
	if _detail == null:
		return Vector2i.ZERO
	return Vector2i(_detail.get_visible_line_count(), _detail.get_line_count())


func detail_geometry() -> Dictionary:
	if _detail == null:
		return {}
	return {
		"size": _detail.size,
		"line_height": _detail.get_line_height(),
		"lines": detail_line_counts(),
	}


func answer_text() -> String:
	return _answer.text if _answer != null else ""


func body_text() -> String:
	return _body_label.text if _body_label != null else ""


func ask_enabled() -> bool:
	return _ask != null and not _ask.disabled


func fill_query(text: String) -> void:
	if _query != null:
		_query.text = text


func query_text() -> String:
	return _query.text if _query != null else ""


func submit_query() -> void:
	_request_ask()


func request_disable() -> void:
	disable_requested.emit(window_id)


func _build() -> void:
	var margin := MarginContainer.new()
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	margin.add_theme_constant_override("margin_left", 28)
	margin.add_theme_constant_override("margin_top", 20)
	margin.add_theme_constant_override("margin_right", 28)
	margin.add_theme_constant_override("margin_bottom", 22)
	body.add_child(margin)

	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 9)
	column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	column.size_flags_vertical = Control.SIZE_EXPAND_FILL
	margin.add_child(column)

	var heading := Label.new()
	heading.text = "VERA / LIVE PANEL"
	heading.add_theme_color_override("font_color", Color(0.91, 0.88, 0.95))
	heading.add_theme_font_size_override("font_size", 24)
	column.add_child(heading)

	var caption := Label.new()
	caption.text = "Opt-in codex surface. The body remains in main.tscn; this is not a second Vera."
	caption.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	caption.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	caption.add_theme_font_size_override("font_size", 11)
	column.add_child(caption)

	_status_label = Label.new()
	_status_label.text = "WAITING · requesting status from the session service..."
	_status_label.add_theme_color_override("font_color", Color(0.64, 0.59, 0.72))
	_status_label.add_theme_font_size_override("font_size", 12)
	column.add_child(_status_label)

	_body_label = Label.new()
	_body_label.text = "3D BODY · not requested"
	_body_label.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	_body_label.add_theme_font_size_override("font_size", 11)
	column.add_child(_body_label)

	var rule := ColorRect.new()
	rule.custom_minimum_size = Vector2(0, 1)
	rule.color = Color(0.30, 0.27, 0.37)
	column.add_child(rule)

	var status_heading := Label.new()
	status_heading.text = "STATUS"
	status_heading.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	status_heading.add_theme_font_size_override("font_size", 10)
	column.add_child(status_heading)

	_detail = Label.new()
	_detail.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_detail.custom_minimum_size = Vector2(0, 160)
	_detail.add_theme_color_override("font_color", Color(0.78, 0.74, 0.85))
	_detail.add_theme_font_size_override("font_size", 12)
	column.add_child(_detail)

	var answer_heading := Label.new()
	answer_heading.text = "ANSWER"
	answer_heading.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	answer_heading.add_theme_font_size_override("font_size", 10)
	column.add_child(answer_heading)

	_answer = RichTextLabel.new()
	_answer.bbcode_enabled = false
	_answer.scroll_active = true
	_answer.custom_minimum_size = Vector2(0, 100)
	_answer.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_answer.add_theme_color_override("default_color", Color(0.86, 0.82, 0.92))
	_answer.add_theme_font_size_override("normal_font_size", 13)
	column.add_child(_answer)

	_query = LineEdit.new()
	_query.placeholder_text = "Ask from Vera's codex..."
	_query.custom_minimum_size = Vector2(0, 36)
	_query.add_theme_color_override("font_color", Color(0.88, 0.84, 0.94))
	_query.add_theme_color_override("font_placeholder_color", Color(0.46, 0.43, 0.53))
	_query.text_submitted.connect(func(_text: String) -> void: _request_ask())
	column.add_child(_query)

	var actions := HBoxContainer.new()
	actions.add_theme_constant_override("separation", 8)
	column.add_child(actions)

	_ask = Button.new()
	_ask.text = "Ask"
	_ask.custom_minimum_size = Vector2(92, 34)
	_ask.disabled = true
	_ask.add_theme_color_override("font_color", Color(0.08, 0.07, 0.10))
	_ask.add_theme_stylebox_override("normal", _button_style(Color(0.78, 0.71, 0.86)))
	_ask.add_theme_stylebox_override("hover", _button_style(Color(0.88, 0.82, 0.95)))
	_ask.add_theme_stylebox_override("pressed", _button_style(Color(0.66, 0.60, 0.75)))
	_ask.pressed.connect(_request_ask)
	actions.add_child(_ask)

	_disable = Button.new()
	_disable.text = "Turn panel off"
	_disable.custom_minimum_size = Vector2(136, 34)
	_disable.add_theme_color_override("font_color", Color(0.76, 0.72, 0.82))
	_disable.add_theme_stylebox_override("normal", _outline_style())
	_disable.add_theme_stylebox_override("hover", _button_style(Color(0.20, 0.17, 0.26)))
	_disable.add_theme_stylebox_override("pressed", _button_style(Color(0.14, 0.12, 0.19)))
	_disable.pressed.connect(request_disable)
	actions.add_child(_disable)


func _update_status_line() -> void:
	var live := bool(_status_data.get("live", false))
	var tick := int(_status_data.get("tick", 0))
	var mood := str(_status_data.get("mood", ""))
	var memory := int(_status_data.get("memory_records", 0))
	if mood == "":
		mood = "—"
	_status_label.text = "%s · tick %d · mood %s · memory %d" % [
		"LIVE" if live else "OFFLINE", tick, mood, memory,
	]
	_status_label.add_theme_color_override(
		"font_color",
		Color(0.56, 0.76, 0.66) if live else Color(0.93, 0.56, 0.55)
	)
	_query.editable = live
	_ask.disabled = not live
	_update_body_line()


func _update_body_line() -> void:
	if _body_label == null:
		return
	var raw: Variant = _status_data.get("body", {})
	var body: Dictionary = raw if typeof(raw) == TYPE_DICTIONARY else {}
	var enabled := bool(body.get("enabled", false))
	var error := str(body.get("error", ""))
	var requested := bool(body.get("requested", enabled or error != ""))
	var connected := bool(body.get("connected", false))
	var frames := int(body.get("frames", 0))
	if not requested:
		_body_label.text = "3D BODY · not requested"
		_body_label.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	elif error != "":
		_body_label.text = "3D BODY · OFFLINE · " + error.left(64)
		_body_label.add_theme_color_override("font_color", Color(0.93, 0.56, 0.55))
	elif connected:
		_body_label.text = "3D BODY · LIVE · %d frames" % frames
		_body_label.add_theme_color_override("font_color", Color(0.56, 0.76, 0.66))
	else:
		_body_label.text = "3D BODY · WAITING · no renderer connected"
		_body_label.add_theme_color_override("font_color", Color(0.82, 0.68, 0.42))


func _refresh_status() -> void:
	if _has_status and not window_id.is_empty():
		status_requested.emit(window_id)


func _request_ask() -> void:
	var text := _query.text.strip_edges() if _query != null else ""
	if text.is_empty():
		show_error("a question is required")
		return
	if not bool(_status_data.get("live", false)):
		show_error("the panel is offline")
		return
	ask_requested.emit(window_id, text)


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
