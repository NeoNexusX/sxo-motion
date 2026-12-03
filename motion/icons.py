"""Line icons in the style of lucide (24x24, round caps), for redrawn interfaces: icon(c, "check", x, y, 16, "#fff")."""
from .gfx import draw_svg


def _svg(body, sw=2.0, cap="round"):
    return (f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" '
            f'stroke-width="{sw}" stroke-linecap="{cap}" stroke-linejoin="round">{body}</svg>')


ICONS = {
    "rect": _svg('<rect x="4.5" y="5.5" width="15" height="13" rx="2"/>', 1.8, "butt"),
    "ellipse": _svg('<ellipse cx="12" cy="12" rx="8.5" ry="5.5"/>', 1.8, "butt"),
    "lasso": _svg('<path d="M6 16c-1.5-4 1-9 6-9.5s7 2.5 5.5 5.5-6 3-8 1.5S11 9 14 10"/><path d="M6 16c.5 2 2 3 3.5 3"/>', 1.8),
    "poly": _svg('<path d="M5 17 8 6l9 2.5L19 16z"/><circle cx="5" cy="17" r="1.3" fill="currentColor"/>'
                 '<circle cx="8" cy="6" r="1.3" fill="currentColor"/><circle cx="17" cy="8.5" r="1.3" fill="currentColor"/>'
                 '<circle cx="19" cy="16" r="1.3" fill="currentColor"/>', 1.8, "butt"),
    "collect": _svg('<rect x="4.5" y="4.5" width="6" height="6" rx="1"/><rect x="13.5" y="4.5" width="6" height="6" rx="1"/>'
                    '<rect x="4.5" y="13.5" width="6" height="6" rx="1"/><path d="m14 16.5 2 2 3.5-3.5"/>', 1.8, "butt"),
    "down": _svg('<path d="m6 9 6 6 6-6"/>'),
    "up": _svg('<path d="m6 15 6-6 6 6"/>'),
    "right": _svg('<path d="m9 6 6 6-6 6"/>'),
    "chev": _svg('<path d="m6 9 6 6 6-6"/>', 2.4),
    "info": _svg('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>'),
    "check": _svg('<path d="m5 12 5 5 9-10"/>', 3),
    "send": _svg('<path d="M12 19V5M6 11l6-6 6 6"/>', 2.4),
    "tune": _svg('<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>', 1.8),
    "close": _svg('<path d="M6 6l12 12M18 6 6 18"/>'),
    "upload": _svg('<path d="M12 15V4M7 9l5-5 5 5"/><path d="M5 15v3a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-3"/>', 1.8),
    "file": _svg('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>', 1.6),
    "zap": _svg('<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>', 1.8),
    "search": _svg('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>', 1.8),
    "layers": _svg('<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>', 1.8),
    "spark": _svg('<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M18 6l-2.5 2.5M8.5 15.5 6 18"/>', 1.8),
}


def icon(c, name, x, y, s, col, alpha=1.0):
    """Icon `name` (a key of ICONS, or SVG markup) in an s x s box at (x, y), stroked in col."""
    draw_svg(c, ICONS.get(name, name), x, y, s, s, col=col, alpha=alpha)
