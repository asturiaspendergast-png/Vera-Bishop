extends SceneTree
## Mounts the shell without a Python endpoint. It checks the scene wiring and
## the fallback login path, not the live session protocol.

func _initialize() -> void:
	var packed := load("res://os/scenes/session.tscn") as PackedScene
	assert(packed != null, "session scene must load")
	var shell := packed.instantiate()
	var client := shell.get_node_or_null("SessionClient")
	assert(client != null, "session scene must include SessionClient")
	client.autostart = false
	root.add_child(shell)
	await process_frame
	assert(shell.get_node_or_null("AvatarStage") != null, "shell must include AvatarStage")
	assert(shell.get_node_or_null("BootLayer") != null, "shell must include BootLayer")
	assert(shell.get_node_or_null("LoginLayer") != null, "shell must include LoginLayer")
	assert(shell.get_node_or_null("DesktopLayer") != null, "shell must include DesktopLayer")
	var login = shell.get_node_or_null("LoginLayer")
	login.show_error("session disconnected")
	assert(login.retry_visible(), "a lost connection must offer retry")
	assert(not login.continue_enabled(), "continue must be disabled while disconnected")
	login.clear_error()
	assert(not login.retry_visible(), "retry must disappear after recovery")
	assert(login.continue_enabled(), "continue must return after recovery")
	var dock = shell.get_node_or_null("DesktopLayer/Dock")
	assert(dock != null, "desktop must include the left dock")
	assert(dock.get_child_count() > 0, "dock must build its items")
	var desktop = shell.get_node_or_null("DesktopLayer")
	desktop.apply_state({
		"windows": [{
			"id": "win-1", "app": "terminal",
			"x": 244, "y": 92, "w": 960, "h": 600, "z": 1,
		}],
		"dock": ["terminal"],
		"last_app": "terminal",
	})
	await process_frame
	var layer = desktop.get_node_or_null("WindowLayer")
	assert(layer != null, "desktop must include a window layer")
	assert(layer.get_child_count() == 1, "desktop must create one terminal window")
	var window = layer.get_child(0)
	assert(window.get_node_or_null("TerminalView") != null, "terminal window must include its view")
	assert(window.window_id == "win-1", "terminal window must carry its session id")
	print("OS_SMOKE shell phases=boot,login,desktop dock=left window=1 retry=ok")
	quit(0)
