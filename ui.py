"""Draws both screens in the style of the game: chunky panels with black outlines."""
import math
from functools import lru_cache
from pathlib import Path
import sys

import updates
from PIL import ImageOps, Image, ImageDraw, ImageFilter, ImageFont

ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "assets"
SIZE = (1173, 700)  # the bottom 28px are the strip for the notice
OX, OY = 0, 0
WHITE, BLACK, GOLD = (255, 255, 255), (14, 16, 30), (255, 197, 36)
NAVY, ROYAL = ((22, 54, 148), (12, 30, 96)), (38, 98, 224)
GREEN, GREY, SOFT = (80, 232, 96), (132, 142, 170), (170, 200, 255)

# Shown along the bottom of every screen, as Supercell's fan content policy asks.
NOTICE = ("This material is unofficial and is not endorsed by Supercell. "
          "For more information see Supercell's Fan Content Policy: ")
POLICY_LINK = "www.supercell.com/fan-content-policy"
POLICY_URL = "https://" + POLICY_LINK
NOTICE_Y = 670

# ---- Main screen layout -----------------------------------------------------
POWER = (30, 300, 390, 640)
ACCOUNT = (420, 30, 938, 132)
MATCH = (420, 156, 1143, 640)
GEAR = (957, 30, 1045, 122)
HIDE = (1055, 30, 1143, 122)         # our own close button
TOGGLE = (90, 330, 330, 500)          # clickable area: switch and On/Off

# ---- Settings layout --------------------------------------------------------
FORM = (30, 30, 700, 420)
PROFILE = (30, 444, 700, 640)
SHOWCASE = (724, 132, 1143, 448)
OPTION_PANEL = (724, 472, 1143, 640)
CLOSE = (1055, 24, 1143, 112)
HELP = (606, 318, 668, 386)                  # the "?" beside the player tag
PIN_SWITCH = (724, 16, 1042, 124)            # "Swap Pin to Brawler Animation"
PIN_PILL = (950, 52, 1030, 96)
BRAWLER = SHOWCASE
UPDATE = (522, 320, 584, 382)                # the arrow beside the "?"
NOTES_BUTTON = (612, 48, 674, 112)           # the clipboard, top corner of the form
ICON_PILL = (592, 547, 672, 591)             # player icon instead of brawler portrait
BOXES = {"api_key": (58, 134, 672, 186),
         "player_tag": (58, 284, 422, 336)}
SWITCHES = [("autostart", "Start with Windows", (744, 484, 1124, 528)),
            ("show_stats", "See my Stats button", (744, 534, 1124, 578)),
            ("show_result", "Show Won / Lost", (744, 584, 1124, 628))]


@lru_cache(maxsize=None)
def font(name, size):
    return ImageFont.truetype(str(ASSETS / name), size)


@lru_cache(maxsize=None)
def asset(name):
    return Image.open(ASSETS / name).convert("RGBA")


def fit(draw, value, size, width, name="lilita.woff"):
    if not value.isascii():           # the display font lacks many symbols
        name = "sans-bold.ttf"
    f = font(name, size)
    while size > 18 and draw.textlength(value, font=f) > width:
        size -= 2
        f = font(name, size)
    return f


def wrap(draw, value, f, width):
    lines = []
    for word in value.split():
        trial = f"{lines[-1]} {word}" if lines else word
        if lines and draw.textlength(trial, font=f) <= width:
            lines[-1] = trial
        else:
            lines.append(word)
    return lines


