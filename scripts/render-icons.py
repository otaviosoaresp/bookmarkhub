#!/usr/bin/env python3

import math
from pathlib import Path
from typing import Tuple

from PIL import Image, ImageDraw


CANVAS_BASE = 128
OUTPUT_SIZES = (16, 48, 128)
RENDER_SCALE = 4

PURPLE = (124, 58, 237, 255)
INDIGO = (79, 70, 229, 255)
AMBER = (251, 191, 36, 255)
WHITE = (255, 255, 255, 255)


def linear_gradient_color(t: float, start: Tuple[int, int, int, int], end: Tuple[int, int, int, int]) -> Tuple[int, int, int, int]:
    return tuple(int(start[i] + (end[i] - start[i]) * t) for i in range(4))


def draw_rounded_gradient_bg(canvas: Image.Image, size: int, radius: int) -> None:
    mask: Image.Image = Image.new("L", (size, size), 0)
    mask_draw: ImageDraw.ImageDraw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)

    gradient: Image.Image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gradient_draw: ImageDraw.ImageDraw = ImageDraw.Draw(gradient)
    diagonal: float = math.sqrt(2) * size
    for y in range(size):
        for x in range(size):
            t: float = (x + y) / (2 * size)
            color = linear_gradient_color(t, INDIGO, PURPLE)
            gradient_draw.point((x, y), fill=color)

    canvas.paste(gradient, (0, 0), mask)


def draw_bookmark_ribbon(draw: ImageDraw.ImageDraw, size: int) -> None:
    s: float = size / CANVAS_BASE
    left: float = 40 * s
    right: float = 88 * s
    top: float = 30 * s
    bottom: float = 96 * s
    notch_y: float = 78 * s
    mid_x: float = (left + right) / 2

    polygon = [
        (left, top),
        (right, top),
        (right, bottom),
        (mid_x, notch_y),
        (left, bottom),
    ]
    draw.polygon(polygon, fill=WHITE)


def draw_sync_arrow(draw: ImageDraw.ImageDraw, size: int, start_angle: float, end_angle: float, arrow_tip: Tuple[float, float], arrow_base_a: Tuple[float, float], arrow_base_b: Tuple[float, float]) -> None:
    s: float = size / CANVAS_BASE
    cx: float = 64 * s
    cy: float = 64 * s
    radius: float = 32 * s
    stroke_width: int = max(2, int(round(6 * s)))

    bbox = (cx - radius, cy - radius, cx + radius, cy + radius)
    draw.arc(bbox, start=start_angle, end=end_angle, fill=AMBER, width=stroke_width)

    tip = (arrow_tip[0] * s, arrow_tip[1] * s)
    base_a = (arrow_base_a[0] * s, arrow_base_a[1] * s)
    base_b = (arrow_base_b[0] * s, arrow_base_b[1] * s)
    draw.polygon([tip, base_a, base_b], fill=AMBER)


def draw_sync_arrows(draw: ImageDraw.ImageDraw, size: int) -> None:
    draw_sync_arrow(draw, size, 180, 270, (88, 36), (78, 32), (82, 46))
    draw_sync_arrow(draw, size, 0, 90, (40, 92), (50, 96), (46, 82))


def render_at_size(size: int) -> Image.Image:
    render_size: int = size * RENDER_SCALE
    canvas: Image.Image = Image.new("RGBA", (render_size, render_size), (0, 0, 0, 0))
    radius: int = int(round(24 * render_size / CANVAS_BASE))
    draw_rounded_gradient_bg(canvas, render_size, radius)
    draw: ImageDraw.ImageDraw = ImageDraw.Draw(canvas)
    draw_bookmark_ribbon(draw, render_size)
    draw_sync_arrows(draw, render_size)
    return canvas.resize((size, size), Image.LANCZOS)


def main() -> None:
    icons_dir: Path = Path(__file__).resolve().parent.parent / "extension" / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)
    for size in OUTPUT_SIZES:
        image: Image.Image = render_at_size(size)
        output_path: Path = icons_dir / f"icon{size}.png"
        image.save(output_path, "PNG")
        print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
