#!/usr/bin/env python3
"""Read one heat map message (docs/heatmap_format.md). Standard library only.

    python3 decode_heatmap.py message.json X Y
"""
import base64
import json
import math
import sys


def cell_probability(msg, x, y):
    """Probability of the cell holding (x, y), in the message's coordinates."""
    dx, dy = msg["step"]
    for table in msg["tables"]:
        col = math.floor((x - table["start"][0]) / dx + 0.5)
        row = math.floor((y - table["start"][1]) / dy + 0.5)
        width, height = table["size"]
        if 0 <= col < width and 0 <= row < height:
            byte = base64.b64decode(table["cells"])[row * width + col]
            # A zero byte means "less than half a step", never "impossible".
            return max(byte, 0.5) / 255 * msg["peak"]
    return msg["outside_cell"]


def evidence(msg, x, y):
    """Score for "this device is at (x, y)": above 0 is better than chance."""
    return math.log(cell_probability(msg, x, y) * msg["grid_cells"])


if __name__ == "__main__":
    with open(sys.argv[1]) as handle:
        message = json.load(handle)
    px, py = float(sys.argv[2]), float(sys.argv[3])
    print(f"probability {cell_probability(message, px, py):.6f}")
    print(f"evidence    {evidence(message, px, py):+.2f}")
