#!/usr/bin/env python3
"""Capture the app's screens from a BUSY Bar and render them for the docs.

The bar's display pixels are round lamps with gaps, not square pixels; squares
are also what `/api/screen` hands back, with red and blue exchanged relative to
the panel. This tool drives the app over the bar's own input API, captures the
states, undoes the colour swap, and renders every pixel as a round lamp — the
way the panel actually looks.

    python3 tools/make-screenshots.py --addr <host> [--out docs] [--catalog screenshots]

The app must be installed. The tool quits whatever is running and launches this
app itself, so it need not be up beforehand. It sets the duration to 25 s
through the encoder for the long states and restores 5 s at the end. Output: the
five state images, a state stack, and a countdown GIF (one full run, warning and
finish included).

With --catalog DIR it also writes the Apps Catalog front-screen shots: the raw,
colour-corrected framebuffer at exactly 72x16 px (no lamp rendering), which is
the size the catalog requires. The first file is the app card cover.
"""

import argparse
import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

STATE_NAMES = ["ready", "running", "paused", "warning", "finished"]

# Raw 72x16 framebuffer shots for the Apps Catalog, in card order: the running
# countdown is the cover, then the red warning, the sideways-hourglass pause,
# and the finish. These are real panel pixels, not the lamp renderings.
CATALOG_FRONT = [
    ("running", "front-1.png"),
    ("warning", "front-2.png"),
    ("paused", "front-3.png"),
    ("finished", "front-4.png"),
]

# Lamp rendering: each framebuffer pixel becomes a circle with a gap, drawn at
# a supersampled size and scaled down, which is what makes the edges smooth.
SUPERSAMPLE = 4
LAMP_GAP = 0.22


def render_lamps(img, scale):
    s = scale * SUPERSAMPLE
    diameter = s - max(2, int(round(s * LAMP_GAP)))
    big = Image.new("RGB", (img.width * s, img.height * s), (0, 0, 0))
    draw = ImageDraw.Draw(big)
    px = img.load()
    offset = (s - diameter) // 2
    for y in range(img.height):
        for x in range(img.width):
            color = px[x, y]
            if max(color) == 0:
                continue
            x0 = x * s + offset
            y0 = y * s + offset
            draw.ellipse((x0, y0, x0 + diameter, y0 + diameter), fill=color)
    return big.resize((img.width * scale, img.height * scale), Image.LANCZOS)


APP_ID = "net.ralphm.timer"

# The bar's front display and this app's own hourglass frames, used to prove a
# captured frame really is this app: Weather and the built-in Clock are also JS
# apps that draw white text, so colour heuristics alone cannot tell them apart.
IMAGES_DIR = Path(__file__).resolve().parent.parent / "src" / "images"
ICON_COLS = 9


class Bar:
    def __init__(self, addr, app_id=APP_ID):
        self.base = f"http://{addr}"
        self.app_id = app_id

    def press(self, key, wait=0.0):
        urllib.request.urlopen(f"{self.base}/api/input?key={key}", data=b"", timeout=5).read()
        if wait:
            time.sleep(wait)

    def get(self, path):
        return urllib.request.urlopen(f"{self.base}{path}", timeout=5).read()

    def post(self, path):
        return urllib.request.urlopen(urllib.request.Request(
            f"{self.base}{path}", data=b""), timeout=5).read()

    def launch(self):
        """Quit whatever JS app is up, then start this app, so the frame we
        capture is ours and not the built-in Weather/Clock the launcher shows.

        A quit with nothing running answers 409; that already is the state we
        want, so it is ignored rather than propagated.
        """
        try:
            self.post("/api/apps/quit")
        except urllib.error.HTTPError as exc:
            if exc.code != 409:            # 409 = nothing running = already the state we want
                raise
        time.sleep(0.3)
        self.post(f"/api/apps/launch?app_id={self.app_id}")

    def screen(self):
        """The front display as logical pixels, colour order corrected.

        The endpoint answers base64 of the raw framebuffer bytes (its
        image/bmp content type notwithstanding), three bytes per pixel in BGR
        order, and the capture has red and blue exchanged relative to the
        panel.
        """
        raw = base64.b64decode(
            urllib.request.urlopen(f"{self.base}/api/screen?display=0", timeout=5).read()
        )
        img = Image.frombytes("RGB", (72, 16), raw)
        r, g, b = img.split()
        return Image.merge("RGB", (b, g, r))


