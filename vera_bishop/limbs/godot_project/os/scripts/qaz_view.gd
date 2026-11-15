extends Control
## The QAZ surface. Every result label comes from the server's qaz.scope,
## qaz.pathway and qaz.state responses; this view only owns presentation and
## refresh requests.

signal refresh_requested
signal state_requested
signal hint_requested
signal complete_requested(lesson: String)
signal mastery_requested(fields: Dictionary)

var _banner: Label
var _scope_line: Label
var _meta: Label
var _values: Dictionary = {}
var _catalog_counts: Label
var _catalog_edges: Label
var _catalog_integrity: Label
var _design_assessments: Label
var _design_methods: Label
var _design_domains: Label
var _relationship: Label
var _mastery_state: Label
var _quests: Label
var _memory: Label
var _record_hint: Button
var _state_receipt: Label
var _has_state := false
var _state: Dictionary = {}
var _error: Label
var _refresh: Button
var _next_title: Label
var _next_detail: Label
var _next_evidence: Label
var _next_status: Label
var _complete: Button
var _has_scope := false
var _scope: Dictionary = {}
var _has_pathway := false
var _pathway: Dictionary = {}
var _completed_lesson_id := ""
var _mastery_toggle: Button
var _mastery_panel: PanelContainer
var _mastery_lesson: Label
var _mastery_level: OptionButton
var _mastery_task: LineEdit
var _mastery_product: LineEdit
var _mastery_verification: LineEdit
var _mastery_failure: LineEdit
var _mastery_defence: TextEdit
var _mastery_limitation: LineEdit
var _mastery_archive: LineEdit
var _mastery_rubric: Dictionary = {}
var _mastery_verified: CheckBox
var _mastery_mentor: LineEdit
var _mastery_decision: OptionButton
var _mastery_reason: LineEdit
var _mastery_status: Label
var _mastery_submit: Button


