"""Unofficial Brawl Stars Rich Presence: replays your finished matches as the "current" one."""
import re
import time
from urllib.parse import quote

import requests
from pypresence import Presence

import modes

# Discord can't show a file from your PC, so these use uploaded art asset names.
# The black-background portraits live in a GitHub repository as icon_0.png, ...
PORTRAITS_URL = "https://raw.githubusercontent.com/asosa0201-glitch/brawl-portraits/main/icon_{}.png"
_portraits = {}  # number: (when checked, link)
# Switched from the app's settings screen.
OPTIONS = {"show_stats": True, "show_result": True}
STATS_URL = "https://brawlhub.gg/player/{}/"
# Showdown has placings instead of win/loss: finishing this high counts as a win.
WINNING_RANK = {"Solo Showdown": 4, "Duo Showdown": 2, "Trio Showdown": 2,
                "Loaded Showdown": 4, "Loaded Duo Showdown": 2}
RESULTS = {"victory": "Won", "defeat": "Lost", "draw": "Draw"}
LOG_FILE = None  # set by the app; keeps the raw battle log for troubleshooting

# ---- Fill these in -------------------------------------------------------
DISCORD_APP_ID = "YOUR_DISCORD_APPLICATION_ID"  # name the application "Brawl Stars"
API_KEY = "YOUR_BRAWL_STARS_API_KEY"
PLAYER_TAG = "#YOURTAG"
# -------------------------------------------------------------------------

POLL_SECONDS = 30
IDLE_SECONDS = 10 * 60      # hide the status after this long with no new match
DEFAULT_DURATION = 150      # used when a battle has no duration (e.g. Showdown)
BRAWLER_ICON = "https://cdn.brawlify.com/brawlers/borderless/{}.png"


def norm(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def pretty(mode):
    """brawlBall -> Brawl Ball"""
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", mode)
    return words[:1].upper() + words[1:]


def load_mode_icons():
    return modes.ICONS


def large_image(brawler_id):
    """Your GitHub portrait if there is one, otherwise the image site's."""
    number = brawler_id - 16000000
    checked, link = _portraits.get(number, (0, None))
    if time.time() - checked < 600:
        return link
    url = PORTRAITS_URL.format(number)
    try:
        r = requests.head(url, timeout=10)
        if r.status_code == 200:
            # Discord remembers pictures by link, so change it when the file changes.
            version = re.sub(r"[^a-zA-Z0-9]", "", r.headers.get("ETag", ""))[-10:]
            link = f"{url}?v={version}" if version else url
        elif r.status_code == 404:
            link = BRAWLER_ICON.format(brawler_id)
    except requests.RequestException as e:
        print("Could not check the portrait:", e)
    link = link or BRAWLER_ICON.format(brawler_id)
    _portraits[number] = (time.time(), link)
    return link


def fetch_battles():
    url = f"https://api.brawlstars.com/v1/players/{quote(PLAYER_TAG)}/battlelog"
    r = requests.get(url, headers={"Authorization": f"Bearer {API_KEY}"}, timeout=15)
    r.raise_for_status()
    if LOG_FILE:
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            LOG_FILE.write_text(r.text, encoding="utf-8")
        except OSError as e:
            print("Could not save the battle log:", e)
    return r.json().get("items", [])


def outcome(battle, mode):
    """Returns "Won", "Lost", "Draw", or None if the log doesn't say."""
    result = RESULTS.get(battle.get("result"))
    rank = battle.get("rank")
    if not result and rank and mode in WINNING_RANK:
        result = "Won" if rank <= WINNING_RANK[mode] else "Lost"
    return result


def parse(item, tag):
    """Turn one battle log entry into what we display, or None if you're not in it."""
    battle = item.get("battle", {})
    people = list(battle.get("players", []))
    for team in battle.get("teams", []):
        people.extend(team)
    for p in people:
        if norm(p.get("tag")) != norm(tag):
            continue
        brawler = p.get("brawler") or (p.get("brawlers") or [None])[0]
        if not brawler:
            return None
        mode = battle.get("mode") or item.get("event", {}).get("mode") or "unknown"
        team_size = next((len(t) for t in battle.get("teams", []) if p in t), 0)
        label = modes.identify(battle, item.get("event", {}), team_size) or pretty(mode)
        return {
            "time": item["battleTime"],
            "mode": label,
            "result": outcome(battle, label),
            "icon_key": norm(label),
            "brawler": brawler["name"].title(),
            "brawler_id": brawler["id"],
            "duration": battle.get("duration") or DEFAULT_DURATION,
        }
    return None


class Tracker:
    """Decides what to show. New matches are queued and played back in order."""

    def __init__(self):
        self.last_seen = None
        self.queue = []
        self.current = None
        self.started = 0

    def add(self, matches):
        matches = sorted((m for m in matches if m), key=lambda m: m["time"])
        if self.last_seen is None:  # first check: ignore old history
            self.last_seen = matches[-1]["time"] if matches else ""
            return
        new = [m for m in matches if m["time"] > self.last_seen]
        if new:
            self.last_seen = new[-1]["time"]
            self.queue = (self.queue + new)[-2:]  # don't fall far behind

    def step(self, now):
        """Returns ("match", match, start), ("menu", match, start) or None."""
        done = self.current and now - self.started >= self.current["duration"]
        if self.queue and (not self.current or done):
            self.current, self.started = self.queue.pop(0), now
            done = False
        if not self.current:
            return None
        ended = self.started + self.current["duration"]
        if done and now - ended >= IDLE_SECONDS:
            self.current = None
            return None
        if done:
            return ("menu", self.current, int(ended))
        return ("match", self.current, int(self.started))


PLAYER_ICON = None  # link to your in-game profile picture


def activity(state, icons):
    kind, m, start = state
    card = {
        "large_image": large_image(m["brawler_id"]),
        "large_text": m["brawler"],
        "start": start,
    }
    if OPTIONS.get("player_icon") and PLAYER_ICON:
        card["large_image"] = PLAYER_ICON
    if OPTIONS["show_stats"]:
        tag = PLAYER_TAG.strip().lstrip("#").upper()
        card["buttons"] = [{"label": "See my Stats!", "url": STATS_URL.format(quote(tag))}]
    if kind == "menu":
        last = f"Last played: {m['brawler']}"
        if OPTIONS["show_result"] and m.get("result"):
            # Discord can't color text, so a colored dot does the job.
            dot = {"Won": "\U0001F7E2", "Lost": "\U0001F534", "Draw": "\u26AA"}[m["result"]]
            last += f" | {dot} {m['result']}"
        card.update(details="Between matches", state=last)
        return card
    card.update(details=m["mode"], state=m["brawler"])
    icon = icons.get(m["icon_key"])
    if icon:
        card.update(small_image=icon, small_text=m["mode"])
    return card


def main():
    icons = load_mode_icons()
    rpc = Presence(DISCORD_APP_ID)
    rpc.connect()
    tracker, shown, next_poll = Tracker(), None, 0
    print("Running. Play a match! Press Ctrl+C to stop.")
    while True:
        now = time.time()
        if now >= next_poll:
            next_poll = now + POLL_SECONDS
            try:
                tracker.add([parse(i, PLAYER_TAG) for i in fetch_battles()])
            except requests.RequestException as e:
                print("Brawl Stars API error:", e)
        state = tracker.step(now)
        card = activity(state, icons) if state else None
        if card != shown:
            if card:
                rpc.update(**card)
            else:
                rpc.clear()
            shown = card
        time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