def red_ink(img):
    px = img.load()
    return sum(1 for y in range(16) for x in range(20, 72)
               if px[x, y][0] > 150 and px[x, y][1] < 80)


def white_ink(img):
    px = img.load()
    return sum(1 for y in range(16) for x in range(20, 72) if min(px[x, y]) > 120)


def _hourglass_refs():
    """The app's own hourglass frames, first ICON_COLS columns, loaded once."""
    refs = []
    for path in sorted(IMAGES_DIR.glob("hourglass*.png")):
        im = Image.open(path).convert("RGB")
        refs.append(im.crop((0, 0, ICON_COLS, 16)))
    return refs


_REF_CACHE = None


def icon_match(img):
    """Smallest mean per-channel distance between the captured icon region and
    any of the app's hourglass frames. Near zero means it really is this app."""
    global _REF_CACHE
    if _REF_CACHE is None:
        _REF_CACHE = _hourglass_refs()
    rp = img.load()
    best = 1e9
    for ref in _REF_CACHE:
        cp = ref.load()
        d = 0
        for y in range(16):
            for x in range(ICON_COLS):
                a = rp[x, y]
                b = cp[x, y]
                d += abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])
        d /= 16 * ICON_COLS * 3
        if d < best:
            best = d
    return best


def warm_ink(img):
    """Lit pixels with the hourglass sand's warm cast (red over blue). Weather's
    clock face and the built-in apps are white/blue; only this app's icon is
    this orange."""
    px = img.load()
    return sum(1 for y in range(16) for x in range(ICON_COLS)
               if px[x, y][0] > 120 and px[x, y][0] > px[x, y][2] + 50)


# Calibrated on the bar: this app matches a frame at ~0, the built-in Clock at
# ~32, Weather higher. Anything under this is the hourglass, i.e. this app.
ICON_MATCH_MAX = 14.0


def ours(img):
    """True only when the screen is definitively this app.

    The bar runs other JS apps (built-in Weather and Clock) that also draw
    white text and a bright left icon, so the earlier colour-only heuristic
    accepted them. This requires a close match to one of the app's own
    hourglass frames and its warm sand, and still rejects the saturated
    blue/green of the launcher's popups.
    """
    px = img.load()
    for y in range(16):
        for x in range(72):
            r, g, b = px[x, y]
            if b > 120 and b > r + 40 and b > g + 40:
                return False
            if g > 120 and g > r + 40 and g > b + 40:
                return False
    if warm_ink(img) < 4:
        return False
    return icon_match(img) <= ICON_MATCH_MAX


def our_screen(bar, timeout=15.0):
    """Waits for this app to be the visible screen, then returns its frame.

    Relaunches the app once if it is not up: a previous back press exits it and
    the launcher shows another JS app, so waiting alone could time out.
    """
    for attempt in (0, 1):
        deadline = time.time() + timeout
        while time.time() < deadline:
            img = bar.screen()
            if ours(img):
                return img
            time.sleep(0.4)
        if attempt == 0:
            bar.launch()
    raise RuntimeError(
        f"{bar.app_id} is not the visible screen after relaunch; is it installed?")


def best_of(bar, n, score, gap=0.09):
    shots = []
    for _ in range(n):
        img = bar.screen()
        if ours(img):
            shots.append(img)
        time.sleep(gap)
    if not shots:
        raise RuntimeError("no frames of the timer app in the window")
    return max(shots, key=score)


def set_duration(bar, seconds, step=5):
    """Sets the duration with spaced encoder clicks (no fast-turn bursts).

    Reads the stored value first: the app keeps its duration across runs, so a
    fixed number of clicks would land anywhere depending on where a previous
    session left it.
    """
    doc = json.loads(
        bar.get(f"/api/apps/settings?app_id={bar.app_id}")
    )
    current = int(doc.get("values", {}).get("duration", 5))
    clicks = abs(seconds - current) // step
    key = "up" if seconds > current else "down"
    for _ in range(clicks):
        bar.press(key, 0.35)
    time.sleep(0.4)


