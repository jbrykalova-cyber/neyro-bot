"""Генерация аватара и обложки бота «Вжух — нейрохудожник» (Pillow)."""
import math
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FONT_BLACK = "/System/Library/Fonts/Supplemental/Arial Black.ttf"
FONT_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gradient(size, c1, c2, c3=None):
    """Диагональный градиент (через 2 или 3 цвета)."""
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(h):
        for x in range(w):
            t = (x / w + y / h) / 2
            if c3:
                if t < 0.5:
                    col = lerp(c1, c2, t * 2)
                else:
                    col = lerp(c2, c3, (t - 0.5) * 2)
            else:
                col = lerp(c1, c2, t)
            px[x, y] = col
    return img


def sparkle(draw, cx, cy, r, color=(255, 255, 255)):
    """Четырёхлучевая «искра» (вжух)."""
    thin = r * 0.16
    pts_v = [(cx, cy - r), (cx + thin, cy), (cx, cy + r), (cx - thin, cy)]
    pts_h = [(cx - r, cy), (cx, cy - thin), (cx + r, cy), (cx, cy + thin)]
    draw.polygon(pts_v, fill=color)
    draw.polygon(pts_h, fill=color)


def glow_layer(size, draw_fn):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw_fn(d)
    return layer.filter(ImageFilter.GaussianBlur(18))


# Палитра: фиолетовый → синий → маджента
C1 = (88, 28, 135)    # фиолетовый
C2 = (37, 99, 235)    # синий
C3 = (219, 39, 119)   # маджента
ACCENT = (255, 214, 64)  # жёлтый


def make_avatar():
    S = 1024
    img = gradient((S, S), C1, C2, C3).convert("RGBA")

    # мягкое свечение искры
    def gl(d):
        sparkle(d, S // 2, int(S * 0.36), int(S * 0.20), (255, 235, 150, 230))
    img.alpha_composite(glow_layer((S, S), gl))

    draw = ImageDraw.Draw(img)
    # крупная искра + маленькие
    sparkle(draw, S // 2, int(S * 0.36), int(S * 0.18), (255, 255, 255))
    sparkle(draw, int(S * 0.70), int(S * 0.20), int(S * 0.05), ACCENT)
    sparkle(draw, int(S * 0.30), int(S * 0.22), int(S * 0.035), (255, 255, 255))

    # текст
    f_big = ImageFont.truetype(FONT_BLACK, 250)
    f_sub = ImageFont.truetype(FONT_BOLD, 70)
    word = "Вжух"
    bb = draw.textbbox((0, 0), word, font=f_big)
    w = bb[2] - bb[0]
    draw.text(((S - w) / 2 - bb[0], int(S * 0.50)), word, font=f_big,
              fill=(255, 255, 255))
    sub = "Н Е Й Р О Х У Д О Ж Н И К"
    bb2 = draw.textbbox((0, 0), sub, font=f_sub)
    w2 = bb2[2] - bb2[0]
    draw.text(((S - w2) / 2 - bb2[0], int(S * 0.80)), sub, font=f_sub,
              fill=ACCENT)
    img.convert("RGB").save("avatar.png", quality=95)
    print("avatar.png готов")


def make_cover():
    W, H = 1280, 640
    img = gradient((W, H), C1, C2, C3).convert("RGBA")

    def gl(d):
        sparkle(d, int(W * 0.20), int(H * 0.5), 150, (255, 235, 150, 220))
    img.alpha_composite(glow_layer((W, H), gl))

    draw = ImageDraw.Draw(img)
    sparkle(draw, int(W * 0.20), int(H * 0.5), 120, (255, 255, 255))
    sparkle(draw, int(W * 0.34), int(H * 0.28), 34, ACCENT)
    sparkle(draw, int(W * 0.30), int(H * 0.74), 22, (255, 255, 255))

    f_big = ImageFont.truetype(FONT_BLACK, 150)
    f_sub = ImageFont.truetype(FONT_BOLD, 48)
    f_small = ImageFont.truetype(FONT_BOLD, 36)
    x = int(W * 0.40)
    draw.text((x, int(H * 0.26)), "Вжух", font=f_big, fill=(255, 255, 255))
    draw.text((x + 6, int(H * 0.55)), "нейрохудожник", font=f_sub, fill=ACCENT)
    draw.text((x + 6, int(H * 0.70)), "фото • видео • нейросети",
              font=f_small, fill=(230, 230, 255))
    img.convert("RGB").save("cover.png", quality=95)
    print("cover.png готов")


if __name__ == "__main__":
    make_avatar()
    make_cover()
