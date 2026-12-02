extends Control
## One terminal window. It owns no terminal state; it forwards bytes and paints
## the frame the Python service already parsed.

signal closed(window: String)
signal input_sent(window: String, data: PackedByteArray)
signal moved(window: String, x: int, y: int)
signal grid_resized(window: String, rows: int, cols: int)

var window_id: String = ""

@onready var frame = $WindowFrame
@onready var view = $TerminalView


func _ready() -> void:
	frame.closed.connect(_on_closed)
	frame.moved.connect(_on_moved)
	view.input.connect(_on_input)
	view.grid_resized.connect(_on_grid_resized)


func set_window_title(title: String) -> void:
	frame.set_title(title)


func apply_frame(frame_data: Dictionary) -> void:
	view.apply_frame(frame_data)


func _on_closed() -> void:
	closed.emit(window_id)


func _on_input(data: PackedByteArray) -> void:
	input_sent.emit(window_id, data)


func _on_moved(x: int, y: int) -> void:
	moved.emit(window_id, x, y)


func _on_grid_resized(rows: int, cols: int) -> void:
	grid_resized.emit(window_id, rows, cols)