func _ready() -> void:
	var margin := MarginContainer.new()
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	margin.add_theme_constant_override("margin_left", 28)
	margin.add_theme_constant_override("margin_top", 24)
	margin.add_theme_constant_override("margin_right", 28)
	margin.add_theme_constant_override("margin_bottom", 24)
	add_child(margin)

	var scroll := ScrollContainer.new()
	scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	margin.add_child(scroll)

	var column := VBoxContainer.new()
	column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	column.add_theme_constant_override("separation", 14)
	scroll.add_child(column)

	var banner_panel := PanelContainer.new()
	banner_panel.add_theme_stylebox_override("panel", _banner_style())
	column.add_child(banner_panel)

	var banner_box := VBoxContainer.new()
	banner_box.add_theme_constant_override("separation", 4)
	banner_box.set("theme_override_constants/margin_left", 20)
	banner_box.set("theme_override_constants/margin_top", 16)
	banner_box.set("theme_override_constants/margin_right", 20)
	banner_box.set("theme_override_constants/margin_bottom", 16)
	banner_panel.add_child(banner_box)

	_banner = Label.new()
	_banner.text = ""
	_banner.add_theme_color_override("font_color", Color(0.91, 0.88, 0.95))
	_banner.add_theme_font_size_override("font_size", 28)
	banner_box.add_child(_banner)

	_scope_line = Label.new()
	_scope_line.text = "Requesting scope from the session service..."
	_scope_line.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_scope_line.add_theme_color_override("font_color", Color(0.70, 0.64, 0.79))
	_scope_line.add_theme_font_size_override("font_size", 13)
	banner_box.add_child(_scope_line)

	_meta = Label.new()
	_meta.text = ""
	_meta.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	_meta.add_theme_font_size_override("font_size", 11)
	banner_box.add_child(_meta)

	var rule := ColorRect.new()
	rule.custom_minimum_size = Vector2(0, 1)
	rule.color = Color(0.30, 0.27, 0.37)
	column.add_child(rule)

	var heading := Label.new()
	heading.text = "SCOPE LEDGER"
	heading.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	heading.add_theme_font_size_override("font_size", 11)
	column.add_child(heading)

	var stats := GridContainer.new()
	stats.columns = 2
	stats.add_theme_constant_override("h_separation", 28)
	stats.add_theme_constant_override("v_separation", 7)
	column.add_child(stats)
	for item in [
		["lessons", "Lessons"],
		["tracks", "Tracks"],
		["modules", "Modules"],
		["sources", "Sources"],
		["reviewed_lessons", "Reviewed"],
	]:
		var label := Label.new()
		label.text = item[1]
		label.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
		label.add_theme_font_size_override("font_size", 12)
		stats.add_child(label)
		var value := Label.new()
		value.text = "—"
		value.add_theme_color_override("font_color", Color(0.82, 0.78, 0.89))
		value.add_theme_font_size_override("font_size", 12)
		stats.add_child(value)
		_values[item[0]] = value

	var catalog_heading := Label.new()
	catalog_heading.text = "CATALOG / INTEGRITY"
	catalog_heading.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	catalog_heading.add_theme_font_size_override("font_size", 11)
	column.add_child(catalog_heading)

	_catalog_counts = _catalog_label(13, Color(0.82, 0.78, 0.89))
	_catalog_counts.text = "Waiting for the server catalog..."
	column.add_child(_catalog_counts)

	_catalog_edges = _catalog_label(11, Color(0.64, 0.59, 0.72))
	column.add_child(_catalog_edges)

	_catalog_integrity = _catalog_label(11, Color(0.56, 0.76, 0.66))
	column.add_child(_catalog_integrity)

	var design_heading := Label.new()
	design_heading.text = "DESIGN RECORDS"
	design_heading.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	design_heading.add_theme_font_size_override("font_size", 11)
	column.add_child(design_heading)

	_design_assessments = _catalog_label(13, Color(0.82, 0.78, 0.89))
	_design_assessments.text = "Waiting for the server design records..."
	column.add_child(_design_assessments)

	_design_methods = _catalog_label(11, Color(0.64, 0.59, 0.72))
	column.add_child(_design_methods)

	_design_domains = _catalog_label(11, Color(0.64, 0.59, 0.72))
	column.add_child(_design_domains)

	var state_heading := Label.new()
	state_heading.text = "LEARNER / STATE"
	state_heading.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	state_heading.add_theme_font_size_override("font_size", 11)
	column.add_child(state_heading)

	_relationship = _catalog_label(13, Color(0.82, 0.78, 0.89))
	_relationship.text = "Waiting for the server learner state..."
	column.add_child(_relationship)

	var state_hint := _catalog_label(10, Color(0.52, 0.49, 0.59))
	state_hint.text = "Separate from completion and mastery. Hints and declines do not lower it."
	column.add_child(state_hint)

	var state_actions := HBoxContainer.new()
	state_actions.add_theme_constant_override("separation", 8)
	column.add_child(state_actions)

	_record_hint = Button.new()
	_record_hint.text = "Record hint request"
	_record_hint.tooltip_text = "Writes one hint_requested relationship event. This is evidence, not a mastery claim."
	_record_hint.custom_minimum_size = Vector2(180, 32)
	_record_hint.disabled = true
	_record_hint.add_theme_color_override("font_color", Color(0.86, 0.80, 0.93))
	_record_hint.add_theme_color_override("font_disabled_color", Color(0.42, 0.39, 0.48))
	_record_hint.add_theme_stylebox_override("normal", _button_style(Color(0.12, 0.10, 0.16)))
	_record_hint.add_theme_stylebox_override("hover", _button_style(Color(0.20, 0.17, 0.26)))
	_record_hint.add_theme_stylebox_override("pressed", _button_style(Color(0.16, 0.14, 0.20)))
	_record_hint.pressed.connect(_on_record_hint)
	state_actions.add_child(_record_hint)

	_state_receipt = _catalog_label(10, Color(0.56, 0.76, 0.66))
	column.add_child(_state_receipt)

	_mastery_state = _catalog_label(11, Color(0.64, 0.59, 0.72))
	column.add_child(_mastery_state)

	_quests = _catalog_label(11, Color(0.64, 0.59, 0.72))
	column.add_child(_quests)

	_memory = _catalog_label(11, Color(0.64, 0.59, 0.72))
	column.add_child(_memory)

	var next_heading := Label.new()
	next_heading.text = "NEXT / PATHWAY"
	next_heading.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	next_heading.add_theme_font_size_override("font_size", 11)
	column.add_child(next_heading)

	_next_title = Label.new()
	_next_title.text = "Waiting for the server pathway..."
	_next_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_next_title.add_theme_color_override("font_color", Color(0.86, 0.80, 0.93))
	_next_title.add_theme_font_size_override("font_size", 18)
	column.add_child(_next_title)

	_next_detail = Label.new()
	_next_detail.text = ""
	_next_detail.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_next_detail.add_theme_color_override("font_color", Color(0.64, 0.59, 0.72))
	_next_detail.add_theme_font_size_override("font_size", 12)
	column.add_child(_next_detail)

	_next_evidence = Label.new()
	_next_evidence.text = ""
	_next_evidence.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_next_evidence.add_theme_color_override("font_color", Color(0.52, 0.49, 0.59))
	_next_evidence.add_theme_font_size_override("font_size", 11)
	column.add_child(_next_evidence)

	_next_status = Label.new()
	_next_status.text = ""
	_next_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_next_status.add_theme_color_override("font_color", Color(0.56, 0.76, 0.66))
	_next_status.add_theme_font_size_override("font_size", 11)
	column.add_child(_next_status)

	var next_actions := HBoxContainer.new()
	next_actions.add_theme_constant_override("separation", 8)
	column.add_child(next_actions)

	_complete = Button.new()
	_complete.text = "Mark lesson done"
	_complete.custom_minimum_size = Vector2(180, 36)
	_complete.disabled = true
	_complete.add_theme_color_override("font_color", Color(0.86, 0.80, 0.93))
	_complete.add_theme_color_override("font_disabled_color", Color(0.42, 0.39, 0.48))
	_complete.add_theme_stylebox_override("normal", _button_style(Color(0.12, 0.10, 0.16)))
	_complete.add_theme_stylebox_override("hover", _button_style(Color(0.20, 0.17, 0.26)))
	_complete.add_theme_stylebox_override("pressed", _button_style(Color(0.16, 0.14, 0.20)))
	_complete.pressed.connect(_on_complete)
	next_actions.add_child(_complete)

	var actions := HBoxContainer.new()
	actions.add_theme_constant_override("separation", 8)
	column.add_child(actions)

	_refresh = Button.new()
	_refresh.text = "Refresh scope"
	_refresh.custom_minimum_size = Vector2(150, 36)
	_refresh.add_theme_color_override("font_color", Color(0.86, 0.80, 0.93))
	_refresh.add_theme_stylebox_override("normal", _button_style(Color(0.12, 0.10, 0.16)))
	_refresh.add_theme_stylebox_override("hover", _button_style(Color(0.20, 0.17, 0.26)))
	_refresh.add_theme_stylebox_override("pressed", _button_style(Color(0.16, 0.14, 0.20)))
	_refresh.pressed.connect(func() -> void: refresh_requested.emit())
	actions.add_child(_refresh)

	_build_mastery_form(column)

	_error = Label.new()
	_error.visible = false
	_error.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_error.add_theme_color_override("font_color", Color(0.93, 0.56, 0.55))
	_error.add_theme_font_size_override("font_size", 12)
	column.add_child(_error)


