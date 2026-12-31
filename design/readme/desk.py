"""Renders the wooden desk under the book. Run only when the wood itself changes."""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

OUT = Path(__file__).parent / "src" / "desk"
W, H, PLANK = 1000, 960, 192


def noise(rng, sy, sx):
    n = gaussian_filter(rng.standard_normal((H, W)), (sy, sx), mode="wrap")
    return (n - n.mean()) / n.std()


def wood(seed=7):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    plank = (yy // PLANK).astype(int)
    shift = rng.uniform(0, W, plank.max() + 1)[plank]
    bend = noise(rng, 34, 150) * 11
    pick = lambda n: map_coordinates(n, [(yy + bend) % H, (xx + shift) % W], order=1, mode="wrap")
    tone = pick(noise(rng, 16, 210)) * .5 + pick(noise(rng, 3.2, 130)) * .3 + pick(noise(rng, .8, 60)) * .16
    tone += rng.normal(0, .3, plank.max() + 1)[plank]
    t = np.clip(.5 + tone * .24, 0, 1)[..., None]
    rgb = np.array([74, 41, 27]) * (1 - t) + np.array([158, 98, 62]) * t
    pores = np.clip(pick(noise(rng, .7, 13)) - 1.9, 0, 1)[..., None]
    rgb *= 1 - pores * .55
    edge = np.minimum(yy % PLANK, PLANK - yy % PLANK)[..., None]
    rgb *= 1 - .72 * np.exp(-(edge / 1.6) ** 2) - .14 * np.exp(-edge / 9)
    light = 1.12 - .34 * (xx / W * .6 + yy / H * .4)[..., None]
    return Image.fromarray(np.clip(rgb * light, 0, 255).astype("uint8"))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    wood().save(OUT / "wood.webp", quality=52, method=6)
    print((OUT / "wood.webp").stat().st_size // 1024, "KB")
