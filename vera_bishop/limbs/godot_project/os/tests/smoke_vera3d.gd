extends SceneTree
## Exercises the opt-in 3D path without a display or a real Vera process.
## A fake bridge listens on a free loopback port, AvatarStage reads the opt-in
## environment, and a real protocol frame must reach VeraBridge and its palette.

var _server := TCPServer.new()


func _initialize() -> void:
	OS.set_environment("STITCHREAPEROS_VERA_3D", "1")
	assert(_server.listen(0, "127.0.0.1") == OK, "fake bridge must listen")
	OS.set_environment("STITCHREAPEROS_VERA_BRIDGE_PORT", str(_server.get_local_port()))

	var stage: Node = load("res://os/scenes/avatar_stage.tscn").instantiate()
	root.add_child(stage)
	await process_frame
	assert(stage.body_feed_enabled(), "AvatarStage must honor the separate 3D opt-in")

	var peer: StreamPeerTCP = await _accept()
	assert(peer != null, "VeraBridge must connect to the fake bridge")
	assert(await _wait_until(func() -> bool: return stage.bridge_status().get("connected", false)),
		"the stage must report a connected bridge")

	_send(peer, {
		"v": 2,
		"op": "look",
		"facing": 32.1,
		"pose": "look",
		"bones": {"Chest": [3.0, 0.0, 0.0]},
		"face": {},
		"self_image": {
			"mood": "calm",
			"palette": {"primary": "#F4C95D", "accent": "#BDC3C7"},
		},
	})
	assert(await _wait_until(func() -> bool:
		return int(stage.bridge_status().get("frames", 0)) >= 1),
		"the bridge must receive a frame")
	var status: Dictionary = stage.bridge_status()
	assert(bool(status.get("enabled", false)), "the stage must remain enabled")
	var bridge = stage.get_node_or_null("Viewport/Main/VeraBridge")
	assert(bridge != null, "the canonical body must own VeraBridge")
	assert(str(bridge.last_frame.get("op", "")) == "look", "the frame op must arrive")
	assert(str(bridge.self_image.get("mood", "")) == "calm", "the palette must arrive")
	print("OS_SMOKE vera3d enabled=ok connected=ok frame=ok")
	peer.disconnect_from_host()
	_server.stop()
	quit(0)


func _accept() -> StreamPeerTCP:
	var deadline := Time.get_ticks_msec() + 5000
	while Time.get_ticks_msec() < deadline:
		if _server.is_connection_available():
			var peer := _server.take_connection()
			peer.set_no_delay(true)
			return peer
		await process_frame
	return null


func _wait_until(predicate: Callable) -> bool:
	var deadline := Time.get_ticks_msec() + 5000
	while Time.get_ticks_msec() < deadline:
		if predicate.call():
			return true
		await process_frame
	return false


func _send(peer: StreamPeerTCP, message: Dictionary) -> void:
	peer.put_data((JSON.stringify(message) + "\n").to_utf8_buffer())
