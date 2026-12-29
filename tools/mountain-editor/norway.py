"""A piece of Norway for the mountain editor.

    python tools/mountain-editor/norway.py 61.3096 12.2154 --name trysil

fetches the ground and the treetops around a place (latitude and longitude, as
a map on the web gives them) from Kartverket, the Norwegian mapping authority,
and writes <name>-ground.tif and <name>-top.tif. Open both with "Real
mountain..." in the editor. --size is the side of the square in metres, 1600
unless said otherwise and at most 4000.

The files at Kartverket are of about 1 GB, 15 x 15 km each; only the parts that
are needed are read, some 10 to 40 MB. The heights are the national height
model at 1 m (DTM1 and DOM1), free to use if Kartverket is named: a mountain
made of them carries "© Kartverket".
"""
import argparse
import math
import re
import struct
import sys
import urllib.error
import urllib.request
from array import array
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FILES = "https://nedlasting.geonorge.no/hoydedata/%s/33-%d-%d.tif"
SIDE, NONE, EPSG = 15000, -32767.0, 25833
SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 11: 4, 12: 8}
CODE = {1: "B", 3: "H", 4: "I", 11: "f", 12: "d"}


def utm33(lat, lon):
    """Metres east and north in Norway's grid (EPSG:25833), to a millimetre."""
    a, f = 6378137.0, 1 / 298.257222101
    n = f / (2 - f)
    big = a / (1 + n) * (1 + n ** 2 / 4 + n ** 4 / 64)
    al = (n / 2 - 2 * n ** 2 / 3 + 5 * n ** 3 / 16, 13 * n ** 2 / 48 - 3 * n ** 3 / 5, 61 * n ** 3 / 240)
    p, l, e = math.radians(lat), math.radians(lon - 15), 2 * math.sqrt(n) / (1 + n)
    t = math.sinh(math.atanh(math.sin(p)) - e * math.atanh(e * math.sin(p)))
    x, y = math.atan2(t, math.cos(l)), math.atanh(math.sin(l) / math.sqrt(1 + t * t))
    east = y + sum(c * math.cos(2 * j * x) * math.sinh(2 * j * y) for j, c in enumerate(al, 1))
    north = x + sum(c * math.sin(2 * j * x) * math.cosh(2 * j * y) for j, c in enumerate(al, 1))
    return 500000 + 0.9996 * big * east, 0.9996 * big * north


def lzw(data):
    """TIFF's LZW: high bit first, the codes grow one early."""
    first = [bytes([i]) for i in range(256)] + [b"", b""]
    table, wide, bits, n, old, out = first[:], 9, 0, 0, None, bytearray()
    for b in data:
        bits, n = bits << 8 | b, n + 8
        if n < wide:
            continue
        n -= wide
        code, bits = bits >> n, bits & (1 << n) - 1
        if code == 256:
            table, wide, old = first[:], 9, None
            continue
        if code == 257:
            break
        if old is None:
            s = table[code]
        else:
            s = table[code] if code < len(table) else old + old[:1]
            table.append(old + s[:1])
            size = len(table)
            wide = 9 if size < 511 else 10 if size < 1023 else 11 if size < 2047 else 12
        out += s
        old = s
    return bytes(out)


