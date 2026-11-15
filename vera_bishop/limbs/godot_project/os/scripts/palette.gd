extends RefCounted
## The terminal wire carries palette indices or #rrggbb. The first sixteen
## xterm colours are enough for the baseline; unknown indices fall back rather
## than pretending to be a full 256-colour renderer.

const BASE := [
	Color8(10, 7, 16),
	Color8(193, 84, 84),
	Color8(111, 168, 112),
	Color8(197, 166, 99),
	Color8(105, 135, 190),
	Color8(166, 112, 175),
	Color8(101, 174, 176),
	Color8(210, 204, 218),
	Color8(92, 85, 105),
	Color8(226, 114, 114),
	Color8(139, 201, 139),
	Color8(230, 199, 126),
	Color8(135, 169, 226),
	Color8(206, 150, 216),
	Color8(131, 211, 211),
	Color8(244, 239, 248),
]


static func color_for(value, fallback: Color) -> Color:
	if value == null:
		return fallback
	if value is int or value is float:
		var index := int(value)
		if index >= 0 and index < BASE.size():
			return BASE[index]
		return fallback
	if value is Array and value.size() >= 3:
		return Color8(int(value[0]), int(value[1]), int(value[2]))
	if value is String:
		return Color.from_string(str(value), fallback)
	return fallback
