"""Loads a brawler's looping idle animation.

Looks in an "animations" folder for Name.webm, loose or inside a .zip, so the
exported zips can be dropped in as they are.
"""
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

FPS = 25                  # the same rate the window animates at
WIDTH, HEIGHT = 960, 480  # decode at half size: still bigger than it is shown
ALIASES = {"colonelruffs": "ruffs"}
# Some models drag extra bits below them that throw off the framing. The number
# is how much of the picture's height to keep, counted from the top.
TRIM = {"hank": 0.76,      # hides the second model under him, so he fills the panel
        "chester": 0.89}   # hides two stray bells


def simple(name):
    """'LARRY & LAWRIE', 'Larry and Lawrie' and 'larry and lawrie.webm' all match."""
    key = "".join(c for c in name.lower().replace("&", "and") if c.isalnum())
    return ALIASES.get(key, key)


def folders():
    if getattr(sys, "frozen", False):  # the .exe sits in dist, inside the app folder
        here = Path(sys.executable).parent
        places = [here, here.parent]
    else:
        places = [Path(__file__).resolve().parent]
    places.append(Path(os.environ.get("APPDATA", Path.home())) / "BrawlStarsRPC")
    return [p / "animations" for p in places]


def find(name):
    """The video's bytes, or None."""
    wanted = simple(name)
    for folder in folders():
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*.webm")):  # single videos win over zips
            if simple(path.stem) == wanted:
                return path.read_bytes()
        for path in sorted(folder.glob("*.zip")):
            try:
                with zipfile.ZipFile(path) as z:
                    for entry in z.namelist():
                        if entry.lower().endswith(".webm") and simple(Path(entry).stem) == wanted:
                            return z.read(entry)
            except (OSError, zipfile.BadZipFile) as e:
                print("Could not read", path, e)
    return None


def decode(video):
    import imageio_ffmpeg
    handle, temp = tempfile.mkstemp(suffix=".webm")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(video)
        # libvpx is named on purpose: ffmpeg's own VP9 reader drops transparency
        result = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-c:v", "libvpx-vp9", "-i", temp,
             "-vf", f"fps={FPS},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
                    f"pad={WIDTH}:{HEIGHT}:-1:-1:color=black@0,format=rgba",
             "-frames:v", "200", "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
            capture_output=True, timeout=60, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # no black box
    finally:
        os.remove(temp)
    size = WIDTH * HEIGHT * 4
    data = result.stdout
    return [Image.frombuffer("RGBA", (WIDTH, HEIGHT), data[i:i + size], "raw", "RGBA", 0, 1)
            for i in range(0, len(data) - size + 1, size)]


# Brawlers that carry something tall are drawn a little larger, so they aren't tiny.
BOOST = {"gus": 1.12}


def outline(frames):
    """One box holding the brawler in every frame, or None."""
    boxes = [f.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox() for f in frames]
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def load(name, width, height):
    """Frames cropped to the brawler and fitted to width x height, or None."""
    try:
        video = find(name)
        if not video:
            return None
        frames = decode(video)
        box = outline(frames)  # the same crop for every frame
        keep = TRIM.get(simple(name))
        if box and keep:
            cut = box[1] + round((box[3] - box[1]) * keep)
            frames = [f.crop((0, 0, f.width, cut)) for f in frames]
            box = outline(frames)  # centre on what is left
        if not box:
            return None
        tall = height * BOOST.get(simple(name), 1)
        scale = min(width / (box[2] - box[0]), tall / (box[3] - box[1]))
        size = (max(1, round((box[2] - box[0]) * scale)), max(1, round((box[3] - box[1]) * scale)))
        return [f.crop(box).resize(size, Image.LANCZOS) for f in frames]
    except Exception as e:  # a missing or odd video just means the still picture
        print("Could not play the idle animation:", repr(e))
        return None
