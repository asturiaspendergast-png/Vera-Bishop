extends SceneTree
## Live 1280x720 interaction pass for the opt-in Vera panel.
##
## Run against a real stitchreaperos.session service started with --vera-3d.
## This is deliberately not a headless smoke: it uses the actual X11 window,
## real pointer/key events, the real StitchRIP PTY, and the real 3D bridge.
## It records drag, resize, focus, terminal input, a six-second 3D motion
## window and the kill switch. The motion log separates bridge continuity from
## cloth and renderer-quality limits.
##
##   VISUAL_OUT=... STITCHREAPEROS_ENDPOINT=... \\
##     godot --path vera_bishop/limbs/godot_project \\
##     --display-driver x11 --rendering-driver opengl3 \\
##     --script res://os/tests/capture_interaction.gd

const SHOT_SIZE := Vector2i(1280, 720)
const MOTION_SECONDS := 6.0
const MOTION_SAMPLE_SECONDS := 0.5
const MOTION_CAPTURE_EVERY := 4

var _out := ""
var _shell: Node
var _desktop: Node
var _terminal: Node
var _view: Node
var _panel: Node
var _stage: Node


func _initialize() -> void:
	_out = OS.get_environment("VISUAL_OUT")
	if _out.is_empty():
		_out = "/tmp/stitchreaperos-interaction"
	var made := DirAccess.make_dir_recursive_absolute(_out)
	assert(made == OK, "visual output directory must be writable: %s" % _out)

	var packed := load("res://os/scenes/session.tscn") as PackedScene
	assert(packed != null, "session scene must load")
	_shell = packed.instantiate()
	root.add_child(_shell)
	await process_frame
	await process_frame
	assert(root.size == SHOT_SIZE, "window must be 1280x720, got %s" % str(root.size))
	_stage = _shell.get_node("AvatarStage")
	var avatar := _stage.get_node("Viewport/Main/Avatar")
	var bounds := _mesh_bounds(avatar)
	assert(bounds.size.y > bounds.size.x * 1.5 and bounds.size.y > bounds.size.z * 2.0,
		"avatar must be the upright model, got bounds %s" % str(bounds.size))
	print("INTERACTION_AVATAR bounds=%s" % str(bounds.size))

	var boot = _shell.get_node("BootLayer")
	var login = _shell.get_node("LoginLayer")
	_desktop = _shell.get_node("DesktopLayer")

	# A real boot run starts at BOOTING; --skip-boot reaches login immediately.
	await _wait(0.25)
	if boot.visible:
		await _capture("09_interaction_boot.png")
	assert(await _wait_until(func() -> bool: return login.visible and not boot.visible, 15.0),
		"the live service must reach login")
	assert(await _wait_until(func() -> bool: return login.continue_enabled(), 15.0),
		"the login button must be usable")
	print("INTERACTION_PHASE login")
	login.continue_pressed.emit()
	assert(await _wait_until(func() -> bool: return _desktop.visible, 15.0),
		"login must reach the desktop")
	assert(await _wait_until(func() -> bool: return _find_terminal() != null, 15.0),
		"the default terminal must open")
	_terminal = _find_terminal()
	_view = _terminal.get_node("TerminalView")
	await _wait(0.4)
	assert(not _view.screen_text().strip_edges().is_empty(),
		"the real terminal must produce its first frame")
	print("INTERACTION_PHASE desktop terminal=%s" % _terminal.window_id)

	# 1. Drag the terminal by its title bar.
	var start: Vector2 = _terminal.position
	var title: Vector2 = start + Vector2(40, 12)
	await _mouse_down(title)
	await _mouse_move(title + Vector2(80, 36), Vector2(80, 36))
	await _mouse_up(title + Vector2(80, 36))
	assert(await _wait_until(func() -> bool: return _terminal.position != start, 5.0),
		"the title-bar drag must move the real terminal window")
	print("INTERACTION_DRAG from=%s to=%s" % [str(start), str(_terminal.position)])
	await _capture("10_interaction_dragged.png")

	# 2. Resize from the bottom-right grip and make the PTY confirm it.
	var before_size: Vector2 = _terminal.size
	var grip: Vector2 = _terminal.position + _terminal.size - Vector2(10, 10)
	await _mouse_down(grip)
	await _mouse_move(grip + Vector2(-260, -100), Vector2(-260, -100))
	await _mouse_up(grip + Vector2(-260, -100))
	assert(await _wait_until(
		func() -> bool: return _terminal.size != before_size, 5.0),
		"the bottom-right grip must resize the terminal window")
	assert(await _wait_until(
		func() -> bool: return _terminal.size.x < before_size.x and _terminal.size.y < before_size.y, 5.0),
		"resize must shrink both dimensions")
	await _wait(0.4)
	print("INTERACTION_RESIZE from=%s to=%s view_grid=%s" % [
		str(before_size), str(_terminal.size), str(_view.grid_size())])

	await _click(_view.get_global_rect().get_center())
	await _type("echo GODOT_PTY_OK")
	await _key(KEY_ENTER)
	assert(await _wait_until(
		func() -> bool: return "GODOT_PTY_OK" in _view.screen_text(), 8.0),
		"the real StitchRIP child must echo the typed command")
	print("INTERACTION_PTY echo=ok")

	var grid: Vector2i = _view.grid_size()
	await _type("stty size")
	await _key(KEY_ENTER)
	var expected := "%d %d" % [grid.y, grid.x]
	assert(await _wait_until(
		func() -> bool: return expected in _view.screen_text(), 8.0),
		"stty size must agree with the resized PTY grid %s" % expected)
	print("INTERACTION_PTY size=%s" % expected)
	await _capture("11_interaction_terminal_resized.png")

	# 3. Open QAZ from the dock, focus it, and close it through its own title bar.
	var dock := _desktop.get_node("Dock")
	var qaz_button := _find_button(dock, "QAZ")
	assert(qaz_button != null and qaz_button.visible, "the QAZ dock item must be visible")
	await _click(qaz_button.get_global_rect().get_center())
	assert(await _wait_until(func() -> bool: return _find_qaz() != null, 15.0),
		"the QAZ dock item must open a QAZ window")
	var qaz := _find_qaz()
	assert(await _wait_until(func() -> bool: return qaz.has_scope(), 15.0),
		"the QAZ window must receive its live scope")
	await _click(qaz.position + Vector2(40, 12))
	await _wait(0.2)
	assert(_desktop.active_window() == qaz.window_id,
		"clicking the QAZ title must focus/raise the QAZ window")
	print("INTERACTION_QAZ scope=ok focus=ok")
	await _capture("12_interaction_qaz.png")
	var qaz_close := _find_button(qaz, "X")
	assert(qaz_close != null, "the QAZ close control must exist")
	await _click(qaz_close.get_global_rect().get_center())
	assert(await _wait_until(func() -> bool: return _find_qaz() == null, 8.0),
		"the QAZ close control must close the QAZ window")

	# 4. Open Vera from the real dock item, then focus the two windows in turn.
	var vera_button := _find_button(dock, "VERA")
	assert(vera_button != null and vera_button.visible, "the opt-in Vera dock item must be visible")
	print("INTERACTION_DOCK button=%s available=%s" % [
		str(vera_button.get_global_rect()), str(dock.vera_available())])
	await _click(vera_button.get_global_rect().get_center())
	await _wait(0.5)
	print("INTERACTION_DOCK_CLICK panel=%s available=%s" % [
		str(_find_panel()), str(dock.vera_available())])
	assert(await _wait_until(func() -> bool: return _find_panel() != null, 15.0),
		"the Vera dock item must open the panel")
	_panel = _find_panel()
	assert(await _wait_until(func() -> bool: return _panel.has_status(), 15.0),
		"the panel must receive a status response")
	assert(_panel.position == Vector2(80, 42), "the panel must open at 80,42")
	assert(_panel.size == Vector2(620, 650), "the panel must open at 620x650")
	print("INTERACTION_PANEL geometry=80,42,620,650")

	await _click(_terminal.position + Vector2(40, 12))
	await _wait(0.2)
	assert(_desktop.active_window() == _terminal.window_id,
		"clicking the terminal title must focus/raise the terminal")
	await _click(_panel.position + Vector2(40, 12))
	await _wait(0.2)
	assert(_desktop.active_window() == _panel.window_id,
		"clicking the Vera title must focus/raise the Vera panel")
	print("INTERACTION_FOCUS terminal_then_vera=ok")

	# Close the terminal with its real title-bar control so the panel can be
	# reviewed over the one canonical body without a competing window.
	var terminal_id: String = _terminal.window_id
	var terminal_close := _find_button(_terminal, "X")
	assert(terminal_close != null, "the terminal close control must exist")
	await _click(terminal_close.get_global_rect().get_center())
	assert(await _wait_until(func() -> bool: return _find_terminal() == null, 8.0),
		"the terminal close control must close the terminal")
	assert(await _wait_until(
		func() -> bool: return str(_shell.last_close_result.get("window", "")) == terminal_id,
		8.0), "the server must report the terminal close result")
	var close_result: Dictionary = _shell.last_close_result
	assert(bool(close_result.get("clean", false)),
		"the real terminal child must exit cleanly: %s" % JSON.stringify(close_result))
	assert(int(close_result.get("exit_status", -1)) == 0,
		"the real terminal child must report exit status 0: %s" % JSON.stringify(close_result))
	print("INTERACTION_CLOSE terminal=ok exit_status=%d method=%s clean=%s" % [
		int(close_result.get("exit_status", -1)),
		str(close_result.get("method", "")),
		str(close_result.get("clean", false))])

	await _observe_motion()

	assert(await _wait_until(_detail_ready, 8.0),
		"the status detail must be fully visible: %s" % JSON.stringify(_panel.detail_geometry()))
	print("INTERACTION_PANEL_DETAIL %s" % JSON.stringify(_panel.detail_geometry()))

	assert(await _wait_until(
		func() -> bool:
			var status: Dictionary = _stage.bridge_status()
			return bool(status.get("connected", false)) and int(status.get("frames", 0)) > 0,
		15.0), "the canonical 3D bridge must connect and receive a frame")
	var live: Dictionary = _stage.bridge_status()
	print("INTERACTION_BODY frames=%d connected=%s" % [
		int(live.get("frames", 0)), str(live.get("connected", false))])
	var panel_live := false
	for _attempt in range(20):
		_panel.status_requested.emit(_panel.window_id)
		await _wait(0.25)
		if "LIVE" in _panel.body_text() and "0 frames" not in _panel.body_text():
			panel_live = true
			break
	assert(panel_live, "the panel must show the live 3D body: %s" % _panel.body_text())
	print("INTERACTION_PANEL_BODY %s" % _panel.body_text())
	await _capture("13_interaction_vera_live.png")

	# 4. Click the real kill switch; the panel and its feed must both stop.
	var disable_button := _find_button(_panel, "Turn panel off")
	assert(disable_button != null, "the Vera kill switch must exist")
	var frames_before := int(live.get("frames", 0))
	await _click(disable_button.get_global_rect().get_center())
	assert(await _wait_until(func() -> bool: return _find_panel() == null, 10.0),
		"the kill switch must remove the Vera panel")
	assert(await _wait_until(
		func() -> bool: return not bool(_stage.bridge_status().get("connected", false)), 8.0),
		"the 3D bridge must disconnect when the panel closes")
	await _wait(1.2)
	var frames_after := int(_stage.bridge_status().get("frames", 0))
	assert(frames_after <= frames_before + 1,
		"the 3D feed must stop after the kill switch (%d -> %d)" % [frames_before, frames_after])
	assert(not dock.vera_available(), "the Vera dock item must disappear after the kill switch")
	print("INTERACTION_KILL panel=removed bridge=disconnected frames=%d->%d" % [
		frames_before, frames_after])
	await _capture("14_interaction_after_kill.png")

	# 5. The ordinary desktop logout path, through the real button.
	var logout := _find_button(_desktop, "Log out")
	assert(logout != null, "the desktop logout button must exist")
	await _click(logout.get_global_rect().get_center())
	assert(await _wait_until(func() -> bool: return login.visible and not _desktop.visible, 10.0),
		"logout must return to the profile gate")
	print("INTERACTION_LOGOUT login=ok")
	await _capture("15_interaction_logout.png")

	print("INTERACTION_CAPTURE size=1280x720 shots=11 out=%s" % _out)
	quit(0)


