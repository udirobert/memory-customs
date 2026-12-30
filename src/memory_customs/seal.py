"""Deterministic customs seals derived from receipt hashes.

The seal is a visual fingerprint, not a replacement for cryptographic
verification: the same seed always draws the same mark, and the receipt hash
remains the thing that actually verifies. Keeping the drawing algorithm tiny
and hex-based lets the Python renderer, the social card, and the browser
receipt exporter draw the identical seal without a network call.
"""

from __future__ import annotations

import hashlib
import math
import re
import struct
import zlib
from functools import lru_cache

_HEX_RE = re.compile(r"[^0-9a-fA-F]")
_MIN_SEED = 8
_CELL_SIZE = 6.2
_CELL_GAP = 1.2
_ORIGIN = (100 - (_CELL_SIZE * 5 + _CELL_GAP * 4)) / 2


def seal_hex(seed: str | None) -> str:
    """Normalize any seed to lowercase hex long enough to draw from."""
    raw = str(seed or "")
    if raw.lower().startswith("sha256:"):
        raw = raw.split(":", 1)[1]
    hex_seed = _HEX_RE.sub("", raw).lower()
    if len(hex_seed) < _MIN_SEED:
        hex_seed = hashlib.sha256(str(seed or "").encode()).hexdigest()
    return hex_seed


def seal_key(seed: str | None) -> str:
    """Stable, URL-safe key for `/seal/{key}.svg` and receipt links."""
    return seal_hex(seed)


def _seal_cells(hex_seed: str) -> list[tuple[int, int]]:
    cells: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    for row in range(5):
        for col in range(3):
            ch = hex_seed[(row * 3 + col) % len(hex_seed)]
            if int(ch, 16) % 2 == 0:
                for x_col in (col, 4 - col):
                    if (x_col, row) in seen:
                        continue
                    seen.add((x_col, row))
                    cells.append((x_col, row))
    if not cells:
        cells.append((2, 2))
    return cells


def _seal_params(hex_seed: str) -> tuple[list[tuple[int, int]], float, int, int]:
    cells = _seal_cells(hex_seed)
    rotation = (int(hex_seed[15 % len(hex_seed)], 16) - 8) * 1.35
    dash = 3 + int(hex_seed[16 % len(hex_seed)], 16) % 4
    gap_len = 2 + int(hex_seed[17 % len(hex_seed)], 16) % 3
    return cells, rotation, dash, gap_len


def seal_svg(seed: str | None, *, size: int = 96, title: bool = False) -> str:
    """Return a self-contained SVG seal for the given hash or receipt id."""
    h = seal_hex(seed)
    cells, rotation, dash, gap_len = _seal_params(h)
    rects: list[str] = []
    for col, row in cells:
        x = _ORIGIN + col * (_CELL_SIZE + _CELL_GAP)
        y = _ORIGIN + row * (_CELL_SIZE + _CELL_GAP)
        rects.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{_CELL_SIZE}" '
            f'height="{_CELL_SIZE}" rx="1.1" fill="#d4a24e"/>'
        )
    title_el = "<title>Memory Customs seal derived from the receipt hash</title>" if title else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" '
        f'width="{size}" height="{size}" role="img" aria-label="Memory Customs seal">'
        f"{title_el}"
        '<circle cx="50" cy="50" r="47" fill="#1b1814" stroke="#d4a24e" stroke-width="3"/>'
        '<circle cx="50" cy="50" r="41" fill="none" stroke="#d4a24e" stroke-width="1.2" '
        f'opacity=".55" stroke-dasharray="{dash} {gap_len}"/>'
        f'<g transform="rotate({rotation:.2f} 50 50)">'
        '<rect x="25.5" y="25.5" width="49" height="49" rx="4" fill="#141210" '
        'stroke="#d4a24e" stroke-width="1" opacity=".55"/>'
        f'{"".join(rects)}'
        "</g>"
        "</svg>"
    )


# ── dependency-free PNG share card (1200x630) ─────────────────────────────


