extends SceneTree
## Exercises the client's re-arm path with two disposable TCP servers. It uses
## the real shell, so the login card's retry signal and error state are covered.

var _endpoint := ""
var _folder := ""


func _initialize() -> void:
	var temp_root := OS.get_environment("TMPDIR")
	if temp_root.is_empty():
		temp_root = "/tmp"
	_folder = temp_root.path_join("stitchreaperos-reconnect-%d" % Time.get_ticks_usec())
	var made := DirAccess.make_dir_recursive_absolute(_folder)
	assert(made == OK, "temporary endpoint directory must be writable")
	_endpoint = _folder.path_join("session.endpoint")
	OS.set_environment("STITCHREAPEROS_ENDPOINT", _endpoint)

	var shell: Node = load("res://os/scenes/session.tscn").instantiate()
	root.add_child(shell)
	await process_frame
	var login = shell.get_node("LoginLayer")
	assert(login.retry_visible(), "missing endpoint must offer retry")

	var first := TCPServer.new()
	assert(first.listen(0, "127.0.0.1") == OK, "first fake server must listen")
	_write_endpoint(first.get_local_port(), "first-token")
	login.retry_pressed.emit()
	var first_peer: StreamPeerTCP = await _accept(first)
	assert(first_peer != null, "client must reach the first fake server")
	var first_hello := await _read_line(first_peer)
	assert(first_hello.get("token") == "first-token", "client must send the endpoint token")
	_send(first_peer, {"type": "welcome", "protocol": 1, "phase": "login"})
	_send(first_peer, {"type": "state", "phase": "login", "windows": [], "dock": [], "last_app": ""})
	assert(await _wait_until(func() -> bool: return login.continue_enabled()),
		"connected login must be usable")

	first_peer.disconnect_from_host()
	first.stop()
	assert(await _wait_until(func() -> bool: return login.retry_visible()),
		"lost connection must return to retry")
	assert(not login.continue_enabled(), "continue must be disabled after a lost connection")
	assert(not shell.get_node("DesktopLayer").visible, "lost connection must not leave a fake desktop")

	var second := TCPServer.new()
	assert(second.listen(0, "127.0.0.1") == OK, "second fake server must listen")
	_write_endpoint(second.get_local_port(), "second-token")
	login.retry_pressed.emit()
	var second_peer: StreamPeerTCP = await _accept(second)
	assert(second_peer != null, "retry must reach the second fake server")
	var second_hello := await _read_line(second_peer)
	assert(second_hello.get("token") == "second-token", "retry must read the new endpoint")
	_send(second_peer, {"type": "welcome", "protocol": 1, "phase": "login"})
	_send(second_peer, {"type": "state", "phase": "login", "windows": [], "dock": [], "last_app": ""})
	assert(await _wait_until(func() -> bool: return login.continue_enabled()),
		"retry must restore the login state")
	assert(not login.retry_visible(), "retry control must disappear after recovery")

	print("OS_SMOKE reconnect first=ok lost=ok retry=ok")
	second_peer.disconnect_from_host()
	second.stop()
	_cleanup()
	quit(0)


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
	var buffer := ""
	var deadline := Time.get_ticks_msec() + 5000
	while Time.get_ticks_msec() < deadline:
		peer.poll()
		var available := peer.get_available_bytes()
		if available > 0:
			buffer += peer.get_utf8_string(available)
			var index := buffer.find("\n")
			if index >= 0:
				var parsed = JSON.parse_string(buffer.substr(0, index).strip_edges())
				if typeof(parsed) == TYPE_DICTIONARY:
					return parsed
		await process_frame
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
