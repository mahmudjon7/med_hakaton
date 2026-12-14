"""Ilova ikonkalari (PNG) — Pillow'siz: rangli fon + oq "+" belgisi. Telefon PWA o'rnatishi PNG talab qiladi."""
import functools
import struct
import zlib

COLORS = {"panel": (15, 123, 108), "103": (179, 38, 30)}


@functools.lru_cache(maxsize=8)
def app_icon(kind, size):
    bg = COLORS.get(kind, COLORS["panel"])
    arm, half = size * 0.13, size * 0.30          # "+" yo'g'onligi va uzunligi
    c = size / 2
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            plus = (abs(x - c) <= arm and abs(y - c) <= half) or (abs(y - c) <= arm and abs(x - c) <= half)
            row += bytes((255, 255, 255) if plus else bg)
        rows.append(bytes(row))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))
