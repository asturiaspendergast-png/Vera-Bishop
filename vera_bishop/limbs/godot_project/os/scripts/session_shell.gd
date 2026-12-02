extends Control
## The visible state host. Python owns phase and windows; this script only
## chooses which layer is visible and forwards intents.

@onready var boot = $BootLayer
@onready var login = $LoginLayer
@onready var desktop = $DesktopLayer
@onready var client = $SessionClient

var _boot_finished := false
var _boot_intent_sent := false
var _qaz_hint_sequence := 0
var _qaz_error_window := ""
var last_close_result: Dictionary = {}


func _ready() -> void:
	client.state_received.connect(_on_state)
	client.close_result_received.connect(_on_close_result)
	client.terminal_frame.connect(_on_frame)
	client.qaz_scope_received.connect(_on_qaz_scope)
	client.qaz_pathway_received.connect(_on_qaz_pathway)
	client.qaz_state_received.connect(_on_qaz_state)
	client.vera_status_received.connect(_on_vera_status)
	client.vera_answer_received.connect(_on_vera_answer)
	client.vera_disabled_received.connect(_on_vera_disabled)
	client.qaz_error_received.connect(_on_qaz_error)
	client.server_error.connect(_on_server_error)
	client.connection_error.connect(_on_error)
	boot.finished.connect(_on_boot_finished)
	login.continue_pressed.connect(_on_login)
	login.retry_pressed.connect(_on_retry)
	desktop.terminal_requested.connect(_on_terminal)
	desktop.qaz_requested.connect(_on_qaz)
	desktop.qaz_scope_requested.connect(_on_qaz_scope_request)
	desktop.qaz_pathway_requested.connect(_on_qaz_pathway_request)
	desktop.qaz_state_requested.connect(_on_qaz_state_request)
	desktop.qaz_hint_requested.connect(_on_qaz_hint)
	desktop.qaz_complete_requested.connect(_on_qaz_complete)
	desktop.qaz_mastery_requested.connect(_on_qaz_mastery)
	desktop.vera_requested.connect(_on_vera)
	desktop.vera_status_requested.connect(_on_vera_status_request)
	desktop.vera_ask_requested.connect(_on_vera_ask_request)
	desktop.vera_disable_requested.connect(_on_vera_disable_request)
	desktop.close_requested.connect(_on_close)
	desktop.input_received.connect(_on_input)
	desktop.move_received.connect(_on_move)
	desktop.resize_received.connect(_on_resize)
	desktop.terminal_grid_resized.connect(_on_terminal_resize)
	desktop.logout_requested.connect(_on_logout)
	_show("booting")
	client.connect_to_session()


func _show(phase: String) -> void:
	boot.visible = phase == "booting"
	login.visible = phase == "login"
	desktop.visible = phase == "desktop"


func _on_state(state: Dictionary) -> void:
	var phase := str(state.get("phase", "booting"))
	login.clear_error()
	_show(phase)
	if phase != "desktop":
		desktop.reset()
	if phase == "booting" and _boot_finished and not _boot_intent_sent:
		_send_boot_complete()
	elif phase == "desktop":
		desktop.apply_state(state)
	elif phase == "login":
		login.visible = true
	elif phase == "exiting":
		get_tree().quit()


func _on_close_result(result: Dictionary) -> void:
	last_close_result = result.duplicate(true)


func _on_frame(frame: Dictionary) -> void:
	desktop.apply_frame(frame)


func _on_error(message: String) -> void:
	_boot_intent_sent = false
	desktop.reset()
	login.show_error(_friendly_error(message))
	login.visible = true
	desktop.visible = false
	boot.visible = false


func _on_boot_finished() -> void:
	_boot_finished = true
	_send_boot_complete()


func _send_boot_complete() -> void:
	if _boot_intent_sent:
		return
	_boot_intent_sent = true
	client.send_intent("boot_complete")


func _on_retry() -> void:
	login.show_connecting()
	client.connect_to_session()


