#!/usr/bin/env python3
"""Convert a BMP image to a GOAL card-image file for the deckbuilder HUD.

Reads a BMP (or any Pillow-supported format), scales to the HUD card slot
dimensions (28x43 by default), and outputs a .gc file with a static uint32
pixel array in #xAABBGGRR format (matching GOAL's rgba struct byte order).

Usage:
    python scripts/bmp-to-card.py <input-image> <card-name> [--width 28] [--height 43]

Examples:
    python scripts/bmp-to-card.py custom_assets/jak1/img/JAK_JUMPCARD.bmp jump
    python scripts/bmp-to-card.py custom_assets/jak1/img/DOUBJUMP.bmp double-jump --width 56 --height 86

Output goes to: goal_src/jak1/engine/mods/cards/img/card-img-<card-name>.gc
The GOAL symbol will be: *card-img-<card-name>*
"""

import argparse
import os
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("Error: Pillow is required. Install with: pip install Pillow", file=sys.stderr)
    sys.exit(1)

# Project root is one level up from scripts/
PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "goal_src" / "jak1" / "engine" / "mods" / "cards" / "img"

DEFAULT_WIDTH = 28
DEFAULT_HEIGHT = 43


def convert(input_path: str, card_name: str, width: int, height: int) -> str:
    img = Image.open(input_path).convert("RGBA")
    original_size = f"{img.size[0]}x{img.size[1]}"
    img = img.resize((width, height), Image.LANCZOS)

    pixels = list(img.getdata())
    total = width * height

    # Convert to #xAABBGGRR (matches GOAL rgba struct: r=byte0, g=byte1, b=byte2, a=byte3)
    hex_vals = []
    for r, g, b, a in pixels:
        gs_a = 0x80 if a > 128 else (a >> 1)
        val = (gs_a << 24) | (b << 16) | (g << 8) | r
        hex_vals.append(f"#x{val:08x}")

    input_name = os.path.basename(input_path)
    file_name = f"card-img-{card_name}"
    symbol_name = f"*card-img-{card_name}*"

    lines = []
    lines.append(";;-*-Lisp-*-")
    lines.append("(in-package goal)")
    lines.append("")
    lines.append(f";; name: {file_name}.gc")
    lines.append(f";; name in dgo: {file_name}")
    lines.append(";; dgos: GAME")
    lines.append("")
    lines.append(f";; Auto-generated from: {input_name} ({original_size} -> {width}x{height})")
    lines.append(f";; {width}x{height} pixels, {total} total")
    lines.append(";; Pixel format: #xAABBGGRR (matches GOAL rgba struct byte order)")
    lines.append("")
    lines.append(f"(define {symbol_name} (new 'static 'array uint32 {total}")

    for row in range(height):
        row_start = row * width
        row_pixels = hex_vals[row_start:row_start + width]
        for chunk_start in range(0, len(row_pixels), 8):
            chunk = row_pixels[chunk_start:chunk_start + 8]
            prefix = f"  ;; row {row}" if chunk_start == 0 else ""
            lines.append("  " + " ".join(chunk) + prefix)

    lines.append("))")
    lines.append("")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"{file_name}.gc"
    with open(out_path, "w", newline="\n") as f:
        f.write("\n".join(lines))

    return str(out_path)


def main():
    parser = argparse.ArgumentParser(description="Convert an image to a GOAL card bitmap file.")
    parser.add_argument("input", help="Path to input image (BMP, PNG, etc.)")
    parser.add_argument("name", help="Card name (e.g. 'jump' -> card-img-jump.gc, *card-img-jump*)")
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH, help=f"Target width (default: {DEFAULT_WIDTH})")
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT, help=f"Target height (default: {DEFAULT_HEIGHT})")
    args = parser.parse_args()

    if not os.path.isfile(args.input):
        print(f"Error: {args.input} not found", file=sys.stderr)
        sys.exit(1)

    out = convert(args.input, args.name, args.width, args.height)
    print(f"Generated: {out}")
    print(f"Symbol:    *card-img-{args.name}*")
    print()
    print("Don't forget to register in the build system:")
    print(f'  game.gd:  "{f"card-img-{args.name}"}.o"')
    print(f'  game.gp:  "mods/cards/img/card-img-{args.name}.gc"')


if __name__ == "__main__":
    main()
