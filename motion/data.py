"""Data images for spatial omics films: the platform's colormaps, the intensities behind a colored ion image (an export
or a screenshot), the regions of a cluster map, and intensities colored back into an image.

Made so a film shows real data reworked for the film (cropped, recolored, cleaned of the interface around it), or
generates a new image whose shape and distribution come from real data: the regions of a real cluster map, the levels
measured on a real ion image. A data image drawn from nothing rarely looks like tissue to people who look at tissue.

    from motion.data import colorize, grid, intensity, regions
    v = intensity("<film>/ion.png", "inferno", bg=(255, 255, 255))   # real data, 0..1, NaN off tissue
    img = colorize(v, "viridis")                                      # the same data in the film's colormap
    draw_image(c, img, x, y, w, h, sampling=gfx.NEAREST)              # square pixels, as on the platform
"""
import numpy as np
import skia

from .gfx import color, image

# SpatialXomics src/shared/viz/colormapLut.ts: the stops each colormap interpolates between
COLORMAPS = {
    "viridis": [(68, 1, 84), (72, 35, 116), (64, 74, 138), (49, 104, 142), (38, 130, 142), (31, 157, 137),
                (108, 206, 89), (254, 231, 37)],
    "inferno": [(0, 0, 4), (40, 11, 84), (101, 21, 110), (159, 42, 99), (212, 72, 66), (245, 125, 21),
                (250, 193, 39), (252, 255, 164)],
    "magma": [(0, 0, 4), (34, 17, 80), (95, 24, 127), (152, 45, 128), (211, 67, 110), (248, 118, 92),
              (254, 187, 129), (252, 253, 191)],
    "hot": [(0, 0, 0), (109, 0, 0), (219, 0, 0), (255, 73, 0), (255, 182, 0), (255, 255, 36), (255, 255, 146),
            (255, 255, 255)],
    "gray": [(0, 0, 0), (255, 255, 255)],
}


def lut(cmap):
    """256 colors through a colormap's stops (a name in COLORMAPS or a list of (r, g, b)), as buildLUT() on the
    platform: uint8 array (256, 3)."""
    s = np.array(COLORMAPS[cmap] if isinstance(cmap, str) else cmap, float)
    x = np.linspace(0, len(s) - 1, 256)
    i = np.minimum(x.astype(int), len(s) - 2)
    return np.round(s[i] + (s[i + 1] - s[i]) * (x - i)[:, None]).astype(np.uint8)


def pixels(src):
    """RGBA array (h, w, 4) of an image: a file under assets/ (or an absolute path), or a skia.Image.
    Crop it by slicing: pixels(...)[top:bottom, left:right]."""
    img = image(src) if isinstance(src, str) else src
    return img.toarray(colorType=skia.kRGBA_8888_ColorType)


def _off(px, bg):
    """Pixels without tissue: transparent ones, and those within 30 (sum of |dr|, |dg|, |db|) of the background."""
    off = px[..., 3] < 128
    if bg is not None:
        off |= np.abs(px[..., :3].astype(np.int32) - np.array(bg)).sum(-1) < 30
    return off


def intensity(src, cmap="inferno", bg=None):
    """A colored ion image -> intensity 0..1 per pixel: the position of its nearest color in the colormap it was
    drawn with. NaN off tissue (transparent, or the background color bg, e.g. (255, 255, 255) for a white page).
    src: a file, a skia.Image or an RGBA array (a crop of pixels())."""
    px = src if isinstance(src, np.ndarray) else pixels(src)
    cols, inv = np.unique(px[..., :3].reshape(-1, 3).astype(np.int32), axis=0, return_inverse=True)
    table = lut(cmap).astype(np.int32)
    near = ((cols[:, None, :] - table[None]) ** 2).sum(-1).argmin(-1)  # each distinct color is looked up once
    v = (near / 255.0)[inv.ravel()].reshape(px.shape[:2])
    v[_off(px, bg)] = np.nan
    return v


