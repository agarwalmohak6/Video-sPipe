"""Procedural lunar surface. Distances on the disc are in sphere radii.
The relief is illustrative, not a map of the real Moon.
"""
from functools import lru_cache
import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates, gaussian_filter


def noise(rng, shape, spacing, aspect=1):
    h, w = shape
    field = rng.normal(size=(int(h / spacing) + 4, int(w / spacing / aspect) + 4)).astype('f')
    return np.asarray(Image.fromarray(field).resize((w, h), Image.Resampling.BICUBIC))


def fractal(rng, shape, levels, decay=.65, aspect=1):
    return sum(noise(rng, shape, s, aspect) * decay ** i for i, s in enumerate(levels))


def saturate(x):
    return np.clip(x, 0, 1)


@lru_cache(maxsize=1)
def terrain():
    rng = np.random.default_rng(420)
    size = 1800
    shape = size, size
    y, x = (np.arange(size, dtype='f') - size / 2)[:, None] / 640, (np.arange(size, dtype='f') - size / 2)[None, :] / 640
    # Large dark basalt regions and fine bright highlands.
    undulations = fractal(rng, shape, [89, 43, 22, 10, 5, 2], .68)
    maria = np.maximum.reduce([1 - ((x - cx) / rx)**2 - ((y - cy) / ry)**2
                               for cx, cy, rx, ry in [(-.41, -.34, .36, .29), (-.66, -.05, .24, .44),
                                                      (-.28, .22, .18, .19), (.18, -.33, .19, .19),
                                                      (.38, -.14, .25, .2), (.59, .058, .23, .14),
                                                      (.71, -.34, .109, .108), (-.45, .42, .13, .11)]])
    dark = saturate(.76 + 1.7 * maria + .77 * undulations)
    albedo = .90 - .38 * dark + .06 * undulations + rng.normal(0, .055, shape).astype('f')
    height = fractal(rng, shape, [40, 15, 7, 3, 1.5], .56) * (.96 - .7 * dark)
    # Each impact carves a bowl, rim and ejecta. The largest have ray systems.
    craters = [(-.08, .59, 45), (-.34, -.092, 37), (.55, .48, 56), (.79, .22, 26),
               (.031, -.73, 32), (-.48, .74, 39), (.142, .078, 22)]
    craters.extend((rng.uniform(-1.2, 1.2), rng.uniform(-1.2, 1.2), min(52, 1.8 * rng.pareto(1.47) + 1.6))
                   for _ in range(9500))
    for i, (u, v, r) in enumerate(craters):
        a, b = int(size / 2 + 640 * u), int(size / 2 + 640 * v)
        if i >= 7 and dark[b, a] > .6 and rng.random() < .78:
            continue
        extent = int(r * (10 if i < 2 else 1.74)) + 2
        region = np.s_[max(0, b - extent):b + extent, max(0, a - extent):a + extent]
        dy, dx = np.ogrid[region[0], region[1]]
        dy, dx = (dy - b) / r, (dx - a) / r
        dist = np.hypot(dx, dy)
        d = dist + .026 * undulations[region]
        rim = np.exp(-((d - 1) / .17)**2)
        height[region] += (.112 * rim - .16 * saturate((1 - d) * 2.1)) * r
        albedo[region] += .11 * rim - .065 * saturate((1 - d) * 5)
        if i < 2:
            ang = np.arctan2(dy, dx) + .009 * undulations[region]
            rays = (.5 + .5 * np.cos(23 * ang + 2 * np.sin(13 * ang)))**7
            albedo[region] += (.3 + .86 * rays) * np.exp(-dist * .41)
    hy, hx = np.gradient(gaussian_filter(height, .65))
    return albedo, hx, hy


@lru_cache(maxsize=3)
def disc(n):
    axis = (np.arange(n, dtype='f') + .5) * (2 / n) - 1
    x, y = axis[None, :], axis[:, None]
    d = x*x + y*y
    z = np.sqrt(saturate(1 - d))
    return x, y, z, saturate((1 - d) * (n / 4) + .5)


def sphere(n, yaw=0., phase=.48):
    """Orthographic sphere intersection, rotating UVs and relit surface normals."""
    x, y, z, alpha = disc(n)
    u = np.cos(yaw) * x - np.sin(yaw) * z
    uv = np.empty((2, n, n), dtype='f')
    uv[0] = 900 + 640 * y
    uv[1] = 900 + 640 * u
    albedo, hx, hy = (map_coordinates(m, uv, order=1) for m in terrain())
    lz = np.sqrt(1 - phase**2 - .27**2)
    illumination = -phase * x - .27 * y + lz * z
    rough = hx * (phase + illumination * x) + hy * (.27 + illumination * y)
    key = saturate(illumination + rough * .92) ** .61
    bounce = (.13 + .11 * (1 - z)) * saturate(.75 + .4 * x)
    glow = (1 - z)**7
    light = albedo * key
    rgba = np.empty((n, n, 4), np.uint8)
    for j, (base, sun, sky) in enumerate(((9, 269, 78), (18, 259, 126), (39, 232, 184))):
        rgba[:, :, j] = np.clip(base + sun * light + sky * (bounce * albedo + glow * .33), 0, 255)
    rgba[:, :, 3] = alpha * 255
    return Image.fromarray(rgba)

