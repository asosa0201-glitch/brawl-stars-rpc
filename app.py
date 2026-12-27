"""Brawl Stars RPC: a small window with an On/Off switch."""
import asyncio
import io
import json
import math
import os
import queue
import struct
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
import tkinter as tk
from tkinter import messagebox
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import requests
from PIL import Image, ImageTk
from pypresence import Presence
from pypresence.utils import get_ipc_path

import brawl_presence as core
import helppage
import idle
import startup
import tray
import updates
import ui

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
CONFIG = Path(os.environ.get("APPDATA", Path.home())) / "BrawlStarsRPC" / "config.json"
# Identifies this program to Discord, not the person using it, so everyone shares it. Not a secret.
APP_ID = "1585085858556416176"
FIELDS = ("api_key", "player_tag")
BG, TEXT, GOLD = "#3a6fd8", "#ffffff", "#f2be34"
PORTRAIT = "https://cdn.brawlify.com/brawlers/portraits/{}.png"
PIN = "https://cdn.brawlify.com/brawlers/emoji/{}.png"
WAITING = "Waiting for match to finish..."
ICON = "https://cdn.brawlify.com/profile-icons/regular/{}.png"
MODEL = "https://cdn.brawlify.com/brawlers/model/{}.png"


class NamedPresence(Presence):
    """pypresence, but it remembers the Discord username sent on connecting."""

    username = None

    async def handshake(self):
        path = get_ipc_path(self.pipe)
        if not path:
            raise ConnectionError("Discord is not running")
        await self.create_reader_writer(path)
        self.send_data(0, {"v": 1, "client_id": self.client_id})
        _, length = struct.unpack("<ii", await self.sock_reader.readexactly(8))
        data = json.loads(await self.sock_reader.readexactly(length))
        if "code" in data:
            raise ConnectionError(data.get("message", "Discord refused the connection"))
        self.username = data.get("data", {}).get("user", {}).get("username")


def find_username(client_id, out):
    """Look up the signed-in account so it shows before you switch on."""
    asyncio.set_event_loop(asyncio.new_event_loop())
    try:
        rpc = NamedPresence(client_id)
        rpc.connect()
        out.put(("user", rpc.username))
        rpc.close()
    except Exception as e:
        print("Could not read the Discord username:", repr(e))


@lru_cache(maxsize=64)
def download(url):
    r = requests.get(url, timeout=15, headers={"User-Agent": "bs-presence"})
    r.raise_for_status()
    return Image.open(io.BytesIO(r.content)).convert("RGBA")


def picture(url):
    if not url:
        return None
    try:
        return download(url)
    except (requests.RequestException, OSError) as e:
        print("Could not load image:", url, e)
        return None


def fetch_profile(api_key, tag):
    r = requests.get(f"https://api.brawlstars.com/v1/players/{quote(tag)}",
                     headers={"Authorization": f"Bearer {api_key}"}, timeout=15)
    r.raise_for_status()
    return r.json()


def name_color(value):
    """The API sends colors like 0xffa8e132 (alpha, red, green, blue)."""
    try:
        return "#" + f"{int(value, 16):08x}"[2:]
    except (TypeError, ValueError):
        return "#ffffff"


def pin(brawler_id):
    return picture(PIN.format(brawler_id))


def brawler_art(brawler_id):
    return picture(MODEL.format(brawler_id)) or picture(PORTRAIT.format(brawler_id))


def profile_worker(seq, cfg, out):
    """Looks up the account for the settings screen."""
    try:
        data = fetch_profile(cfg["api_key"], cfg["player_tag"])
        owned = data.get("brawlers", [])
        ids = [b["id"] for b in owned]
        favorite = cfg.get("favorite")
        if favorite not in ids:  # the API has no favorite, so use the top brawler
            favorite = max(owned, key=lambda b: b.get("trophies", 0))["id"] if owned else None
        names = {b["id"]: b["name"] for b in owned}
        x1, y1, x2, y2 = ui.SHOWCASE
        video = idle.load(names[favorite], x2 - x1 - 40, y2 - y1 - 50) if favorite else None
        out.put(("profile", (seq, {
            "video": video,
            "message": "Account Found!", "good": True, "name": data["name"],
            "color": name_color(data.get("nameColor")),
            "icon": picture(ICON.format(data.get("icon", {}).get("id"))),
            "brawler": brawler_art(favorite) if favorite else None,
        }, sorted((b["name"].title(), b["id"]) for b in owned))))
    except (requests.RequestException, ValueError, KeyError) as e:
        code = getattr(getattr(e, "response", None), "status_code", None)
        message = {403: "API key refused (check your IP)", 404: "Account not found"}.get(
            code, "Can't reach Brawl Stars")
        out.put(("profile", (seq, {"message": message}, [])))