def capture_states(bar, scale, catalog_out=None):
    """Captures the five states so they read as one countdown: the ready
    screen shows the run's full duration, then the run is caught mid-way, at
    the pause, at the red warning, and at the finish."""
    images = {}

    bar.launch()
    set_duration(bar, 25)
    images["ready"] = our_screen(bar)      # the start value of the run below

    bar.press("start")
    time.sleep(5.0)                        # 00:20 of the 25 s run
    images["running"] = best_of(bar, 4, white_ink)

    time.sleep(6.0)                        # ~00:14, then pause: ~00:13
    bar.press("start", 0.7)
    images["paused"] = our_screen(bar)

    bar.press("start")                     # resume into the red last-seconds flash
    deadline = time.time() + 30
    while time.time() < deadline:
        img = bar.screen()
        if ours(img) and red_ink(img) > 8:
            break
        time.sleep(0.25)
    images["warning"] = best_of(bar, 8, red_ink)
    bar.press("back", 0.8)

    # The finished state only flashes "DONE" for FINISH_MS (~3 s), so catch it
    # on its own short run: zero lands ~10 s in and the flash fills 10–13 s.
    bar.launch()
    set_duration(bar, 10)
    our_screen(bar)                        # wait for ready before starting,
    bar.press("start")                     # or a fast launch swallows the press
    time.sleep(10.9)                       # into the DONE flash window
    images["finished"] = best_of(bar, 10, red_ink, gap=0.1)
    bar.press("back", 0.8)
    set_duration(bar, 5)

    if catalog_out is not None:
        catalog_out.mkdir(parents=True, exist_ok=True)
        for state, fname in CATALOG_FRONT:
            path = catalog_out / fname
            images[state].save(path)
            print(f"wrote {path} ({images[state].width}x{images[state].height})")

    rendered = {name: render_lamps(images[name], scale) for name in STATE_NAMES}

    gap = 2 * scale
    width = rendered["ready"].width
    height = sum(i.height for i in rendered.values()) + gap * (len(STATE_NAMES) - 1)
    stack = Image.new("RGB", (width, height), (16, 16, 16))
    y = 0
    for name in STATE_NAMES:
        stack.paste(rendered[name], (0, y))
        y += rendered[name].height + gap
    rendered["states"] = stack
    return rendered


def capture_countdown(bar, scale):
    """One full 10 s run from the ready screen: the white countdown, the red
    last seconds with their flashing, and the finish — a hero loop.

    Captures as fast as the screen endpoint answers, then subsamples to a
    steady 20 fps for playback, so the GIF runs in real time whatever the
    capture rate happened to be.
    """
    bar.launch()
    set_duration(bar, 10)
    our_screen(bar)                        # wait for ready so the start press
    frames = []                            # isn't eaten by the launch transition
    times = []
    skipped = 0
    bar.press("start")
    t0 = time.time()
    while time.time() - t0 < 13.4:
        img = bar.screen()
        if ours(img):
            frames.append(img)
            times.append(time.time())
        else:
            skipped += 1
    set_duration(bar, 5)
    # A stray frame is fine (a status-light flash, the auto-return to ready);
    # only bail when most of the window was some other app, which would mean
    # the run never really happened on this app.
    if skipped > len(frames) * 0.2 or len(frames) < 60:
        raise RuntimeError(f"{skipped} of {skipped + len(frames)} frames showed another app; re-run")
    # The run only really happened if the final-seconds/finish red appeared; a
    # swallowed start press leaves a static ready screen that passes the checks.
    if not any(red_ink(f) > 8 for f in frames):
        raise RuntimeError("no red in the captured run; the countdown never started — re-run")

    dt = (times[-1] - times[0]) / (len(frames) - 1)
    step = max(1, round(0.05 / dt))
    picked = frames[::step]
    duration_ms = max(20, int(round(dt * step * 1000)))
    gif = [render_lamps(f, scale) for f in picked]
    return gif, duration_ms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--addr", required=True, help="the bar's address")
    parser.add_argument("--out", default="docs", type=Path, help="output directory")
    parser.add_argument("--catalog", type=Path, default=None,
                        help="also write catalog front screenshots (raw 72x16) here")
    parser.add_argument("--scale", default=10, type=int, help="pixels per lamp")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    bar = Bar(args.addr)

    rendered = capture_states(bar, args.scale, catalog_out=args.catalog)
    for name, img in rendered.items():
        img.save(args.out / f"{name}.png")
        print(f"wrote {args.out / (name + '.png')}")

    gif, duration_ms = capture_countdown(bar, args.scale)
    gif[0].save(args.out / "countdown.gif", save_all=True, append_images=gif[1:],
                duration=duration_ms, loop=0, optimize=True)
    print(f"wrote {args.out / 'countdown.gif'} ({len(gif)} frames at {duration_ms} ms)")


if __name__ == "__main__":
    main()