func _build_mastery_form(column: VBoxContainer) -> void:
	var heading_row := HBoxContainer.new()
	heading_row.add_theme_constant_override("separation", 8)
	column.add_child(heading_row)

	var heading := _field_label("MASTERY / CLAIM")
	heading_row.add_child(heading)

	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	heading_row.add_child(spacer)

	_mastery_toggle = Button.new()
	_mastery_toggle.text = "Open claim form"
	_mastery_toggle.custom_minimum_size = Vector2(170, 32)
	_mastery_toggle.disabled = true
	_mastery_toggle.add_theme_color_override("font_color", Color(0.86, 0.80, 0.93))
	_mastery_toggle.add_theme_color_override("font_disabled_color", Color(0.42, 0.39, 0.48))
	_mastery_toggle.add_theme_stylebox_override("normal", _button_style(Color(0.12, 0.10, 0.16)))
	_mastery_toggle.add_theme_stylebox_override("hover", _button_style(Color(0.20, 0.17, 0.26)))
	_mastery_toggle.add_theme_stylebox_override("pressed", _button_style(Color(0.16, 0.14, 0.20)))
	_mastery_toggle.pressed.connect(_toggle_mastery_form)
	heading_row.add_child(_mastery_toggle)

	var hint := Label.new()
	hint.text = "A scored assessment of a completed lesson. Completion alone is not mastery."
	hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	hint.add_theme_color_override("font_color", Color(0.52, 0.49, 0.59))
	hint.add_theme_font_size_override("font_size", 11)
	column.add_child(hint)

	_mastery_panel = PanelContainer.new()
	_mastery_panel.visible = false
	_mastery_panel.add_theme_stylebox_override("panel", _banner_style())
	column.add_child(_mastery_panel)

	var form_margin := MarginContainer.new()
	form_margin.add_theme_constant_override("margin_left", 16)
	form_margin.add_theme_constant_override("margin_top", 14)
	form_margin.add_theme_constant_override("margin_right", 16)
	form_margin.add_theme_constant_override("margin_bottom", 14)
	_mastery_panel.add_child(form_margin)

	var form := VBoxContainer.new()
	form.add_theme_constant_override("separation", 9)
	form_margin.add_child(form)

	form.add_child(_field_label("Completed lesson"))
	_mastery_lesson = Label.new()
	_mastery_lesson.text = "Complete a lesson first."
	_mastery_lesson.add_theme_color_override("font_color", Color(0.86, 0.80, 0.93))
	_mastery_lesson.add_theme_font_size_override("font_size", 13)
	form.add_child(_mastery_lesson)

	_mastery_level = OptionButton.new()
	for number in range(12):
		_mastery_level.add_item("M%d" % number)
	_mastery_level.select(4)
	form.add_child(_form_row("Level", _mastery_level))

	_mastery_task = _line_edit("What the learner did")
	form.add_child(_form_row("Task", _mastery_task))
	_mastery_product = _line_edit("Path or location of the inspected product")
	form.add_child(_form_row("Product", _mastery_product))
	_mastery_verification = _line_edit("Acceptance test and observed passing result")
	form.add_child(_form_row("Verification test", _mastery_verification))
	_mastery_failure = _line_edit("What fails, and how that failure is handled")
	form.add_child(_form_row("Failure path", _mastery_failure))

	form.add_child(_field_label("Defence (three to six sentences)"))
	_mastery_defence = TextEdit.new()
	_mastery_defence.custom_minimum_size = Vector2(0, 92)
	_mastery_defence.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
	_mastery_defence.placeholder_text = "Explain the work, the evidence, and what it does not prove."
	form.add_child(_mastery_defence)

	_mastery_limitation = _line_edit("The boundary the claim does not cross")
	form.add_child(_form_row("Limitation", _mastery_limitation))
	_mastery_archive = _line_edit("Where the product, test output and notes are archived")
	form.add_child(_form_row("Archive", _mastery_archive))

	form.add_child(_field_label("Rubric (0–3; every dimension at least 2)"))
	var rubric_grid := GridContainer.new()
	rubric_grid.columns = 4
	rubric_grid.add_theme_constant_override("h_separation", 12)
	rubric_grid.add_theme_constant_override("v_separation", 4)
	form.add_child(rubric_grid)
	for dimension in ["correctness", "reasoning", "evidence", "transfer"]:
		var cell := VBoxContainer.new()
		cell.add_theme_constant_override("separation", 2)
		var score_label := _field_label(str(dimension).capitalize())
		cell.add_child(score_label)
		var score := SpinBox.new()
		score.min_value = 0
		score.max_value = 3
		score.step = 1
		score.value = 2
		score.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		cell.add_child(score)
		rubric_grid.add_child(cell)
		_mastery_rubric[dimension] = score

	_mastery_verified = CheckBox.new()
	_mastery_verified.text = "Verification passed, including the failure path"
	_mastery_verified.add_theme_color_override("font_color", Color(0.70, 0.64, 0.79))
	_mastery_verified.add_theme_font_size_override("font_size", 12)
	form.add_child(_mastery_verified)

	_mastery_mentor = _line_edit("Named mentor or reviewer")
	form.add_child(_form_row("Mentor", _mastery_mentor))
	_mastery_decision = OptionButton.new()
	for decision in ["advance", "revise", "reenter"]:
		_mastery_decision.add_item(decision)
	form.add_child(_form_row("Mentor decision", _mastery_decision))
	_mastery_reason = _line_edit("What the mentor inspected and why this decision")
	form.add_child(_form_row("Mentor reason", _mastery_reason))

	_mastery_status = Label.new()
	_mastery_status.text = ""
	_mastery_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_mastery_status.add_theme_color_override("font_color", Color(0.93, 0.73, 0.55))
	_mastery_status.add_theme_font_size_override("font_size", 11)
	form.add_child(_mastery_status)

	var form_actions := HBoxContainer.new()
	form_actions.add_theme_constant_override("separation", 8)
	form.add_child(form_actions)
	_mastery_submit = Button.new()
	_mastery_submit.text = "Submit scored claim"
	_mastery_submit.custom_minimum_size = Vector2(180, 34)
	_mastery_submit.disabled = true
	_mastery_submit.add_theme_color_override("font_color", Color(0.86, 0.80, 0.93))
	_mastery_submit.add_theme_color_override("font_disabled_color", Color(0.42, 0.39, 0.48))
	_mastery_submit.add_theme_stylebox_override("normal", _button_style(Color(0.16, 0.13, 0.21)))
	_mastery_submit.add_theme_stylebox_override("hover", _button_style(Color(0.24, 0.20, 0.31)))
	_mastery_submit.add_theme_stylebox_override("pressed", _button_style(Color(0.20, 0.17, 0.26)))
	_mastery_submit.pressed.connect(_submit_mastery)
	form_actions.add_child(_mastery_submit)
	var close_form := Button.new()
	close_form.text = "Close"
	close_form.custom_minimum_size = Vector2(80, 34)
	close_form.add_theme_color_override("font_color", Color(0.70, 0.64, 0.79))
	close_form.add_theme_stylebox_override("normal", _button_style(Color(0.10, 0.09, 0.13)))
	close_form.add_theme_stylebox_override("hover", _button_style(Color(0.18, 0.15, 0.23)))
	close_form.pressed.connect(func() -> void: _set_mastery_form_visible(false))
	form_actions.add_child(close_form)