def load_config():
    for path in (CONFIG, Path(__file__).parent / "config.json"):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {}


def save_config(cfg):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def explain(error):
    code = getattr(getattr(error, "response", None), "status_code", None)
    if code == 403:
        return "API key refused. Your IP may have changed: make a new key."
    if code == 404:
        return "Player tag not found. Check it in Settings."
    return "Can't reach Brawl Stars. Retrying..."


ICON_COOLDOWN = 15  # seconds between flips of the player icon switch
nudge = threading.Event()  # a setting changed: redo the Discord status now


def player_icon():
    """The link to the player's current in-game profile picture."""
    try:
        number = fetch_profile(core.API_KEY, core.PLAYER_TAG)["icon"]["id"]
        return ICON.format(number)
    except (requests.RequestException, ValueError, KeyError) as e:
        print("Could not read the profile icon:", e)
        return core.PLAYER_ICON


def pause(stop, seconds):
    """Wait, but wake at once when switched off or a setting changes."""
    end = time.time() + seconds
    while time.time() < end and not stop.is_set() and not nudge.is_set():
        stop.wait(0.1)
    nudge.clear()


def worker(cfg, stop, out):
    """Runs in the background while the switch is on."""
    asyncio.set_event_loop(asyncio.new_event_loop())
    core.API_KEY, core.PLAYER_TAG = cfg["api_key"], cfg["player_tag"]
    core.LOG_FILE = CONFIG.parent / "battlelog.json"
    core.PLAYER_ICON = None
    rpc = None
    try:
        icons = core.load_mode_icons()
        tracker, shown, next_poll = core.Tracker(), None, 0
        problem = None
        while not stop.is_set():
            try:
                if rpc is None:
                    new = NamedPresence(APP_ID)
                    new.connect()
                    rpc, shown = new, None
                    out.put(("user", rpc.username))
                now = time.time()
                if now >= next_poll:
                    next_poll = now + core.POLL_SECONDS
                    try:
                        core.modes.load_maps()
                        items = core.fetch_battles()
                        tracker.add([core.parse(i, core.PLAYER_TAG) for i in items])
                        problem = None
                    except (requests.RequestException, ValueError) as e:
                        problem = explain(e)
                    core.PLAYER_ICON = None  # it may have been changed in the game
                if core.OPTIONS.get("player_icon") and not core.PLAYER_ICON:
                    core.PLAYER_ICON = player_icon()
                state = tracker.step(now)
                card = core.activity(state, icons) if state else None
                if card != shown:
                    if card:
                        rpc.update(**card)
                    else:
                        rpc.clear()
                    shown = card
                if state:
                    match = state[1]
                    out.put(("match", (match["brawler"], match["mode"],
                             pin(match["brawler_id"]),
                             picture(icons.get(match["icon_key"])))))
                if problem:
                    out.put(("status", (problem, True)))
                elif state and state[0] == "match":
                    out.put(("status", ("Showing your latest match!", False)))
                else:
                    out.put(("status", (WAITING, False)))
                pause(stop, 5)
            except Exception as e:  # usually Discord being closed
                print("Discord error:", repr(e))
                rpc = None
                out.put(("status", ("Can't reach Discord. Is it open?", True)))
                stop.wait(10)
    finally:
        if rpc:
            try:
                rpc.clear()
                rpc.close()
            except Exception:
                pass


