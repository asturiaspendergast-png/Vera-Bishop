extends Control
## A QAZ window. It renders scope data received from the server and never
## computes an academy result locally.

signal closed(window: String)
signal moved(window: String, x: int, y: int)
signal scope_requested(window: String)
signal state_requested(window: String)
signal hint_requested(window: String)
signal complete_requested(window: String, lesson: String)
signal mastery_requested(window: String, fields: Dictionary)

var window_id: String = ""

@onready var frame = $WindowFrame
@onready var view = $QazView


func _ready() -> void:
	frame.closed.connect(_on_closed)
	frame.moved.connect(_on_moved)
	view.refresh_requested.connect(_on_refresh)
	view.state_requested.connect(_on_state_request)
	view.hint_requested.connect(_on_hint)
	view.complete_requested.connect(_on_complete)
	view.mastery_requested.connect(_on_mastery)


func set_window_title(title: String) -> void:
	if frame.has_method("set_title"):
		frame.set_title(title)


func apply_scope(scope: Dictionary) -> void:
	view.apply_scope(scope)


func show_error(message: String) -> void:
	view.show_error(message)


func show_server_error(code: String, message: String) -> void:
	view.show_server_error(code, message)


func clear_scope() -> void:
	view.clear_scope()


func apply_pathway(message: Dictionary) -> void:
	view.apply_pathway(message)


func apply_state(message: Dictionary) -> void:
	view.apply_state(message)


func record_hint_request() -> void:
	view.record_hint_request()


func hint_enabled() -> bool:
	return view.hint_enabled()


func state_receipt_text() -> String:
	return view.state_receipt_text()


func has_state() -> bool:
	return view.has_state()


func state_status_text() -> String:
	return view.state_status_text()


func state_snapshot() -> Dictionary:
	return view.state_snapshot()


func has_pathway() -> bool:
	return view.has_pathway()


func complete_enabled() -> bool:
	return view.complete_enabled()


func open_mastery_form() -> void:
	view.open_mastery_form()


func fill_mastery_form(values: Dictionary) -> void:
	view.fill_mastery_form(values)


func submit_mastery_form() -> void:
	view.submit_mastery_form()


func mastery_form_visible() -> bool:
	return view.mastery_form_visible()


func mastery_form_enabled() -> bool:
	return view.mastery_form_enabled()


func mastery_lesson_id() -> String:
	return view.mastery_lesson_id()


func mastery_status_text() -> String:
	return view.mastery_status_text()


func next_lesson_id() -> String:
	return view.next_lesson_id()


func pathway_snapshot() -> Dictionary:
	return view.pathway_snapshot()


func pathway_status_text() -> String:
	return view.pathway_status_text()


func pathway_message() -> String:
	return view.pathway_message()


func has_scope() -> bool:
	return view.has_scope()


func banner_text() -> String:
	return view.banner_text()


func scope_snapshot() -> Dictionary:
	return view.scope_snapshot()


func catalog_status_text() -> String:
	return view.catalog_status_text()


func design_status_text() -> String:
	return view.design_status_text()


func _on_closed() -> void:
	closed.emit(window_id)


func _on_moved(x: int, y: int) -> void:
	moved.emit(window_id, x, y)


func _on_refresh() -> void:
	scope_requested.emit(window_id)


func _on_state_request() -> void:
	state_requested.emit(window_id)


func _on_hint() -> void:
	hint_requested.emit(window_id)


func _on_complete(lesson: String) -> void:
	complete_requested.emit(window_id, lesson)


func _on_mastery(fields: Dictionary) -> void:
	mastery_requested.emit(window_id, fields)
