"""Обложка-аватар бота «Вжух AI» — современный минимализм (Pillow)."""
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FONT = "/System/Library/Fonts/SFNSRounded.ttf"  # San Francisco Rounded


def load(size, weight=820):
    f = ImageFont.truetype(FONT, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def diagonal_gradient(size, c1, c2):
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = lerp(c1, c2, (x / w + y / h) / 2)
    return img


def glow(size, center, radius, color, alpha=200, blur=120):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = center
    d.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
              fill=color + (alpha,))
    return layer.filter(ImageFilter.GaussianBlur(blur))


def spark(draw, cx, cy, r, color, thin=0.14):
    t = r * thin
    draw.polygon([(cx, cy - r), (cx + t, cy), (cx, cy + r), (cx - t, cy)], fill=color)
    draw.polygon([(cx - r, cy), (cx, cy - t), (cx + r, cy), (cx, cy + t)], fill=color)


def fit_font(text, target_w, start=320, weight=820):
    size = start
    while size > 40:
        f = load(size, weight)
        bb = f.getbbox(text)
        if bb[2] - bb[0] <= target_w:
            return f
        size -= 4
    return load(40, weight)


def centered(draw, y, text, font, fill, spacing=0):
    if spacing:
        widths = [draw.textbbox((0, 0), ch, font=font)[2] for ch in text]
        total = sum(widths) + spacing * (len(text) - 1)
        x = (S - total) / 2
        for ch, w in zip(text, widths):
            draw.text((x, y), ch, font=font, fill=fill)
            x += w + spacing
    else:
        bb = draw.textbbox((0, 0), text, font=font)
        draw.text(((S - (bb[2] - bb[0])) / 2 - bb[0], y), text, font=font, fill=fill)


# Палитра: премиальный фиолет
C_TOP = (24, 17, 51)      # тёмный индиго
C_BOT = (62, 34, 112)     # насыщенный фиолет
ACCENT = (168, 150, 255)  # мягкий лавандовый
GLOW = (124, 92, 255)


def build(S, name, square=True):
    img = diagonal_gradient((S, S) if square else (S[0], S[1]), C_TOP, C_BOT).convert("RGBA")
    W, H = img.size
    img.alpha_composite(glow((W, H), (W // 2, int(H * 0.46)), int(H * 0.38), GLOW, 150, int(H * 0.13)))
    draw = ImageDraw.Draw(img)

    spark(draw, W // 2, int(H * 0.20), int(H * 0.052), (255, 255, 255))
    spark(draw, int(W * 0.67), int(H * 0.13), int(H * 0.018), ACCENT)

    f_big = fit_font("Вжух", int(W * 0.68), start=int(H * 0.26))
    bb = draw.textbbox((0, 0), "Вжух", font=f_big)
    word_h = bb[3] - bb[1]

    f_ai = load(int(H * 0.072), 760)
    ai_text, ai_sp = "A I", int(H * 0.025)
    ab = draw.textbbox((0, 0), ai_text, font=f_ai)
    ai_h = ab[3] - ab[1]

    gap = int(H * 0.05)
    block = word_h + gap + ai_h
    top = int((H - block) / 2 + H * 0.06)  # чуть ниже центра (искра сверху)

    draw_word_y = top - bb[1]
    centered(draw, draw_word_y, "Вжух", f_big, (255, 255, 255))
    centered(draw, top + word_h + gap - ab[1], ai_text, f_ai, ACCENT, spacing=ai_sp)
    return img


S = 1024
img = build(S, "cover")
img.convert("RGB").save("cover_vzhuh.png", quality=95)
print("cover_vzhuh.png готов (1024x1024)")
