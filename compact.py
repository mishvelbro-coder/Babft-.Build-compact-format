"""Reference parser for the BABFT Compact format (#Ver:2). Python 3.8+, no dependencies."""

import json
import math
import sys
from urllib.parse import unquote

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
TRANSPARENCY = (0.0, 0.25, 0.5, 0.75, 1.0)
BINDS = {"F": "BindFire", "U": "BindUp", "D": "BindDown", "L": "BindLeft", "R": "BindRight"}
WALLS = "/\\[](){}@"


def decode_state(ch):
    """-> (anchored, can_collide, cast_shadow, transparency)"""
    i = ALPHABET.index(ch)
    if i >= 40:
        raise ValueError(f"bad state code {ch!r}")
    return bool(i // 20), bool(i // 10 % 2), bool(i // 5 % 2), TRANSPARENCY[i % 5]


def rotation_matrix(rx, ry, rz):
    """R = Rz * Ry * Rx (degrees) -> 9 numbers, row-major."""
    cx, sx = math.cos(math.radians(rx)), math.sin(math.radians(rx))
    cy, sy = math.cos(math.radians(ry)), math.sin(math.radians(ry))
    cz, sz = math.cos(math.radians(rz)), math.sin(math.radians(rz))
    return [cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx,
            sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx,
            -sy, cy * sx, cy * cx]


def _typed(token):
    if token in ("T", "F"):
        return token == "T"
    for cast in (int, float):
        try:
            return cast(token)
        except ValueError:
            pass
    if token.startswith("~"):
        return json.loads(unquote(token[1:]))
    return unquote(token)


def _mvalues(text, schema):
    if text.startswith("!"):
        out = {}
        for token in text[1:].split(","):
            key, sep, value = token.partition(":")
            if not sep:
                raise ValueError(f"expected key:value, got {token!r}")
            out[unquote(key)] = _typed(value)
        return out
    if schema is None:
        raise ValueError("values without schema")
    keys, packed = schema
    if packed:
        if len(text) != len(keys) or set(text) - {"0", "1"}:
            raise ValueError(f"expected {len(keys)} digits 0/1, got {text!r}")
        return {k: c == "1" for k, c in zip(keys, text)}
    values = text.split(",")
    if len(values) != len(keys):
        raise ValueError(f"expected {len(keys)} values, got {len(values)}")
    return {k: _typed(v) for k, v in zip(keys, values)}


def _binds(text):
    out = []
    for group in text.split(";"):
        if not group or (group[0] != "<" and group[0] not in BINDS):
            raise ValueError(f"bad link group {group!r}")
        if group.startswith("<"):
            name, _, sources = group[1:].partition(">")
        else:
            name, sources = BINDS[group[0]], group[1:]
        for item in sources.split(","):
            src, _, key = item.partition(":")
            out.append([int(src), name, int(key) if key else -1])
    return out


class _Refs:
    """Back-references: '30a' defines marker a = 30, a lone 'a' repeats it."""

    def __init__(self):
        self.component, self.vector = {}, {}

    def read(self, text, field, default):
        if len(text) == 1 and text.isalpha() and (field, text) in self.vector:
            return list(self.vector[field, text])
        if "," not in text:
            raise ValueError(f"unknown vector reference {text!r}")
        out = []
        for token in text.split(","):
            if len(token) == 1 and token.isalpha():
                out.append(self.component[token])
            elif token and token[-1].isalpha():
                self.component[token[-1]] = float(token[:-1])
                out.append(float(token[:-1]))
            else:
                out.append(float(token) if token else default)
        if text[-1].isalpha():
            self.vector[field, text[-1]] = list(out)
        return out


def parse(data):
    """Compact text -> list of block dicts (file order, ID = 1-based index)."""
    header, body, schema = {}, [], {}
    for line in data.lstrip("\ufeff").splitlines():
        line = line.strip()
        if line.startswith("#"):
            key, _, value = line[1:].partition(":")
            header[key] = value
        else:
            body.append(line)
    if header.get("Ver") != "2":
        raise ValueError("only #Ver:2 is supported")
    types = header["BlockTypes"].split(",")
    default_state = header["DefaultState"]
    default_color = header["DefaultColor"]
    codes = dict(p.split("=", 1) for p in header.get("ColorCodes", "").split(",") if p)
    for part in filter(None, header.get("MSchema", "").split(";")):
        tid, _, keys = part.partition("=")
        schema[int(tid)] = ([unquote(k) for k in keys.lstrip("*").split(",")], keys.startswith("*"))
    delta = header.get("PosMode") == "D"

    refs, previous, blocks = _Refs(), [0.0, 0.0, 0.0], []
    for number, raw in enumerate(filter(None, "".join(body).split("_")), 1):
        try:
            # tails first: ']' binds, then '@' values (both are escaped inside strings)
            head, _, binds = raw.partition("]")
            head, has_values, values = head.partition("@")
            type_text, _, rest = head.partition("/")
            tid = int(type_text)

            # split the rest into (marker, text); the first chunk is the position
            fields, mark, start = {}, "/", 0
            for i, ch in enumerate(rest):
                if ch in WALLS:
                    fields[mark], mark, start = rest[start:i], ch, i + 1
            fields[mark] = rest[start:]

            pos = refs.read(fields["/"], "pos", 0.0)
            if delta:
                pos = previous = [round(a + b, 6) for a, b in zip(previous, pos)]
            rot = refs.read(fields["\\"], "rot", 0.0) if "\\" in fields else [0.0, 0.0, 0.0]
            size = refs.read(fields["["], "size", 2.0) if "[" in fields else [2.0, 2.0, 2.0]
            anchored, collide, shadow, transparency = decode_state(fields.get("(", default_state))
            color = fields.get("{", default_color)

            block = {
                "ID": len(blocks) + 1,
                "Type": types[tid],
                "Position": pos,
                "Rotation": rot,
                "CFrame": pos + rotation_matrix(*rot),
                "Size": size,
                "Color": codes.get(color, color),
                "Anchored": anchored,
                "CanCollide": collide,
                "CastShadow": shadow,
                "Transparency": float(fields["}"]) if "}" in fields else transparency,
            }
            if ")" in fields:
                block["Density"] = float(fields[")"])
            if has_values:
                block["MValues"] = _mvalues(values, schema.get(tid))
            if binds:
                block["Binds"] = _binds(binds)
            blocks.append(block)
        except (ValueError, KeyError, IndexError) as error:
            raise ValueError(f"block {number}: {error}") from error
    return blocks


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        print(json.dumps(parse(f.read()), ensure_ascii=False, indent=1))
