"""Timeline math. Every value on screen is a pure function of t (seconds); nothing reads a clock or the previous frame."""
import math
from functools import cache
from types import SimpleNamespace


def bezier(p1x, p1y, p2x, p2y):
    """CSS cubic-bezier(p1x, p1y, p2x, p2y) as a function of progress 0..1."""
    cx = 3 * p1x; bx = 3 * (p2x - p1x) - cx; ax = 1 - cx - bx
    cy = 3 * p1y; by = 3 * (p2y - p1y) - cy; ay = 1 - cy - by
    sx = lambda t: ((ax * t + bx) * t + cx) * t
    sy = lambda t: ((ay * t + by) * t + cy) * t
    dx = lambda t: (3 * ax * t + 2 * bx) * t + cx

    def solve(x):
        t = x
        for _ in range(8):  # Newton
            e = sx(t) - x
            if abs(e) < 1e-7:
                return t
            d = dx(t)
            if abs(d) < 1e-7:
                break
            t -= e / d
        lo, hi, t = 0.0, 1.0, x  # bisection fallback
        for _ in range(40):
            v = sx(t)
            if abs(v - x) < 1e-7:
                break
            lo, hi = (t, hi) if x > v else (lo, t)
            t = (lo + hi) / 2
        return t

    return lambda x: 0.0 if x <= 0 else 1.0 if x >= 1 else sy(solve(x))


E = SimpleNamespace(
    linear=lambda t: t,
    outExpo=bezier(0.16, 1, 0.3, 1),
    inExpo=bezier(0.7, 0, 0.84, 0),
    inOutCubic=bezier(0.65, 0, 0.35, 1),
    outCubic=bezier(0.33, 1, 0.68, 1),
    inCubic=bezier(0.32, 0, 0.67, 0),
    outQuint=bezier(0.22, 1, 0.36, 1),
    outQuart=bezier(0.25, 1, 0.5, 1),
    inOutSine=bezier(0.37, 0, 0.63, 1),
    inOutQuint=bezier(0.83, 0, 0.17, 1),
    m3Decel=bezier(0.05, 0.7, 0.1, 1),
    m3Std=bezier(0.2, 0, 0, 1),
)


@cache
def spring(k, c):
    """Damped spring 0 -> 1, zero initial velocity, mass 1; k = stiffness, c = damping. Returns f(seconds)."""
    w0, z = math.sqrt(k), c / (2 * math.sqrt(k))
    if z < 1:
        wd = w0 * math.sqrt(1 - z * z)
        return lambda s: 0.0 if s <= 0 else 1 - math.exp(-z * w0 * s) * (math.cos(wd * s) + z * w0 / wd * math.sin(wd * s))
    if z == 1:
        return lambda s: 0.0 if s <= 0 else 1 - math.exp(-w0 * s) * (1 + w0 * s)
    r1, r2 = -w0 * (z - math.sqrt(z * z - 1)), -w0 * (z + math.sqrt(z * z - 1))
    return lambda s: 0.0 if s <= 0 else 1 - (r2 * math.exp(r1 * s) - r1 * math.exp(r2 * s)) / (r2 - r1)


def clamp(x, a=0.0, b=1.0):
    return min(b, max(a, x))


def lerp(a, b, p):
    return a + (b - a) * p


def P(t, t0, d, e=E.inOutCubic):
    """Eased progress of a tween that starts at t0 and lasts d seconds."""
    return e(clamp((t - t0) / d))


def S(t, t0, k=260, c=26):
    """Spring progress starting at t0 (may overshoot 1)."""
    return spring(k, c)(t - t0)


def bump(t, t0, d):
    """0 -> 1 -> 0 over d seconds (press feedback)."""
    return math.sin(math.pi * clamp((t - t0) / d))


def fade(t, a, b, d=0.12):
    """Fade in at a, fade out at b."""
    return P(t, a, d, E.outCubic) * (1 - P(t, b, d, E.outCubic))


def typed(text, n):
    """Typewriter: the first floor(n) characters."""
    return text[: max(0, math.floor(n))]


def hash01(n):
    """Deterministic pseudo-random 0..1 (grain jitter)."""
    x = math.sin(n * 127.1 + 311.7) * 43758.5453
    return x - math.floor(x)
