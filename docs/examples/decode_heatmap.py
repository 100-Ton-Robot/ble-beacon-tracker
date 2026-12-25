#!/usr/bin/env python3
"""Read one heat map message (docs/heatmap_format.md). Standard library only.

    python3 decode_heatmap.py message.json X Y [AREA]
"""
import base64
import json
import math
import sys


def area_probability(msg, x, y, area):
    """Probability of the cell holding (x, y) in the named area."""
    dx, dy = msg["step"]
    for table in msg["tables"]:
        if table["area"] != area:
            continue
        col = math.floor((x - table["start"][0]) / dx + 0.5)
        row = math.floor((y - table["start"][1]) / dy + 0.5)
        width, height = table["size"]
        if 0 <= col < width and 0 <= row < height:
            byte = base64.b64decode(table["cells"])[row * width + col]
            # A zero byte means "less than half a step", never "impossible".
            return max(byte, 0.5) / 255 * msg["peak"]
    return msg["outside_cell"]


def evidence(msg, x, y, area=None):
    """Score for "this device is at (x, y) in this area": above 0 is better than chance.

    Without an area, the score is for (x, y) in any of them.
    """
    areas = msg["areas"] if area is None else [area]
    probability = sum(area_probability(msg, x, y, name) for name in areas)
    return math.log(probability * msg["grid_cells"] / len(areas))


if __name__ == "__main__":
    with open(sys.argv[1]) as handle:
        message = json.load(handle)
    point = [float(value) for value in sys.argv[2:4]]
    print(f"evidence {evidence(message, *point, *sys.argv[4:5]):+.2f}")
