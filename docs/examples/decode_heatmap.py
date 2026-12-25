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
    col = math.floor((x - msg["start"][0]) / msg["step"][0] + 0.5)
    row = math.floor((y - msg["start"][1]) / msg["step"][1] + 0.5)
    width, height = msg["size"]
    if not (0 <= col < width and 0 <= row < height):
        return msg["outside_cell"]
    byte = base64.b64decode(msg["cells"])[row * width + col]
    # A zero byte means "less than half a step", never "impossible".
    return max(byte, 0.5) / 255 * msg["peak"]


def evidence(msg, x, y):
    """Score for "this device is at (x, y)": above 0 is better than chance."""
    return math.log(cell_probability(msg, x, y) * msg["grid_cells"])


if __name__ == "__main__":
    with open(sys.argv[1]) as handle:
        message = json.load(handle)
    px, py = float(sys.argv[2]), float(sys.argv[3])
    print(f"probability {cell_probability(message, px, py):.6f}")
    print(f"evidence    {evidence(message, px, py):+.2f}")