func _field_label(text: String) -> Label:
	var label := Label.new()
	label.text = text.to_upper()
	label.add_theme_color_override("font_color", Color(0.55, 0.51, 0.62))
	label.add_theme_font_size_override("font_size", 10)
	return label


func _catalog_label(font_size: int, colour: Color) -> Label:
	var label := Label.new()
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.add_theme_color_override("font_color", colour)
	label.add_theme_font_size_override("font_size", font_size)
	return label


func _line_edit(placeholder: String) -> LineEdit:
	var field := LineEdit.new()
	field.placeholder_text = placeholder
	field.add_theme_color_override("font_color", Color(0.82, 0.78, 0.89))
	field.add_theme_color_override("font_placeholder_color", Color(0.42, 0.39, 0.48))
	field.add_theme_font_size_override("font_size", 12)
	return field


func _form_row(title: String, control: Control) -> VBoxContainer:
	var row := VBoxContainer.new()
	row.add_theme_constant_override("separation", 3)
	row.add_child(_field_label(title))
	control.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(control)
	return row


func _toggle_mastery_form() -> void:
	_set_mastery_form_visible(not _mastery_panel.visible)


func _set_mastery_form_visible(value: bool) -> void:
	if _mastery_panel == null:
		return
	_mastery_panel.visible = value
	_mastery_toggle.text = "Close claim form" if value else "Open claim form"
	if value:
		_update_mastery_controls()


func _update_mastery_controls() -> void:
	if _mastery_toggle == null:
		return
	var has_lesson := not _completed_lesson_id.is_empty()
	_mastery_toggle.disabled = not has_lesson
	_mastery_submit.disabled = not has_lesson
	_mastery_lesson.text = _completed_lesson_id if has_lesson else "Complete a lesson first."


func _submit_mastery() -> void:
	if _completed_lesson_id.is_empty():
		return
	_mastery_submit.disabled = true
	_mastery_status.text = "Submitting assessment..."
	mastery_requested.emit(_mastery_payload())