def regions(src, bg=None, n=None, tol=24):
    """A cluster map (one flat color per region) -> region number per pixel, 0 for the largest region, 1 for the
    next...; -1 off tissue. The region colors are found where the map is flat (a pixel matches its four neighbours
    within tol), so the mixed colors that antialiasing and JPEG leave along edges are no region; colors within tol
    of a more common one count as that one, and colors on less than 0.2% of the tissue are dropped. Every pixel then
    joins the nearest region color. n keeps the n largest regions (the number of clusters). Palettes like tab20
    have pairs only ~38 apart, so keep tol below that. src: a file, a skia.Image or an RGBA array (a crop of
    pixels())."""
    px = src if isinstance(src, np.ndarray) else pixels(src)
    off = _off(px, bg)
    rgb = px[..., :3].astype(np.int32)
    flat = ~off
    for shift in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        flat &= np.abs(rgb - np.roll(rgb, shift, (0, 1))).sum(-1) <= tol
    cols, inv = np.unique(rgb.reshape(-1, 3), axis=0, return_inverse=True)
    inv = inv.ravel()
    count = np.bincount(inv[flat.ravel()], minlength=len(cols))
    centers, mass = np.zeros((0, 3), np.int32), []
    for i in np.argsort(-count):  # most common first: each color joins a center within tol or starts one
        if count[i] == 0:
            break
        d = ((centers - cols[i]) ** 2).sum(-1)
        if len(d) and d.min() <= tol * tol:
            mass[d.argmin()] += count[i]
        else:
            centers, mass = np.vstack([centers, cols[i]]), mass + [count[i]]
    big = [k for k in np.argsort(mass)[::-1] if mass[k] >= 0.002 * count.sum()][:n]
    near = ((cols[:, None, :] - centers[big][None]) ** 2).sum(-1).argmin(-1)
    lab = near[inv].reshape(px.shape[:2])
    rank = np.argsort(np.argsort(-np.bincount(lab[~off], minlength=len(big)), kind="stable"))  # 0 = largest
    lab = rank[lab]
    lab[off] = -1
    return lab


def grid(a, w, h):
    """Nearest-pixel resample of an array (intensities or regions) to w x h: back to the dataset's own pixel grid
    (a screenshot shows each data pixel as a block of screen pixels), so a generated image has square pixels of the
    real size."""
    ys = ((np.arange(h) + 0.5) * a.shape[0] / h).astype(int)
    xs = ((np.arange(w) + 0.5) * a.shape[1] / w).astype(int)
    return a[ys][:, xs]


def fill_holes(m):
    """A tissue mask with the cavities inside it filled (vessels and lumens carry no signal but are not outside the
    section): only blank pixels connected to the border of the image are outside."""
    out = np.zeros_like(m, dtype=bool)
    out[[0, -1], :], out[:, [0, -1]] = True, True
    out &= ~m
    while True:
        grown = out | ((np.roll(out, 1, 0) | np.roll(out, -1, 0) | np.roll(out, 1, 1) | np.roll(out, -1, 1)) & ~m)
        if (grown == out).all():
            return ~out
        out = grown


def erode(m, n=1):
    """The mask shrunk by n pixels (4-neighbourhood). The edge band of a section: m & ~erode(fill_holes(m), n)."""
    for _ in range(n):
        m = m & np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1)
    return m


def outline(m, n=1):
    """The outermost n pixels of a mask: a region's contour, in data pixels."""
    return m & ~erode(m, n)


def mask_image(m, col):
    """A mask -> skia.Image of one opaque color where it is set, transparent elsewhere (give the opacity when drawing
    it). For region overlays and contours on a data image, drawn with the same rectangle and gfx.NEAREST."""
    c = color(col)
    rgba = np.zeros(m.shape + (4,), np.uint8)
    rgba[m] = ((c >> 16) & 255, (c >> 8) & 255, c & 255, 255)
    return skia.Image.fromarray(rgba)


def colorize(v, cmap="inferno", gamma=1.0):
    """Intensities 0..1 (NaN = no tissue) -> skia.Image in the colormap, transparent off tissue. gamma > 1 darkens
    the low end. Draw it with draw_image(..., sampling=gfx.NEAREST) to keep each data pixel a sharp square."""
    rgba = np.zeros(v.shape + (4,), np.uint8)
    on = ~np.isnan(v)
    rgba[on, :3] = lut(cmap)[np.round(np.clip(v[on], 0, 1) ** gamma * 255).astype(int)]
    rgba[on, 3] = 255
    return skia.Image.fromarray(rgba)
