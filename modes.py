"""Works out which gamemode a battle really was, and which icon goes with it."""
import re

import requests

ICON_URL = "https://cdn.brawlify.com/game-modes/regular/{}.png"

# name shown: icon number
MODES = {
    "Gem Grab": 48000000, "Heist": 48000002, "Bounty": 48000003, "Brawl Ball": 48000005,
    "Solo Showdown": 48000006, "Big Game": 48000007, "Robo Rumble": 48000008,
    "Duo Showdown": 48000009, "Boss Fight": 48000010, "Takedown": 48000014,
    "Lone Star": 48000015, "Present Plunder": 48000016, "Hot Zone": 48000017,
    "Super City Rampage": 48000018, "Knockout": 48000020, "Basket Brawl": 48000022,
    "Volley Brawl": 48000023, "Duels": 48000024, "Wipeout": 48000025,
    "Wipeout 5v5": 48000031, "Brawl Ball 5v5": 48000032, "Gem Grab 5v5": 48000033,
    "Knockout 5v5": 48000035, "Paint Brawl": 48000037, "Trio Showdown": 48000038,
    "Soul Collector": 48000040, "Brawl Hockey": 48000045, "Brawl Arena": 48000048,
    "Brawl Ball 2v2": 48000049, "Token Run": 48000055, "Treasure Hunt": 48000056,
    "Loaded Showdown": 48000072, "Super Ball": 48000076, "Loaded Duo Showdown": 48000078,
    "Food Fight": 48000080,
    "Brawl Hockey 5v5": 48000045,  # no 5v5 icon listed, so use the hockey one
}


def key(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


NAMES = {key(name): name for name in MODES}
NAMES["siege"] = "Treasure Hunt"  # the log still reports Treasure Hunt as Siege
BY_ID = {number: name for name, number in MODES.items() if name != "Brawl Hockey 5v5"}
ICONS = {key(name): ICON_URL.format(number) for name, number in MODES.items()}


MAPS_URL = "https://api.brawlapi.com/v1/maps"
MAP_MODES = {}  # map number -> mode number, filled in by load_maps()


def load_maps():
    """The log can call a Brawl Hockey match "brawlBall", but the map gives it away."""
    if MAP_MODES:
        return
    try:
        r = requests.get(MAPS_URL, timeout=20, headers={"User-Agent": "bs-presence"})
        r.raise_for_status()
        for m in r.json()["list"]:
            mode = m.get("gameMode") or {}
            MAP_MODES[m["id"]] = mode.get("scId") or mode.get("id")
    except (requests.RequestException, KeyError, TypeError, ValueError) as e:
        print("Could not load the map list:", e)


def identify(battle, event, team_size):
    """Return the display name, or None if it's a mode we don't know."""
    # The mode number is the most exact clue, then the event, then the battle.
    name = BY_ID.get(event.get("modeId"))
    for raw in (event.get("mode"), battle.get("mode")):
        name = name or NAMES.get(key(raw))
    if name in (None, "Brawl Ball", "Solo Showdown", "Duo Showdown"):
        name = BY_ID.get(MAP_MODES.get(event.get("id"))) or name
    if name in ("Solo Showdown", "Duo Showdown") and team_size == 3:
        return "Trio Showdown"
    if team_size == 5 and name and f"{name} 5v5" in MODES:
        return f"{name} 5v5"
    return name