func _mastery_payload() -> Dictionary:
	var rubric: Dictionary = {}
	for dimension in _mastery_rubric:
		rubric[dimension] = int(_mastery_rubric[dimension].value)
	return {
		"lesson": _completed_lesson_id,
		"level": _mastery_level.get_item_text(_mastery_level.selected),
		"task": _mastery_task.text.strip_edges(),
		"product": _mastery_product.text.strip_edges(),
		"verification_test": _mastery_verification.text.strip_edges(),
		"verification_passed": _mastery_verified.button_pressed,
		"failure_path": _mastery_failure.text.strip_edges(),
		"defence": _mastery_defence.text.strip_edges(),
		"limitation": _mastery_limitation.text.strip_edges(),
		"archive": _mastery_archive.text.strip_edges(),
		"mentor": _mastery_mentor.text.strip_edges(),
		"mentor_decision": _mastery_decision.get_item_text(_mastery_decision.selected),
		"mentor_reason": _mastery_reason.text.strip_edges(),
		"rubric": rubric,
		"assessed_on": Time.get_date_string_from_system(),
	}


func fill_mastery_form(values: Dictionary) -> void:
	var fields := {
		"task": _mastery_task,
		"product": _mastery_product,
		"verification_test": _mastery_verification,
		"failure_path": _mastery_failure,
		"limitation": _mastery_limitation,
		"archive": _mastery_archive,
		"mentor": _mastery_mentor,
		"mentor_reason": _mastery_reason,
	}
	for key in fields:
		if values.has(key):
			fields[key].text = str(values[key])
	if values.has("defence"):
		_mastery_defence.text = str(values["defence"])
	if values.has("verification_passed"):
		_mastery_verified.button_pressed = bool(values["verification_passed"])
	if values.has("level"):
		_select_option(_mastery_level, str(values["level"]))
	if values.has("mentor_decision"):
		_select_option(_mastery_decision, str(values["mentor_decision"]))
	var rubric = values.get("rubric", {})
	if typeof(rubric) == TYPE_DICTIONARY:
		for dimension in _mastery_rubric:
			if rubric.has(dimension):
				_mastery_rubric[dimension].value = int(rubric[dimension])


func _select_option(option: OptionButton, value: String) -> void:
	for index in range(option.item_count):
		if option.get_item_text(index) == value:
			option.select(index)
			return


func open_mastery_form() -> void:
	_set_mastery_form_visible(true)


func submit_mastery_form() -> void:
	_submit_mastery()


func mastery_form_visible() -> bool:
	return _mastery_panel != null and _mastery_panel.visible


func mastery_form_enabled() -> bool:
	return _mastery_toggle != null and not _mastery_toggle.disabled


func mastery_lesson_id() -> String:
	return _completed_lesson_id


func mastery_status_text() -> String:
	return _mastery_status.text if _mastery_status != null else ""


func apply_state(message: Dictionary) -> void:
	var state: Dictionary = message.get("state", {})
	var relationship = state.get("relationship", {})
	var mastery = state.get("mastery", {})
	var quests = state.get("quests", {})
	var memory = state.get("memory", {})
	if typeof(relationship) != TYPE_DICTIONARY or typeof(mastery) != TYPE_DICTIONARY \
			or typeof(quests) != TYPE_DICTIONARY or typeof(memory) != TYPE_DICTIONARY:
		_reset_learner_state("The learner state response is incomplete.")
		return
	var relationship_record: Dictionary = relationship
	var mastery_record: Dictionary = mastery
	var quest_records: Dictionary = quests
	var memory_record: Dictionary = memory

	var dimensions = relationship_record.get("dimensions", {})
	if typeof(dimensions) != TYPE_DICTIONARY:
		_reset_learner_state("Relationship evidence is unavailable.")
		return
	var dimension_values: Dictionary = dimensions
	var relationship_bits: Array[String] = []
	for dimension in ["trust", "rapport", "respect", "concern", "friction", "autonomy_support"]:
		relationship_bits.append("%s %s" % [dimension, _scope_value(dimension_values, dimension)])
	var relationship_events := int(relationship_record.get("events", 0))
	_relationship.text = "Relationship · " + " · ".join(relationship_bits) + " · events %d" % relationship_events
	_relationship.add_theme_color_override("font_color", Color(0.82, 0.78, 0.89))

	var mastery_bits: Array[String] = []
	var counts = mastery_record.get("counts", {})
	if typeof(counts) == TYPE_DICTIONARY:
		var count_values: Dictionary = counts
		for name in [
			"introduced", "practicing", "provisional", "demonstrated",
			"retained", "transferable",
		]:
			if int(count_values.get(name, 0)) > 0:
				mastery_bits.append("%s %s" % [name, str(count_values[name])])
	_mastery_state.text = "Mastery states · " + (
		"no evidenced states" if mastery_bits.is_empty() else " · ".join(mastery_bits)
	)

	var quest_bits: Array[String] = []
	for quest in quest_records:
		var record = quest_records[quest]
		if typeof(record) == TYPE_DICTIONARY:
			var quest_record: Dictionary = record
			quest_bits.append("%s %s" % [str(quest), str(quest_record.get("state", "?"))])
	_quests.text = "Quests · " + (
		"none recorded" if quest_bits.is_empty() else " · ".join(quest_bits)
	)

	var memory_bits: Array[String] = []
	var memory_counts = memory_record.get("counts", {})
	if typeof(memory_counts) == TYPE_DICTIONARY:
		var kind_counts: Dictionary = memory_counts
		for kind in [
			"world_fact", "player_action", "learning_evidence", "preference_explicit",
			"relationship_event", "open_question", "correction", "quest_commitment",
		]:
			if int(kind_counts.get(kind, 0)) > 0:
				memory_bits.append("%s %s" % [kind, str(kind_counts[kind])])
	var entries := int(memory_record.get("events", 0))
	var entry_word: String = "entry" if entries == 1 else "entries"
	_memory.text = "Memory · %d %s" % [entries, entry_word]
	if not memory_bits.is_empty():
		_memory.text += " · " + " · ".join(memory_bits)

	_has_state = true
	_state = state.duplicate(true)
	_state_receipt.text = ""
	_update_hint_control()
	_error.visible = false
	var receipt = message.get("hint_receipt")
	if typeof(receipt) == TYPE_DICTIONARY:
		_state_receipt.text = "Hint request recorded · relationship evidence only"
		_state_receipt.add_theme_color_override("font_color", Color(0.56, 0.76, 0.66))
	var rejection = message.get("error")
	if typeof(rejection) == TYPE_DICTIONARY:
		var rejection_record: Dictionary = rejection
		_state_receipt.text = "QAZ learner state: %s: %s" % [
			str(rejection_record.get("code", "error")),
			str(rejection_record.get("message", "")),
		]
		_state_receipt.add_theme_color_override("font_color", Color(0.93, 0.56, 0.55))