class Tile:
    """One of Kartverket's files, read a part at a time."""
    def __init__(self, url):
        self.url, self.read = url, 0
        head = self.get(0, 65536)
        if head[:4] != b"II*\0":
            raise ValueError("Kartverket's file is of another kind than this tool knows: " + url)
        at = struct.unpack("<I", head[4:8])[0]
        n = struct.unpack("<H", head[at:at + 2])[0]
        t = {}
        for i in range(n):
            tag, kind, count = struct.unpack("<HHI", head[at + 2 + 12 * i:at + 10 + 12 * i])
            size, v = SIZE.get(kind, 0) * count, head[at + 10 + 12 * i:at + 14 + 12 * i]
            if kind not in CODE:
                continue
            if size > 4:
                o = struct.unpack("<I", v)[0]
                v = head[o:o + size] if o + size <= len(head) else self.get(o, size)
            t[tag] = struct.unpack("<%d%s" % (count, CODE[kind]), v[:size])
        if (t[258], t[259], t.get(317, (1,)), t[339]) != ((32,), (5,), (1,), (3,)):
            raise ValueError("Kartverket's file is packed in another way than this tool knows: " + url)
        self.w, self.h, self.side = t[256][0], t[257][0], t[322][0]
        self.x, self.y, self.at, self.size = round(t[33922][3]), round(t[33922][4]), t[324], t[325]

    def get(self, at, size):
        ask = urllib.request.Request(self.url, headers={"Range": "bytes=%d-%d" % (at, at + size - 1), "User-Agent": "RE-Amped2-mountain-editor"})
        for left in (2, 1, 0):
            try:
                with urllib.request.urlopen(ask, timeout=30) as r:
                    if r.status != 206:
                        raise ValueError("Kartverket's server doesn't give parts of a file")
                    data = r.read()
                self.read += len(data)
                return data
            except urllib.error.HTTPError:
                raise
            except OSError:
                if not left:
                    raise

    def into(self, out, x, y, w, h):
        """Its heights into out, w x h metres with x, y at the top left."""
        c0, r0, c1, r1 = max(0, x - self.x), max(0, self.y - y), min(self.w, x + w - self.x), min(self.h, self.y - y + h)
        if c1 <= c0 or r1 <= r0:
            return
        s, across = self.side, -(-self.w // self.side)
        parts = [(c, r) for r in range(r0 // s, (r1 - 1) // s + 1) for c in range(c0 // s, (c1 - 1) // s + 1)]
        with ThreadPoolExecutor(4) as pool:
            for (c, r), data in zip(parts, pool.map(lambda p: self.get(self.at[p[1] * across + p[0]], self.size[p[1] * across + p[0]]), parts)):
                px = array("f")
                px.frombytes(lzw(data))
                a, b = max(c0, c * s), min(c1, c * s + s)
                for row in range(max(r0, r * s), min(r1, r * s + s)):
                    i, k = (row - self.y + y) * w + a - x + self.x, (row - r * s) * s + a - c * s
                    out[i:i + b - a] = px[k:k + b - a]


def write(path, heights, x, y, w, h):
    tags = [(256, 4, [w]), (257, 4, [h]), (258, 3, [32]), (259, 3, [1]), (262, 3, [1]), (273, 4, [0]), (277, 3, [1]), (278, 4, [h]),
            (279, 4, [4 * w * h]), (339, 3, [3]), (33550, 12, [1, 1, 0]), (33922, 12, [0, 0, 0, x, y, 0]),
            (34735, 3, [1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, EPSG]), (42113, 2, b"-32767\0")]
    end = 8 + 2 + 12 * len(tags) + 4
    rest = b""
    rows = []
    for tag, kind, v in tags:
        d = v if kind == 2 else struct.pack("<%d%s" % (len(v), CODE[kind]), *v)
        if len(d) > 4:
            d, rest = struct.pack("<I", end + len(rest)), rest + d + b"\0" * (len(d) % 2)
        rows.append([tag, kind, len(v), d])
    rows[5][3] = struct.pack("<I", end + len(rest))
    ifd = b"".join(struct.pack("<HHI", *r[:3]) + r[3].ljust(4, b"\0") for r in rows)
    path.write_bytes(b"II*\0" + struct.pack("<IH", 8, len(tags)) + ifd + b"\0" * 4 + rest + heights.tobytes())


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog="The heights: © Kartverket, free to use if it is named.")
    p.add_argument("lat", type=float)
    p.add_argument("lon", type=float)
    p.add_argument("--name", default="norway")
    p.add_argument("--size", type=int, default=1600)
    p.add_argument("--out", type=Path, default=Path("."))
    a = p.parse_args()
    if not (57 < a.lat < 72 and 4 < a.lon < 32):
        p.error("the place has to be in Norway: latitude first, then longitude, such as 61.3096 12.2154")
    if not 400 <= a.size <= 4000:
        p.error("--size has to be from 400 to 4000")
    if not re.fullmatch(r"[\w-]{1,40}", a.name):
        p.error("--name can have letters, numbers, - and _")
    east, north = utm33(a.lat, a.lon)
    x, y, n = round(east - a.size / 2), round(north + a.size / 2), a.size
    # Tile 130-124 begins 350425 m east and 6801005 m north, and each overlaps the next by 10 m.
    tiles = [(i, k) for k in range(math.floor((y - n - 6801005) / SIDE) + 125, math.floor((y - 6801005) / SIDE) + 126)
             for i in range(math.floor((x - 350425) / SIDE) + 130, math.floor((x + n - 350425) / SIDE) + 131)]
    a.out.mkdir(parents=True, exist_ok=True)
    for kind, name in (("DTM1", "ground"), ("DOM1", "top")):
        out, read = array("f", [NONE]) * (n * n), 0
        for i, k in tiles:
            try:
                t = Tile(FILES % (kind, i, k))
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                continue                # the sea, or another country
            t.into(out, x, y, n, n)
            read += t.read
        seen = [v for v in out if v > -1000]
        if not seen:
            print("Kartverket has no heights there.", file=sys.stderr)
            return 1
        path = a.out / ("%s-%s.tif" % (a.name, name))
        write(path, out, x, y, n, n)
        print("%s: %d x %d m, %.0f to %.0f m over the sea, %d%% of it known (%.0f MB read)" % (path, n, n, min(seen), max(seen), 100 * len(seen) // len(out), read / 1e6))
    print("When you share a mountain made of these, it has to say: © Kartverket")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as e:
        sys.exit("The heights couldn't be fetched: %s" % e)