func _observe_motion() -> void:
	var avatar := _stage.get_node("Viewport/Main/Avatar")
	var bridge := _stage.get_node("Viewport/Main/VeraBridge")
	var start_position: Vector3 = avatar.position
	var start_frames := int(bridge.frames_received)
	var skirt_bones := _skirt_bones(avatar)
	var capture_names := [
		"13a_interaction_motion_start.png",
		"13b_interaction_motion_2s.png",
		"13c_interaction_motion_4s.png",
		"13d_interaction_motion_end.png",
	]
	var positions: Array[Vector3] = []
	var frame_counts: Array[int] = []
	var poses: Dictionary = {}
	var chest_values: Array[float] = []
	var hip_values: Array[float] = []
	var captures := 0
	var started := Time.get_ticks_msec()
	var steps := int(MOTION_SECONDS / MOTION_SAMPLE_SECONDS)

	for step in range(steps + 1):
		if step % MOTION_CAPTURE_EVERY == 0:
			await _capture(capture_names[int(step / MOTION_CAPTURE_EVERY)])
			captures += 1
		var live: Dictionary = bridge.describe()
		positions.append(avatar.position)
		frame_counts.append(int(live.get("frames", 0)))
		poses[str(live.get("pose", ""))] = true
		chest_values.append(_bone_angle(avatar, "Chest"))
		var left_hip := _bone_angle(avatar, "Hip_L")
		var right_hip := _bone_angle(avatar, "Hip_R")
		hip_values.append(left_hip)
		hip_values.append(right_hip)
		if step < steps:
			await _wait(MOTION_SAMPLE_SECONDS)

	var elapsed := float(Time.get_ticks_msec() - started) / 1000.0
	var moved := 0.0
	for position in positions:
		moved = maxf(moved, start_position.distance_to(position))
	var frames_added: int = int(frame_counts.back()) - start_frames
	var pose_names := ",".join(PackedStringArray(poses.keys()))
	assert(captures == capture_names.size(), "the motion window must capture every requested frame")
	assert(elapsed >= MOTION_SECONDS - 0.25,
		"the motion window must span several seconds, got %.1fs" % elapsed)
	assert(frames_added >= 1,
		"the sustained window must receive a new 3D frame (%d -> %d)" % [start_frames, frame_counts.back()])
	assert(moved >= 0.1,
		"the avatar must move during the sustained window (moved %.2f)" % moved)
	print("INTERACTION_MOTION seconds=%.1f samples=%d captures=%d frames=%d->%d moved=%.2f poses=%s chest_swing=%.1f hip_swing=%.1f" % [
		elapsed, positions.size(), captures, start_frames, frame_counts.back(), moved, pose_names,
		_swing(chest_values), _swing(hip_values)])
	print("INTERACTION_CLOTH skirt_bones=%d simulated=false note=rigid_to_hips" % skirt_bones)
	var renderer := str(RenderingServer.get_video_adapter_name())
	print("INTERACTION_LIMIT renderer=%s software_render=%s cloth=%s cloth_quality=unverified visual_quality=unverified" % [
		renderer, str(renderer.to_lower().contains("llvmpipe")),
		"absent" if skirt_bones == 0 else "rigid_bones"])