func show_server_error(code: String, message: String) -> void:
	# A failed request must not clear the loaded learner state. It is a domain
	# failure, not a scope failure, so keep the window and its evidence visible.
	var text := "QAZ request failed · %s: %s" % [code, message]
	if _state_receipt != null:
		_state_receipt.text = text
		_state_receipt.add_theme_color_override("font_color", Color(0.93, 0.56, 0.55))
	if _error != null:
		_error.text = text
		_error.visible = true
	_update_hint_control()


func _on_record_hint() -> void:
	if not _has_state or _record_hint == null or _record_hint.disabled:
		return
	_record_hint.disabled = true
	hint_requested.emit()


func record_hint_request() -> void:
	_on_record_hint()


func hint_enabled() -> bool:
	return _record_hint != null and not _record_hint.disabled


func state_receipt_text() -> String:
	return _state_receipt.text if _state_receipt != null else ""


func _update_hint_control() -> void:
	if _record_hint != null:
		_record_hint.disabled = not _has_state


func has_state() -> bool:
	return _has_state


func state_snapshot() -> Dictionary:
	return _state.duplicate(true)


func state_status_text() -> String:
	if _relationship == null:
		return ""
	var parts: Array[String] = [_relationship.text]
	for label in [_mastery_state, _quests, _memory]:
		if label != null and not label.text.is_empty():
			parts.append(label.text)
	return "\n".join(parts)


func apply_scope(scope: Dictionary) -> void:
	for key in ["banner", "scope_line", "title", "version"]:
		if not scope.has(key) or str(scope[key]).is_empty():
			show_error("The server returned an incomplete QAZ scope.")
			return
	_banner.text = str(scope["banner"])
	_scope_line.text = str(scope["scope_line"])
	_meta.text = "%s · v%s · %s" % [
		str(scope["title"]),
		str(scope["version"]),
		str(scope.get("released", "")),
	]
	for key in _values:
		if scope.has(key):
			_values[key].text = str(scope[key])
		else:
			_values[key].text = "—"
	_apply_catalog_scope(scope)
	_apply_design_records(scope)
	_has_scope = true
	_scope = scope.duplicate(true)
	_error.visible = false


func _apply_catalog_scope(scope: Dictionary) -> void:
	if _catalog_counts == null:
		return
	var catalog = scope.get("catalogs")
	if typeof(catalog) != TYPE_DICTIONARY:
		_catalog_counts.text = "Catalog integrity unavailable."
		_catalog_edges.text = ""
		_catalog_integrity.text = ""
		return
	_catalog_counts.text = "Knowledge %s · Skills %s · Methods %s · Roadmaps %s" % [
		_scope_value(catalog, "knowledge"),
		_scope_value(catalog, "skills"),
		_scope_value(catalog, "methods"),
		_scope_value(catalog, "roadmaps"),
	]
	var edge_types = catalog.get("edge_types")
	if typeof(edge_types) != TYPE_DICTIONARY:
		_catalog_edges.text = "Typed edges %s" % _scope_value(catalog, "edges")
	else:
		_catalog_edges.text = "Typed edges %s · requires %s · applies %s · recommends %s" % [
			_scope_value(catalog, "edges"),
			_scope_value(edge_types, "requires"),
			_scope_value(edge_types, "applies"),
			_scope_value(edge_types, "recommends"),
		]
	var integrity = catalog.get("integrity")
	if typeof(integrity) != TYPE_DICTIONARY:
		_catalog_integrity.text = "Integrity unavailable."
		_catalog_integrity.add_theme_color_override("font_color", Color(0.93, 0.73, 0.55))
		return
	var errors := _scope_value(integrity, "errors")
	_catalog_integrity.text = "Integrity %s error(s)" % errors
	_catalog_integrity.add_theme_color_override(
		"font_color",
		Color(0.56, 0.76, 0.66) if errors == "0" else Color(0.93, 0.56, 0.55)
	)


