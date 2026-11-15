extends SceneTree
## Captures a 1280x720 visual review set from the real shell scenes.
##
## This is a rendering harness, not a protocol test. It mounts session.tscn,
## stops the boot animation on a generated frame, and feeds the desktop and QAZ
## views fixture state so every screen can be captured without a live service.
## Run it under a real display:
##
##   VISUAL_OUT=/tmp/stitchreaperos-visual \
##     godot --path vera_bishop/limbs/godot_project \
##     --script res://os/tests/capture_visual.gd
##
## The PNGs are evidence of composition and typography only. The headless
## smokes remain the protocol and behavior tests.

const SHOT_SIZE := Vector2i(1280, 720)

var _out := ""
var _shell: Node


func _initialize() -> void:
	_out = OS.get_environment("VISUAL_OUT")
	if _out.is_empty():
		_out = ProjectSettings.globalize_path("res://../../../artifacts/visual")
	var made := DirAccess.make_dir_recursive_absolute(_out)
	assert(made == OK, "visual output directory must be writable: %s" % _out)

	var packed := load("res://os/scenes/session.tscn") as PackedScene
	assert(packed != null, "session scene must load")
	_shell = packed.instantiate()
	root.add_child(_shell)
	await process_frame
	await process_frame
	assert(root.size == SHOT_SIZE, "window must be 1280x720, got %s" % str(root.size))
	var avatar := _shell.get_node("AvatarStage/Viewport/Main/Avatar")
	var bounds := _mesh_bounds(avatar)
	assert(bounds.size.y > bounds.size.x * 1.5 and bounds.size.y > bounds.size.z * 2.0,
		"avatar must stand upright, got bounds %s" % str(bounds.size))
	print("VISUAL_AVATAR bounds=%s" % str(bounds.size))

	var boot = _shell.get_node("BootLayer")
	var login = _shell.get_node("LoginLayer")
	var desktop = _shell.get_node("DesktopLayer")
	boot.set_process(false)
	boot.set_process_input(false)

	# 01 — boot on a generated frame, over the canonical body.
	boot.visible = true
	login.visible = false
	desktop.visible = false
	boot.get_node("Image").texture = _boot_texture(8)
	await _capture("01_boot.png")

	# 02 — the profile gate with a live service.
	boot.visible = false
	login.visible = true
	desktop.visible = false
	login.clear_error()
	await _capture("02_login.png")

	# 03 — the retry state after transport loss.
	login.show_error("The session service disconnected. The terminal is closed; restart it, then retry.")
	await _capture("03_login_retry.png")

	# 04 — desktop, dock and terminal window.
	login.visible = false
	desktop.visible = true
	desktop.apply_state({
		"windows": [{
			"id": "win-terminal", "app": "terminal",
			"x": 244, "y": 92, "w": 960, "h": 600, "z": 1,
		}],
		"dock": ["terminal", "qaz"],
		"last_app": "terminal",
	})
	await process_frame
	desktop.apply_frame(_terminal_frame("win-terminal"))
	await _capture("04_desktop_terminal.png")

	# 05 — QAZ scope, from the top of the real scroll view.
	desktop.reset()
	desktop.apply_state({
		"windows": [{
			"id": "win-qaz", "app": "qaz",
			"x": 244, "y": 50, "w": 960, "h": 620, "z": 1,
		}],
		"dock": ["terminal", "qaz"],
		"last_app": "qaz",
	})
	await process_frame
	var qaz = desktop.get_node("WindowLayer").get_child(0)
	desktop.apply_qaz_scope(_scope("win-qaz"))
	desktop.apply_qaz_pathway(_pathway("win-qaz"))
	desktop.apply_qaz_state(_learner_state("win-qaz"))
	await process_frame
	await _capture("05_qaz_scope.png")

	# 06 — the learner-state section, via the window's own scroll container.
	var scroll := _find_scroll(qaz)
	assert(scroll != null, "QAZ view must expose a scroll container")
	scroll.scroll_vertical = int(scroll.get_v_scroll_bar().max_value)
	await process_frame
	await _capture("06_qaz_learner_state.png")

	# 07 — logout returns to a clean profile gate.
	desktop.reset()
	desktop.visible = false
	login.visible = true
	login.clear_error()
	await _capture("07_login_return.png")

	print("VISUAL_CAPTURE size=1280x720 shots=7 out=%s" % _out)
	quit(0)


func _capture(name: String) -> void:
	await process_frame
	await RenderingServer.frame_post_draw
	var image := root.get_texture().get_image()
	assert(image != null, "viewport must produce an image for %s" % name)
	assert(image.get_size() == SHOT_SIZE, "shot must be 1280x720: %s" % name)
	var path := _out.path_join(name)
	var error := image.save_png(path)
	assert(error == OK, "could not save %s: %s" % [path, error])
	print("VISUAL_SHOT %s %s" % [name, path])