def _fill_span(buf: bytearray, width: int, y: int, x0: int, x1: int, color: bytes) -> None:
    if y < 0 or x0 >= x1:
        return
    start = (y * width + max(0, x0)) * 3
    end = (y * width + x1) * 3
    buf[start:end] = color * (x1 - max(0, x0))


def _fill_circle(
    buf: bytearray, width: int, height: int, cx: int, cy: int, radius: int, color: bytes
) -> None:
    r2 = radius * radius
    for y in range(max(0, cy - radius), min(height, cy + radius + 1)):
        dy = y - cy
        span = math.isqrt(max(0, r2 - dy * dy))
        _fill_span(buf, width, y, cx - span, cx + span + 1, color)


def _fill_rect(
    buf: bytearray,
    width: int,
    height: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: bytes,
) -> None:
    x0, x1 = max(0, x0), min(width, x1)
    for y in range(max(0, y0), min(height, y1)):
        _fill_span(buf, width, y, x0, x1, color)


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


# 5x7 pixel font: each row is a 5-bit mask, MSB on the left. Keeping the
# alphabet here makes the share card dependency-free and deterministic.
_FONT: dict[str, tuple[int, ...]] = {
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E),
    "D": (0x1E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1E),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F),
    "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0E),
    "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x1F),
    "J": (0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11),
    "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11),
    "N": (0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D),
    "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E),
    "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11),
    "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04),
    "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F),
    "3": (0x1E, 0x01, 0x01, 0x0E, 0x01, 0x01, 0x1E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    " ": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    "-": (0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00),
    ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x06, 0x06),
    ",": (0x00, 0x00, 0x00, 0x00, 0x06, 0x04, 0x08),
    ":": (0x00, 0x00, 0x06, 0x00, 0x06, 0x00, 0x00),
    "/": (0x01, 0x02, 0x02, 0x04, 0x08, 0x08, 0x10),
    "'": (0x04, 0x04, 0x08, 0x00, 0x00, 0x00, 0x00),
    '"': (0x0A, 0x0A, 0x0A, 0x00, 0x00, 0x00, 0x00),
    "?": (0x0E, 0x11, 0x01, 0x02, 0x04, 0x00, 0x04),
    "!": (0x04, 0x04, 0x04, 0x04, 0x04, 0x00, 0x04),
    "&": (0x0C, 0x12, 0x14, 0x08, 0x15, 0x12, 0x0D),
    "(": (0x02, 0x04, 0x08, 0x08, 0x08, 0x04, 0x02),
    ")": (0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08),
    "+": (0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00),
    "=": (0x00, 0x00, 0x1F, 0x00, 0x1F, 0x00, 0x00),
    "%": (0x18, 0x19, 0x02, 0x04, 0x08, 0x13, 0x03),
}


def _card_text(value: str | None) -> str:
    """Uppercase and normalize a claim to the share card's pixel alphabet."""
    text = str(value or "").upper()
    for old, new in (
        ("—", "-"),
        ("–", "-"),
        ("−", "-"),
        ("’", "'"),
        ("‘", "'"),
        ("“", '"'),
        ("”", '"'),
        ("·", "-"),
        ("•", "-"),
        ("…", "..."),
    ):
        text = text.replace(old, new)
    return "".join(ch if ch in _FONT else "?" for ch in text if ch.isprintable())


def _text_width(text: str, scale: int) -> int:
    return max(0, len(text) * 6 * scale - scale)


def _wrap_text(text: str, scale: int, max_width: int, max_lines: int = 3) -> list[str]:
    words = _card_text(text).split()
    if not words:
        return []
    lines: list[str] = []
    current = ""
    for word in words:
        while _text_width(word, scale) > max_width:
            word = word[:-1]
        if not word:
            continue
        candidate = word if not current else f"{current} {word}"
        if current and _text_width(candidate, scale) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and _text_width(last + "...", scale) > max_width:
            last = last[:-1].rstrip()
        lines[-1] = last + "..."
    return lines