func _apply_design_records(scope: Dictionary) -> void:
	if _design_assessments == null:
		return
	var records = scope.get("design_records")
	if typeof(records) != TYPE_DICTIONARY:
		_reset_design_records("Design records unavailable.")
		return
	var assessments = records.get("assessments")
	var methods = records.get("methods")
	var domains = records.get("domains")
	if typeof(assessments) != TYPE_DICTIONARY or typeof(methods) != TYPE_DICTIONARY or typeof(domains) != TYPE_DICTIONARY:
		_reset_design_records("Design records unavailable.")
		return
	_design_assessments.text = "Assessment designs %s · %s mapped · %s unmapped · lesson links %s · domain links %s · learner results %s" % [
		_scope_value(assessments, "records"),
		_scope_value(assessments, "mapped"),
		_scope_value(assessments, "unmapped"),
		_scope_value(assessments, "lesson_links"),
		_scope_value(assessments, "domain_links"),
		_scope_value(records, "learner_results"),
	]
	_design_methods.text = "Method records %s · %s mapped · %s unmapped · lessons cited %s" % [
		_scope_value(methods, "records"),
		_scope_value(methods, "mapped"),
		_scope_value(methods, "unmapped"),
		_scope_value(methods, "lesson_links"),
	]
	_design_domains.text = "Domain map %s domains / %s subtopics · %s mapped · %s" % [
		_scope_value(domains, "domains"),
		_scope_value(domains, "subtopics"),
		_scope_value(domains, "mapped"),
		_scope_value(domains, "mapping_status"),
	]


func _scope_value(source: Dictionary, key: String) -> String:
	if not source.has(key) or source[key] == null:
		return "—"
	return str(source[key])


func apply_pathway(message: Dictionary) -> void:
	# The server sends qaz.pathway as a flat result: next/evidence/learner/
	# mastery live at the message root, not under a nested pathway object.
	var pathway: Dictionary = message
	var next = pathway.get("next")
	var evidence = pathway.get("evidence", {})
	var learner = pathway.get("learner", {})
	var mastery = pathway.get("mastery", {})
	var mastery_text := "mastery not claimed"
	if int(mastery.get("record_count", 0)) > 0:
		mastery_text = "mastery %s recorded" % str(mastery.get("latest_level", "?"))
	var completed = learner.get("last_completed_lesson", "")
	if completed != null and not str(completed).is_empty():
		_completed_lesson_id = str(completed)
	else:
		_completed_lesson_id = ""
	if typeof(next) == TYPE_DICTIONARY and not next.is_empty():
		_next_title.text = "%s — %s" % [str(next.get("id", "")), str(next.get("title", ""))]
		var review := str(next.get("review_status", "unknown"))
		var caveat := str(next.get("review_caveat", ""))
		_next_detail.text = "%s · %s · %s min · %s%s" % [
			str(next.get("track_title", "")),
			str(next.get("level", "")),
			str(next.get("minutes", "")),
			review,
			" (%s)" % caveat if not caveat.is_empty() else "",
		]
		var prerequisite_bits: Array[String] = []
		for prerequisite in next.get("prerequisite_closure", []):
			prerequisite_bits.append(str(prerequisite))
		var prerequisite_text := "entry" if prerequisite_bits.is_empty() else ", ".join(prerequisite_bits)
		_next_evidence.text = "Prerequisites: %s · Required evidence: %s · %s · completed %s/%s" % [
			prerequisite_text,
			str(next.get("evidence_required", "—")),
			mastery_text,
			str(learner.get("completed_count", 0)),
			str(learner.get("catalog_lessons", 0)),
		]
		_complete.disabled = false
	else:
		_next_title.text = str(pathway.get("reason", "No next lesson returned."))
		var blocked = pathway.get("blocked", [])
		var blocked_bits: Array[String] = []
		if typeof(blocked) == TYPE_ARRAY:
			for item in blocked.slice(0, 3):
				if typeof(item) == TYPE_DICTIONARY:
					var codes: Array[String] = []
					for reason in item.get("reasons", []):
						if typeof(reason) == TYPE_DICTIONARY:
							codes.append(str(reason.get("code", "blocked")))
					blocked_bits.append("%s: %s" % [str(item.get("id", "?")), ", ".join(codes)])
		_next_detail.text = " · ".join(blocked_bits) if not blocked_bits.is_empty() else ""
		_next_evidence.text = "Matrix: %s · blocked %s/%s · completed %s" % [
			str(evidence.get("rule", "server eligibility")),
			str(evidence.get("blocked_count", 0)),
			str(learner.get("catalog_lessons", 0)),
			str(learner.get("completed_count", 0)),
		]
		_complete.disabled = true
	_next_status.text = ""
	if message.has("completion_receipt"):
		var completion = message["completion_receipt"]
		if typeof(completion) == TYPE_DICTIONARY:
			_next_status.text = "Recorded completion: %s · evidence only" % str(completion.get("lesson", ""))
	if message.has("mastery_receipt"):
		var mastery_receipt = message["mastery_receipt"]
		if typeof(mastery_receipt) == TYPE_DICTIONARY:
			_next_status.text = "Recorded mastery: %s · %s" % [
				str(mastery_receipt.get("lesson", "")),
				str(mastery_receipt.get("level", "")),
			]
			_mastery_status.text = "Recorded mastery: %s · %s" % [
				str(mastery_receipt.get("lesson", "")),
				str(mastery_receipt.get("level", "")),
			]
			_set_mastery_form_visible(false)
	if message.has("error"):
		var rejection = message["error"]
		if typeof(rejection) == TYPE_DICTIONARY:
			var rejection_text := "QAZ rejected: %s — %s" % [
				str(rejection.get("code", "rejected")),
				str(rejection.get("message", "")),
			]
			_next_status.text = rejection_text
			if _mastery_panel != null and _mastery_panel.visible:
				_mastery_status.text = rejection_text
	_has_pathway = true
	_pathway = pathway.duplicate(true)
	_update_mastery_controls()
	_error.visible = false


