RAINBOW = "https://gdz.ru/class-11/english/rainbow-afanasjeva/"

PRESETS = {
    RAINBOW: {
        "subjects": ["английский", "english"],
        "page_map": [
            {"path": [f"Unit {unit}", f"Step {step}"], "start_page": page}
            for unit, pages in enumerate(
                [
                    [6, 9, 14, 18, 23, 28, 33, 37, 42, 45],
                    [51, 56, 61, 65, 71, 76, 81, 86, 89, 92],
                    [97, 102, 105, 109, 114, 121, 125, 129, 133, 137],
                    [142, 147, 151, 156, 160, 164, 168, 172, 176, 180],
                ],
                1,
            )
            for step, page in enumerate(pages, 1)
        ],
    },
}
