extends SceneTree
## Exercises the visible opt-in Vera panel through the real shell and client.
## The fake server proves the launch, status, ask and kill-switch round trips;
## it does not prove the live codex answer, which the Python panel tests cover.

var _endpoint := ""
var _folder := ""
var _read_buffers: Dictionary = {}
var _intent_backlog: Dictionary = {}


func _initialize() -> void:
	var temp_root := OS.get_environment("TMPDIR")
	if temp_root.is_empty():
		temp_root = "/tmp"
	_folder = temp_root.path_join("stitchreaperos-vera-%d" % Time.get_ticks_usec())
	var made := DirAccess.make_dir_recursive_absolute(_folder)
	assert(made == OK, "temporary endpoint directory must be writable")
	_endpoint = _folder.path_join("session.endpoint")
	OS.set_environment("STITCHREAPEROS_ENDPOINT", _endpoint)
	OS.set_environment("STITCHREAPEROS_VERA", "1")

	var shell: Node = load("res://os/scenes/session.tscn").instantiate()
	root.add_child(shell)
	await process_frame
	var login = shell.get_node("LoginLayer")
	var desktop = shell.get_node("DesktopLayer")
	assert(login.retry_visible(), "missing endpoint must offer retry")

	var server := TCPServer.new()
	assert(server.listen(0, "127.0.0.1") == OK, "fake server must listen")
	_write_endpoint(server.get_local_port(), "vera-token")
	login.retry_pressed.emit()
	var peer: StreamPeerTCP = await _accept(server)
	assert(peer != null, "client must reach the fake server")
	var hello := await _read_line(peer)
	assert(hello.get("token") == "vera-token", "client must send the endpoint token")
	_send(peer, {"type": "welcome", "protocol": 1, "phase": "login"})
	_send(peer, _state("login", []))
	assert(await _wait_until(func() -> bool: return login.continue_enabled()),
		"connected login must be usable")

	login.continue_pressed.emit()
	var login_intent := await _read_intent(peer, "login")
	assert(login_intent.get("name") == "login", "client must request login")
	_send(peer, _state("desktop", [_terminal_window()]))
	assert(await _wait_until(func() -> bool: return desktop.visible),
		"login must reach the desktop")

	var dock = desktop.get_node("Dock")
	assert(dock.vera_available(), "the opt-in Vera dock item must be visible")
	dock.vera_pressed.emit()
	var launch := await _read_intent(peer, "launch")
	assert(launch.get("app") == "vera", "the Vera dock item must launch the vera app")
	_send(peer, _state("desktop", [
		_terminal_window(),
		{"id": "win-2", "app": "vera", "x": 80, "y": 42, "w": 620, "h": 650, "z": 2},
	], {
		"enabled": true, "live": true, "tick": 7, "mood": "calm", "memory_records": 3,
		"body": {"requested": true, "enabled": true, "connected": false, "frames": 0, "port": 0},
	}))
	var panel = await _wait_for_panel(desktop)
	assert(panel != null, "the desktop must create the Vera window")
	assert(panel.position == Vector2(80, 42), "the panel must open clear of the body")
	assert(panel.size == Vector2(620, 650), "the panel must use the visible default size")
	assert(panel.body_text().contains("WAITING"), "the body must start offline")

	var status_request := await _read_intent(peer, "vera.status")
	assert(status_request.get("window") == "win-2", "status must target the Vera window")
	_send(peer, {
		"type": "vera.status",
		"window": "win-2",
		"status": {
			"enabled": true, "live": true, "tick": 7, "mood": "calm",
			"memory_records": 3, "text": "Vera Bishop · memory 3 · calm",
			"body": {
				"requested": true, "enabled": false, "connected": false,
				"frames": 0, "port": 0, "error": "address already in use",
			},
		},
	})
	assert(await _wait_until(func() -> bool: return panel.body_text().contains("OFFLINE")),
		"a requested body that failed to start must render offline")
	_send(peer, {
		"type": "vera.status",
		"window": "win-2",
		"status": {
			"enabled": true, "live": true, "tick": 7, "mood": "calm",
			"memory_records": 3, "text": "Vera Bishop · memory 3 · calm",
			"body": {"requested": true, "enabled": true, "connected": true, "frames": 3, "port": 8765},
		},
	})
	assert(await _wait_until(func() -> bool: return panel.body_text().contains("LIVE")),
		"the panel must receive the live body status")
	assert(panel.status_text().contains("LIVE"), "the status line must show live state")
	assert(panel.status_text().contains("memory 3"), "the status line must show memory")
	assert(panel.detail_text().contains("Vera Bishop"), "the status text must render")
	assert(panel.body_text().contains("LIVE"), "a connected body must show live")
	assert(panel.ask_enabled(), "a live panel must enable asking")

	panel.fill_query("lighthouse")
	panel.submit_query()
	var ask_request := await _read_intent(peer, "vera.ask")
	assert(ask_request.get("window") == "win-2", "asking must target the Vera window")
	assert(ask_request.get("query") == "lighthouse", "the typed query must be sent")
	_send(peer, {
		"type": "vera.answer", "window": "win-2", "query": "lighthouse",
		"answer": "A lighthouse on a cold shore.", "live": true, "trace": "t-abc123",
	})
	assert(await _wait_until(func() -> bool: return panel.answer_text().contains("lighthouse")),
		"the answer text must render")
	assert(panel.answer_text().contains("t-abc123"), "the bridge trace must render")

	_send(peer, {"type": "error", "code": "vera_unavailable", "message": "codex offline"})
	assert(await _wait_until(func() -> bool: return panel.answer_text().contains("codex offline")),
		"a panel error must render locally")
	assert(desktop.visible, "a panel error must not throw the session back to login")

	# A body can connect and then hit a frame error. The error must win over
	# `connected` so the panel never calls a broken feed LIVE.
	_send(peer, {
		"type": "vera.status",
		"window": "win-2",
		"status": {
			"enabled": true, "live": true, "tick": 7, "mood": "calm",
			"memory_records": 3, "text": "Vera Bishop · memory 3 · calm",
			"body": {
				"requested": true, "enabled": true, "connected": true,
				"frames": 3, "port": 8765, "error": "frame decode failed",
			},
		},
	})
	assert(await _wait_until(func() -> bool: return panel.body_text().contains("OFFLINE")),
		"a connected body with an error must render offline")
	assert(not panel.body_text().contains("LIVE"),
		"connected must not override an error in the body line")
	assert(panel.body_text().contains("frame decode failed"),
		"the body error must render")

	# A pre-split status omits `requested`. A recorded body error still proves
	# the feed was attempted, so it must render OFFLINE, not unrequested.
	panel.apply_status({
		"enabled": true, "live": true, "tick": 7, "mood": "calm",
		"memory_records": 3, "text": "Vera Bishop · memory 3 · calm",
		"body": {
			"enabled": false, "connected": false, "frames": 0, "port": 0,
			"error": "legacy address already in use",
		},
	})
	assert(panel.body_text().contains("OFFLINE"),
		"an old failed-start payload must render offline")

	panel.apply_status({
		"enabled": true, "live": true, "tick": 7, "mood": "calm",
		"memory_records": 3,
		"text": "Vera Bishop — companion intelligence and operating-system presence\n" +
			"  voice     Irish, register Irish v2.0\n" +
			"  tick      7\n" +
			"  body      x= 1.00 y= 1.00 pose=idle energy=0.85\n" +
			"  mood      calm (valence +0.15)\n" +
			"  thinking  (quiet)\n" +
			"  tilt      (none yet)\n" +
			"  memory    3 records in session home",
		"body": {"requested": true, "enabled": true, "connected": true, "frames": 3, "port": 8765},
	})
	await process_frame
	await process_frame
	# The dummy headless font has different metrics from the X11 font; the live
	# interaction harness asserts the visible detail after the real layout.
	print("VERA_DETAIL %s" % JSON.stringify(panel.detail_geometry()))

	panel.request_disable()
	var disable := await _read_intent(peer, "vera.disable")
	assert(disable.get("window") == "win-2", "the kill switch must target the panel")
	_send(peer, {"type": "vera.disabled", "window": "win-2"})
	_send(peer, _state("desktop", [_terminal_window()]))
	assert(await _wait_until(func() -> bool: return _panel(desktop) == null),
		"the disabled panel must leave the desktop")
	assert(not dock.vera_available(), "the dock item must disappear after the kill switch")

	print("OS_SMOKE vera launch=ok status=ok ask=ok trace=ok error=local kill=ok")
	peer.disconnect_from_host()
	server.stop()
	_cleanup()
	quit(0)