func show_pathway_error(message: String) -> void:
	_has_pathway = false
	_pathway = {}
	_completed_lesson_id = ""
	_update_mastery_controls()
	_set_mastery_form_visible(false)
	_next_title.text = "Pathway unavailable"
	_next_detail.text = message
	_next_evidence.text = ""
	_next_status.text = ""
	_complete.disabled = true


func clear_pathway() -> void:
	_has_pathway = false
	_pathway = {}
	_completed_lesson_id = ""
	_update_mastery_controls()
	_set_mastery_form_visible(false)
	if _next_title != null:
		_next_title.text = "Waiting for the server pathway..."
		_next_detail.text = ""
		_next_evidence.text = ""
		_next_status.text = ""
		_complete.disabled = true


func has_pathway() -> bool:
	return _has_pathway


func complete_enabled() -> bool:
	return _complete != null and not _complete.disabled


func _on_complete() -> void:
	_complete.disabled = true
	complete_requested.emit(next_lesson_id())


func next_lesson_id() -> String:
	var next = _pathway.get("next", {})
	if typeof(next) == TYPE_DICTIONARY:
		return str(next.get("id", ""))
	return ""


func pathway_snapshot() -> Dictionary:
	return _pathway.duplicate(true)


func pathway_status_text() -> String:
	return _next_status.text if _next_status != null else ""


func pathway_message() -> String:
	if _next_title == null:
		return ""
	return "%s\n%s" % [_next_title.text, _next_detail.text]


func show_error(message: String) -> void:
	_has_scope = false
	_scope = {}
	clear_pathway()
	_banner.text = "QAZ"
	_scope_line.text = "The scope request did not complete."
	_meta.text = ""
	for key in _values:
		_values[key].text = "—"
	_reset_catalog("Catalog integrity unavailable.")
	_reset_design_records("Design records unavailable.")
	_reset_learner_state("Learner state unavailable.")
	_error.text = message
	_error.visible = true


func clear_scope() -> void:
	_has_scope = false
	_scope = {}
	clear_pathway()
	_banner.text = ""
	_scope_line.text = "Requesting scope from the session service..."
	_meta.text = ""
	for key in _values:
		_values[key].text = "—"
	_reset_catalog("Waiting for the server catalog...")
	_reset_design_records("Waiting for the server design records...")
	_reset_learner_state("Waiting for the server learner state...")
	_error.visible = false


func _reset_catalog(message: String) -> void:
	if _catalog_counts == null:
		return
	_catalog_counts.text = message
	_catalog_edges.text = ""
	_catalog_integrity.text = ""


func _reset_design_records(message: String) -> void:
	if _design_assessments == null:
		return
	_design_assessments.text = message
	_design_methods.text = ""
	_design_domains.text = ""


func _reset_learner_state(message: String) -> void:
	_has_state = false
	_state = {}
	if _state_receipt != null:
		_state_receipt.text = ""
	_update_hint_control()
	if _relationship == null:
		return
	_relationship.text = message
	_relationship.add_theme_color_override("font_color", Color(0.93, 0.73, 0.55))
	_mastery_state.text = ""
	_quests.text = ""
	_memory.text = ""


func has_scope() -> bool:
	return _has_scope


func banner_text() -> String:
	return _banner.text if _banner != null else ""


func scope_snapshot() -> Dictionary:
	return _scope.duplicate(true)


func catalog_status_text() -> String:
	if _catalog_counts == null:
		return ""
	var parts: Array[String] = [_catalog_counts.text]
	if _catalog_edges != null and not _catalog_edges.text.is_empty():
		parts.append(_catalog_edges.text)
	if _catalog_integrity != null and not _catalog_integrity.text.is_empty():
		parts.append(_catalog_integrity.text)
	return "\n".join(parts)


func design_status_text() -> String:
	if _design_assessments == null:
		return ""
	var parts: Array[String] = [_design_assessments.text]
	if _design_methods != null and not _design_methods.text.is_empty():
		parts.append(_design_methods.text)
	if _design_domains != null and not _design_domains.text.is_empty():
		parts.append(_design_domains.text)
	return "\n".join(parts)


func _banner_style() -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.085, 0.073, 0.115, 0.96)
	style.border_color = Color(0.34, 0.30, 0.42, 0.95)
	style.set_border_width_all(1)
	style.set_corner_radius_all(2)
	return style


func _button_style(colour: Color) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = colour
	style.border_color = Color(0.30, 0.27, 0.37)
	style.set_border_width_all(1)
	style.set_corner_radius_all(2)
	return style
