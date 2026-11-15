extends SceneTree
## Verifies that the OS host embeds the canonical main.tscn once, instead of
## creating a second body, scene, or .glb import.

func _initialize() -> void:
	var packed := load("res://os/scenes/avatar_stage.tscn") as PackedScene
	assert(packed != null, "avatar stage scene must load")
	var stage := packed.instantiate()
	root.add_child(stage)
	await process_frame
	var viewport := stage.get_node_or_null("Viewport") as SubViewport
	assert(viewport != null, "avatar stage must expose Viewport")
	var count := viewport.get_child_count()
	assert(count == 1, "avatar stage must mount exactly one body (got %d)" % count)
	assert(viewport.get_child(0).name == "Main", "avatar stage must mount main.tscn")
	print("OS_SMOKE avatar body=main children=%d" % count)
	quit(0)