def text(card, x, y, value, f, fill=WHITE, anchor="mm", stroke=None, drop=True):
    """Outlined game lettering with a small drop shadow."""
    d = ImageDraw.Draw(card)
    stroke = max(2, f.size // 12) if stroke is None else stroke
    if drop:
        d.text((x, y + max(2, f.size // 14)), value, font=f, anchor=anchor,
               fill=BLACK, stroke_width=stroke, stroke_fill=BLACK)
    d.text((x, y), value, font=f, anchor=anchor, fill=fill,
           stroke_width=stroke, stroke_fill=BLACK)


def gradient(size, top, bottom):
    ramp = Image.linear_gradient("L").resize(size)
    return Image.composite(Image.new("RGBA", size, (*bottom, 255)),
                           Image.new("RGBA", size, (*top, 255)), ramp)


def rounded(size, radius, s=3):
    mask = Image.new("L", (size[0] * s, size[1] * s), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] * s - 1, size[1] * s - 1), radius * s, fill=255)
    return mask.resize(size, Image.LANCZOS)


def panel(card, box, top=NAVY[0], bottom=NAVY[1], radius=26, lip=8, rays=False):
    """A raised block: shadow, black outline, gradient face, thin highlight."""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    shadow = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((x1, y1 + lip + 4, x2, y2 + lip + 4), radius, fill=(0, 8, 48, 110))
    card.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(7)))
    card.paste(Image.new("RGBA", (w, h + lip), (*BLACK, 255)), (x1, y1), rounded((w, h + lip), radius))
    inner = (w - 10, h - 10)
    face = gradient(inner, top, bottom)
    if rays:
        s = 2
        burst = Image.new("RGBA", (inner[0] * s, inner[1] * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(burst)
        cx, cy, far = inner[0] * s / 2, inner[1] * s * 0.36, inner[0] * s
        for i in range(0, 360, 24):
            d.polygon([(cx, cy)] + [(cx + far * math.cos(math.radians(a)), cy + far * math.sin(math.radians(a)))
                                    for a in (i, i + 12)], fill=(255, 255, 255, 24))
        face.alpha_composite(burst.resize(inner, Image.LANCZOS))
    shine = Image.new("RGBA", inner, (0, 0, 0, 0))
    ImageDraw.Draw(shine).rounded_rectangle((3, 3, inner[0] - 4, inner[1] - 4), radius - 8,
                                            outline=(255, 255, 255, 40), width=2)
    face.alpha_composite(shine)
    card.paste(face, (x1 + 5, y1 + 5), rounded(inner, radius - 5))


def contain(image, width, height):
    """Scale a picture to fit inside width x height."""
    scale = min(width / image.width, height / image.height)
    return image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)


def put(card, image, cx, cy, width=None, height=None):
    """Centre a picture on (cx, cy), scaled to fit inside width x height."""
    if width:
        image = contain(image, width, height)
    layer = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    layer.paste(image, (round(cx - image.width / 2), round(cy - image.height / 2)))
    card.alpha_composite(layer)


def floor_shadow(card, cx, cy, width):
    shadow = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((cx - width / 2, cy - 16, cx + width / 2, cy + 16), fill=(0, 6, 40, 150))
    card.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(9)))