func _state(phase: String, windows: Array, vera: Dictionary = {}) -> Dictionary:
	var state := {
		"type": "state",
		"phase": phase,
		"profile": "default",
		"windows": windows,
		"dock": ["terminal", "vera"],
		"last_app": "vera" if windows.size() > 1 else "terminal",
	}
	if not vera.is_empty():
		state["vera"] = vera
	return state


func _terminal_window() -> Dictionary:
	return {"id": "win-1", "app": "terminal", "x": 244, "y": 92, "w": 960, "h": 600, "z": 1}


func _panel(desktop: Node) -> Node:
	var layer := desktop.get_node("WindowLayer")
	for child in layer.get_children():
		if child.get("window_id") == "win-2":
			return child
	return null


func _wait_for_panel(desktop: Node) -> Node:
	var deadline := Time.get_ticks_msec() + 5000
	while Time.get_ticks_msec() < deadline:
		var node := _panel(desktop)
		if node != null:
			return node
		await process_frame
	return null


func _accept(server: TCPServer) -> StreamPeerTCP:
	var deadline := Time.get_ticks_msec() + 5000
	while Time.get_ticks_msec() < deadline:
		if server.is_connection_available():
			var peer := server.take_connection()
			peer.set_no_delay(true)
			return peer
		await process_frame
	return null