func _bone_angle(avatar: Node, bone_name: String) -> float:
	var skeleton := avatar.get("skeleton") as Skeleton3D
	if skeleton == null:
		return 0.0
	var index := skeleton.find_bone(bone_name)
	if index < 0:
		return 0.0
	return rad_to_deg(skeleton.get_bone_pose_rotation(index).get_euler().x)


func _skirt_bones(avatar: Node) -> int:
	var skeleton := avatar.get("skeleton") as Skeleton3D
	if skeleton == null:
		return 0
	var count := 0
	for index in skeleton.get_bone_count():
		if str(skeleton.get_bone_name(index)).begins_with("Skirt_"):
			count += 1
	return count


func _swing(values: Array[float]) -> float:
	if values.is_empty():
		return 0.0
	return float(values.max()) - float(values.min())


func _detail_ready() -> bool:
	var counts: Vector2i = _panel.detail_line_counts()
	return _panel.detail_fits() and counts.x >= counts.y


func _find_terminal() -> Node:
	var layer := _desktop.get_node("WindowLayer")
	for child in layer.get_children():
		if child.has_method("apply_frame") and not child.has_method("body_text"):
			return child
	return null


func _find_qaz() -> Node:
	var layer := _desktop.get_node("WindowLayer")
	for child in layer.get_children():
		if child.has_method("banner_text"):
			return child
	return null


