extends Node3D
## main.gd — her room, the light in it, and the camera that watches her.
##
## The room is deliberately plain: a floor she cannot fall through, four pillars
## she cannot walk through, and enough light to see a face. Everything that
## looks like a character comes from the rig; everything that looks like a
## decision comes from her. Nothing here is dressed as a game level, because the
## point of the room is that it is measurable.

const SPAWN := Vector3(1.0, 0.05, 1.0)
const CAMERA_OFFSET := Vector3(2.6, 2.3, 3.2)
const LOOK_HEIGHT := Vector3(0.0, 1.25, 0.0)

## Presentation offset for hosts that place UI beside the body. The canonical
## main scene leaves it at zero; the session shell frames Vera to the right of
## the profile card.
@export var framing_offset: Vector3 = Vector3.ZERO

var avatar: CharacterBody3D
var camera: Camera3D


func _ready() -> void:
	_build_room()
	avatar = get_node_or_null("Avatar") as CharacterBody3D
	if avatar != null:
		avatar.position = SPAWN
	camera = Camera3D.new()
	camera.name = "Camera"
	camera.fov = 52.0
	add_child(camera)
	_place_camera()
	print("VERA_WORLD ready avatar=%s" % [avatar != null])


func _place_camera() -> void:
	if avatar == null or camera == null:
		return
	camera.position = avatar.position + CAMERA_OFFSET
	camera.look_at(avatar.position + LOOK_HEIGHT + framing_offset)


func _process(_delta: float) -> void:
	# A fixed three-quarter view: she is the subject, not the camera.
	_place_camera()


func _build_room() -> void:
	var environment := WorldEnvironment.new()
	var settings := Environment.new()
	settings.background_mode = Environment.BG_COLOR
	settings.background_color = Color(0.055, 0.05, 0.085)
	settings.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	settings.ambient_light_color = Color(0.55, 0.52, 0.68)
	settings.ambient_light_energy = 0.55
	environment.environment = settings
	add_child(environment)

	var moon := DirectionalLight3D.new()
	moon.rotation_degrees = Vector3(-52, -38, 0)
	moon.light_energy = 1.15
	moon.light_color = Color(0.86, 0.88, 1.0)
	moon.shadow_enabled = true
	# The bridge finds this by group and tints it with her current self_image
	# palette. The room keeps its shape; only the light changes hue.
	moon.add_to_group("vera_palette_light")
	add_child(moon)

	_add_box(Vector3(0, -0.1, 0), Vector3(16, 0.2, 16), Color(0.19, 0.18, 0.24), true)
	# Four pillars, far enough apart that she can be seen walking between them.
	for corner in [Vector2(4.0, 3.0), Vector2(-4.0, 3.0), Vector2(4.0, -3.0), Vector2(-4.0, -3.0)]:
		_add_box(Vector3(corner.x, 1.6, corner.y), Vector3(0.5, 3.2, 0.5),
			Color(0.42, 0.38, 0.5), true)
	# Two low stones: knee height, so a fall is possible but a walk is not blocked.
	_add_box(Vector3(2.4, 0.22, 4.2), Vector3(1.1, 0.44, 0.8), Color(0.3, 0.28, 0.36), true)
	_add_box(Vector3(-2.6, 0.3, 4.8), Vector3(0.9, 0.6, 0.9), Color(0.28, 0.26, 0.34), true)


func _add_box(at: Vector3, size: Vector3, colour: Color, collide: bool) -> void:
	var mesh := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = size
	mesh.mesh = box
	mesh.position = at
	var material := StandardMaterial3D.new()
	material.albedo_color = colour
	material.roughness = 0.85
	mesh.material_override = material
	add_child(mesh)
	if not collide:
		return
	var body := StaticBody3D.new()
	body.position = at
	var shape := CollisionShape3D.new()
	var box_shape := BoxShape3D.new()
	box_shape.size = size
	shape.shape = box_shape
	body.add_child(shape)
	add_child(body)
