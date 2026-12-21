from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "bt_ota", "assets")

BADGE_TEXT = "FW"
BADGE = (168, 22, 32, 255)
WHITE = (255, 255, 255, 255)


def _font(size):
    for path, index in (("/System/Library/Fonts/HelveticaNeue.ttc", 1),
                        ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0),
                        ("C:/Windows/Fonts/arialbd.ttf", 0),
                        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0)):
        try:
            return ImageFont.truetype(path, size, index=index)
        except OSError:
            continue
    raise SystemExit("no bold font found (Helvetica Neue, Arial Bold or DejaVu Sans Bold)")


def _rounded(size, box, radius, fill):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius, fill=fill)
    return layer


def draw(source: Image.Image, inset: int, radius: int, shadow: bool) -> Image.Image:
    src = source.convert("RGBA")
    blue = src.getpixel((round(src.width * 0.04), src.height // 2))[:3]
    blue_top = tuple(min(255, int(c * 1.18 + 8)) for c in blue)
    mark = src.convert("L").resize((2048, 2048), Image.LANCZOS).point(lambda v: 255 if v > 150 else 0)
    mark = mark.filter(ImageFilter.GaussianBlur(1.2))

    size = 1024
    side = size - 2 * inset
    unit = side / 824
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if shadow:
        sh = _rounded((size, size), (inset, inset + 12, inset + side, inset + side + 12), radius, (0, 0, 0, 90))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))

    grad = Image.new("RGBA", (size, size))
    gd = ImageDraw.Draw(grad)
    for y in range(size):
        t = min(1.0, max(0.0, (y - inset) / side))
        gd.line([(0, y), (size, y)], fill=tuple(int(blue_top[i] * (1 - t) + blue[i] * t) for i in range(3)) + (255,))
    tile = _rounded((size, size), (inset, inset, inset + side, inset + side), radius, WHITE).split()[3]
    img.paste(grad, (0, 0), tile)

    a = round(600 * unit)
    ax = inset + (side - a) // 2 - round(52 * unit)
    ay = inset + (side - a) // 2 + round(62 * unit)
    a_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    a_layer.paste(Image.new("RGBA", (a, a), WHITE), (ax, ay), mark.resize((a, a), Image.LANCZOS))
    a_layer.putalpha(ImageChops.multiply(a_layer.split()[3], tile))
    img.alpha_composite(a_layer)

    font = _font(round(118 * unit))
    d = ImageDraw.Draw(img)
    tb = d.textbbox((0, 0), BADGE_TEXT, font=font)
    padx, pady = round(34 * unit), round(20 * unit)
    bw, bh = tb[2] - tb[0] + 2 * padx, tb[3] - tb[1] + 2 * pady
    bx = inset + side - round(56 * unit) - bw
    by = inset + round(56 * unit)
    pill_shadow = _rounded((size, size), (bx, by + 6, bx + bw, by + bh + 6), bh // 2, (0, 0, 0, 70))
    img.alpha_composite(pill_shadow.filter(ImageFilter.GaussianBlur(6)))
    img.alpha_composite(_rounded((size, size), (bx, by, bx + bw, by + bh), bh // 2, BADGE))
    ImageDraw.Draw(img).text((bx + padx - tb[0], by + pady - tb[1]), BADGE_TEXT, font=font, fill=WHITE)
    return img


def make(src: str) -> None:
    if not os.path.isfile(src):
        raise SystemExit(f"source not found: {src}")
    source = Image.open(src)
    os.makedirs(ASSETS, exist_ok=True)

    win = draw(source, inset=24, radius=170, shadow=False)
    win.save(os.path.join(ASSETS, "AesApp.ico"),
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    win.resize((256, 256), Image.LANCZOS).save(os.path.join(ASSETS, "AesApp_icon.png"), optimize=True)
    print("wrote AesApp.ico and AesApp_icon.png")

    if sys.platform != "darwin":
        print("(not macOS: AesApp.icns left as it is; iconutil makes it)")
        return
    mac = draw(source, inset=100, radius=185, shadow=True)
    iconset = tempfile.mkdtemp(suffix=".iconset")
    try:
        for s in (16, 32, 128, 256, 512):
            mac.resize((s, s), Image.LANCZOS).save(os.path.join(iconset, f"icon_{s}x{s}.png"))
            mac.resize((s * 2, s * 2), Image.LANCZOS).save(os.path.join(iconset, f"icon_{s}x{s}@2x.png"))
        subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(ASSETS, "AesApp.icns")], check=True)
    finally:
        shutil.rmtree(iconset, ignore_errors=True)
    print("wrote AesApp.icns")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Draw the app icon (AesApp.icns, AesApp.ico, AesApp_icon.png).")
    p.add_argument("src", help="the A mark: a square PNG, white on blue")
    make(p.parse_args(argv).src)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