func _find_panel() -> Node:
	var layer := _desktop.get_node("WindowLayer")
	for child in layer.get_children():
		if child.has_method("body_text"):
			return child
	return null


func _find_button(node: Node, label: String) -> Button:
	if node is Button and str((node as Button).text) == label:
		return node as Button
	for child in node.get_children():
		var found := _find_button(child, label)
		if found != null:
			return found
	return null


func _click(position: Vector2) -> void:
	await _mouse_down(position)
	await _mouse_up(position)


func _mouse_down(position: Vector2) -> void:
	var event := InputEventMouseButton.new()
	event.button_index = MOUSE_BUTTON_LEFT
	event.pressed = true
	event.position = position
	event.global_position = position
	Input.parse_input_event(event)
	await process_frame


func _mouse_up(position: Vector2) -> void:
	var event := InputEventMouseButton.new()
	event.button_index = MOUSE_BUTTON_LEFT
	event.pressed = false
	event.position = position
	event.global_position = position
	Input.parse_input_event(event)
	await process_frame


func _mouse_move(position: Vector2, relative: Vector2) -> void:
	var event := InputEventMouseMotion.new()
	event.position = position
	event.global_position = position
	event.relative = relative
	event.button_mask = MOUSE_BUTTON_MASK_LEFT
	Input.parse_input_event(event)
	await process_frame


