"""Render the original reference icons using simple geometric primitives."""
from pathlib import Path
import struct
import zlib

ROOT = Path(__file__).resolve().parents[1]
SIZE, SCALE = 128, 3
WHITE = (255, 255, 255)


def paint(name, start, end, accent):
    # Draw on a 64-unit square, then average subpixels at the export size.
    n = SIZE * SCALE
    pixels = [[None] * n for _ in range(n)]

    def shape(rect, test, color):
        a, b, c, d = [round(t * n / 64) for t in rect]
        for j in range(max(0, b), min(d, n)):
            y = (j + 0.5) * 64 / n
            for i in range(max(0, a), min(c, n)):
                x = (i + 0.5) * 64 / n
                if test(x, y):
                    pixels[j][i] = color(x, y) if callable(color) else color

    def rect(a, b, c, d, r, color):
        def inside(x, y):
            return max(a+r-x, x-c+r, 0)**2 + max(b+r-y, y-d+r, 0)**2 <= r*r
        shape((a, b, c, d), inside, color)

    def circle(x, y, r, color):
        rect(x-r, y-r, x+r, y+r, r, color)

    def line(x, y, u, v, r, color):
        a, b = u-x, v-y

        def inside(s, t):
            k = min(1, max(0, ((s-x)*a + (t-y)*b)/(a*a+b*b)))
            return (s-x-k*a)**2 + (t-y-k*b)**2 <= r*r
        shape((min(x, u)-r, min(y, v)-r, max(x, u)+r, max(y, v)+r), inside, color)

    def gradient(x, y):
        k = (x + y*2) / 192
        return tuple(round(a*(1-k) + b*k) for a, b in zip(start, end))

    rect(0, 0, 64, 64, 15, gradient)
    if name == "ai-flow":
        line(18, 21, 18, 42, 2.7, WHITE)
        line(18, 36, 30, 36, 2.7, WHITE)
        shape((28, 20, 50, 39), lambda x,y: x >= 30 and y >= 20
              and abs(((x-30)**2 + (y-20)**2)**0.5-16) <= 2.7, WHITE)
        for x, y, ink in ((18,15, WHITE), (18,49, WHITE), (46,15, accent)):
            circle(x, y, 8.5, ink)
            circle(x, y, 3.5, gradient)
    elif name == "free-vpn":
        circle(32, 32, 21, WHITE)
        circle(32, 32, 17.5, gradient)
        for a, b in [((14, 32), (29, 23)), ((29, 23), (36, 41)), ((36, 41), (50, 30))]:
            line(*a, *b, 1.65, WHITE)
        for x, y in [(14, 32), (29, 23), (36, 41)]:
            circle(x, y, 4.3, WHITE)
        circle(50, 30, 8, gradient)
        circle(50, 30, 5.5, accent)
    elif name == "news":
        rect(37, 21, 54, 50, 5, accent)
        rect(37, 19, 49, 47, 2, gradient)
        rect(10, 14, 46, 50, 4, WHITE)
        rect(16, 21, 40, 25, 1.5, end)
        rect(16, 30, 26, 43, 1, start)
        for y in (30, 35, 40):
            rect(30, y, 40, y+3, 1, end)
    else:
        rect(13, 12, 44, 53, 4, WHITE)
        for y, x in ((20, 36), (27, 32), (34, 26)):
            rect(19, y, x, y+3.5, 1.5, end)
        line(31, 46, 50, 27, 7, gradient)
        line(31, 46, 50, 27, 4, accent)
        line(45, 27, 50, 32, 1.4, end)
        circle(26, 51, 2, end)

    raw = bytearray()
    for j in range(0, n, SCALE):
        raw.append(0)
        for i in range(0, n, SCALE):
            points = [p for row in pixels[j:j+SCALE] for p in row[i:i+SCALE] if p]
            raw.extend((round(sum(ch)/len(ch)) for ch in zip(*points)) if points else (0, 0, 0))
            raw.append(round(255*len(points)/SCALE**2))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind+data))

    head = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    (ROOT / "plugins" / name / "icon.png").write_bytes(png)


def flow():
    paint("ai-flow", (13, 150, 123), (4, 83, 83), (196, 245, 151))


if __name__ == "__main__":
    flow()
    paint("free-vpn", (19, 160, 147), (7, 77, 101), (187, 254, 115))
    paint("news", (251, 158, 75), (185, 53, 47), (255, 218, 136))
    paint("brief-lab", (123, 102, 225), (61, 47, 138), (255, 217, 102))
