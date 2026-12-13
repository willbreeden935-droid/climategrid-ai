"""US state outlines for the region map: us-atlas 3.0.1 states-albers-10m (US Census cartographic boundaries, pre-projected
Albers USA, ISC licence) -> SVG path strings, each state tagged with the EIA-930 region that serves most of its load.
States split between regions are assigned to one (approximation, labelled on the map); Alaska and Hawaii are not in EIA-930.
Usage: python pipeline/nation/us_map.py path/to/states-albers-10m.json"""
import json
import os
import sys

STATE_REGION = {
    "Washington": "NW", "Oregon": "NW", "Idaho": "NW", "Montana": "NW", "Wyoming": "NW", "Utah": "NW", "Nevada": "NW", "Colorado": "NW",
    "California": "CAL", "Arizona": "SW", "New Mexico": "SW", "Texas": "TEX",
    "Oklahoma": "CENT", "Kansas": "CENT", "Nebraska": "CENT", "South Dakota": "CENT",
    "North Dakota": "MIDW", "Minnesota": "MIDW", "Iowa": "MIDW", "Wisconsin": "MIDW", "Michigan": "MIDW", "Missouri": "MIDW", "Arkansas": "MIDW",
    "Louisiana": "MIDW", "Mississippi": "MIDW", "Indiana": "MIDW", "Kentucky": "MIDW",
    "Illinois": "MIDA", "Ohio": "MIDA", "Pennsylvania": "MIDA", "New Jersey": "MIDA", "Maryland": "MIDA", "Delaware": "MIDA", "Virginia": "MIDA",
    "West Virginia": "MIDA", "District of Columbia": "MIDA",
    "North Carolina": "CAR", "South Carolina": "CAR", "Georgia": "SE", "Alabama": "SE", "Florida": "FLA", "Tennessee": "TEN", "New York": "NY",
    "Maine": "NE", "New Hampshire": "NE", "Vermont": "NE", "Massachusetts": "NE", "Rhode Island": "NE", "Connecticut": "NE",
    "Alaska": None, "Hawaii": None,
}


def main(src):
    t = json.load(open(src))
    sx, sy = t["transform"]["scale"]
    tx, ty = t["transform"]["translate"]
    arcs = []
    for a in t["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in a:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def ring(idx):
        out = []
        for i in idx:
            pts = arcs[i] if i >= 0 else arcs[~i][::-1]
            out.extend(pts if not out else pts[1:])
        return "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in out) + "Z"
    states = []
    for g in t["objects"]["states"]["geometries"]:
        polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
        d = "".join(ring(r) for poly in polys for r in poly)
        name = g["properties"]["name"]
        states.append({"name": name, "region": STATE_REGION[name], "d": d})
    out = {"source": "us-atlas 3.0.1 states-albers-10m (US Census Bureau cartographic boundaries), ISC licence",
           "viewBox": [0, 0, 975, 610], "states": states}
    dst = os.path.join(os.path.dirname(__file__), "..", "..", "site", "regions", "us_states.json")
    json.dump(out, open(dst, "w"), separators=(",", ":"))
    print(len(states), os.path.getsize(dst))


if __name__ == "__main__":
    main(sys.argv[1])