func _friendly_error(message: String) -> String:
	if message.begins_with("session endpoint not found"):
		return "No session service was found. Start StitchReaperOS, then retry."
	if message.begins_with("invalid session endpoint"):
		return "The session endpoint is unreadable. Restart the service, then retry."
	if message == "session disconnected":
		return "The session service disconnected. The terminal is closed; restart it, then retry."
	if message == "session connection failed" or message.begins_with("could not connect"):
		return "The session service is not reachable. Start it, then retry."
	return message


func _on_login() -> void:
	client.send_intent("login", {"profile": "default"})


func _on_terminal() -> void:
	client.send_intent("launch", {"app": "terminal"})


func _on_qaz() -> void:
	client.send_intent("launch", {"app": "qaz"})


func _on_vera() -> void:
	client.send_intent("launch", {"app": "vera"})


func _on_qaz_scope_request(window: String) -> void:
	_qaz_error_window = window
	client.send_intent("qaz.scope", {"window": window})


func _on_qaz_scope(message: Dictionary) -> void:
	desktop.apply_qaz_scope(message)


func _on_qaz_pathway_request(window: String) -> void:
	_qaz_error_window = window
	client.send_intent("qaz.pathway", {"window": window})


func _on_qaz_pathway(message: Dictionary) -> void:
	desktop.apply_qaz_pathway(message)


func _on_qaz_state_request(window: String) -> void:
	_qaz_error_window = window
	client.send_intent("qaz.state", {"window": window})


func _on_qaz_state(message: Dictionary) -> void:
	desktop.apply_qaz_state(message)


func _on_qaz_hint(window: String) -> void:
	_qaz_error_window = window
	_qaz_hint_sequence += 1
	var request_id := "hint-%d-%d" % [Time.get_ticks_usec(), _qaz_hint_sequence]
	client.send_intent("qaz.hint", {
		"window": window,
		"request_id": request_id,
	})


func _on_qaz_error(code: String, message: String) -> void:
	desktop.show_qaz_error(code, message, _qaz_error_window)
	_qaz_error_window = ""


func _on_vera_status_request(window: String) -> void:
	client.send_intent("vera.status", {"window": window})


func _on_vera_ask_request(window: String, query: String) -> void:
	client.send_intent("vera.ask", {"window": window, "query": query})


func _on_vera_disable_request(window: String) -> void:
	client.send_intent("vera.disable", {"window": window})


func _on_vera_status(message: Dictionary) -> void:
	desktop.apply_vera_status(message)


func _on_vera_answer(message: Dictionary) -> void:
	desktop.apply_vera_answer(message)


func _on_vera_disabled(message: Dictionary) -> void:
	desktop.apply_vera_disabled(message)


func _on_server_error(code: String, message: String) -> void:
	desktop.show_vera_error("%s: %s" % [code, message])


func _on_qaz_complete(window: String, lesson: String) -> void:
	_qaz_error_window = window
	client.send_intent("qaz.complete", {"window": window, "lesson": lesson})


func _on_qaz_mastery(window: String, fields: Dictionary) -> void:
	_qaz_error_window = window
	var payload := fields.duplicate(true)
	payload["window"] = window
	client.send_intent("qaz.mastery", payload)


func _on_close(window: String) -> void:
	client.send_intent("close", {"window": window})


func _on_input(window: String, data: PackedByteArray) -> void:
	client.send_input(window, data)


func _on_move(window: String, x: int, y: int) -> void:
	client.send_intent("move", {"window": window, "x": x, "y": y})


func _on_resize(window: String, x: int, y: int, w: int, h: int) -> void:
	client.send_intent("resize", {
		"window": window, "x": x, "y": y, "w": w, "h": h,
	})


func _on_terminal_resize(window: String, rows: int, cols: int) -> void:
	client.send_resize(window, rows, cols)


func _on_logout() -> void:
	client.send_intent("logout")