def switch(card, box, enabled):
    """An on/off pill filling `box`."""
    x1, y1, x2, y2 = box
    w, h, s = x2 - x1, y2 - y1, 4
    pill = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(pill)
    d.rounded_rectangle((0, 0, w * s - 1, h * s - 1), h * s // 2, fill=BLACK)
    edge = max(4, h // 14) * s
    d.rounded_rectangle((edge, edge, w * s - edge, h * s - edge), h * s // 2 - edge,
                        fill=(58, 196, 72) if enabled else (104, 114, 142))
    r = h * s // 2 - edge - s * max(1, h // 30)
    cx = w * s - h * s // 2 if enabled else h * s // 2
    d.ellipse((cx - r, h * s // 2 - r, cx + r, h * s // 2 + r), fill=(214, 222, 240))
    d.ellipse((cx - r, h * s // 2 - r, cx + r, h * s // 2 + r - r // 5), fill=WHITE)
    card.alpha_composite(pill.resize((w, h), Image.LANCZOS), (x1, y1))


def backdrop():
    return ImageOps.fit(asset("background.png"), SIZE, Image.LANCZOS)


@lru_cache(maxsize=1)
def policy_box():
    """Where the policy link is, so it can be clicked. The whole notice is centred."""
    face = font("sans-bold.ttf", 13)
    link = face.getlength(POLICY_LINK)
    right = (SIZE[0] + face.getlength(NOTICE) + link) / 2
    return (right - link - 4, NOTICE_Y - 12, right + 4, NOTICE_Y + 14)


LINK_BLUE = (140, 225, 255)


def border(card):
    s = 2
    frame = Image.new("RGBA", (SIZE[0] * s, SIZE[1] * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(frame)
    d.rectangle((0, 0, SIZE[0] * s, SIZE[1] * s), outline=BLACK, width=7 * s)
    d.rounded_rectangle((6 * s, 6 * s, (SIZE[0] - 6) * s, (SIZE[1] - 6) * s), 14 * s,
                        outline=(80, 198, 240), width=4 * s)
    card.alpha_composite(frame.resize(SIZE, Image.LANCZOS))
    d = ImageDraw.Draw(card)
    left, _, right, _ = policy_box()
    split = right - 4 - d.textlength(POLICY_LINK, font=font("sans-bold.ttf", 13))
    for x, value, anchor, color in ((split, NOTICE, "rm", WHITE),
                                    (split, POLICY_LINK, "lm", LINK_BLUE)):
        d.text((x, NOTICE_Y), value, font=font("sans-bold.ttf", 13), anchor=anchor,
               fill=color, stroke_width=2, stroke_fill=BLACK)
    d.line((split, NOTICE_Y + 9, right - 4, NOTICE_Y + 9), fill=LINK_BLUE, width=1)
    text(card, 18, 20, "v" + updates.VERSION, font("lilita.woff", 16), WHITE, "lm", stroke=2, drop=False)
    return card


def buttons(screen):
    """What grows under the mouse: name -> (box, corner radius)."""
    if screen == "main":
        mid = (POWER[0] + POWER[2]) // 2
        x1, y1, x2, y2 = GEAR
        left, top, right, bottom = HIDE
        return {"toggle": ((mid - 100, 334, mid + 100, 430), 48),
                "gear": ((x1, y1, x2, y2 + 6), 20),
                "hide": ((left, top, right, bottom + 6), 20)}
    x1, y1, x2, y2 = CLOSE
    found = {"close": ((x1, y1, x2, y2 + 6), 20), "help": (HELP, 14), "pin_animation": (PIN_PILL, 22),
             "notes": (NOTES_BUTTON, 14), "player_icon": (ICON_PILL, 22)}
    for setting, _, (_, top, right, bottom) in SWITCHES:
        cy = (top + bottom) // 2
        found[setting] = ((right - 74, cy - 20, right, cy + 20), 20)
    return found


def icons(screen, portrait=None, icon=None, brawler=None):
    """The pictures that move: name -> (picture, width, height, centre)."""
    found = {}
    if screen == "main":
        x1, y1, x2, _ = MATCH
        found["gear"] = (asset("gear.png"), 60, 66,
                         ((GEAR[0] + GEAR[2]) // 2, (GEAR[1] + GEAR[3]) // 2))
        if portrait:
            found["pin"] = (portrait, 330, 282, ((x1 + x2) // 2, y1 + 162))
        if icon:
            found["mode"] = (icon, 132, 120, (x2 - 88, y1 + 86))
    elif brawler:
        x1, y1, x2, y2 = SHOWCASE
        found["brawler"] = (brawler, x2 - x1 - 40, y2 - y1 - 50, ((x1 + x2) // 2, (y1 + y2) // 2 - 6))
    return found


def draw_icons(card, **pictures):
    for picture, width, height, (cx, cy) in icons(**pictures).values():
        put(card, picture, cx, cy, width, height)


def accent(icon):
    """Card colours taken from the gamemode icon, so each mode looks its own."""
    if icon is None:
        return ROYAL, NAVY[1]
    small = icon.resize((32, 32))
    pixels = [(r, g, b) for r, g, b, a in small.getdata()
              if a > 200 and max(r, g, b) - min(r, g, b) > 70 and max(r, g, b) > 90]
    if not pixels:
        return ROYAL, NAVY[1]
    mean = [sum(p[i] for p in pixels) / len(pixels) for i in range(3)]
    top = 190 / max(mean)
    return (tuple(int(c * top * 0.92) for c in mean), tuple(int(c * top * 0.36) for c in mean))


def close_button(card, box):
    panel(card, box, (255, 96, 86), (196, 30, 40), radius=20, lip=6)
    d = ImageDraw.Draw(card)
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    for width, colour in ((24, BLACK), (12, WHITE)):
        for dx in (-20, 20):
            d.line((x - dx, y - 20, x + dx, y + 20), fill=colour, width=width)
            for px, py in ((x - dx, y - 20), (x + dx, y + 20)):
                d.ellipse((px - width / 2, py - width / 2, px + width / 2, py + width / 2), fill=colour)


@lru_cache(maxsize=None)
def main_base():
    card = backdrop()
    put(card, asset("logo.png"), 210, 108, 330, 160)
    put(card, asset("rich.png"), 210, 209, 150, 62)
    put(card, asset("presense.png"), 210, 262, 262, 56)
    panel(card, POWER)
    panel(card, ACCOUNT, radius=22)
    panel(card, GEAR, (70, 140, 255), (30, 80, 200), radius=20, lip=6)
    close_button(card, HIDE)
    return card


def render(on, username, status, bad=False, brawler=None, mode=None,
           portrait=None, icon=None, moving=False):
    card = main_base().copy()
    d = ImageDraw.Draw(card)

    # Account
    x1, y1, x2, y2 = ACCOUNT
    cy = (y1 + y2) // 2
    d.ellipse((x1 + 28, cy - 17, x1 + 62, cy + 17), fill=GREEN if on else GREY, outline=BLACK, width=5)
    text(card, x1 + 84, y1 + 32, "Active on account" if on else "Inactive on account",
         font("lilita.woff", 28), SOFT, "lm")
    name = f"({username})" if username else "(open Discord)"
    text(card, x1 + 84, y1 + 70, name, fit(d, name, 42, x2 - x1 - 110), anchor="lm")

    # Power
    mid = (POWER[0] + POWER[2]) // 2
    switch(card, (mid - 100, 334, mid + 100, 430), on)
    text(card, mid, 473, "On" if on else "Off", font("lilita.woff", 66),
         GOLD if on else (190, 198, 220))
    d.line((POWER[0] + 34, 520, POWER[2] - 34, 520), fill=(64, 108, 214), width=4)
    size = 34
    lines = wrap(d, status, font("lilita.woff", size), 310)
    if len(lines) > 2:
        size = 28
        lines = wrap(d, status, font("lilita.woff", size), 310)
    for i, line in enumerate(lines[:3]):
        text(card, mid, 576 + (i - (len(lines[:3]) - 1) / 2) * (size + 6), line,
             font("lilita.woff", size), (255, 214, 92) if bad else WHITE)

    # Match
    panel(card, MATCH, *accent(icon), radius=30, rays=True)
    d = ImageDraw.Draw(card)
    x1, y1, x2, y2 = MATCH
    mid = (x1 + x2) // 2
    band = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    ImageDraw.Draw(band).rounded_rectangle((x1 + 18, y2 - 168, x2 - 18, y2 - 18), 20, fill=(6, 10, 30, 165))
    card.alpha_composite(band)
    if portrait:
        floor_shadow(card, mid, y2 - 184, 250)

    if not moving:  # otherwise the app animates these on top
        draw_icons(card, screen="main", portrait=portrait, icon=icon)
    title = brawler.upper() if brawler else "NO MATCH YET"
    d = ImageDraw.Draw(card)
    if mode:
        text(card, mid, y2 - 129, title, fit(d, title, 46, 620))
        text(card, mid, y2 - 66, mode.upper(), fit(d, mode.upper(), 70, 650), GOLD)
    else:
        text(card, mid, y2 - 93, title, fit(d, title, 62, 620))
    return border(card)


# ---- Settings screen --------------------------------------------------------
@lru_cache(maxsize=None)
def settings_base():
    card = backdrop()
    panel(card, FORM)
    panel(card, PROFILE)
    panel(card, SHOWCASE, ROYAL, NAVY[1], rays=True)
    panel(card, OPTION_PANEL)
    for file, key in (("label_key.png", "api_key"), ("label_tag.png", "player_tag")):
        image = asset(file)
        image = image.resize((round(image.width * 0.8), round(image.height * 0.8)), Image.LANCZOS)
        x, y = BOXES[key][:2]
        put(card, image, x + image.width / 2, y - 26)
    s = 3
    boxes = Image.new("RGBA", (SIZE[0] * s, SIZE[1] * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(boxes)
    for x1, y1, x2, y2 in BOXES.values():
        d.rounded_rectangle((x1 * s, y1 * s, x2 * s, y2 * s), 18 * s, fill=WHITE, outline=BLACK, width=5 * s)
    card.alpha_composite(boxes.resize(SIZE, Image.LANCZOS))
    close_button(card, CLOSE)
    return card


def update_button(card, available):
    """A green arrow when there is something new, grey when there isn't."""
    top, bottom = ((126, 232, 70), (40, 150, 36)) if available else ((150, 160, 186), (90, 98, 124))
    panel(card, UPDATE, top, bottom, radius=16, lip=4)
    x, y = (UPDATE[0] + UPDATE[2]) / 2, (UPDATE[1] + UPDATE[3]) / 2
    arrow = [(x, y - 19), (x + 18, y), (x + 8, y), (x + 8, y + 17), (x - 8, y + 17), (x - 8, y), (x - 18, y)]
    d = ImageDraw.Draw(card)
    d.line(arrow + arrow[:2], fill=BLACK, width=7, joint="curve")
    d.polygon(arrow, fill=WHITE if available else (206, 212, 228))


def render_settings(message="", good=False, name=None, color=WHITE, icon=None, brawler=None, switches=None, moving=False,
                    update=False):
    card = settings_base().copy()
    d = ImageDraw.Draw(card)

    mid = (HELP[0] + HELP[2]) / 2, (HELP[1] + HELP[3]) / 2
    if (ASSETS / "help.png").is_file():
        put(card, asset("help.png"), *mid, HELP[2] - HELP[0], HELP[3] - HELP[1])
    else:
        text(card, *mid, "?", font("lilita.woff", 78), stroke=6)
    update_button(card, update)
    put(card, asset("notes.png"), (NOTES_BUTTON[0] + NOTES_BUTTON[2]) / 2,
        (NOTES_BUTTON[1] + NOTES_BUTTON[3]) / 2, 54, 60)
    for i, line in enumerate(("Use Player Icon", "instead of", "Brawler Portrait")):
        text(card, 502, 544 + i * 25, line, font("lilita.woff", 21), stroke=2)
    switch(card, ICON_PILL, bool((switches or {}).get("player_icon")))
    for i, line in enumerate(("Swap Pin to", "Brawler", "Animation")):
        text(card, 832, 38 + i * 33, line, font("lilita.woff", 29))
    switch(card, PIN_PILL, bool((switches or {}).get("pin_animation")))
    d = ImageDraw.Draw(card)

    x1, y1, x2, y2 = SHOWCASE
    if brawler:
        floor_shadow(card, (x1 + x2) / 2, y2 - 34, 220)
        if not moving:
            draw_icons(card, screen="settings", brawler=brawler)

    px, py = PROFILE[0] + 24, PROFILE[1] + 22
    side = 152
    d.rounded_rectangle((px - 5, py - 5, px + side + 5, py + side + 5), 12, fill=BLACK)
    put(card, icon or asset("unknown.png"), px + side / 2, py + side / 2, side, side)
    left = px + side + 30
    room = PROFILE[2] - left - 24
    d = ImageDraw.Draw(card)
    if name:
        if message:
            text(card, left, py + 36, message, fit(d, message, 34, room), GREEN if good else (255, 120, 108), "lm")
        text(card, left, py + 102, name, fit(d, name, 70, 172), color, "lm")  # leaves space for the switch
    elif message:
        text(card, left, py + 36, message, fit(d, message, 36, room),
             GREEN if good else (255, 120, 108), "lm")

    for setting, label, (bx1, by1, bx2, by2) in SWITCHES:
        d = ImageDraw.Draw(card)
        cy = (by1 + by2) // 2
        note = "Stats provided by brawlhub.gg" if setting == "show_stats" else None
        text(card, bx1, cy - 10 if note else cy, label, fit(d, label, 30, bx2 - bx1 - 92), WHITE, "lm")
        if note:
            text(card, bx1, cy + 16, note, font("lilita.woff", 17), SOFT, "lm", stroke=2)
        switch(card, (bx2 - 74, cy - 20, bx2, cy + 20), bool((switches or {}).get(setting)))
    return border(card)
