"""Convert a PNG image to a GOAL source file with hardcoded pixel data.

Usage:
    python tools/convert_bitmap_to_goal.py <input.png> [--size 32] [--output goal_src/jak1/engine/mods/bitmap-test.gc]

The output GOAL file contains:
  - BITMAP-WIDTH / BITMAP-HEIGHT constants
  - *bitmap-data* static array of uint32 (RGBA packed, PS2 GS alpha 0-128)
  - *show-bitmap* toggle
  - draw-bitmap / bitmap-render functions
"""

import argparse
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("ERROR: Pillow is required. Install with: pip install Pillow")
    sys.exit(1)


def convert_png_to_goal(input_path: str, size: int, output_path: str, bg_threshold: int = 0):
    img = Image.open(input_path).convert("RGBA")
    img = img.resize((size, size), Image.LANCZOS)

    pixels = list(img.getdata())
    total = size * size

    # Pack RGBA into uint32 with PS2 GS alpha (0-128)
    packed = []
    visible_count = 0
    bg_removed = 0
    for r, g, b, a in pixels:
        a_gs = (a + 1) >> 1  # 0-255 -> 0-128
        # If bg_threshold > 0, treat near-white pixels as transparent
        if bg_threshold > 0 and a_gs > 0 and r >= bg_threshold and g >= bg_threshold and b >= bg_threshold:
            a_gs = 0
            bg_removed += 1
        val = (a_gs << 24) | (b << 16) | (g << 8) | r
        packed.append(val)
        if a_gs > 0:
            visible_count += 1

    print(f"Image: {size}x{size} = {total} pixels, {visible_count} visible (alpha > 0)")
    if bg_threshold > 0:
        print(f"Background removal: {bg_removed} near-white pixels removed (threshold {bg_threshold})")

    # Generate GOAL source
    lines = []
    lines.append(";;-*-Lisp-*-")
    lines.append("(in-package goal)")
    lines.append("")
    lines.append(";; name: bitmap-test.gc")
    lines.append(";; name in dgo: bitmap-test")
    lines.append(";; dgos: GAME")
    lines.append("")
    lines.append(f";; Auto-generated from: {Path(input_path).name}")
    lines.append(f";; {size}x{size} pixels, {visible_count} visible")
    lines.append("")
    lines.append(";;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;")
    lines.append(";; Bitmap pixel data")
    lines.append(";;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;")
    lines.append("")
    lines.append(f"(defconstant BITMAP-WIDTH {size})")
    lines.append(f"(defconstant BITMAP-HEIGHT {size})")
    lines.append("")

    # Static array with all pixels, 8 values per line
    lines.append(f"(define *bitmap-data* (new 'static 'array uint32 {total}")
    for row in range(size):
        row_start = row * size
        row_vals = packed[row_start:row_start + size]
        # Format as hex, 8 per line
        for chunk_start in range(0, len(row_vals), 8):
            chunk = row_vals[chunk_start:chunk_start + 8]
            hex_vals = " ".join(f"#x{v:08x}" for v in chunk)
            prefix = "  " if chunk_start == 0 else "   "
            comment = f"  ;; row {row}" if chunk_start == 0 else ""
            lines.append(f"{prefix}{hex_vals}{comment}")
    lines.append("  ))")
    lines.append("")

    # Toggle and render functions (RLE square-pixel version using raw GIF packets)
    lines.append(";;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;")
    lines.append(";; Render functions")
    lines.append(";;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;")
    lines.append("")
    lines.append("(define *show-bitmap* #f)")
    lines.append("")
    lines.append('(defun draw-bitmap ((buf dma-buffer) (screen-x int) (screen-y int) (pixel-size int))')
    lines.append('  "Draw bitmap with square pixels using RLE. Computes pixel-aspect correction from')
    lines.append('   actual framebuffer dimensions so pixels are square at any aspect ratio."')
    lines.append('  (let* ((fb-w (the float (-> *pc-settings* framebuffer-scissor-width)))')
    lines.append('         (fb-h (the float (-> *pc-settings* framebuffer-scissor-height)))')
    lines.append('         (gs-y-range (the float (- (-> *video-parms* screen-maxy) (-> *video-parms* screen-miny))))')
    lines.append('         (y-scale (/ (* fb-w gs-y-range) (* fb-h 512.0)))')
    lines.append('         (base-gx-f (* (+ screen-x 1792) 16))')
    lines.append('         (base-gy-f (* (+ (the int (* (the float screen-y) y-scale)) (-> *video-parms* screen-miny)) 16))')
    lines.append('         (x-step (* pixel-size 16))')
    lines.append('         (y-step (the int (* (* (the float pixel-size) y-scale) 16.0))))')
    lines.append('    (dotimes (row BITMAP-HEIGHT)')
    lines.append('      (let ((gy1 (+ base-gy-f (* row y-step)))')
    lines.append('            (gy2 (+ base-gy-f (* (+ row 1) y-step)))')
    lines.append('            (col 0))')
    lines.append('        (while (< col BITMAP-WIDTH)')
    lines.append('          (let ((color (-> *bitmap-data* (+ (* row BITMAP-WIDTH) col)))')
    lines.append('                (run-len 1))')
    lines.append('            (while (and (< (+ col run-len) BITMAP-WIDTH)')
    lines.append('                        (= (-> *bitmap-data* (+ (* row BITMAP-WIDTH) (+ col run-len))) color))')
    lines.append('              (+! run-len 1))')
    lines.append('            (let ((gx1 (+ base-gx-f (* col x-step)))')
    lines.append('                  (gx2 (+ base-gx-f (* (+ col run-len) x-step))))')
    lines.append('              (with-cnt-vif-block (buf)')
    lines.append('                (dma-buffer-add-gif-tag buf')
    lines.append('                  (new \'static \'gif-tag64 :nloop 1 :eop 1 :flg (gif-flag reg-list) :nreg 4)')
    lines.append('                  (gs-reg-list prim rgbaq xyzf2 xyzf2))')
    lines.append('                (dma-buffer-add-uint64 buf')
    lines.append('                  (new \'static \'gs-prim :prim (gs-prim-type sprite) :abe 1)')
    lines.append('                  (the-as uint64 (the-as uint color))')
    lines.append('                  (new \'static \'gs-xyzf :x gx1 :y gy1 :z #x3fffff)')
    lines.append('                  (new \'static \'gs-xyzf :x gx2 :y gy2 :z #x3fffff))))')
    lines.append('            (+! col run-len))))))')
    lines.append('  (none))')
    lines.append("")
    lines.append('(defun bitmap-render ()')
    lines.append('  "Render the bitmap overlay if *show-bitmap* is enabled."')
    lines.append('  (when *show-bitmap*')
    lines.append('    (with-dma-buffer-add-bucket ((buf (-> (current-frame) global-buf))')
    lines.append('                                 (bucket-id debug-no-zbuf))')
    lines.append(f'      (draw-bitmap buf 10 10 1)))')
    lines.append('  (none))')
    lines.append("")
    lines.append(";;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;")
    lines.append(";; Debug menu toggle")
    lines.append(";;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;")
    lines.append("")
    lines.append("(when *debug-segment*")
    lines.append("  (when (-> *debug-menu-context* root-menu)")
    lines.append("    (debug-menu-append-item (-> *debug-menu-context* root-menu)")
    lines.append('                            (new-dm-bool "Show Bitmap" *show-bitmap* dm-boolean-toggle-pick-func))))')
    lines.append("")

    with open(output_path, "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    print(f"Wrote {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Convert PNG to GOAL pixel data")
    parser.add_argument("input", help="Input PNG file path")
    parser.add_argument("--size", type=int, default=32, help="Output resolution (default: 32)")
    parser.add_argument("--output", default="goal_src/jak1/engine/mods/bitmap-test.gc",
                        help="Output GOAL file path")
    parser.add_argument("--bg-threshold", type=int, default=0,
                        help="Remove near-white background pixels (0=disabled, 240-254 typical)")
    args = parser.parse_args()
    convert_png_to_goal(args.input, args.size, args.output, args.bg_threshold)


if __name__ == "__main__":
    main()
