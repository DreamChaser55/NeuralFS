"""Fit the top-down briefing camera to FSPort's fixed-size map icons."""
import math
from typing import List, Sequence

from common.utils import calculate_briefing_camera_height
from FSIF_to_FS2_Converter.data_models import BriefingIcon


# Regular bitmap dimensions from FSPort 3.7.3 icons.tbl, taking the larger
# dimension where species differ. Camera zoom only affects the icon centers.
ICON_SIZES = {
    "Fighter": (24, 23),
    "Fighter Wing": (50, 46),
    "Cargo": (24, 23),
    "Cargo Wing": (50, 46),
    "Science Cruiser": (55, 40),
    "Science Cruiser Wing": (112, 73),
    "Capital Ship": (97, 29),
    "Planet": (128, 130),
    "Asteroid Field": (117, 123),
    "Waypoint": (23, 26),
    "Support Ship": (35, 22),
    "Freighter (no cargo)": (64, 24),
    "Freighter (has cargo)": (64, 33),
    "Freighter Wing (no cargo)": (130, 49),
    "Freighter Wing (has cargo)": (129, 67),
    "Installation": (130, 91),
    "Bomber": (34, 34),
    "Bomber Wing": (70, 70),
    "Cruiser": (70, 29),
    "Cruiser Wing": (142, 57),
    "Unknown": (128, 128),
    "Unknown Wing": (62, 42),
    "Player Fighter": (24, 23),
    "Player Fighter Wing": (50, 46),
    "Player Bomber": (34, 34),
    "Player Bomber Wing": (70, 70),
    "Small Planet": (24, 24),
    "Transport Wing": (85, 73),
    "Transport": (35, 41),
    "Supercapital Ship": (145, 74),
    "Sentry Gun": (20, 15),
    "Jump Node": (23, 26),
}

# FSO's brief_render_map clips the 640x480 grid to 554x230. The 1024x768
# layout has more room for the same icons. FSO's default briefing zoom
# (0.29375) times PROJ_FOV_FACTOR (80 degrees) gives a 23.5 degree FOV.
MAP_WIDTH = 554
MAP_HEIGHT = 230
FOCAL_LENGTH = MAP_HEIGHT / (2 * math.tan(math.radians(23.5) / 2))
SIDE_MARGIN = 2
LABEL_HEIGHT = 10


def briefing_camera_position(icons: Sequence[BriefingIcon]) -> List[float]:
    """Keep the original framing unless an icon needs more room at an edge."""
    if not icons:
        return [0.0, 2000.0, 0.0]

    xs, _, zs = zip(*(icon.map_position for icon in icons))
    left, right = min(xs), max(xs)
    bottom, top = min(zs), max(zs)
    cx, cz = (left + right) / 2, (bottom + top) / 2
    height = calculate_briefing_camera_height(right - left, top - bottom)

    # Each icon must fit to the left and right of the horizontal midpoint.
    # A label only takes space above its icon, so the vertical fit can be
    # asymmetric. Keep track of the space needed on both sides of each Z.
    extents = []
    for icon in icons:
        x, _, z = icon.map_position
        width, icon_height = ICON_SIZES.get(icon.icon_type, ICON_SIZES["Unknown"])
        room_x = (MAP_WIDTH - width) / 2 - SIDE_MARGIN
        height = max(height, FOCAL_LENGTH * abs(x - cx) / room_x)
        labeled = icon.label or icon.icon_type in {"Player Fighter", "Player Bomber"}
        half_height = icon_height / 2
        extents.append((z, half_height, half_height + (LABEL_HEIGHT if labeled else 0)))

    # The projected separation of any two centers must leave enough pixels
    # for the lower icon's bottom and the upper icon's top. An interior
    # planet can extend farther than a small icon at the edge.
    for lower, below, _ in extents:
        for upper, _, above in extents:
            height = max(height, FOCAL_LENGTH * (upper - lower) / (MAP_HEIGHT - below - above))

    # Use spare space on the opposite side before zooming out further.
    # Stay as close to the original center as the visible extents allow.
    units_per_pixel = height / FOCAL_LENGTH
    min_z = max(z - (MAP_HEIGHT / 2 - above) * units_per_pixel for z, _, above in extents)
    max_z = min(z + (MAP_HEIGHT / 2 - below) * units_per_pixel for z, below, _ in extents)
    cz = min(max_z, max(cz, min_z))

    return [cx, height, cz]
