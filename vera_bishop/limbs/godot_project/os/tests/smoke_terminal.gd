extends SceneTree
## Exercises the view's byte mapping and its run renderer input without a PTY.
## The real PTY is covered by the Python suite and the end-to-end test.

func _initialize() -> void:
	var view = load("res://os/scripts/terminal_view.gd").new()
	root.add_child(view)

	var key := InputEventKey.new()
	key.pressed = true
	key.keycode = KEY_A
	key.unicode = 97
	assert(view.key_to_bytes(key).get_string_from_utf8() == "a", "printable key must map to utf8")

	var enter := InputEventKey.new()
	enter.pressed = true
	enter.keycode = KEY_ENTER
	assert(view.key_to_bytes(enter).size() == 1, "enter must map to CR")
	assert(view.key_to_bytes(enter)[0] == 13, "enter must be carriage return")

	assert(view.paste_bytes("a\r\nb").get_string_from_utf8() == "a b", "paste must flatten newlines")

	view.apply_frame({
		"rows": 2,
		"cols": 20,
		"dirty": [[0, [["$ ", [null, null, 0]]]]],
		"cursor": {"row": 0, "col": 2, "visible": true},
	})
	print("OS_SMOKE terminal bytes=ok frame=ok")
	quit(0)
