extends SceneTree
## Exercises QAZ through the real shell and client with disposable TCP servers.
## It proves the launch, qaz.scope, qaz.pathway, qaz.state and qaz.hint round trips,
## banner and learner-state rendering, generic qaz.* and bad_eligibility error
## routing, active-QAZ-window fallback, transport loss cleanup, retry, and a
## second response set after recovery.

var _endpoint := ""
var _folder := ""
var _read_buffers: Dictionary = {}
var _intent_backlog: Dictionary = {}


func _initialize() -> void:
	var temp_root := OS.get_environment("TMPDIR")
	if temp_root.is_empty():
		temp_root = "/tmp"
	_folder = temp_root.path_join("stitchreaperos-qaz-%d" % Time.get_ticks_usec())
	var made := DirAccess.make_dir_recursive_absolute(_folder)
	assert(made == OK, "temporary endpoint directory must be writable")
	_endpoint = _folder.path_join("session.endpoint")
	OS.set_environment("STITCHREAPEROS_ENDPOINT", _endpoint)

	var shell: Node = load("res://os/scenes/session.tscn").instantiate()
	root.add_child(shell)
	await process_frame
	var login = shell.get_node("LoginLayer")
	var desktop = shell.get_node("DesktopLayer")
	assert(login.retry_visible(), "missing endpoint must offer retry")

	var first := TCPServer.new()
	assert(first.listen(0, "127.0.0.1") == OK, "first fake server must listen")
	_write_endpoint(first.get_local_port(), "qaz-first-token")
	login.retry_pressed.emit()
	var first_peer: StreamPeerTCP = await _accept(first)
	assert(first_peer != null, "client must reach the first fake server")
	var hello := await _read_line(first_peer)
	assert(hello.get("token") == "qaz-first-token", "client must send the endpoint token")
	_send(first_peer, {"type": "welcome", "protocol": 1, "phase": "login"})
	_send(first_peer, _state("login", []))
	assert(await _wait_until(func() -> bool: return login.continue_enabled()),
		"connected login must be usable")

	login.continue_pressed.emit()
	var login_intent := await _read_intent(first_peer, "login")
	assert(login_intent.get("name") == "login", "client must request login")
	_send(first_peer, _state("desktop", [
		{"id": "win-1", "app": "terminal", "x": 244, "y": 92, "w": 960, "h": 600, "z": 1},
	]))
	assert(await _wait_until(func() -> bool: return desktop.visible),
		"login must reach the desktop")

	desktop.qaz_requested.emit()
	var launch := await _read_intent(first_peer, "launch")
	assert(launch.get("app") == "qaz", "QAZ launch must use the qaz app id")
	_send(first_peer, _state("desktop", [
		{"id": "win-1", "app": "terminal", "x": 244, "y": 92, "w": 960, "h": 600, "z": 1},
		{"id": "win-2", "app": "qaz", "x": 300, "y": 110, "w": 960, "h": 600, "z": 2},
	]))
	var qaz_request := await _read_intent(first_peer, "qaz.scope")
	assert(qaz_request.get("window") == "win-2", "scope must target the qaz window")
	_send(first_peer, _scope("win-2", "QAZ / ACADEMY", "qaz-persona + qaz-academy · vera-bishop excluded", 368, 4, 120, 47))
	assert(await _wait_until(func() -> bool: return _qaz_window(desktop) != null),
		"desktop must create the QAZ window")
	var qaz = _qaz_window(desktop)
	assert(await _wait_until(func() -> bool: return qaz.has_scope()),
		"QAZ must receive the server scope")
	assert(qaz.banner_text() == "QAZ / ACADEMY", "banner must render the server value")
	assert(qaz.scope_snapshot().get("lessons") == 368, "scope facts must come from the server")
	assert(qaz.catalog_status_text().contains("Knowledge 368"),
		"the catalog counts must render from the scope")
	assert(qaz.catalog_status_text().contains("Typed edges 1100"),
		"the catalog edge total must render from the scope")
	assert(qaz.catalog_status_text().contains("Integrity 0 error(s)"),
		"the catalog integrity status must render from the scope")
	assert(qaz.design_status_text().contains("Assessment designs 8"),
		"the assessment design count must render from the scope")
	assert(qaz.design_status_text().contains("2 mapped"),
		"the mapped assessment count must render from the scope")
	assert(qaz.design_status_text().contains("learner results 0"),
		"the window must state that no learner results are stored")
	assert(qaz.design_status_text().contains("Method records 8"),
		"the method record count must render from the scope")
	assert(qaz.design_status_text().contains("Domain map 21 domains / 224 subtopics"),
		"the domain inventory count must render from the scope")

	var server_scope: Dictionary = qaz.scope_snapshot()
	var custom_scope: Dictionary = server_scope.duplicate(true)
	custom_scope["catalogs"] = {
		"schema": 1,
		"knowledge": 17,
		"skills": 18,
		"methods": 19,
		"roadmaps": 2,
		"edges": 23,
		"edge_types": {"requires": 4, "applies": 19, "recommends": 0},
		"integrity": {"errors": 2, "issues": []},
	}
	qaz.apply_scope(custom_scope)
	var custom_text: String = qaz.catalog_status_text()
	assert(custom_text.contains("Knowledge 17"),
		"catalog counts must render the snapshot value, not a constant")
	assert(custom_text.contains("Skills 18"),
		"skill counts must render the snapshot value")
	assert(custom_text.contains("Methods 19"),
		"method counts must render the snapshot value")
	assert(custom_text.contains("Roadmaps 2"),
		"roadmap counts must render the snapshot value")
	assert(custom_text.contains("Typed edges 23"),
		"edge totals must render the snapshot value")
	assert(custom_text.contains("requires 4"),
		"requires edges must render the snapshot value")
	assert(custom_text.contains("applies 19"),
		"applies edges must render the snapshot value")
	assert(custom_text.contains("recommends 0"),
		"recommends edges must render the snapshot value")
	assert(custom_text.contains("Integrity 2 error(s)"),
		"integrity errors must render the snapshot value")

	var partial_scope: Dictionary = server_scope.duplicate(true)
	partial_scope["catalogs"] = {"knowledge": 1}
	partial_scope.erase("design_records")
	qaz.apply_scope(partial_scope)
	assert(qaz.catalog_status_text().contains("Knowledge 1"),
		"a partial catalog snapshot must render the fields it has")
	assert(qaz.catalog_status_text().contains("Skills —"),
		"a partial catalog snapshot must mark missing fields")
	assert(qaz.catalog_status_text().contains("Integrity unavailable."),
		"a partial catalog snapshot must not crash on missing integrity")
	assert(qaz.design_status_text().contains("Design records unavailable."),
		"a scope without design records must render an explicit fallback")

	var missing_scope: Dictionary = server_scope.duplicate(true)
	missing_scope.erase("catalogs")
	qaz.apply_scope(missing_scope)
	assert(qaz.catalog_status_text().contains("Catalog integrity unavailable."),
		"a scope without catalogs must render an explicit fallback")
	qaz.apply_scope(server_scope)
	assert(qaz.catalog_status_text().contains("Knowledge 368"),
		"the server scope must remain usable after a fallback")

	var pathway_request := await _read_intent(first_peer, "qaz.pathway")
	assert(pathway_request.get("window") == "win-2", "pathway must target the QAZ window")
	_send(first_peer, _blocked_pathway("win-2"))
	assert(await _wait_until(func() -> bool: return qaz.has_pathway()),
		"QAZ must receive the blocked matrix result")
	assert(qaz.next_lesson_id() == "", "a blocked matrix must not expose a next lesson")
	assert(not qaz.complete_enabled(), "a blocked matrix must disable completion")
	assert(qaz.pathway_message().contains("No catalog lesson passes"),
		"the blocked reason must be rendered")
	_send(first_peer, _pathway("win-2", "LANG-L0-01-01", "Hear the First Sound", [], {}))
	assert(await _wait_until(func() -> bool: return qaz.next_lesson_id() == "LANG-L0-01-01"),
		"QAZ must receive the eligible server pathway")
	assert(qaz.next_lesson_id() == "LANG-L0-01-01", "next lesson must come from the server")
	assert(qaz.complete_enabled(), "a server pathway must enable completion")
	var first_snapshot: Dictionary = qaz.pathway_snapshot()
	assert(first_snapshot.get("next", {}).get("review_status") == "authored",
		"the review status must come from the server")
	assert(first_snapshot.get("next", {}).get("canonical") == false,
		"an authored lesson must not be presented as canonical")
	assert(first_snapshot.get("next", {}).get("eligibility", {}).get("matrix_version") == 1,
		"the eligibility matrix version must be server-owned")
	assert(first_snapshot.get("mastery", {}).get("claimed") == false,
		"completion must not claim mastery")

	var state_request := await _read_intent(first_peer, "qaz.state")
	assert(state_request.get("window") == "win-2",
		"learner state must target the QAZ window")
	_send(first_peer, _learner_state("win-2"))
	assert(await _wait_until(func() -> bool: return qaz.has_state()),
		"QAZ must receive the learner state")
	for expected in [
		"trust 54", "rapport 52", "respect 50",
		"concern 50", "friction 49", "autonomy_support 53",
	]:
		assert(qaz.state_status_text().contains(expected),
			"relationship dimension must render: %s" % expected)
	assert(qaz.state_status_text().contains("Mastery states · practicing 1"),
		"mastery states must render their evidence counts")
	assert(qaz.state_status_text().contains("Quests · first-sound active"),
		"quest states must render")
	assert(qaz.state_status_text().contains("Memory · 1 entry"),
		"the memory count must render")
	assert(qaz.state_status_text().contains("world_fact 1"),
		"memory kinds must render as counts")
	assert(not qaz.state_status_text().contains("PRIVATE_MEMORY_TEXT"),
		"the summary must not print memory text")
	print("QAZ_STATE " + qaz.state_status_text().replace("\n", " | "))

	assert(qaz.hint_enabled(),
		"a loaded learner state must enable the hint-evidence control")
	qaz.record_hint_request()
	var hint_request := await _read_intent(first_peer, "qaz.hint")
	assert(hint_request.get("window") == "win-2",
		"hint evidence must target the QAZ window")
	assert(not hint_request.has("kind"),
		"the hint action must not carry a generic relationship kind")
	assert(str(hint_request.get("request_id", "")).begins_with("hint-"),
		"hint evidence must carry a client request id")
	var hint_state := _learner_state("win-2")
	hint_state["state"]["relationship"]["dimensions"]["autonomy_support"] = 54
	hint_state["state"]["relationship"]["events"] = 4
	hint_state["hint_receipt"] = {
		"request_id": str(hint_request.get("request_id", "")),
		"deltas": {"autonomy_support": 1},
	}
	_send(first_peer, hint_state)
	assert(await _wait_until(func() -> bool: return qaz.state_receipt_text().contains("Hint request recorded")),
		"the hint receipt must render")
	assert(qaz.state_status_text().contains("autonomy_support 54"),
		"the updated relationship dimension must render")
	assert(qaz.state_status_text().contains("events 4"),
		"the relationship event count must render")
	assert(qaz.hint_enabled(),
		"a completed observation must restore the control")

	qaz.record_hint_request()
	var rejected_hint := await _read_intent(first_peer, "qaz.hint")
	assert(str(rejected_hint.get("request_id", "")).begins_with("hint-"),
		"the rejection probe must carry a fresh request id")
	var rejected_state := hint_state.duplicate(true)
	rejected_state.erase("hint_receipt")
	rejected_state["error"] = {
		"code": "invalid_request_id",
		"message": "request id must be 1-80 letters, digits, dots, colons, dashes or underscores",
	}
	_send(first_peer, rejected_state)
	assert(await _wait_until(func() -> bool: return qaz.state_receipt_text().contains("invalid_request_id")),
		"a rejected observation must render its domain error")
	assert(qaz.hint_enabled(),
		"a rejected observation must restore the control")

	qaz.record_hint_request()
	var unavailable_hint := await _read_intent(first_peer, "qaz.hint")
	assert(str(unavailable_hint.get("request_id", "")).begins_with("hint-"),
		"the generic-error probe must carry a fresh request id")
	_send(first_peer, {
		"type": "error",
		"code": "qaz_state_unavailable",
		"message": "learner state ledger is unreadable",
	})
	assert(await _wait_until(func() -> bool: return qaz.state_receipt_text().contains("qaz_state_unavailable")),
		"a generic qaz error must render in the active QAZ window")
	assert(qaz.hint_enabled(),
		"a generic qaz error must restore the hint control")
	assert(qaz.has_state(),
		"a generic qaz error must preserve the loaded learner state")
	assert(desktop.visible,
		"a generic qaz error must not tear down the desktop")

	qaz.record_hint_request()
	var eligibility_hint := await _read_intent(first_peer, "qaz.hint")
	assert(str(eligibility_hint.get("request_id", "")).begins_with("hint-"),
		"the eligibility probe must carry a fresh request id")
	_send(first_peer, {
		"type": "error",
		"code": "bad_eligibility",
		"message": "the selected lesson is blocked by the eligibility matrix",
	})
	assert(await _wait_until(func() -> bool: return qaz.state_receipt_text().contains("bad_eligibility")),
		"bad_eligibility must route through the active QAZ window")
	assert(qaz.has_state(),
		"bad_eligibility must preserve the loaded learner state")
	assert(qaz.hint_enabled(),
		"bad_eligibility must restore the hint control")
	assert(desktop.visible,
		"bad_eligibility must not tear down the desktop")

	_send(first_peer, _state("desktop", [
		{"id": "win-1", "app": "terminal", "x": 244, "y": 92, "w": 960, "h": 600, "z": 1},
		{"id": "win-2", "app": "qaz", "x": 300, "y": 110, "w": 960, "h": 600, "z": 2},
		{"id": "win-3", "app": "qaz", "x": 330, "y": 140, "w": 960, "h": 600, "z": 3},
	]))
	assert(await _wait_until(func() -> bool: return _qaz_window_by_id(desktop, "win-3") != null),
		"the second QAZ window must be created for the fallback probe")
	var older_qaz = _qaz_window_by_id(desktop, "win-2")
	var active_qaz = _qaz_window_by_id(desktop, "win-3")
	assert(older_qaz != null and active_qaz != null,
		"both QAZ windows must exist for the fallback probe")
	desktop.show_qaz_error("qaz_window_probe", "no preferred window was supplied", "")
	assert(active_qaz.state_receipt_text().contains("qaz_window_probe"),
		"show_qaz_error must fall back to the active QAZ window")
	assert(not older_qaz.state_receipt_text().contains("qaz_window_probe"),
		"show_qaz_error must not target an older QAZ window")

	qaz.complete_requested.emit(qaz.window_id, qaz.next_lesson_id())
	var complete_request := await _read_intent(first_peer, "qaz.complete")
	assert(complete_request.get("window") == "win-2", "completion must target the QAZ window")
	assert(complete_request.get("lesson") == "LANG-L0-01-01",
		"completion must name the server-provided next lesson")
	_send(first_peer, _pathway(
		"win-2", "LANG-L0-01-02", "Rhyme and Syllables",
		["LANG-L0-01-01"],
		{
			"claim": "completion", "lesson": "LANG-L0-01-01",
		},
	))
	assert(await _wait_until(func() -> bool: return qaz.next_lesson_id() == "LANG-L0-01-02"),
		"completion must advance from the server response")
	var after_completion: Dictionary = qaz.pathway_snapshot()
	assert(after_completion.get("learner", {}).get("last_completed_lesson") == "LANG-L0-01-01",
		"the server must report the derived completion target")
	assert(after_completion.get("learner", {}).get("completed_count") == 1,
		"the server completion count must be one")
	assert(not after_completion.get("learner", {}).has("completed"),
		"the raw completion list must not cross the wire")
	assert(after_completion.get("mastery", {}).get("record_count") == 0,
		"completion must not create a mastery record")
	assert(qaz.pathway_status_text().contains("Recorded completion"),
		"the completion receipt must render as evidence only")
	assert(qaz.mastery_form_enabled(), "completion must enable the mastery claim form")
	assert(qaz.mastery_lesson_id() == "LANG-L0-01-01",
		"the mastery form must target the most recently completed lesson")
	assert(not qaz.mastery_form_visible(), "the mastery form must start closed")
	qaz.open_mastery_form()
	assert(qaz.mastery_form_visible(), "the mastery form must open on request")
	var claim := {
		"level": "M4",
		"task": "Build and test a two-player score keeper.",
		"product": "archive/programming/LANG-L0-01-01/scorekeeper.py",
		"verification_test": "python test_scorekeeper.py; all eight cases pass",
		"verification_passed": false,
		"failure_path": "The zero-input case reports a diagnostic instead of crashing.",
		"defence": "The score is kept by a pure reducer. A tie is represented explicitly, not as a missing score. The limitation is that undo history is not persisted.",
		"limitation": "Undo history is not persisted between runs.",
		"archive": "archive/programming/LANG-L0-01-01/manifest.txt",
		"mentor": "Vera Bishop",
		"mentor_decision": "advance",
		"mentor_reason": "The failure path, revision and transfer sample were inspected.",
		"rubric": {"correctness": 3, "reasoning": 3, "evidence": 3, "transfer": 2},
	}
	qaz.fill_mastery_form(claim)
	qaz.submit_mastery_form()
	var refused_request := await _read_intent(first_peer, "qaz.mastery")
	assert(refused_request.get("verification_passed") == false,
		"the rejected claim must carry the failed verification")
	var refused := _pathway(
		"win-2", "LANG-L0-01-02", "Rhyme and Syllables",
		["LANG-L0-01-01"], {},
	)
	refused["error"] = {
		"code": "verification_not_passed",
		"message": "the acceptance test, including its failure path, must pass",
	}
	_send(first_peer, refused)
	assert(await _wait_until(func() -> bool: return qaz.mastery_status_text().contains("verification_not_passed")),
		"the window must render the specific rejected claim reason")
	assert(qaz.mastery_form_visible(), "a rejected claim must leave the form open")

	claim["verification_passed"] = true
	qaz.fill_mastery_form(claim)
	qaz.submit_mastery_form()
	var mastery_request := await _read_intent(first_peer, "qaz.mastery")
	assert(mastery_request.get("window") == "win-2", "mastery must target the QAZ window")
	assert(mastery_request.get("lesson") == "LANG-L0-01-01",
		"mastery must name the completed lesson, not the next one")
	assert(mastery_request.get("level") == "M4", "the selected mastery level must be sent")
	assert(mastery_request.get("verification_passed") == true,
		"the corrected form must send explicit verification")
	assert(mastery_request.get("mentor_decision") == "advance",
		"the mentor decision must be sent")
	assert(mastery_request.get("rubric", {}).get("transfer") == 2,
		"the rubric scores must be sent")
	var mastered := _pathway(
		"win-2", "LANG-L0-01-02", "Rhyme and Syllables",
		["LANG-L0-01-01"], {},
	)
	mastered["mastery_receipt"] = {
		"claim": "mastery", "lesson": "LANG-L0-01-01", "level": "M4",
	}
	mastered["mastery"] = {
		"claimed": false, "record_count": 1,
		"latest_level": "M4", "latest_lesson": "LANG-L0-01-01",
	}
	_send(first_peer, mastered)
	assert(await _wait_until(func() -> bool: return qaz.pathway_status_text().contains("Recorded mastery")),
		"the mastery receipt must render")
	assert(qaz.pathway_snapshot().get("mastery", {}).get("record_count") == 1,
		"the mastery summary must come from the server")
	assert(qaz.pathway_snapshot().get("mastery", {}).get("latest_level") == "M4",
		"the derived mastery level must come from the server")
	assert(not qaz.pathway_snapshot().get("mastery", {}).has("latest"),
		"the raw mastery record must not cross the wire")
	assert(not qaz.mastery_form_visible(), "a recorded claim must close the form")

	qaz.complete_requested.emit(qaz.window_id, "LANG-L0-01-01")
	var rejected_request := await _read_intent(first_peer, "qaz.complete")
	assert(rejected_request.get("lesson") == "LANG-L0-01-01",
		"the rejection test must name the old lesson")
	var rejected := _pathway(
		"win-2", "LANG-L0-01-02", "Rhyme and Syllables",
		["LANG-L0-01-01"], {},
	)
	rejected["error"] = {
		"code": "already_completed",
		"message": "that lesson already has completion evidence",
	}
	_send(first_peer, rejected)
	assert(await _wait_until(func() -> bool: return qaz.pathway_status_text().contains("already_completed")),
		"the QAZ view must render an eligibility rejection")
	assert(qaz.next_lesson_id() == "LANG-L0-01-02",
		"a rejection must not advance the pathway")

	first_peer.disconnect_from_host()
	first.stop()
	assert(await _wait_until(func() -> bool: return login.retry_visible()),
		"lost transport must return to retry")
	assert(not desktop.visible, "lost transport must hide the desktop")
	await process_frame
	assert(desktop.get_node("WindowLayer").get_child_count() == 0,
		"lost transport must remove stale QAZ windows")

	var second := TCPServer.new()
	assert(second.listen(0, "127.0.0.1") == OK, "second fake server must listen")
	_write_endpoint(second.get_local_port(), "qaz-second-token")
	login.retry_pressed.emit()
	var second_peer: StreamPeerTCP = await _accept(second)
	assert(second_peer != null, "retry must reach the second fake server")
	var second_hello := await _read_line(second_peer)
	assert(second_hello.get("token") == "qaz-second-token", "retry must read the new endpoint")
	_send(second_peer, {"type": "welcome", "protocol": 1, "phase": "login"})
	_send(second_peer, _state("login", []))
	assert(await _wait_until(func() -> bool: return login.continue_enabled()),
		"retry must restore the login")
	login.continue_pressed.emit()
	await _read_intent(second_peer, "login")
	_send(second_peer, _state("desktop", [
		{"id": "win-2", "app": "qaz", "x": 300, "y": 110, "w": 960, "h": 600, "z": 1},
	]))
	var recovered_request := await _read_intent(second_peer, "qaz.scope")
	assert(recovered_request.get("window") == "win-2",
		"recovered QAZ must request fresh scope")
	_send(second_peer, _scope("win-2", "QAZ / ACADEMY · RECOVERED", "qaz-persona + qaz-academy · vera-bishop excluded", 369, 4, 120, 47))
	var recovered = await _wait_for_qaz(desktop)
	assert(recovered != null, "recovery must recreate the QAZ window")
	assert(await _wait_until(func() -> bool: return recovered.has_scope()),
		"recovered QAZ must receive fresh scope")
	assert(recovered.banner_text() == "QAZ / ACADEMY · RECOVERED",
		"recovered banner must use the second server response")
	assert(recovered.scope_snapshot().get("lessons") == 369,
		"recovered scope must not reuse stale state")
	var recovered_pathway := await _read_intent(second_peer, "qaz.pathway")
	assert(recovered_pathway.get("window") == "win-2",
		"recovered QAZ must request a fresh pathway")
	_send(second_peer, _pathway(
		"win-2", "LANG-L0-01-02", "Rhyme and Syllables",
		["LANG-L0-01-01"], {}
	))
	assert(await _wait_until(func() -> bool: return recovered.has_pathway()),
		"recovered QAZ must receive a fresh pathway")
	assert(recovered.next_lesson_id() == "LANG-L0-01-02",
		"recovered pathway must not reuse stale state")
	var recovered_state := await _read_intent(second_peer, "qaz.state")
	assert(recovered_state.get("window") == "win-2",
		"recovered QAZ must request fresh learner state")
	_send(second_peer, _learner_state("win-2"))
	assert(await _wait_until(func() -> bool: return recovered.has_state()),
		"recovered QAZ must receive fresh learner state")

	print("OS_SMOKE qaz launch=ok scope=ok pathway=ok state=ok hint=ok complete=ok mastery=ok reject=visible eligibility=ok fallback=ok loss=clean retry=ok")
	second_peer.disconnect_from_host()
	second.stop()
	_cleanup()
	quit(0)