func _boot_texture(index: int) -> Texture2D:
	var path := "res://os/assets/boot/boot_%03d.png" % index
	var texture = load(path)
	if texture is Texture2D:
		return texture
	var image := Image.load_from_file(ProjectSettings.globalize_path(path))
	assert(image != null, "boot frame must load: %s" % path)
	return ImageTexture.create_from_image(image)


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


func _find_scroll(node: Node) -> ScrollContainer:
	for child in node.get_children():
		if child is ScrollContainer:
			return child
		var found := _find_scroll(child)
		if found != null:
			return found
	return null


func _scope(window: String) -> Dictionary:
	return {
		"window": window,
		"scope": {
			"banner": "QAZ / ACADEMY",
			"scope_line": "qaz-persona + qaz-academy · vera-bishop excluded",
			"title": "QAZ Academy",
			"version": "5.2.0",
			"released": "2026-10-30",
			"tracks": 4,
			"modules": 120,
			"lessons": 368,
			"sources": 47,
			"reviewed_lessons": 0,
			"catalogs": {
				"knowledge": 368,
				"skills": 368,
				"methods": 120,
				"roadmaps": 4,
				"edges": 1100,
				"edge_types": {"requires": 364, "applies": 736, "recommends": 0},
				"integrity": {"errors": 0},
			},
			"design_records": {
				"learner_results": 0,
				"assessments": {
					"records": 8, "mapped": 2, "unmapped": 6,
					"lesson_links": 2, "domain_links": 1,
				},
				"methods": {
					"records": 8, "mapped": 1, "unmapped": 7, "lesson_links": 1,
				},
				"domains": {
					"domains": 21, "subtopics": 224, "mapped": 0,
					"unmapped": 224, "mapping_status": "inventory-only",
				},
			},
		},
	}


func _pathway(window: String) -> Dictionary:
	return {
		"window": window,
		"pathway": {
			"next": {
				"id": "LANG-L0-01-01",
				"title": "Hear the First Sound",
				"track_title": "Languages",
				"level": "L0",
				"minutes": 30,
				"review_status": "authored",
				"review_caveat": "written but not specialist-reviewed",
				"prerequisite_closure": [],
				"evidence_required": "A sorted set of ten cards.",
			},
			"reason": "First catalog lesson with a complete prerequisite closure.",
			"blocked": [],
			"evidence": {
				"rule": "eligibility_matrix_v1",
				"blocked_count": 0,
			},
			"learner": {
				"completed_count": 0,
				"catalog_lessons": 368,
				"last_completed_lesson": null,
			},
			"mastery": {
				"claimed": false, "record_count": 0,
				"latest_level": "", "latest_lesson": "",
			},
		},
	}


func _learner_state(window: String) -> Dictionary:
	return {
		"window": window,
		"state": {
			"relationship": {
				"dimensions": {
					"trust": 54, "rapport": 52, "respect": 50,
					"concern": 50, "friction": 49, "autonomy_support": 53,
				},
			},
			"mastery": {
				"counts": {
					"introduced": 0, "practicing": 1, "provisional": 0,
					"demonstrated": 0, "retained": 0, "transferable": 0,
				},
			},
			"quests": {
				"first-sound": {"state": "active"},
			},
			"memory": {
				"events": 1,
				"counts": {
					"world_fact": 1, "player_action": 0, "learning_evidence": 0,
					"preference_explicit": 0, "relationship_event": 0,
					"open_question": 0, "correction": 0, "quest_commitment": 0,
				},
			},
		},
	}


func _terminal_frame(window: String) -> Dictionary:
	var rows: Array = []
	for _row in range(30):
		rows.append([])
	var lines := [
		["STITCHRIP", "  local session · real PTY · VFS mounted", 15, 8],
		["", "", null, null],
		["$ stitchrip --status", "", 10, null],
		["session      desktop · profile default · 1280x720", "", null, null],
		["terminal     pty · 100x30 · no network fallback", "", null, null],
		["vfs          /work · write-scoped to the session home", "", null, null],
		["vera         body mounted · live bridge off", "", null, null],
		["qaz          ready · eligibility matrix v1", "", null, null],
		["", "", null, null],
		["$ tree -L 2 /work", "", 10, null],
		["/work", "", 12, null],
		["├── notes/", "", 14, null],
		["│   ├── first-sound.md", "", null, null],
		["│   └── session-log.md", "", null, null],
		["├── projects/", "", 14, null],
		["│   └── scorekeeper/", "", null, null],
		["└── README.md", "", null, null],
		["", "", null, null],
		["$ _", "", 10, null],
	]
	for index in range(lines.size()):
		var line: Array = lines[index]
		var runs: Array = []
		if not str(line[0]).is_empty():
			runs.append([str(line[0]), [line[2], null, 0]])
		if not str(line[1]).is_empty():
			runs.append([str(line[1]), [line[3], null, 0]])
		rows[index] = runs
	var dirty: Array = []
	for index in range(lines.size()):
		dirty.append([index, rows[index]])
	return {
		"window": window,
		"rows": 30,
		"cols": 100,
		"dirty": dirty,
		"cursor": {"row": 18, "col": 2, "visible": true},
	}
