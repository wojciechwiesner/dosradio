"""The still video frame for a YouTube restream: station art, now-playing text, approved chat message.

The local and server ffmpeg builds may lack ``drawtext`` (no freetype), so the text is drawn with
Pillow into a PNG. ffmpeg reads it with ``-f image2 -loop 1``, which re-opens the file for every
frame; the file is replaced atomically (write temp, rename) so ffmpeg never sees half a PNG.
"""
from __future__ import annotations

import os
import textwrap
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from .config import BRAND_NAME
from .og_card import ACCENT, BG, FONT_BOLD, FONT_REG, MUTED, SOFT, WHITE, _font, shorten

FRAME_W, FRAME_H = 1280, 720
MARGIN = 80
LIVE_BADGE = "NA ŻYWO"
CHAT_LABEL = "Z czatu YouTube"
COMMENT_WRAP = 46
COMMENT_MAX_LINES = 3
TAGLINE_MAX = 90
TITLE_MAX = 60
ART_SIZE = 260
ART_RADIUS = 28
PANEL_FILL = (22, 22, 32)


@dataclass(frozen=True)
class FrameInfo:
    station_name: str
    tagline: str = ""
    host_name: str = ""
    now_playing: str = ""
    comment_nick: str = ""
    comment_text: str = ""
    art_path: str = ""          # optional station artwork (PNG/JPG), drawn top-right


def _draw_art(img: Image.Image, art_path: str) -> None:
    if not art_path or not Path(art_path).is_file():
        return
    try:
        art = Image.open(art_path).convert("RGB").resize((ART_SIZE, ART_SIZE))
    except Exception:
        return
    mask = Image.new("L", (ART_SIZE, ART_SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, ART_SIZE, ART_SIZE), radius=ART_RADIUS, fill=255)
    img.paste(art, (FRAME_W - MARGIN - ART_SIZE, MARGIN), mask)


def _draw_header(draw: ImageDraw.ImageDraw, info: FrameInfo) -> int:
    badge_font = _font(FONT_BOLD, 26)
    badge_w = int(draw.textlength(LIVE_BADGE, font=badge_font)) + 36
    draw.rounded_rectangle((MARGIN, MARGIN, MARGIN + badge_w, MARGIN + 46), radius=12, fill=ACCENT)
    draw.text((MARGIN + 18, MARGIN + 8), LIVE_BADGE, font=badge_font, fill=(10, 10, 14))
    draw.text((MARGIN + badge_w + 20, MARGIN + 6), BRAND_NAME, font=_font(FONT_BOLD, 32), fill=WHITE)
    y = MARGIN + 90
    draw.text((MARGIN, y), shorten(info.station_name, TITLE_MAX), font=_font(FONT_BOLD, 64), fill=WHITE)
    y += 86
    if info.tagline:
        draw.text((MARGIN, y), shorten(info.tagline, TAGLINE_MAX), font=_font(FONT_REG, 30), fill=SOFT)
        y += 48
    meta = " · ".join(part for part in (f"Prowadzi: {info.host_name}" if info.host_name else "",
                                         shorten(info.now_playing, TITLE_MAX)) if part)
    if meta:
        draw.text((MARGIN, y), meta, font=_font(FONT_REG, 28), fill=MUTED)
        y += 44
    return y


def _draw_comment(draw: ImageDraw.ImageDraw, info: FrameInfo) -> None:
    if not info.comment_text:
        return
    lines = textwrap.wrap(info.comment_text, width=COMMENT_WRAP)[:COMMENT_MAX_LINES]
    top = FRAME_H - MARGIN - 70 - len(lines) * 44
    draw.rounded_rectangle((MARGIN - 24, top - 20, FRAME_W - MARGIN + 24, FRAME_H - MARGIN + 10),
                           radius=24, fill=PANEL_FILL, outline=ACCENT, width=2)
    draw.text((MARGIN, top), f"{CHAT_LABEL} · {shorten(info.comment_nick, 32)}", font=_font(FONT_BOLD, 26), fill=ACCENT)
    y = top + 46
    for line in lines:
        draw.text((MARGIN, y), line, font=_font(FONT_REG, 34), fill=WHITE)
        y += 44


def render_frame(info: FrameInfo) -> Image.Image:
    img = Image.new("RGB", (FRAME_W, FRAME_H), BG)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((28, 28, FRAME_W - 28, FRAME_H - 28), radius=32, outline=(40, 40, 56), width=2)
    _draw_art(img, info.art_path)
    _draw_header(draw, info)
    _draw_comment(draw, info)
    return img


def write_frame(info: FrameInfo, path: Path) -> Path:
    """Render and replace ``path`` atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.stem}.tmp.png")
    render_frame(info).save(tmp, format="PNG")
    os.replace(tmp, path)
    return path
