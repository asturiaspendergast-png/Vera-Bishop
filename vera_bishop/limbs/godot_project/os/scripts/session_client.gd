extends Node
## The Godot half of the session bridge. Python decides; this node carries
## intents and terminal bytes, and emits the state/frame messages it receives.

signal state_received(state: Dictionary)
signal close_result_received(result: Dictionary)
signal terminal_frame(frame: Dictionary)
signal qaz_scope_received(message: Dictionary)
signal qaz_pathway_received(message: Dictionary)
signal qaz_state_received(message: Dictionary)
signal vera_status_received(message: Dictionary)
signal vera_answer_received(message: Dictionary)
signal vera_disabled_received(message: Dictionary)
signal qaz_error_received(code: String, message: String)
signal server_error(code: String, message: String)
signal connection_error(message: String)

@export var autostart: bool = false

var _peer := StreamPeerTCP.new()
var _connected := false
var _hello_sent := false
var _reported := false
var _token := ""
var _port := 0
var _buffer := ""
var _pending: Array[Dictionary] = []
var _connect_elapsed := 0.0


func _ready() -> void:
	if autostart:
		connect_to_session()


func connect_to_session() -> void:
	_reset_transport()
	_reported = false
	var path := _endpoint_path()
	var file := FileAccess.open(path, FileAccess.READ)
	if file == null:
		_fail("session endpoint not found: %s" % path)
		return
	var parsed = JSON.parse_string(file.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		_fail("invalid session endpoint")
		return
	_token = str(parsed.get("token", ""))
	_port = int(parsed.get("port", 0))
	if _port <= 0 or _token.is_empty():
		_fail("invalid session endpoint")
		return
	var err := _peer.connect_to_host("127.0.0.1", _port)
	if err != OK:
		_fail("could not connect to session: %s" % err)
		return
	set_process(true)


func _endpoint_path() -> String:
	var path := OS.get_environment("STITCHREAPEROS_ENDPOINT")
	if path.is_empty():
		path = OS.get_environment("HOME").path_join(".stitchreaperos/session.endpoint")
	return path


func _reset_transport() -> void:
	set_process(false)
	if _peer.get_status() == StreamPeerTCP.STATUS_CONNECTED:
		_peer.disconnect_from_host()
	_peer = StreamPeerTCP.new()
	_connected = false
	_hello_sent = false
	_buffer = ""
	_pending.clear()
	_connect_elapsed = 0.0


func session_connected() -> bool:
	return _connected


func _process(delta: float) -> void:
	_peer.poll()
	var status := _peer.get_status()
	if status == StreamPeerTCP.STATUS_ERROR:
		_hello_sent = false
		_connected = false
		_fail("session connection failed")
		set_process(false)
		return
	if status != StreamPeerTCP.STATUS_CONNECTED:
		if _connected:
			_connected = false
			_hello_sent = false
			_fail("session disconnected")
			set_process(false)
		else:
			_connect_elapsed += delta
			if _connect_elapsed > 5.0:
				_fail("session connection timed out")
				set_process(false)
		return
	_connect_elapsed = 0.0
	if not _connected:
		_connected = true
		_reported = false
	if not _hello_sent:
		_send_raw({
			"type": "hello",
			"protocol": 1,
			"token": _token,
			"client": "godot",
		})
		_hello_sent = true
		_flush()
	var available := _peer.get_available_bytes()
	if available <= 0:
		return
	_buffer += _peer.get_utf8_string(available)
	while _buffer.find("\n") >= 0:
		var index := _buffer.find("\n")
		var line := _buffer.substr(0, index).strip_edges()
		_buffer = _buffer.substr(index + 1)
		if line.is_empty():
			continue
		var parsed = JSON.parse_string(line)
		if typeof(parsed) != TYPE_DICTIONARY:
			continue
		_handle(parsed)


func _handle(message: Dictionary) -> void:
	var kind := str(message.get("type", ""))
	if kind == "state":
		state_received.emit(message)
	elif kind == "close.result":
		close_result_received.emit(message)
	elif kind == "terminal.frame":
		terminal_frame.emit(message)
	elif kind == "qaz.scope":
		qaz_scope_received.emit(message)
	elif kind == "qaz.pathway":
		qaz_pathway_received.emit(message)
	elif kind == "qaz.state":
		qaz_state_received.emit(message)
	elif kind == "vera.status":
		vera_status_received.emit(message)
	elif kind == "vera.answer":
		vera_answer_received.emit(message)
	elif kind == "vera.disabled":
		vera_disabled_received.emit(message)
	elif kind == "error":
		var code := str(message.get("code", ""))
		var text := str(message.get("message", "session error"))
		if code.begins_with("qaz_") or code == "bad_eligibility":
			# QAZ request failures are domain responses, not transport loss.
			# Keep the desktop alive and let the active QAZ window show them.
			qaz_error_received.emit(code, text)
		elif code in [
			"vera_disabled", "vera_unavailable", "vera_already_open",
			"no_vera_window", "query_required", "query_too_long",
		]:
			server_error.emit(code, text)
		else:
			_fail(text)
	elif kind == "welcome":
		pass


func send_intent(name: String, fields: Dictionary = {}) -> void:
	var message := {"type": "intent", "name": name}
	for key in fields:
		message[key] = fields[key]
	_send(message)


func send_input(window: String, data: PackedByteArray) -> void:
	_send({
		"type": "terminal.input",
		"window": window,
		"data": Marshalls.raw_to_base64(data),
	})


func send_resize(window: String, rows: int, cols: int) -> void:
	_send({
		"type": "terminal.resize",
		"window": window,
		"rows": rows,
		"cols": cols,
	})


func _send(message: Dictionary) -> void:
	if _connected and _hello_sent:
		_send_raw(message)
	else:
		_pending.append(message)


func _send_raw(message: Dictionary) -> void:
	if _peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
		return
	_peer.put_data((JSON.stringify(message) + "\n").to_utf8_buffer())


func _flush() -> void:
	var pending := _pending
	_pending = []
	for message in pending:
		_send_raw(message)


func _fail(message: String) -> void:
	if _reported:
		return
	_reported = true
	connection_error.emit(message)
