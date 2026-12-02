extends Control
## A terminal view, not a text box: cell runs, cursor, and bytes. The ANSI
## parser lives in Python; this script only paints the runs it receives.

signal input(bytes: PackedByteArray)
signal focused
signal grid_resized(rows: int, cols: int)

const FONT_SIZE := 16
const FONT_NAMES := [
	"JetBrains Mono",
	"DejaVu Sans Mono",
	"Liberation Mono",
	"monospace",
]
const Palette = preload("res://os/scripts/palette.gd")

var _font: SystemFont
var _cell_w := 9.0
var _cell_h := 18.0
var _ascent := 14.0
var _rows := 30
var _cols := 100
var _runs: Array = []
var _cursor: Dictionary = {"row": 0, "col": 0, "visible": true}


func _ready() -> void:
	focus_mode = Control.FOCUS_ALL
	mouse_filter = Control.MOUSE_FILTER_STOP
	_font = SystemFont.new()
	_font.font_names = PackedStringArray(FONT_NAMES)
	_cell_w = maxf(_font.get_string_size("M", HORIZONTAL_ALIGNMENT_LEFT, -1, FONT_SIZE).x, 1.0)
	_cell_h = maxf(_font.get_height(FONT_SIZE), 1.0)
	_ascent = _font.get_ascent(FONT_SIZE)
	_reset_rows()
	queue_redraw()
	grab_focus()
	refresh_grid.call_deferred()


func refresh_grid() -> void:
	if _font == null or size.x < 80.0 or size.y < 40.0:
		return
	var rows := maxi(1, int(floor(size.y / _cell_h)))
	var cols := maxi(1, int(floor(size.x / _cell_w)))
	if rows == _rows and cols == _cols:
		return
	_rows = rows
	_cols = cols
	_reset_rows()
	queue_redraw()
	grid_resized.emit(rows, cols)


func grid_size() -> Vector2i:
	return Vector2i(_cols, _rows)


func screen_text() -> String:
	var lines: Array[String] = []
	for row in _runs:
		var line := ""
		for run in row:
			if typeof(run) == TYPE_ARRAY and run.size() > 0:
				line += str(run[0])
		lines.append(line)
	return "\n".join(lines)


func apply_frame(frame: Dictionary) -> void:
	var rows := int(frame.get("rows", _rows))
	var cols := int(frame.get("cols", _cols))
	if rows != _rows or cols != _cols:
		_rows = maxi(1, rows)
		_cols = maxi(1, cols)
		_reset_rows()
	for entry in frame.get("dirty", []):
		if typeof(entry) != TYPE_ARRAY or entry.size() < 2:
			continue
		var row := int(entry[0])
		if row >= 0 and row < _rows:
			_runs[row] = entry[1]
	var next_cursor = frame.get("cursor", _cursor)
	if typeof(next_cursor) == TYPE_DICTIONARY:
		_cursor = next_cursor
	queue_redraw()


func _draw() -> void:
	draw_rect(
		Rect2(Vector2.ZERO, Vector2(_cols * _cell_w, _rows * _cell_h)),
		Color(0.025, 0.024, 0.034)
	)
	var count := mini(_rows, _runs.size())
	for row in range(count):
		var x := 0.0
		var runs: Array = _runs[row]
		for run in runs:
			if typeof(run) != TYPE_ARRAY or run.size() < 2:
				continue
			var text := str(run[0])
			var style: Array = run[1] if typeof(run[1]) == TYPE_ARRAY else [null, null, 0]
			var fg := Palette.color_for(style[0] if style.size() > 0 else null,
				Color(0.84, 0.81, 0.88))
			var bg := Palette.color_for(style[1] if style.size() > 1 else null,
				Color(0, 0, 0, 0))
			var width := _font.get_string_size(
				text, HORIZONTAL_ALIGNMENT_LEFT, -1, FONT_SIZE).x
			if bg.a > 0.0:
				draw_rect(
					Rect2(Vector2(x, row * _cell_h), Vector2(width, _cell_h)),
					bg
				)
			draw_string(
				_font,
				Vector2(x, row * _cell_h + _ascent),
				text,
				HORIZONTAL_ALIGNMENT_LEFT,
				-1,
				FONT_SIZE,
				fg
			)
			x += width
	if bool(_cursor.get("visible", true)):
		var cursor_row := int(_cursor.get("row", 0))
		var cursor_col := int(_cursor.get("col", 0))
		draw_rect(
			Rect2(Vector2(cursor_col * _cell_w, cursor_row * _cell_h),
				Vector2(_cell_w, _cell_h)),
			Color(0.78, 0.71, 0.86, 0.55)
		)


func key_to_bytes(event: InputEventKey) -> PackedByteArray:
	if event.ctrl_pressed and event.keycode >= KEY_A and event.keycode <= KEY_Z:
		return PackedByteArray([event.keycode - KEY_A + 1])
	match event.keycode:
		KEY_ENTER:
			return PackedByteArray([13])
		KEY_KP_ENTER:
			return PackedByteArray([13])
		KEY_BACKSPACE:
			return PackedByteArray([127])
		KEY_TAB:
			return PackedByteArray([9])
		KEY_ESCAPE:
			return PackedByteArray([27])
		KEY_UP:
			return PackedByteArray([27, 91, 65])
		KEY_DOWN:
			return PackedByteArray([27, 91, 66])
		KEY_RIGHT:
			return PackedByteArray([27, 91, 67])
		KEY_LEFT:
			return PackedByteArray([27, 91, 68])
		KEY_HOME:
			return PackedByteArray([27, 91, 72])
		KEY_END:
			return PackedByteArray([27, 91, 70])
		KEY_DELETE:
			return PackedByteArray([27, 91, 51, 126])
		KEY_PAGEUP:
			return PackedByteArray([27, 91, 53, 126])
		KEY_PAGEDOWN:
			return PackedByteArray([27, 91, 54, 126])
	if event.unicode > 0:
		return String.chr(event.unicode).to_utf8_buffer()
	return PackedByteArray()


func paste_bytes(text: String) -> PackedByteArray:
	var cleaned := text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", " ")
	return cleaned.to_utf8_buffer()


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		var mouse := event as InputEventMouseButton
		if mouse.button_index == MOUSE_BUTTON_LEFT and mouse.pressed:
			grab_focus()
			focused.emit()
			accept_event()
		return
	if not (event is InputEventKey):
		return
	var key := event as InputEventKey
	if not key.pressed or key.echo:
		return
	if key.ctrl_pressed and key.shift_pressed and key.keycode == KEY_V:
		var text := DisplayServer.clipboard_get()
		if not text.is_empty():
			input.emit(paste_bytes(text))
			accept_event()
		return
	var data := key_to_bytes(key)
	if not data.is_empty():
		input.emit(data)
		accept_event()


func _notification(what: int) -> void:
	if what == NOTIFICATION_RESIZED:
		refresh_grid()


func _reset_rows() -> void:
	_runs = []
	for _row in range(_rows):
		_runs.append([])
