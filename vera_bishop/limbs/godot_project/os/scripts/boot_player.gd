extends Control
## Boot is a generated PNG sequence, not a replay of a shell. If the assets are
## absent (fresh clone before make boot-frames), leave the login path unblocked.

signal finished

const MANIFEST := "res://os/assets/boot/manifest.json"
const FPS := 12.0

@onready var image: TextureRect = $Image

var _frames: Array[Texture2D] = []
var _index := 0
var _elapsed := 0.0
var _done := false


func _ready() -> void:
	set_process(false)
	var file := FileAccess.open(MANIFEST, FileAccess.READ)
	if file == null:
		_fallback()
		return
	var parsed = JSON.parse_string(file.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		_fallback()
		return
	for entry in parsed.get("frames", []):
		var name := str(entry.get("file", ""))
		if name.is_empty():
			continue
		var texture = load("res://os/assets/boot/" + name)
		if texture is Texture2D:
			_frames.append(texture)
	if _frames.is_empty():
		_fallback()
		return
	image.texture = _frames[0]
	set_process(true)
	set_process_input(true)


func _process(delta: float) -> void:
	if _done:
		return
	_elapsed += delta
	if _elapsed < 1.0 / FPS:
		return
	_elapsed = 0.0
	_index += 1
	if _index >= _frames.size():
		_finish()
		return
	image.texture = _frames[_index]


func _input(event: InputEvent) -> void:
	if _done:
		return
	if event is InputEventKey or event is InputEventMouseButton:
		_finish()


func _fallback() -> void:
	get_tree().create_timer(0.5).timeout.connect(_finish)
	set_process_input(false)


func _finish() -> void:
	if _done:
		return
	_done = true
	set_process(false)
	set_process_input(false)
	visible = false
	finished.emit()
