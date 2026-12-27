"""The "?" screen: setup steps with pictures, and common questions.

To use your own screenshot for a step, save it as assets/help/step1.png (to
step5.png). Without one, a simple drawing is shown.
"""
from functools import lru_cache

from PIL import Image, ImageDraw

import ui
import updates

# title, what to do, web page, what the drawing shows: (address bar, rows, highlighted row)
STEPS = [
    ("Get a Brawl Stars API key",
     "Register or log in at the developer site, then choose Create New Key. Enter "
     "your IP address (search \"what is my IP\"). Copy the key into the first box. "
     "Never share it.",
     "https://developer.brawlstars.com"),
    ("Find your player tag",
     "In Brawl Stars, tap your profile picture in the top left corner. Your tag is under "
     "your picture and starts with #. Type it into the second box.",
     None),
    ("Switch it on",
     "Wait for Account Found! and close Settings. Keep the Discord desktop app open, "
     "flip the switch to On, then finish a match. It appears within about 30 seconds.",
     None),
]

FAQ = [
    ("Is this showing my match live?",
     "No. Brawl Stars only reports finished matches, so your latest one is shown as the "
     "current one, with a timer as long as that match."),
    ("Why does nothing show yet?",
     "Older matches are ignored when you switch on. Finish a new one, then give it about "
     "30 seconds. Discord's desktop app must be open."),
    ("What happens between matches?",
     "Your status reads Between matches with your last brawler. After 10 minutes "
     "without a new match it is hidden."),
    ("Can I play on my phone?",
     "Yes. The app reads your account online. It only needs this PC to be on, with "
     "the app and Discord running."),
    ("Why can't I see the Stats button?",
     "Discord only shows status buttons to other people. Ask a friend to check your profile."),
    ("It says my API key was refused",
     "Your internet address has probably changed. Make a new key with your current IP "
     "and paste it into Settings."),
    ("Where is the app when I close it?",
     "In the tray by the clock. Click its icon to open it, or right-click and choose Quit."),
    ("A brawler doesn't animate. Why?",
     "There is no video for it in the animations folder. It shows the normal picture instead."),
    ("Is this an official app?",
     "No. It is unofficial fan content, not endorsed by Supercell or Discord."),
]
PER_PAGE = 3

TABS = {"setup": (30, 26, 250, 96), "faq": (268, 26, 448, 96)}
BODY = (30, 118, 1143, 640)
SHOT = (52, 200, 672, 560)  # where the screenshots go
SHOT_PREV = (48, 350, 106, 408)
SHOT_NEXT = (618, 350, 676, 408)
LINK = (696, 480, 966, 532)
PREV = (58, 564, 148, 620)
NEXT = (1025, 564, 1115, 620)