func _state(phase: String, windows: Array) -> Dictionary:
	return {
		"type": "state",
		"phase": phase,
		"profile": "default",
		"windows": windows,
		"dock": ["terminal", "qaz"],
		"last_app": "qaz" if windows.size() > 1 else "terminal",
	}


func _scope(window: String, banner: String, scope_line: String, lessons: int, tracks: int, modules: int, sources: int) -> Dictionary:
	return {
		"type": "qaz.scope",
		"window": window,
		"scope": {
			"schema": 1,
			"banner": banner,
			"scope_line": scope_line,
			"title": "QAZ Academy",
			"version": "5.2.0",
			"released": "2026-10-30",
			"tracks": tracks,
			"modules": modules,
			"lessons": lessons,
			"hours": 365.8,
			"sources": sources,
			"reviewed_lessons": 0,
			"authored_lessons": lessons,
			"memory": "qaz-persona",
			"corpus": "qaz-academy",
			"excluded": ["vera-bishop"],
			"lab": "disabled",
			"catalogs": {
				"schema": 1,
				"model_version": "qaz-catalogs-v1",
				"knowledge": 368,
				"skills": 368,
				"methods": 120,
				"roadmaps": 4,
				"edges": 1100,
				"edge_types": {"requires": 364, "applies": 736, "recommends": 0},
				"integrity": {"errors": 0, "issues": []},
			},
			"design_records": {
				"scope": "designs only; learner results are not stored",
				"learner_results": 0,
				"assessments": {
					"records": 8, "mapped": 2, "unmapped": 6,
					"lesson_links": 2, "domain_links": 1, "pilot_records": 8,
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


func _blocked_pathway(window: String) -> Dictionary:
	var result := {
		"schema": 2,
		"next": null,
		"reason": "No catalog lesson passes eligibility matrix v1.",
		"blocked": [
			{
				"id": "LANG-L0-01-01",
				"reasons": [{"code": "lesson_spec_incomplete"}],
			},
		],
		"evidence": {
			"rule": "eligibility_matrix_v1",
			"matrix_version": 1,
			"blocked_count": 1,
		},
		"learner": {
			"completed_count": 0,
			"catalog_lessons": 368,
			"events": 0,
			"last_completed_lesson": null,
		},
		"mastery": {
			"claimed": false, "record_count": 0,
			"latest_level": "", "latest_lesson": "",
		},
	}
	result["type"] = "qaz.pathway"
	result["window"] = window
	return result


func _pathway(window: String, next_id: String, title: String, completed: Array, receipt: Dictionary) -> Dictionary:
	var last_completed = completed[completed.size() - 1] if not completed.is_empty() else null
	var pathway := {
		"schema": 2,
		"next": {
			"id": next_id,
			"title": title,
			"track": "languages",
			"track_title": "Languages",
			"level": "L0",
			"module": "LANG-L0-01",
			"module_title": "First Sounds",
			"minutes": 30,
			"focus": "Sound and meaning before symbols.",
			"prerequisites": [] if completed.is_empty() else ["LANG-L0-01-01"],
			"prerequisite_closure": [] if completed.is_empty() else ["LANG-L0-01-01"],
			"task": "Sort ten picture cards by their first sound.",
			"evidence_required": "A sorted set of ten cards.",
			"status": "authored",
			"review_status": "authored",
			"canonical": false,
			"review_caveat": "written but not specialist-reviewed",
			"eligibility": {
				"matrix_version": 1,
				"eligible": true,
				"checks": ["prerequisite_closure", "lesson_spec", "review_status"],
				"missing_prerequisites": [],
			},
			"mastery": {"claimed": false},
		},
		"reason": "First catalog lesson with a complete prerequisite closure, a complete lesson specification and a teachable review status.",
		"evidence": {
			"rule": "eligibility_matrix_v1",
			"matrix_version": 1,
			"tie_break": "catalog_order",
			"catalog_version": "5.2.0",
			"completed_count": completed.size(),
			"catalog_lessons": 368,
			"reviewed_lessons": 0,
			"blocked_count": 0,
			"mastery_claimed": false,
		},
		"learner": {
			"completed_count": completed.size(),
			"catalog_lessons": 368,
			"events": completed.size(),
			"last_completed_lesson": last_completed,
		},
		"mastery": {
			"claimed": false, "record_count": 0,
			"latest_level": "", "latest_lesson": "",
		},
	}
	# Mirror the live server: qaz.pathway carries the pathway fields at the
	# message root. There is no nested "pathway" envelope.
	var result := pathway.duplicate(true)
	result["type"] = "qaz.pathway"
	result["window"] = window
	if not receipt.is_empty():
		result["completion_receipt"] = receipt
	return result


func _learner_state(window: String) -> Dictionary:
	return {
		"type": "qaz.state",
		"window": window,
		"state": {
			"schema": 1,
			"scope": "qaz-persona",
			"excluded": ["vera-bishop"],
			"relationship": {
				"dimensions": {
					"trust": 54, "rapport": 52, "respect": 50,
					"concern": 50, "friction": 49, "autonomy_support": 53,
				},
				"bounds": {"min": 0, "max": 100},
				"events": 3,
			},
			"mastery": {
				"lessons": {"LANG-L0-01-01": "practicing"},
				"evidence": {
					"LANG-L0-01-01": {"kind": "completion", "lesson": "LANG-L0-01-01"},
				},
				"counts": {
					"unknown": 0, "introduced": 0, "practicing": 1,
					"provisional": 0, "demonstrated": 0, "retained": 0,
					"transferable": 0,
				},
				"events": 1,
			},
			"quests": {
				"first-sound": {"state": "active", "history": []},
			},
			"memory": {
				"entries": [{
					"id": "mem-1", "kind": "world_fact",
					"subject": "privacy", "text": "PRIVATE_MEMORY_TEXT",
					"source": "smoke", "at": "", "supersedes": "",
					"superseded_by": "",
				}],
				"counts": {
					"world_fact": 1, "player_action": 0, "learning_evidence": 0,
					"preference_explicit": 0, "relationship_event": 0,
					"open_question": 0, "correction": 0, "quest_commitment": 0,
				},
				"events": 1,
			},
			"events": 4,
			"ledger": "qaz/learner-state-events.jsonl",
			"evidence_ledgers": {
				"completion": "qaz/learner-events.jsonl",
				"mastery": "qaz/mastery-events.jsonl",
			},
		},
	}


func _qaz_window(desktop: Node) -> Node:
	return _qaz_window_by_id(desktop, "win-2")


func _qaz_window_by_id(desktop: Node, window_id: String) -> Node:
	var layer := desktop.get_node("WindowLayer")
	for child in layer.get_children():
		if child.get("window_id") == window_id:
			return child
	return null


func _wait_for_qaz(desktop: Node) -> Node:
	var deadline := Time.get_ticks_msec() + 5000
	while Time.get_ticks_msec() < deadline:
		var node := _qaz_window(desktop)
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
