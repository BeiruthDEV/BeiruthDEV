"""Renders the desert: a small height-field renderer in numpy.

Every scene is the same desert under a different sun. Output is WebP with a
transparent sky, so the sun and the letters can stand behind the sand.

    python dunes.py            all scenes, in parallel
    python dunes.py dawn noon  only these
"""
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

OUT = Path(__file__).parent / "src" / "dunes"
RNG = np.random.default_rng(1007)
NOISE = {s: gaussian_filter(RNG.standard_normal((512, 512)), s, mode="wrap") for s in (3, 9, 22)}
for k in NOISE:
    NOISE[k] = NOISE[k] / NOISE[k].std()


def noise(x, z, scale, sigma=9):
    return map_coordinates(NOISE[sigma], [np.mod(z / scale, 512), np.mod(x / scale, 512)],
                           order=1, mode="grid-wrap")


def ridge(u):
    """Dune profile: long climb on the wind side, short fall on the other."""
    t = np.mod(u, 1.0)
    up = np.clip(t / 0.7, 0, 1)
    down = np.clip((1 - t) / 0.3, 0, 1)
    p = np.minimum(up, down)
    return p * p * (3 - 2 * p) * 0.45 + p * 0.55


def height(x, z, seed):
    x = x + seed * 137.0
    z = z + seed * 71.0
    warp = noise(x, z, 0.55, 22) * 0.34 + noise(x, z, 0.5, 9) * 0.05
    big = ridge((z * 0.95 + x * 0.34) / 46 + warp) * (4.4 + 1.5 * noise(x, z, 0.8, 22))
    mid = ridge((z * 0.80 - x * 0.62) / 19 + warp * 1.6) * 0.9
    return big + mid + noise(x, z, 0.5, 9) * 0.10


def ripples(x, z, seed):
    w = noise(x + seed * 9, z, 0.11, 22) * 2.2 + noise(x, z, 0.06, 9) * 0.35
    return np.sin((z * 1.0 + x * 0.35) * 7.5 + w * 3.2)


def render(name, w, h, horizon, seed, sun, sun_col, sky_col, sand, haze, haze_col,
           near=4.0, far=420.0, cam=7.0, focal=1.15, lift=0.0, quality=80, ss=2,
           gain=1.0, split_y=None):
    W, H = w * ss, h * ss
    f = focal * W
    hy = horizon * ss
    depth = np.geomspace(near, far, 1000)
    sx = (np.arange(W) - W / 2) / f
    base = height(np.zeros(1), np.array([near]), seed)[0]
    eye = max(base, 2.5) + cam

    X = sx[None, :] * depth[:, None]
    Z = np.broadcast_to(depth[:, None], X.shape)
    Y = hy + (eye - height(X, Z, seed) - lift) * f / depth[:, None]
    run = np.minimum.accumulate(Y, axis=0)

    # world depth for each pixel
    rows = np.arange(H) + 0.5
    zpix = np.full((H, W), np.nan)
    for c in range(W):
        r = run[:, c][::-1]                       # ascending screen y
        i = np.searchsorted(r, rows, side="left")
        ok = (i > 0) & (i < len(r))
        a, b = r[np.clip(i - 1, 0, len(r) - 1)], r[np.clip(i, 0, len(r) - 1)]
        t = np.where(b > a, (rows - a) / np.maximum(b - a, 1e-6), 0)
        dz = depth[::-1]
        z = dz[np.clip(i - 1, 0, len(r) - 1)] * (1 - t) + dz[np.clip(i, 0, len(r) - 1)] * t
        z = np.where(i >= len(r), near, z)
        zpix[:, c] = np.where(ok | (i >= len(r)), z, np.nan)
    mask = ~np.isnan(zpix)
    z = zpix[mask]
    x = np.broadcast_to(sx[None, :], zpix.shape)[mask] * z

    e = np.clip(z * 0.0012, 0.02, 0.4)
    hh = height(x, z, seed)
    gx = (height(x + e, z, seed) - hh) / e
    gz = (height(x, z + e, seed) - hh) / e
    fade = np.clip(1 - z / 46, 0, 1) ** 1.4
    er = 0.02
    r0 = ripples(x, z, seed)
    gx = gx + (ripples(x + er, z, seed) - r0) / er * 0.022 * fade
    gz = gz + (ripples(x, z + er, seed) - r0) / er * 0.022 * fade
    n = np.stack([-gx, np.ones_like(gx), -gz])
    n /= np.linalg.norm(n, axis=0)

    s = np.array(sun, float)
    s /= np.linalg.norm(s)
    lam = np.clip(n[0] * s[0] + n[1] * s[1] + n[2] * s[2], 0, 1)

    shade = np.ones_like(z)
    for d in np.geomspace(0.5, 46, 15):
        gap = hh + s[1] * d - height(x + s[0] * d, z + s[2] * d, seed)
        shade = np.minimum(shade, np.clip(0.5 + gap / (0.05 * d + 0.12), 0, 1))
    lam = lam * shade

    grain = noise(x * 60, z * 60, 1.0, 3) * 0.018 * np.clip(1 - z / 60, 0.2, 1)
    up = 0.55 + 0.45 * n[1]
    col = np.stack([
        sand[i] * (np.array(sun_col)[i] * lam * gain + np.array(sky_col)[i] * up) + grain
        for i in range(3)])
    fog = (1 - np.exp(-z / haze))
    col = col * (1 - fog) + np.array(haze_col)[:, None] * fog

    img = np.zeros((H, W, 4))
    for i in range(3):
        img[..., i][mask] = np.clip(col[i], 0, 1)
        # bleed colour upward so edges do not pick up black
        ch = img[..., i]
        top = np.argmax(mask, axis=0)
        fill = ch[top, np.arange(W)]
        img[..., i] = np.where(mask, ch, fill[None, :])
    img[..., 3] = mask
    OUT.mkdir(parents=True, exist_ok=True)
    save(img, name, w, h, quality)
    if split_y:
        # the sand nearer than the letters, so they stand buried at one depth
        row = zpix[split_y * ss]
        cut = np.nanmedian(row)
        front = img.copy()
        front[..., 3] = np.where(np.isnan(zpix), 0, zpix < cut)
        save(front, f"{name}-front", w, h, quality)