class Animator:
    """Moves a few small pictures over the still background.

    Frames are prepared ahead, so animating only shifts or swaps ready-made
    images. Buttons grow a little under the mouse. Everything pauses
    while you are in another window, or the app is minimised.
    """

    TICK = 16  # milliseconds, about 60 frames a second

    def __init__(self, root, canvas, scale):
        self.root, self.canvas, self.scale = root, canvas, scale
        self.sprites, self.hover, self.spin = {}, None, 0
        self.background, self.buttons, self.pops = None, {}, {}
        self.last_hover, self.hopped, self.clock = None, 0, 0.0
        self.before = time.perf_counter()
        if os.name == "nt":  # otherwise Windows rounds short waits up unevenly
            import ctypes
            ctypes.windll.winmm.timeBeginPeriod(1)
        self.tick()

    def frames(self, name, picture, width, height):
        if isinstance(picture, list):  # an idle animation, one picture per frame
            return [self.frames("still", f, width, height)[0] for f in picture]
        big = ui.contain(picture, width, height)
        if name in ("gear", "mode"):  # these turn, so leave room for the corners
            side = math.ceil(math.hypot(*big.size))
            square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            square.paste(big, ((side - big.width) // 2, (side - big.height) // 2))
            angles = range(0, -360, -3) if name == "gear" else range(-7, 8)
            turned = [square.rotate(a, Image.BICUBIC) for a in angles]
        else:
            turned = [big]
        size = (max(1, round(turned[0].width * self.scale)), max(1, round(turned[0].height * self.scale)))
        return [ImageTk.PhotoImage(f.resize(size, Image.LANCZOS)) for f in turned]

    def show(self, wanted, background, buttons):
        self.background, self.buttons = background, buttons
        for name in [n for n in self.sprites if n not in wanted]:
            self.canvas.delete(self.sprites.pop(name)["item"])
        for name, (picture, width, height, (cx, cy)) in wanted.items():
            old = self.sprites.get(name)
            if old and old["source"] is picture:
                self.canvas.tag_raise(old["item"])
                continue
            if old:
                self.canvas.delete(old["item"])
            frames = self.frames(name, picture, width, height)
            x, y = cx * self.scale, cy * self.scale
            item = self.canvas.create_image(x, y, image=frames[len(frames) // 2 if name == "mode" else 0])
            self.sprites[name] = {"source": picture, "item": item, "frames": frames,
                                  "home": (x, y), "last": None, "video": isinstance(picture, list)}

    STEPS = 12          # sizes between resting and fully grown
    GROW = 0.14         # seconds to get there

    def pop_frames(self, name):
        """The button cut out of the picture, at a run of sizes up to 9% bigger."""
        (x1, y1, x2, y2), radius = self.buttons[name]
        cut = self.background.crop((x1, y1, x2, y2))
        cut.putalpha(ui.rounded(cut.size, radius))
        width, height = round(cut.width * self.scale), round(cut.height * self.scale)
        frames = []
        for step in range(1, self.STEPS + 1):
            grow = 0.09 * step / self.STEPS
            # even amounts, so the middle never shifts by a pixel from one size to the next
            size = (width + 2 * round(width * grow / 2), height + 2 * round(height * grow / 2))
            frames.append(ImageTk.PhotoImage(cut.resize(size, Image.BICUBIC)))
        return frames

    def pop(self, passed):
        if self.hover in self.buttons and self.hover not in self.pops:
            (x1, y1, x2, y2), _ = self.buttons[self.hover]
            item = self.canvas.create_image(round((x1 + x2) / 2 * self.scale), round((y1 + y2) / 2 * self.scale))
            self.pops[self.hover] = {"item": item, "amount": 0.0, "source": None, "last": None}
        for name, pop in list(self.pops.items()):
            if name in self.buttons:
                change = passed / self.GROW
                pop["amount"] = min(1.0, pop["amount"] + change) if name == self.hover \
                    else pop["amount"] - change
            if name not in self.buttons or pop["amount"] <= 0:
                self.canvas.delete(self.pops.pop(name)["item"])
                continue
            if pop["source"] is not self.background:  # the screen was redrawn
                pop["source"], pop["frames"], pop["last"] = self.background, self.pop_frames(name), None
            eased = pop["amount"] * pop["amount"] * (3 - 2 * pop["amount"])  # gentle start and stop
            step = max(0, round(eased * self.STEPS) - 1)
            if step != pop["last"]:
                self.canvas.itemconfig(pop["item"], image=pop["frames"][step])
                pop["last"] = step
        if "gear" in self.sprites:  # keep the gear on top of its button
            self.canvas.tag_raise(self.sprites["gear"]["item"])

    def away(self):
        # Tk reports no focused widget when another program is in front
        return self.root.state() in ("iconic", "withdrawn") or not str(self.root.tk.call("focus", "-displayof", "."))

    def rest(self):
        """Freeze where we are, and let any enlarged button shrink back."""
        for pop in self.pops.values():
            self.canvas.delete(pop["item"])
        self.pops, self.hover, self.last_hover = {}, None, None

    def tick(self):
        if self.away():
            self.rest()
            self.root.after(250, self.tick)  # only checking for your return
            return
        started = time.perf_counter()
        passed = min(0.05, started - self.before)  # by the clock, so a slow moment can't slow it down
        self.before = started
        self.clock += passed  # stands still while paused
        now = self.clock
        if self.hover != self.last_hover:
            if self.hover == "brawler":
                self.hopped = now
            self.last_hover = self.hover
        self.pop(passed)
        if self.hover == "gear" or self.spin:  # spin on hover, then finish the turn
            self.spin += 250 * passed  # degrees
            if self.spin >= 360:
                self.spin = self.spin % 360 if self.hover == "gear" else 0
        for name, sprite in self.sprites.items():
            x, y = sprite["home"]
            frame = 0
            if name == "gear":
                frame = int(self.spin / 3) % len(sprite["frames"])
            elif name == "mode":  # a slow wiggle
                frame = 7 + round(7 * math.sin(now * 2.2))
            elif sprite["video"]:  # play the loop, feet on the ground
                frame = int(now * idle.FPS + 0.5) % len(sprite["frames"])
            else:  # still pictures float up and down
                y += round(6 * self.scale * math.sin(now * 2.0))
            if name == "brawler":
                if now - self.hopped < 0.5:  # a hop on hover
                    y -= round(24 * self.scale * math.sin((now - self.hopped) * 2 * math.pi))
            state = (frame, round(y))
            if state != sprite["last"]:
                self.canvas.coords(sprite["item"], x, y)
                self.canvas.itemconfig(sprite["item"], image=sprite["frames"][frame])
                sprite["last"] = state
        spent = (time.perf_counter() - started) * 1000
        self.root.after(max(1, round(self.TICK - spent)), self.tick)


class App:
    def __init__(self, root, commands=None, hidden=False):
        """`hidden` starts it as just the icon by the clock."""
        self.commands = commands or queue.Queue()
        if hidden:
            root.withdraw()  # before anything is drawn, so nothing flashes up
        self.root, self.cfg = root, load_config()
        self.thread, self.stop, self.out = None, None, queue.Queue()
        self.view = {"on": False, "username": None, "status": "Your status is hidden.",
                     "bad": False}
        root.title("Brawl Stars Rich Presence")
        root.resizable(False, False)
        self.logo = tk.PhotoImage(file=str(HERE / "icon.png"))
        root.iconphoto(True, self.logo)
        if os.name == "nt":
            root.iconbitmap(default=str(HERE / "icon.ico"))

        width = min(ui.SIZE[0], int(root.winfo_screenwidth() * 0.55))
        width = max(width, 700)
        self.scale = width / ui.SIZE[0]
        self.size = (width, round(ui.SIZE[1] * self.scale))
        self.canvas = tk.Canvas(root, width=self.size[0], height=self.size[1],
                                highlightthickness=0, bg=BG)
        self.canvas.pack()
        self.item = self.canvas.create_image(0, 0, anchor="nw")
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "grabbed", None))
        self.grabbed = None
        self.animator = Animator(root, self.canvas, self.scale)
        self.canvas.bind("<Motion>", self.move)
        self.canvas.bind("<Leave>", lambda e: setattr(self.animator, "hover", None))
        self.tray = tray.start(Image.open(HERE / "icon.png"), self.commands, lambda: self.on)
        root.protocol("WM_DELETE_WINDOW", self.hide if self.tray else self.quit)
        if hidden and not self.tray:
            root.deiconify()  # never leave it running with no way to reach it
        self.remove_border()
        for option in core.OPTIONS:  # both are on unless switched off
            core.OPTIONS[option] = self.cfg.get(option, True)
        core.OPTIONS["player_icon"] = self.cfg.get("player_icon", False)  # off until chosen
        self.update_info, self.update_state, self.checked = None, None, 0
        self.releases, self.tip, self.notes_page = queue.Queue(), [], 0
        self.icon_locked, self.count, self.counting = 0, None, False  # the switch's cooldown
        self.screen, self.profile, self.owned = "main", {}, []
        self.entries, self.windows, self.seq, self.pending = {}, [], 0, None
        self.found = queue.Queue()
        self.videos, self.video_done = {}, queue.Queue()  # main screen animations
        self.help_tab, self.help_page, self.help_shot = "setup", 0, 0
        self.draw()
        threading.Thread(target=find_username, daemon=True, args=(APP_ID, self.out)).start()
        self.check_updates()
        self.poll()
        self.obey()
        if self.cfg.get("autostart"):
            startup.set_enabled(True)  # keeps the path right if the app has moved
            if all(self.cfg.get(key) for key in FIELDS):
                self.toggle()

    def remove_border(self):
        """No Windows title bar: the app draws its own close button."""
        x = max(0, (self.root.winfo_screenwidth() - self.size[0]) // 2)
        y = max(0, (self.root.winfo_screenheight() - self.size[1]) // 3)
        self.root.geometry(f"+{x}+{y}")
        self.root.overrideredirect(True)
        if os.name == "nt":
            self.root.bind("<Map>", lambda e: e.widget is self.root
                           and self.root.after(10, self.keep_on_taskbar))
        if self.root.state() != "withdrawn":
            self.root.after(50, self.show)

    def use_our_icon(self, window):
        """Hand Windows our icon directly, or the taskbar may show Python's."""
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.SendMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.HANDLE)
        for which, metric in ((0, 49), (1, 11)):  # small and big, at the size Windows wants
            side = user32.GetSystemMetrics(metric)
            icon = user32.LoadImageW(None, str(HERE / "icon.ico"), 1, side, side, 0x10)
            if icon:
                user32.SendMessageW(window, 0x80, which, icon)  # WM_SETICON

    def keep_on_taskbar(self):
        """Borderless windows lose their taskbar button, so ask Windows for it back."""
        import ctypes
        user32 = ctypes.windll.user32
        window = user32.GetParent(self.root.winfo_id())
        self.use_our_icon(window)
        style = user32.GetWindowLongW(window, -20)          # extended style
        if style & 0x40000 or self.root.state() == "withdrawn":
            return
        user32.SetWindowLongW(window, -20, (style & ~0x80) | 0x40000)
        self.root.withdraw()  # the taskbar notices when it reappears
        self.root.after(20, self.show)

    def drag(self, event):
        if self.grabbed:
            x, y = self.grabbed
            self.root.geometry(f"+{event.x_root - x}+{event.y_root - y}")

    def move(self, event):
        target = self.animator.hover = self.hit(event)
        live = target and not (target == "update" and not self.update_info)
        self.canvas.config(cursor="hand2" if live else "")
        self.tooltip(target)

    def tooltip(self, target):
        """The note under the update arrow."""
        for item in self.tip:
            self.canvas.delete(item)
        self.tip = []
        if target != "update" or self.screen != "settings":
            return
        if self.update_state:
            note = self.update_state
        elif self.update_info:
            note = f"Version {self.update_info['version']} is ready. Click to update."
        else:
            note = "No update is currently available. Check back soon."
        x, y = (ui.UPDATE[0] + ui.UPDATE[2]) / 2 * self.scale, (ui.UPDATE[3] + 14) * self.scale
        words = self.canvas.create_text(x, y, text=note, anchor="n", fill="#ffffff",
                                        font=("Arial", -max(12, round(17 * self.scale)), "bold"))
        x1, y1, x2, y2 = self.canvas.bbox(words)
        back = self.canvas.create_rectangle(x1 - 10, y1 - 5, x2 + 10, y2 + 5, fill="#0e101e",
                                            outline="#50c6f0", width=2)
        self.canvas.tag_raise(words, back)
        self.tip = [back, words]

    def icon_wait(self):
        """Whole seconds until the player icon switch can be flipped again."""
        return max(0, math.ceil(self.icon_locked - time.monotonic()))

    def countdown(self):
        """The seconds left, written under the player icon switch."""
        if self.count:
            self.canvas.delete(self.count[0])
            self.count = None
        left = self.icon_wait()
        if not left or self.screen != "settings":
            return
        label = Image.new("RGBA", (150, 34))
        ui.text(label, 75, 17, f"Wait {left}s", ui.font("lilita.woff", 22), ui.GOLD, stroke=2)
        k = self.scale
        photo = ImageTk.PhotoImage(label.resize((round(150 * k), round(34 * k)), Image.LANCZOS))
        x1, _, x2, bottom = ui.ICON_PILL
        item = self.canvas.create_image((x1 + x2) / 2 * k, (bottom + 19) * k, image=photo)
        self.count = item, photo  # the picture is lost unless it is held on to

    def count_down(self):
        self.counting = self.icon_wait() > 0
        if self.counting:
            self.countdown()
            self.root.after(200, self.count_down)
        elif self.screen == "settings":
            self.draw()  # the switch can be used again

    def check_updates(self):
        """Ask GitHub now and then, in the background."""
        if time.time() - self.checked < 900:
            return
        self.checked = time.time()

        def ask():
            try:
                self.releases.put(("info", updates.check()))
            except (requests.RequestException, ValueError, KeyError) as e:
                print("Could not check for updates:", e)
                self.releases.put(("offline", None))
        threading.Thread(target=ask, daemon=True).start()

    def start_update(self):
        info = self.update_info
        if not info or self.update_state == "Downloading the update...":
            return
        if not messagebox.askyesno("Update Brawl Stars RPC",
                                   f"Install version {info['version']} now?\nThe app will close and reopen.",
                                   parent=self.root):
            return
        self.update_state = "Downloading the update..."
        self.tooltip("update")

        def fetch():
            try:
                self.releases.put(("file", updates.download(info)))
            except (requests.RequestException, ValueError, OSError) as e:
                print("Update failed:", e)
                self.releases.put(("failed", None))
        threading.Thread(target=fetch, daemon=True).start()

    def obey(self):
        """Act on clicks from the tray icon, or from opening the app a second time."""
        while not self.commands.empty():
            command = self.commands.get()
            if command == "show":
                self.show()
            elif command == "toggle":
                if not all(self.cfg.get(key) for key in FIELDS):
                    self.show()  # the settings screen needs to be seen
                self.toggle()
            elif command == "quit":
                self.quit()
                return
        self.root.after(200, self.obey)

    def show(self):
        self.root.deiconify()
        self.root.attributes("-topmost", True)  # Windows may otherwise leave it behind
        self.root.attributes("-topmost", False)
        self.root.focus_force()

    def hide(self):
        """The X button: keep running, out of the way."""
        if self.screen in ("help", "notes"):
            self.close_help()
        if self.screen == "settings":
            self.close_settings()
        self.root.withdraw()

    def refresh_tray(self):
        if self.tray:
            self.tray.update_menu()  # keeps the tick next to "On" right

    def draw(self):
        buttons = None
        self.tooltip(None)
        if self.screen == "main":
            frame = ui.render(**self.view, moving=True)
            moving = ui.icons("main", self.pin_video() or self.view.get("portrait"), self.view.get("icon"))
        elif self.screen == "help":
            frame, moving = helppage.render(self.help_tab, self.help_page, self.help_shot), {}
            buttons = helppage.buttons(self.help_tab, self.help_page, self.help_shot)
        elif self.screen == "notes":
            frame, moving = helppage.render_notes(self.notes_page, self.update_info), {}
            buttons = helppage.note_buttons(self.notes_page, len(helppage.note_pages(self.update_info)))
        else:
            switches = {"autostart": self.cfg.get("autostart"),
                        "pin_animation": self.cfg.get("pin_animation"), **core.OPTIONS}
            still = {k: v for k, v in self.profile.items() if k != "video"}
            frame = ui.render_settings(**still, switches=switches, moving=True,
                                       update=bool(self.update_info))
            buttons = ui.buttons("settings")
            if self.update_info:
                buttons["update"] = (ui.UPDATE, 16)
            if self.icon_wait():
                del buttons["player_icon"]  # no hover pop while it is locked
            moving = ui.icons("settings", brawler=self.profile.get("video") or self.profile.get("brawler"))
        self.photo = ImageTk.PhotoImage(frame.resize(self.size, Image.LANCZOS))
        self.canvas.itemconfig(self.item, image=self.photo)
        self.animator.show(moving, frame, buttons or ui.buttons(self.screen))
        self.countdown()

    def pin_video(self):
        """The match brawler's idle animation, if that setting is on and it's ready."""
        name = self.view.get("brawler")
        if not (name and self.cfg.get("pin_animation")):
            return None
        if name not in self.videos:  # read it in the background, then redraw
            while len(self.videos) >= 3:  # only the last few are kept in memory
                del self.videos[next(iter(self.videos))]
            self.videos[name] = None
            threading.Thread(target=lambda: self.video_done.put((name, idle.load(name, 330, 282))),
                             daemon=True).start()
        return self.videos[name]

    def update(self, **changes):
        if any(self.view.get(k) != v for k, v in changes.items()):
            self.view.update(changes)
            if self.screen == "main":
                self.draw()

    def hit(self, event):
        x, y = event.x / self.scale, event.y / self.scale
        if self.screen == "main":
            x, y = x + ui.OX, y + ui.OY
            areas = (("toggle", ui.TOGGLE), ("gear", ui.GEAR), ("hide", ui.HIDE))
        elif self.screen == "help":
            areas = [(name, box) for name, (box, _) in
                     helppage.buttons(self.help_tab, self.help_page, self.help_shot).items()]
        elif self.screen == "notes":
            total = len(helppage.note_pages(self.update_info))
            areas = [(name, box) for name, (box, _) in helppage.note_buttons(self.notes_page, total).items()]
        else:
            areas = (("close", ui.CLOSE), ("help", ui.HELP), ("pin_animation", ui.PIN_SWITCH),
                     ("update", ui.UPDATE), ("notes", ui.NOTES_BUTTON), ("player_icon", ui.ICON_PILL),
                     *((setting, box) for setting, _, box in ui.SWITCHES)) + ((("brawler", ui.BRAWLER),) if self.owned else ())
        areas = (("policy", ui.policy_box()), *areas)  # on every screen
        for name, (x1, y1, x2, y2) in areas:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return name

    def click(self, event):
        target = self.hit(event)
        self.canvas.focus_set()
        if target is None:  # bare background: drag the window by it
            self.grabbed = (event.x_root - self.root.winfo_rootx(),
                            event.y_root - self.root.winfo_rooty())
        elif target == "policy":
            webbrowser.open(ui.POLICY_URL)
        elif target == "hide":
            (self.hide if self.tray else self.quit)()
        elif target == "toggle":
            self.toggle()
        elif target == "gear":
            self.open_settings()
        elif self.screen == "help":
            self.help_click(target)
        elif self.screen == "notes":
            if target == "close":
                self.close_help()
            else:
                self.notes_page += 1 if target == "next" else -1
                self.draw()
        elif target == "update":
            self.start_update()
        elif target == "notes":
            self.open_help("notes")
        elif target == "help":
            self.open_help()
        elif target == "pin_animation":
            self.cfg["pin_animation"] = not self.cfg.get("pin_animation")
            save_config(self.cfg)
            self.draw()
        elif target == "close":
            self.close_settings()
        elif target == "player_icon" and self.icon_wait():
            return
        elif target in core.OPTIONS:
            core.OPTIONS[target] = self.cfg[target] = not core.OPTIONS[target]
            save_config(self.cfg)
            nudge.set()  # redo the Discord status now, if it is on
            if target == "player_icon":
                self.icon_locked = time.monotonic() + ICON_COOLDOWN
                if not self.counting:
                    self.counting = True
                    self.root.after(200, self.count_down)
            self.draw()
        elif target == "autostart":
            enabled = not self.cfg.get("autostart")
            if startup.set_enabled(enabled):
                self.cfg["autostart"] = enabled
                save_config(self.cfg)
                self.draw()
        elif target == "brawler":
            self.choose_brawler(event)

    @property
    def on(self):
        return self.stop is not None and not self.stop.is_set()

    def toggle(self):
        if self.on:
            self.stop.set()
            self.update(on=False, status="Your status is hidden.", bad=False)
            self.refresh_tray()
            return
        if self.thread and self.thread.is_alive():
            return  # still switching off
        if not all(self.cfg.get(key) for key in FIELDS):
            self.open_settings()
            return
        self.stop, self.out = threading.Event(), queue.Queue()
        self.thread = threading.Thread(target=worker, args=(dict(self.cfg), self.stop, self.out), daemon=True)
        self.update(on=True, status="Connecting...", bad=False)
        self.thread.start()
        self.refresh_tray()

    def poll(self):
        while not self.out.empty():
            kind, value = self.out.get()
            if kind == "user":
                self.update(username=value)
            elif self.on and kind == "status":
                self.update(status=value[0], bad=value[1])
            elif self.on and kind == "match":
                self.update(brawler=value[0], mode=value[1], portrait=value[2], icon=value[3])
        while not self.video_done.empty():
            name, frames = self.video_done.get()
            if name in self.videos:
                self.videos[name] = frames
                if self.screen == "main":
                    self.draw()
        while not self.releases.empty():
            kind, value = self.releases.get()
            if kind == "info":
                self.update_info, self.update_state = value, None
                if self.screen == "settings":
                    self.draw()
            elif kind == "offline":
                self.checked, self.update_state = 0, None  # try again next time
                if not self.update_info:
                    self.update_state = "Couldn't check for updates. Are you online?"
            elif kind == "failed":
                self.update_state = "The update didn't download. Try again later."
            elif kind == "file":
                updates.run(value)
                self.quit()
                return
        while not self.found.empty():
            _, (seq, profile, owned) = self.found.get()
            if seq == self.seq:  # ignore answers to older lookups
                self.profile, self.owned = profile, owned
                if self.screen == "settings":
                    self.draw()
        self.root.after(500, self.poll)

    def open_settings(self):
        self.screen, self.before = "settings", dict(self.cfg)
        self.make_entries()
        self.draw()
        self.lookup()
        self.check_updates()

    def make_entries(self):
        for key in FIELDS:
            x1, y1, x2, y2 = (v * self.scale for v in ui.BOXES[key])
            entry = tk.Entry(self.canvas, bd=0, highlightthickness=0, bg="#ffffff", fg="#101010",
                             insertbackground="#101010", show="*" if key == "api_key" else "",
                             font=("Arial", -max(14, round(24 * self.scale)), "bold"))
            entry.insert(0, self.cfg.get(key, ""))
            entry.bind("<KeyRelease>", lambda e: self.typed())
            entry.bind("<<Paste>>", lambda e: self.root.after(50, self.typed))
            entry.bind("<Button-1>", lambda e: e.widget.focus_force())  # borderless windows need this
            pad = (y2 - y1) * 0.4
            self.windows.append(self.canvas.create_window(
                x1 + pad, (y1 + y2) / 2, anchor="w", window=entry,
                width=x2 - x1 - 2 * pad, height=(y2 - y1) * 0.7))
            self.entries[key] = entry

    def remove_entries(self):
        for window in self.windows:
            self.canvas.delete(window)
        for entry in self.entries.values():
            entry.destroy()
        self.entries, self.windows = {}, []

    def open_help(self, screen="help"):
        self.read_entries()
        save_config(self.cfg)
        self.remove_entries()
        self.screen, self.help_tab, self.help_page = screen, "setup", 0
        self.help_shot, self.notes_page = 0, 0
        self.draw()

    def close_help(self):
        self.screen = "settings"
        self.make_entries()
        self.draw()

    def help_click(self, target):
        if target == "close":
            self.close_help()
            return
        if target in ("shot_prev", "shot_next"):
            self.help_shot += 1 if target == "shot_next" else -1
        elif target != "link":
            self.help_shot = 0  # a new page starts at its first picture
        if target in ("setup", "faq"):
            self.help_tab, self.help_page = target, 0
        elif target == "prev":
            self.help_page -= 1
        elif target == "next":
            self.help_page += 1
        elif target == "link":
            webbrowser.open(helppage.STEPS[self.help_page][2])
        self.draw()

    def read_entries(self):
        values = {key: e.get().strip() for key, e in self.entries.items()}
        tag = values["player_tag"].upper().lstrip("#")
        values["player_tag"] = "#" + tag if tag else ""
        self.cfg.update(values)

    def typed(self):
        if self.screen != "settings":
            return
        before = dict(self.cfg)
        self.read_entries()
        if before == self.cfg:
            return
        self.seq += 1  # what was on screen is out of date
        self.profile, self.owned = {}, []
        self.draw()
        if self.pending:
            self.root.after_cancel(self.pending)
        self.pending = self.root.after(900, self.lookup)

    def lookup(self):
        self.pending = None
        if self.screen != "settings" or not (self.cfg.get("api_key") and self.cfg.get("player_tag")):
            return
        self.seq += 1
        self.profile, self.owned = {"message": "Looking for account...", "good": True}, []
        self.draw()
        threading.Thread(target=profile_worker, daemon=True,
                         args=(self.seq, dict(self.cfg), self.found)).start()

    def choose_brawler(self, event):
        menu = tk.Menu(self.root, tearoff=False)
        for i, (name, brawler_id) in enumerate(self.owned):
            menu.add_command(label=name, columnbreak=i > 0 and i % 20 == 0,
                             command=lambda b=brawler_id: self.set_favorite(b))
        menu.tk_popup(event.x_root, event.y_root)

    def set_favorite(self, brawler_id):
        self.cfg["favorite"] = brawler_id
        save_config(self.cfg)
        self.lookup()

    def close_settings(self):
        self.read_entries()
        save_config(self.cfg)
        self.remove_entries()
        self.screen = "main"
        if self.on and any(self.cfg.get(k) != self.before.get(k) for k in FIELDS):
            self.toggle()  # switch off so the new settings apply next time
        self.draw()
        if not self.view["username"]:
            threading.Thread(target=find_username, daemon=True, args=(APP_ID, self.out)).start()

    def quit(self):
        if self.screen in ("help", "notes"):
            self.close_help()
        if self.screen == "settings":
            self.close_settings()
        if self.stop:
            self.stop.set()
            self.thread.join(timeout=3)
        if self.tray:
            self.tray.stop()
        self.root.destroy()


def without_console():
    """Started with python.exe, a black window sits beside the app: reopen without it."""
    if os.name != "nt" or getattr(sys, "frozen", False):
        return False
    python = Path(sys.executable)
    windowless = python.with_name("pythonw.exe")
    if python.name.lower() != "python.exe" or not windowless.exists():
        return False
    subprocess.Popen([str(windowless), str(Path(__file__).resolve()), *sys.argv[1:]])
    return True


def main():
    if without_console():
        return
    if os.name == "nt":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BrawlStarsRPC")
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # keeps the art sharp
        except (AttributeError, OSError):
            pass
    hidden, commands = "--tray" in sys.argv, queue.Queue()
    if not tray.only_copy(commands, show=not hidden):
        return  # already running
    window = tk.Tk()
    App(window, commands, hidden)
    window.mainloop()


if __name__ == "__main__":
    if sys.stdout is None:  # the windowed .exe has no console
        sys.stdout = sys.stderr = open(os.devnull, "w")
    try:
        main()
    except Exception:
        report = traceback.format_exc()
        print(report)
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        (CONFIG.parent / "error.log").write_text(report, encoding="utf-8")
        messagebox.showerror("Brawl Stars RPC could not start", report[-1500:])
