#!/usr/bin/env python3
"""Read one heat map message (docs/heatmap_format.md). Standard library only.

    python3 decode_heatmap.py message.json X Y [Z]
"""
import base64
import json
import math
import sys


def layer_probability(msg, x, y, z):
    """Probability of the cell holding (x, y) in the layer at height z."""
    dx, dy = msg["step"]
    for table in msg["tables"]:
        if table["z"] != z:
            continue
        col = math.floor((x - table["start"][0]) / dx + 0.5)
        row = math.floor((y - table["start"][1]) / dy + 0.5)
        width, height = table["size"]
        if 0 <= col < width and 0 <= row < height:
            byte = base64.b64decode(table["cells"])[row * width + col]
            # A zero byte means "less than half a step", never "impossible".
            return max(byte, 0.5) / 255 * msg["peak"]
    return msg["outside_cell"]


def evidence(msg, x, y, z=None):
    """Score for "this device is at (x, y, z)": above 0 is better than chance.

    Without z, the score is for (x, y) at any height.
    """
    if z is None:
        layers = msg["layers"]
    else:
        layers = [min(msg["layers"], key=lambda layer: abs(layer - z))]
    probability = sum(layer_probability(msg, x, y, layer) for layer in layers)
    return math.log(probability * msg["grid_cells"] / len(layers))


if __name__ == "__main__":
    with open(sys.argv[1]) as handle:
        message = json.load(handle)
    point = [float(value) for value in sys.argv[2:5]]
    print(f"evidence {evidence(message, *point):+.2f}")