def save(img, name, w, h, quality):
    out = Image.fromarray((img * 255 + 0.5).astype("uint8"), "RGBA")
    out = out.resize((w * 3 // 2, h * 3 // 2), Image.LANCZOS)
    f = OUT / f"{name}.webp"
    out.save(f, quality=quality, method=6, alpha_quality=80)
    print(name, f.stat().st_size // 1024, "KB")


SAND = (1.0, 0.56, 0.33)
SCENES = {
    # x right, y up, z away from the viewer
    "dawn": dict(w=1000, h=420, horizon=70, seed=1, sun=(-0.55, 0.26, 0.60), sun_col=(1.0, .70, .52),
                 sky_col=(.62, .38, .36), sand=SAND, haze=150, haze_col=(1.0, .74, .55), gain=1.2, split_y=225),
    "morning": dict(w=1000, h=430, horizon=70, seed=2, sun=(-0.80, 0.42, 0.25), sun_col=(.90, .72, .60),
                    sky_col=(.60, .46, .42), sand=SAND, haze=170, haze_col=(1.0, .84, .68)),
    "noon": dict(w=1000, h=430, horizon=70, seed=3, sun=(-0.30, 0.95, 0.10), sun_col=(.78, .64, .56),
                 sky_col=(.34, .28, .27), sand=SAND, haze=190, haze_col=(1.0, .88, .74)),
    "afternoon": dict(w=1000, h=430, horizon=70, seed=4, sun=(0.62, 0.60, -0.10), sun_col=(.86, .60, .46),
                      sky_col=(.46, .33, .30), sand=SAND, haze=170, haze_col=(1.0, .78, .54)),
    "golden": dict(w=1000, h=430, horizon=70, seed=6, sun=(0.80, 0.30, 0.20), sun_col=(1.0, .62, .36),
                   sky_col=(.50, .28, .26), sand=SAND, haze=150, haze_col=(1.0, .60, .36), gain=1.15),
    "dusk": dict(w=1000, h=430, horizon=70, seed=7, sun=(0.70, 0.20, 0.55), sun_col=(1.0, .36, .22),
                 sky_col=(.36, .15, .18), sand=SAND, haze=140, haze_col=(.86, .25, .16), gain=1.3),
    "night": dict(w=1000, h=260, horizon=60, seed=8, sun=(-0.70, 0.30, 0.20), sun_col=(.34, .27, .33),
                  sky_col=(.09, .075, .10), sand=(1.0, .72, .62), haze=140, haze_col=(.10, .075, .095)),
    # the opening's own dune, twelve hours later
    "sunset": dict(w=1000, h=340, horizon=70, seed=1, sun=(0.60, 0.26, 0.55), sun_col=(1.0, .34, .20),
                   sky_col=(.30, .11, .13), sand=SAND, haze=150, haze_col=(.70, .17, .12), gain=1.25, split_y=225),
}


def job(n):
    render(n, **SCENES[n])


if __name__ == "__main__":
    names = sys.argv[1:] or list(SCENES)
    with Pool(min(8, len(names))) as p:
        p.map(job, names, chunksize=1)