func _type(text: String) -> void:
	for index in range(text.length()):
		var event := InputEventKey.new()
		event.pressed = true
		event.unicode = text.unicode_at(index)
		Input.parse_input_event(event)
		await process_frame


func _key(keycode: Key) -> void:
	var event := InputEventKey.new()
	event.pressed = true
	event.keycode = keycode
	Input.parse_input_event(event)
	await process_frame


func _wait_until(predicate: Callable, timeout: float) -> bool:
	var deadline := Time.get_ticks_msec() + int(timeout * 1000.0)
	while Time.get_ticks_msec() < deadline:
		if predicate.call():
			return true
		await process_frame
	return predicate.call()


func _wait(seconds: float) -> void:
	await create_timer(seconds).timeout


func _capture(name: String) -> void:
	await process_frame
	await RenderingServer.frame_post_draw
	var image := root.get_texture().get_image()
	assert(image != null, "viewport must produce an image for %s" % name)
	assert(image.get_size() == SHOT_SIZE, "shot must be 1280x720: %s" % name)
	var path := _out.path_join(name)
	var error := image.save_png(path)
	assert(error == OK, "could not save %s: %s" % [path, error])
	print("INTERACTION_SHOT %s %s" % [name, path])


func _mesh_bounds(node: Node) -> AABB:
	var bounds := AABB()
	var started := false
	for child in node.get_children():
		if child is MeshInstance3D:
			var mesh := child as MeshInstance3D
			var box := mesh.global_transform * mesh.get_aabb()
			bounds = box if not started else bounds.merge(box)
			started = true
		var nested := _mesh_bounds(child)
		if nested.size != Vector3.ZERO:
			bounds = nested if not started else bounds.merge(nested)
			started = true
	return bounds