def pages(tab):
    return len(STEPS) if tab == "setup" else -(-len(FAQ) // PER_PAGE)


def note_pages(update):
    """(heading, lines) per page. A newer release, if there is one, comes first."""
    pages = [(f"Version {version}", lines) for version, lines in updates.NOTES]
    if update:
        pages.insert(0, (f"New: version {update['version']}", update["notes"] or ["No notes."]))
    return pages


def note_buttons(page, total):
    found = {"close": ((*ui.CLOSE[:3], ui.CLOSE[3] + 6), 20)}
    if page > 0:
        found["prev"] = ((*PREV[:3], PREV[3] + 5), 18)
    if page < total - 1:
        found["next"] = ((*NEXT[:3], NEXT[3] + 5), 18)
    return found


def render_notes(page, update=None):
    pages = note_pages(update)
    heading, lines = pages[page]
    card = ui.backdrop()
    ui.panel(card, BODY)
    ui.close_button(card, ui.CLOSE)
    ui.text(card, 60, 70, "Patch Notes", ui.font("lilita.woff", 56), ui.GOLD, "lm")
    ui.text(card, 70, 172, heading, ui.font("lilita.woff", 44), ui.WHITE, "lm")
    d = ImageDraw.Draw(card)
    face = ui.font("sans-bold.ttf", 23)
    y = 232
    for line in lines:
        rows = ui.wrap(d, line, face, 990)
        if y + len(rows) * 32 > 552:
            ui.text(card, 100, y, "... see GitHub for the rest", face, ui.SOFT, "lm", stroke=2)
            break
        d.ellipse((72, y - 6, 84, y + 6), fill=ui.GOLD, outline=ui.BLACK, width=2)
        for row in rows:
            ui.text(card, 100, y, row, face, ui.WHITE, "lm", stroke=2)
            y += 32
        y += 14
    if page > 0:
        button(card, PREV, "<", size=44)
    if page < len(pages) - 1:
        button(card, NEXT, ">", size=44)
    ui.text(card, 586, 594, f"{page + 1} / {len(pages)}", ui.font("lilita.woff", 30), ui.SOFT)
    return ui.border(card)


def buttons(tab, page, shot=0):
    """name -> (box, corner radius) of everything clickable."""
    found = {"close": ((ui.CLOSE[0], ui.CLOSE[1], ui.CLOSE[2], ui.CLOSE[3] + 6), 20)}
    for name, (x1, y1, x2, y2) in TABS.items():
        found[name] = ((x1, y1, x2, y2 + 5), 18)
    if page > 0:
        found["prev"] = ((*PREV[:3], PREV[3] + 5), 18)
    if page < pages(tab) - 1:
        found["next"] = ((*NEXT[:3], NEXT[3] + 5), 18)
    if tab == "setup" and STEPS[page][2]:
        found["link"] = ((*LINK[:3], LINK[3] + 5), 18)
    if tab == "setup" and shot > 0:
        found["shot_prev"] = ((*SHOT_PREV[:3], SHOT_PREV[3] + 5), 18)
    if tab == "setup" and shot < len(shots(page)) - 1:
        found["shot_next"] = ((*SHOT_NEXT[:3], SHOT_NEXT[3] + 5), 18)
    return found


def button(card, box, label, on=True, size=34):
    colours = ((70, 140, 255), (30, 80, 200)) if on else (ui.NAVY[0], ui.NAVY[1])
    ui.panel(card, box, *colours, radius=18, lip=5)
    ui.text(card, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, label, ui.font("lilita.woff", size))


def paragraph(card, x, y, words, size, width, fill=ui.WHITE):
    f = ui.font("lilita.woff", size)
    for line in ui.wrap(ImageDraw.Draw(card), words, f, width):
        ui.text(card, x, y, line, f, fill, "lm", stroke=2)
        y += size + 9


def shots(page):
    """The screenshots for a setup step, in order."""
    return sorted((ui.ASSETS / "help").glob(f"step{page + 1}-*.jpg"))


def picture(card, path):
    image = ui.contain(Image.open(path).convert("RGBA"), SHOT[2] - SHOT[0], SHOT[3] - SHOT[1])
    x, y = (SHOT[0] + SHOT[2] - image.width) // 2, (SHOT[1] + SHOT[3] - image.height) // 2
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((x - 5, y - 5, x + image.width + 4, y + image.height + 4), 8, fill=ui.BLACK)
    card.alpha_composite(image, (x, y))


@lru_cache(maxsize=16)
def render(tab, page, shot=0):
    card = ui.backdrop()
    button(card, TABS["setup"], "How to set up", tab == "setup", 30)
    button(card, TABS["faq"], "FAQ", tab == "faq")
    ui.close_button(card, ui.CLOSE)
    ui.panel(card, BODY)
    if tab == "setup":
        title, words, link = STEPS[page]
        ui.text(card, 60, 164, f"Step {page + 1}:  {title}",
                ui.fit(ImageDraw.Draw(card), title, 44, 900), ui.GOLD, "lm")
        found = shots(page)
        if found:
            picture(card, found[shot])
        if shot > 0:
            button(card, SHOT_PREV, "<", size=44)
        if shot < len(found) - 1:
            button(card, SHOT_NEXT, ">", size=44)
        for i in range(len(found) if len(found) > 1 else 0):  # which picture you are on
            x = (SHOT[0] + SHOT[2]) / 2 + (i - (len(found) - 1) / 2) * 26
            ImageDraw.Draw(card).ellipse((x - 8, 576, x + 8, 592), fill=ui.GOLD if i == shot else ui.SOFT,
                                         outline=ui.BLACK, width=3)
        paragraph(card, 696, 222, words, 27, 420)
        if link:
            button(card, LINK, "Open the page", True, 30)
    else:
        y = 160
        for question, answer in FAQ[page * PER_PAGE:(page + 1) * PER_PAGE]:
            ui.text(card, 62, y, question, ui.font("lilita.woff", 33), ui.GOLD, "lm")
            paragraph(card, 62, y + 41, answer, 25, 1040)
            y += 132
    if page > 0:
        button(card, PREV, "<", size=44)
    if page < pages(tab) - 1:
        button(card, NEXT, ">", size=44)
    ui.text(card, 586, 594, f"{page + 1} / {pages(tab)}", ui.font("lilita.woff", 30), ui.SOFT)
    return ui.border(card)