func _read_line(peer: StreamPeerTCP) -> Dictionary:
	var key := peer.get_instance_id()
	var buffer: String = _read_buffers.get(key, "")
	var deadline := Time.get_ticks_msec() + 5000
	while Time.get_ticks_msec() < deadline:
		var index := buffer.find("\n")
		if index >= 0:
			var line := buffer.substr(0, index).strip_edges()
			buffer = buffer.substr(index + 1)
			_read_buffers[key] = buffer
			var parsed = JSON.parse_string(line)
			if typeof(parsed) == TYPE_DICTIONARY:
				return parsed
			continue
		peer.poll()
		var available := peer.get_available_bytes()
		if available > 0:
			buffer += peer.get_utf8_string(available)
			_read_buffers[key] = buffer
		await process_frame
	_read_buffers[key] = buffer
	return {}


func _read_intent(peer: StreamPeerTCP, name: String) -> Dictionary:
	var key := peer.get_instance_id()
	var backlog: Array = _intent_backlog.get(key, [])
	for index in range(backlog.size()):
		var message = backlog[index]
		if message.get("type") == "intent" and message.get("name") == name:
			backlog.remove_at(index)
			_intent_backlog[key] = backlog
			return message
	var deadline := Time.get_ticks_msec() + 5000
	while Time.get_ticks_msec() < deadline:
		var message := await _read_line(peer)
		if message.is_empty():
			_intent_backlog[key] = backlog
			return {}
		if message.get("type") == "intent" and message.get("name") == name:
			_intent_backlog[key] = backlog
			return message
		backlog.append(message)
		_intent_backlog[key] = backlog
	return {}


func _wait_until(predicate: Callable) -> bool:
	var deadline := Time.get_ticks_msec() + 5000
	while Time.get_ticks_msec() < deadline:
		if predicate.call():
			return true
		await process_frame
	return false


func _send(peer: StreamPeerTCP, message: Dictionary) -> void:
	peer.put_data((JSON.stringify(message) + "\n").to_utf8_buffer())


func _write_endpoint(port: int, token: String) -> void:
	var file := FileAccess.open(_endpoint, FileAccess.WRITE)
	assert(file != null, "endpoint file must be writable")
	file.store_string(JSON.stringify({"port": port, "token": token}))
	file.close()


func _cleanup() -> void:
	if _endpoint != "":
		DirAccess.remove_absolute(_endpoint)
	if _folder != "":
		DirAccess.remove_absolute(_folder)