def _draw_text(
    buf: bytearray,
    width: int,
    height: int,
    x: int,
    y: int,
    text: str,
    scale: int,
    color: bytes,
) -> None:
    cursor = x
    for ch in _card_text(text):
        glyph = _FONT.get(ch, _FONT["?"])
        for row, bits in enumerate(glyph):
            for col in range(5):
                if bits & (1 << (4 - col)):
                    _fill_rect(
                        buf,
                        width,
                        height,
                        cursor + col * scale,
                        y + row * scale,
                        cursor + (col + 1) * scale,
                        y + (row + 1) * scale,
                        color,
                    )
        cursor += 6 * scale


@lru_cache(maxsize=64)
def seal_badge_png(
    seed: str | None, claim: str | None = None, status: str = "active"
) -> bytes:
    """A 1200x630 social card: deterministic seal plus receipt typography.

    The claim is only rendered when the caller passes one (active, verified
    receipts); forgotten, superseded, expired, or unverifiable receipts get a
    status-only card so the share image never leaks withheld text.
    """
    width, height = 1200, 630
    bg = bytes((20, 18, 16))
    ink = bytes((27, 24, 20))
    gold = bytes((212, 162, 78))
    cream = bytes((243, 235, 219))
    dim = bytes((155, 141, 117))
    buf = bytearray(bg * (width * height))

    # gold top rule and striped border tape along the bottom
    _fill_rect(buf, width, height, 0, 0, width, 18, gold)
    for x in range(0, width, 28):
        if (x // 14) % 2 == 0:
            _fill_rect(buf, width, height, x, height - 12, min(x + 14, width), height, gold)

    # seal on the left; the right side carries the receipt typography
    cx, cy = 300, height // 2 + 8
    _fill_circle(buf, width, height, cx, cy, 194, gold)
    _fill_circle(buf, width, height, cx, cy, 181, ink)
    for i in range(36):
        angle = (i / 36) * math.tau
        px = cx + int(math.cos(angle) * 162)
        py = cy + int(math.sin(angle) * 162)
        _fill_circle(buf, width, height, px, py, 4, gold)

    h = seal_hex(seed)
    cells, _, _, _ = _seal_params(h)
    seal_scale = 3.9
    for col, row in cells:
        ux = _ORIGIN + col * (_CELL_SIZE + _CELL_GAP)
        uy = _ORIGIN + row * (_CELL_SIZE + _CELL_GAP)
        x0 = cx + int(round((ux - 50) * seal_scale))
        y0 = cy + int(round((uy - 50) * seal_scale))
        size = int(round(_CELL_SIZE * seal_scale))
        _fill_rect(buf, width, height, x0, y0, x0 + size, y0 + size, gold)

    text_x = 560
    max_text_w = 1090 - text_x
    active_claim = bool(claim and status == "active")
    kicker = (
        "MEMORY CUSTOMS  /  VERIFIED RECEIPT"
        if active_claim
        else "MEMORY CUSTOMS  /  RECEIPT RECORD"
    )
    title = "OWNER-APPROVED MEMORY" if active_claim else f"CLAIM WITHHELD · {status.upper()}"
    _draw_text(buf, width, height, text_x, 152, kicker, 2, gold)
    _draw_text(buf, width, height, text_x, 212, title[:29], 3, gold)
    _fill_rect(buf, width, height, text_x, 264, 1090, 267, gold)

    lines = _wrap_text(claim, 4, max_text_w, 3) if active_claim else [f"STATUS: {status.upper()}"]
    line_y = 316
    for line in lines:
        _draw_text(buf, width, height, text_x, line_y, line, 4, cream)
        line_y += 50

    _draw_text(buf, width, height, text_x, 502, "HASH-CHAINED RECEIPT", 2, dim)
    _draw_text(buf, width, height, text_x, 540, f"HASH {h[:16].upper()}", 2, dim)

    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw.extend(buf[y * stride : (y + 1) * stride])
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 8))
        + _png_chunk(b"IEND", b"")
    )
