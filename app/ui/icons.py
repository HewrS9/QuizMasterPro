from __future__ import annotations

import math
import struct
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QProxyStyle, QStyle, QStyleOption, QWidget

_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}
_APP_ICON_CACHE: QIcon | None = None


def _squircle_path(rect: QRectF, exponent: float = 4.2, steps: int = 96) -> QPainterPath:
    """Build a continuous Apple macOS Big Sur / Sequoia superellipse squircle path."""
    cx = rect.center().x()
    cy = rect.center().y()
    rx = rect.width() / 2.0
    ry = rect.height() / 2.0
    power = 2.0 / exponent

    path = QPainterPath()
    for i in range(steps + 1):
        theta = (2.0 * math.pi * i) / steps
        cos_t = math.cos(theta)
        sin_t = math.sin(theta)
        x = cx + rx * math.copysign(abs(cos_t) ** power, cos_t)
        y = cy + ry * math.copysign(abs(sin_t) ** power, sin_t)
        if i == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
    path.closeSubpath()
    return path


def render_app_icon_pixmap(size: int = 256) -> QPixmap:
    """Render the Apple-style macOS squircle application icon at any resolution."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    pad = max(1.0, size * 0.055)
    body_rect = QRectF(pad, pad, size - 2.0 * pad, size - 2.0 * pad)
    sq = _squircle_path(body_rect, exponent=4.2)

    # Rich Apple System Blue -> Deep Indigo gradient
    grad = QLinearGradient(body_rect.topLeft(), body_rect.bottomRight())
    grad.setColorAt(0.0, QColor("#2997FF"))
    grad.setColorAt(0.52, QColor("#0A84FF"))
    grad.setColorAt(1.0, QColor("#5E5CE6"))
    p.fillPath(sq, QBrush(grad))

    # Subtle top radial glass sheen
    sheen = QRadialGradient(
        QPointF(body_rect.center().x(), body_rect.top() + body_rect.height() * 0.12),
        body_rect.width() * 0.72,
    )
    sheen.setColorAt(0.0, QColor(255, 255, 255, 68))
    sheen.setColorAt(0.65, QColor(255, 255, 255, 12))
    sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.fillPath(sq, QBrush(sheen))

    # Crisp inner glass rim
    rim_inset = max(1.0, size * 0.014)
    rim_sq = _squircle_path(
        body_rect.adjusted(rim_inset, rim_inset, -rim_inset, -rim_inset),
        exponent=4.2,
    )
    p.setPen(QPen(QColor(255, 255, 255, 72), max(1.0, size * 0.01)))
    p.drawPath(rim_sq)

    # Central SF-style open book / knowledge emblem + verified checkmark badge
    s = size / 256.0
    p.save()
    p.translate(size * 0.5, size * 0.5)

    book_pen = QPen(QColor("#FFFFFF"), max(1.6, 13.5 * s))
    book_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    book_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(book_pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    # Left page & right page
    left_page = QPainterPath()
    left_page.moveTo(0.0, -34.0 * s)
    left_page.cubicTo(-22.0 * s, -48.0 * s, -54.0 * s, -46.0 * s, -72.0 * s, -36.0 * s)
    left_page.lineTo(-72.0 * s, 38.0 * s)
    left_page.cubicTo(-54.0 * s, 28.0 * s, -22.0 * s, 30.0 * s, 0.0, 44.0 * s)

    right_page = QPainterPath()
    right_page.moveTo(0.0, -34.0 * s)
    right_page.cubicTo(22.0 * s, -48.0 * s, 54.0 * s, -46.0 * s, 72.0 * s, -36.0 * s)
    right_page.lineTo(72.0 * s, 38.0 * s)
    right_page.cubicTo(54.0 * s, 28.0 * s, 22.0 * s, 30.0 * s, 0.0, 44.0 * s)

    p.drawPath(left_page)
    p.drawPath(right_page)
    p.drawLine(QPointF(0.0, -34.0 * s), QPointF(0.0, 44.0 * s))

    # Subtle page lines on left page
    line_pen = QPen(QColor(255, 255, 255, 195), max(1.2, 8.5 * s))
    line_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(line_pen)
    p.drawLine(QPointF(-50.0 * s, -12.0 * s), QPointF(-20.0 * s, -8.0 * s))
    p.drawLine(QPointF(-50.0 * s, 10.0 * s), QPointF(-20.0 * s, 14.0 * s))

    # Emerald Apple badge in bottom-right with crisp white checkmark
    badge_cx = 46.0 * s
    badge_cy = 34.0 * s
    badge_r = 34.0 * s
    p.setPen(QPen(QColor("#1D4ED8"), max(1.0, 4.0 * s)))
    p.setBrush(QBrush(QColor("#30D158")))
    p.drawEllipse(QPointF(badge_cx, badge_cy), badge_r, badge_r)

    chk_pen = QPen(QColor("#FFFFFF"), max(1.5, 10.5 * s))
    chk_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    chk_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(chk_pen)
    chk = QPainterPath()
    chk.moveTo(badge_cx - 14.0 * s, badge_cy + 1.0 * s)
    chk.lineTo(badge_cx - 4.0 * s, badge_cy + 11.0 * s)
    chk.lineTo(badge_cx + 15.0 * s, badge_cy - 10.0 * s)
    p.drawPath(chk)

    p.restore()
    p.end()
    return pm


def build_app_icon() -> QIcon:
    """Return a multi-resolution Apple-style QIcon for the application and dialogs."""
    global _APP_ICON_CACHE
    if _APP_ICON_CACHE is not None:
        return _APP_ICON_CACHE
    icon = QIcon()
    for sz in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(render_app_icon_pixmap(sz))
    _APP_ICON_CACHE = icon
    return icon


def _write_ico_from_png_frames(ico_path: Path, sizes: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)) -> None:
    """Write a valid multi-resolution Windows .ico containing PNG-compressed frames."""
    frames: list[tuple[int, bytes]] = []
    for sz in sizes:
        pm = render_app_icon_pixmap(sz)
        img = pm.toImage()
        tmp_png = ico_path.parent / f".tmp_icon_{sz}.png"
        img.save(str(tmp_png), "PNG")
        data = tmp_png.read_bytes()
        tmp_png.unlink(missing_ok=True)
        frames.append((sz, data))

    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = bytearray()
    payload = bytearray()
    for sz, data in frames:
        w_byte = 0 if sz >= 256 else sz
        h_byte = 0 if sz >= 256 else sz
        entries += struct.pack(
            "<BBBBHHII",
            w_byte,
            h_byte,
            0,
            0,
            1,
            32,
            len(data),
            offset,
        )
        payload += data
        offset += len(data)

    ico_path.write_bytes(header + bytes(entries) + bytes(payload))


def _save_indicator_png(path: Path, size: int, draw_fn) -> None:
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    draw_fn(p, size)
    p.end()
    img.save(str(path), "PNG")


def ensure_ui_assets() -> None:
    """Generate crisp Apple-style PNG & ICO assets referenced by QSS and Windows shortcuts."""
    try:
        _ASSETS_DIR.mkdir(parents=True, exist_ok=True)

        # 1. White rounded checkmark for QCheckBox::indicator:checked
        def draw_check(p: QPainter, sz: int) -> None:
            pen = QPen(QColor("#FFFFFF"), sz * 0.17)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            path = QPainterPath()
            path.moveTo(sz * 0.22, sz * 0.52)
            path.lineTo(sz * 0.42, sz * 0.72)
            path.lineTo(sz * 0.78, sz * 0.30)
            p.drawPath(path)

        _save_indicator_png(_ASSETS_DIR / "check_white.png", 24, draw_check)

        # 2. White centered dot for QRadioButton::indicator:checked
        def draw_radio_dot(p: QPainter, sz: int) -> None:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(QColor("#FFFFFF")))
            r = sz * 0.22
            p.drawEllipse(QPointF(sz * 0.5, sz * 0.5), r, r)

        _save_indicator_png(_ASSETS_DIR / "radio_dot_white.png", 24, draw_radio_dot)

        # 3. Crisp SF-style chevrons for QComboBox and QSpinBox
        for suffix, hex_col in (("light", "#E2E8F0"), ("dark", "#1E293B")):
            col = QColor(hex_col)

            def make_chev(direction: str):
                def _draw(p: QPainter, sz: int) -> None:
                    pen = QPen(col, sz * 0.14)
                    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                    p.setPen(pen)
                    path = QPainterPath()
                    if direction == "down":
                        path.moveTo(sz * 0.24, sz * 0.38)
                        path.lineTo(sz * 0.50, sz * 0.64)
                        path.lineTo(sz * 0.76, sz * 0.38)
                    elif direction == "up":
                        path.moveTo(sz * 0.24, sz * 0.62)
                        path.lineTo(sz * 0.50, sz * 0.36)
                        path.lineTo(sz * 0.76, sz * 0.62)
                    elif direction == "left":
                        path.moveTo(sz * 0.62, sz * 0.24)
                        path.lineTo(sz * 0.36, sz * 0.50)
                        path.lineTo(sz * 0.62, sz * 0.76)
                    else:
                        path.moveTo(sz * 0.38, sz * 0.24)
                        path.lineTo(sz * 0.64, sz * 0.50)
                        path.lineTo(sz * 0.38, sz * 0.76)
                    p.drawPath(path)

                return _draw

            for d in ("down", "up", "left", "right"):
                _save_indicator_png(_ASSETS_DIR / f"chevron_{d}_{suffix}.png", 20, make_chev(d))

        # 4. Save 256px PNG and multi-size Windows ICO for desktop packaging
        app_png = _ASSETS_DIR / "app_icon.png"
        render_app_icon_pixmap(256).save(str(app_png), "PNG")
        app_ico = _ASSETS_DIR / "app_icon.ico"
        _write_ico_from_png_frames(app_ico)
    except Exception:
        pass


def sf_icon(name: str, color: str = "#F1F5F9", size: int = 18) -> QIcon:
    """
    Render an Apple SF Symbols-inspired vector icon on an optical 24x24 grid
    with 2x HiDPI supersampling and rounded stroke caps/joins.
    """
    key = (name, color, size)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached

    dpr = 2
    px_size = size * dpr
    pm = QPixmap(px_size, px_size)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(dpr)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    scale = size / 24.0
    p.scale(scale, scale)

    c = QColor(color)
    pen = QPen(c, 1.85)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "dashboard":
        # SF: square.grid.2x2
        p.drawRoundedRect(QRectF(3.5, 3.5, 7.2, 7.2), 2.1, 2.1)
        p.drawRoundedRect(QRectF(13.3, 3.5, 7.2, 7.2), 2.1, 2.1)
        p.drawRoundedRect(QRectF(3.5, 13.3, 7.2, 7.2), 2.1, 2.1)
        p.drawRoundedRect(QRectF(13.3, 13.3, 7.2, 7.2), 2.1, 2.1)

    elif name == "library":
        # SF: books.vertical
        p.drawRoundedRect(QRectF(4.0, 4.0, 4.2, 16.0), 1.2, 1.2)
        p.drawRoundedRect(QRectF(10.0, 4.0, 4.2, 16.0), 1.2, 1.2)
        p.save()
        p.translate(16.0, 12.0)
        p.rotate(-10.0)
        p.drawRoundedRect(QRectF(-1.5, -7.8, 4.0, 15.6), 1.2, 1.2)
        p.restore()

    elif name in ("study", "bookmark"):
        # SF: bookmark
        path = QPainterPath()
        path.moveTo(6.0, 4.5)
        path.lineTo(18.0, 4.5)
        path.lineTo(18.0, 20.0)
        path.lineTo(12.0, 15.6)
        path.lineTo(6.0, 20.0)
        path.closeSubpath()
        p.drawPath(path)

    elif name in ("study_filled", "bookmark_filled"):
        # SF: bookmark (transparent interior with double-line accent so background shows through)
        path = QPainterPath()
        path.moveTo(6.0, 4.5)
        path.lineTo(18.0, 4.5)
        path.lineTo(18.0, 20.0)
        path.lineTo(12.0, 15.6)
        path.lineTo(6.0, 20.0)
        path.closeSubpath()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.drawLine(QPointF(9.2, 8.2), QPointF(14.8, 8.2))

    elif name in ("flame", "flame_filled", "very_difficult"):
        # SF: flame (transparent interior so hover/active highlight shows through the lines)
        path = QPainterPath()
        path.moveTo(12.2, 2.8)
        path.cubicTo(15.8, 6.2, 18.8, 9.5, 18.8, 13.8)
        path.cubicTo(18.8, 17.8, 15.8, 20.8, 12.0, 20.8)
        path.cubicTo(8.2, 20.8, 5.2, 17.8, 5.2, 13.8)
        path.cubicTo(5.2, 11.4, 6.4, 9.2, 7.8, 7.6)
        path.cubicTo(7.9, 9.5, 9.0, 10.6, 10.2, 10.6)
        path.cubicTo(9.4, 8.0, 10.4, 5.1, 12.2, 2.8)
        path.closeSubpath()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        if name == "flame_filled":
            inner = QPainterPath()
            inner.moveTo(12.2, 12.2)
            inner.cubicTo(14.0, 13.8, 14.8, 15.2, 14.8, 16.8)
            inner.cubicTo(14.8, 18.3, 13.6, 19.4, 12.0, 19.4)
            inner.cubicTo(10.4, 19.4, 9.2, 18.3, 9.2, 16.8)
            inner.cubicTo(9.2, 15.3, 10.3, 13.8, 12.2, 12.2)
            inner.closeSubpath()
            p.drawPath(inner)

    elif name == "exam":
        # SF: play.circle (transparent interior so hover/active highlight shows through)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(3.2, 3.2, 17.6, 17.6))
        tri = QPainterPath()
        tri.moveTo(10.0, 8.3)
        tri.lineTo(16.2, 12.0)
        tri.lineTo(10.0, 15.7)
        tri.closeSubpath()
        p.drawPath(tri)

    elif name == "results":
        # SF: chart.bar.xaxis
        p.drawLine(QPointF(3.5, 19.5), QPointF(20.5, 19.5))
        p.drawRoundedRect(QRectF(5.2, 11.5, 3.2, 8.0), 1.0, 1.0)
        p.drawRoundedRect(QRectF(10.4, 6.0, 3.2, 13.5), 1.0, 1.0)
        p.drawRoundedRect(QRectF(15.6, 9.0, 3.2, 10.5), 1.0, 1.0)

    elif name == "history":
        # SF: clock.arrow.circlepath
        arc_rect = QRectF(4.0, 4.0, 16.0, 16.0)
        p.drawArc(arc_rect, 45 * 16, 285 * 16)
        # Arrowhead
        p.drawLine(QPointF(4.2, 5.2), QPointF(4.2, 9.2))
        p.drawLine(QPointF(4.2, 9.2), QPointF(8.2, 9.2))
        # Clock hands
        p.drawLine(QPointF(12.0, 7.6), QPointF(12.0, 12.2))
        p.drawLine(QPointF(12.0, 12.2), QPointF(15.2, 14.0))

    elif name == "moon":
        # SF: moon.stars
        path = QPainterPath()
        path.moveTo(15.8, 14.8)
        path.cubicTo(11.6, 14.8, 8.5, 11.7, 8.5, 7.5)
        path.cubicTo(8.5, 6.1, 8.9, 4.8, 9.6, 3.7)
        path.cubicTo(6.1, 4.6, 3.6, 7.8, 3.6, 11.6)
        path.cubicTo(3.6, 16.2, 7.3, 19.9, 11.9, 19.9)
        path.cubicTo(15.7, 19.9, 18.9, 17.4, 19.8, 13.9)
        path.cubicTo(18.6, 14.5, 17.2, 14.8, 15.8, 14.8)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(17.5, 4.2), QPointF(17.5, 7.4))
        p.drawLine(QPointF(15.9, 5.8), QPointF(19.1, 5.8))

    elif name == "sun":
        # SF: sun.max
        p.drawEllipse(QRectF(7.6, 7.6, 8.8, 8.8))
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            p.drawLine(
                QPointF(12.0 + 6.8 * math.cos(rad), 12.0 + 6.8 * math.sin(rad)),
                QPointF(12.0 + 9.2 * math.cos(rad), 12.0 + 9.2 * math.sin(rad)),
            )

    elif name == "settings":
        # SF-style gearshape: eight broad teeth and a clearly defined center hub.
        gear = QPainterPath()
        tooth_profile = ((-22, 7.2), (-16, 7.2), (-12, 9.2), (12, 9.2), (16, 7.2), (22, 7.2))
        points = []
        for tooth in range(8):
            center = tooth * 45.0
            for offset, radius in tooth_profile:
                angle = math.radians(center + offset - 90.0)
                points.append(QPointF(12.0 + radius * math.cos(angle), 12.0 + radius * math.sin(angle)))
        if points:
            gear.moveTo(points[0])
            for point in points[1:]:
                gear.lineTo(point)
            gear.closeSubpath()
        p.drawPath(gear)
        p.drawEllipse(QRectF(8.6, 8.6, 6.8, 6.8))

    elif name == "clipboard":
        # SF: doc.on.clipboard
        p.drawRoundedRect(QRectF(5.5, 5.2, 13.0, 15.3), 2.2, 2.2)
        p.drawRoundedRect(QRectF(9.0, 3.2, 6.0, 3.4), 1.4, 1.4)
        p.drawLine(QPointF(8.8, 11.0), QPointF(15.2, 11.0))
        p.drawLine(QPointF(8.8, 14.8), QPointF(13.6, 14.8))

    elif name == "import":
        # SF: square.and.arrow.down
        tray = QPainterPath()
        tray.moveTo(4.5, 14.0)
        tray.lineTo(4.5, 18.2)
        tray.cubicTo(4.5, 19.3, 5.4, 20.0, 6.5, 20.0)
        tray.lineTo(17.5, 20.0)
        tray.cubicTo(18.6, 20.0, 19.5, 19.3, 19.5, 18.2)
        tray.lineTo(19.5, 14.0)
        p.drawPath(tray)
        p.drawLine(QPointF(12.0, 4.0), QPointF(12.0, 14.8))
        p.drawLine(QPointF(8.4, 11.4), QPointF(12.0, 15.0))
        p.drawLine(QPointF(15.6, 11.4), QPointF(12.0, 15.0))

    elif name == "export":
        # SF: square.and.arrow.up
        tray = QPainterPath()
        tray.moveTo(4.5, 14.0)
        tray.lineTo(4.5, 18.2)
        tray.cubicTo(4.5, 19.3, 5.4, 20.0, 6.5, 20.0)
        tray.lineTo(17.5, 20.0)
        tray.cubicTo(18.6, 20.0, 19.5, 19.3, 19.5, 18.2)
        tray.lineTo(19.5, 14.0)
        p.drawPath(tray)
        p.drawLine(QPointF(12.0, 14.8), QPointF(12.0, 4.0))
        p.drawLine(QPointF(8.4, 7.6), QPointF(12.0, 4.0))
        p.drawLine(QPointF(15.6, 7.6), QPointF(12.0, 4.0))

    elif name == "plus":
        # SF: plus.circle
        p.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
        p.drawLine(QPointF(12.0, 8.2), QPointF(12.0, 15.8))
        p.drawLine(QPointF(8.2, 12.0), QPointF(15.8, 12.0))

    elif name == "merge":
        # SF: arrow.triangle.merge
        p.drawLine(QPointF(7.0, 5.0), QPointF(12.0, 11.5))
        p.drawLine(QPointF(17.0, 5.0), QPointF(12.0, 11.5))
        p.drawLine(QPointF(12.0, 11.5), QPointF(12.0, 19.5))
        p.drawLine(QPointF(9.0, 16.5), QPointF(12.0, 19.5))
        p.drawLine(QPointF(15.0, 16.5), QPointF(12.0, 19.5))

    elif name == "play":
        # SF: play.fill
        tri = QPainterPath()
        tri.moveTo(7.2, 5.2)
        tri.lineTo(18.6, 12.0)
        tri.lineTo(7.2, 18.8)
        tri.closeSubpath()
        p.setBrush(QBrush(c))
        p.drawPath(tri)

    elif name == "bolt":
        # SF: bolt.fill
        bolt = QPainterPath()
        bolt.moveTo(13.4, 3.0)
        bolt.lineTo(6.2, 13.2)
        bolt.lineTo(11.6, 13.2)
        bolt.lineTo(10.6, 21.0)
        bolt.lineTo(17.8, 10.8)
        bolt.lineTo(12.4, 10.8)
        bolt.closeSubpath()
        p.setBrush(QBrush(c))
        p.drawPath(bolt)

    elif name == "refresh":
        # SF: arrow.clockwise
        arc_rect = QRectF(4.2, 4.2, 15.6, 15.6)
        p.drawArc(arc_rect, 45 * 16, 290 * 16)
        p.drawLine(QPointF(19.6, 4.8), QPointF(19.6, 9.0))
        p.drawLine(QPointF(15.4, 9.0), QPointF(19.6, 9.0))

    elif name == "edit":
        # SF: square.and.pencil
        box = QPainterPath()
        box.moveTo(11.5, 4.5)
        box.lineTo(6.2, 4.5)
        box.cubicTo(5.0, 4.5, 4.2, 5.3, 4.2, 6.5)
        box.lineTo(4.2, 17.8)
        box.cubicTo(4.2, 19.0, 5.0, 19.8, 6.2, 19.8)
        box.lineTo(17.5, 19.8)
        box.cubicTo(18.7, 19.8, 19.5, 19.0, 19.5, 17.8)
        box.lineTo(19.5, 12.5)
        p.drawPath(box)
        p.drawLine(QPointF(10.5, 13.5), QPointF(19.2, 4.8))
        p.drawLine(QPointF(16.8, 4.5), QPointF(19.5, 7.2))

    elif name == "trash":
        # SF: trash
        p.drawLine(QPointF(4.5, 6.8), QPointF(19.5, 6.8))
        p.drawRoundedRect(QRectF(9.2, 3.8, 5.6, 3.0), 1.0, 1.0)
        can = QPainterPath()
        can.moveTo(6.5, 6.8)
        can.lineTo(7.4, 19.2)
        can.cubicTo(7.5, 20.0, 8.1, 20.5, 8.9, 20.5)
        can.lineTo(15.1, 20.5)
        can.cubicTo(15.9, 20.5, 16.5, 20.0, 16.6, 19.2)
        can.lineTo(17.5, 6.8)
        p.drawPath(can)
        p.drawLine(QPointF(10.3, 10.2), QPointF(10.6, 17.2))
        p.drawLine(QPointF(13.7, 10.2), QPointF(13.4, 17.2))

    elif name in ("flag", "flag_filled"):
        # SF: flag / flag.fill
        p.drawLine(QPointF(6.0, 4.2), QPointF(6.0, 20.2))
        flg = QPainterPath()
        flg.moveTo(6.0, 4.8)
        flg.cubicTo(9.5, 3.6, 13.5, 6.4, 18.2, 5.0)
        flg.lineTo(18.2, 13.4)
        flg.cubicTo(13.5, 14.8, 9.5, 12.0, 6.0, 13.2)
        flg.closeSubpath()
        if name == "flag_filled":
            p.setBrush(QBrush(c))
        p.drawPath(flg)

    elif name == "check":
        # SF: checkmark.circle
        p.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
        chk = QPainterPath()
        chk.moveTo(8.2, 12.2)
        chk.lineTo(10.9, 14.9)
        chk.lineTo(16.0, 9.3)
        p.drawPath(chk)

    elif name == "chevron_left":
        path = QPainterPath()
        path.moveTo(14.8, 5.5)
        path.lineTo(8.5, 12.0)
        path.lineTo(14.8, 18.5)
        p.drawPath(path)

    elif name == "chevron_right":
        path = QPainterPath()
        path.moveTo(9.2, 5.5)
        path.lineTo(15.5, 12.0)
        path.lineTo(9.2, 18.5)
        p.drawPath(path)

    elif name == "stop":
        # SF: xmark.circle
        p.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
        p.drawLine(QPointF(9.0, 9.0), QPointF(15.0, 15.0))
        p.drawLine(QPointF(15.0, 9.0), QPointF(9.0, 15.0))

    elif name == "eye":
        # SF: eye
        eye_path = QPainterPath()
        eye_path.moveTo(2.8, 12.0)
        eye_path.cubicTo(6.2, 6.5, 17.8, 6.5, 21.2, 12.0)
        eye_path.cubicTo(17.8, 17.5, 6.2, 17.5, 2.8, 12.0)
        eye_path.closeSubpath()
        p.drawPath(eye_path)
        p.drawEllipse(QRectF(9.5, 9.5, 5.0, 5.0))

    elif name == "layers":
        # SF: square.3.layers.3d
        top = QPainterPath()
        top.moveTo(12.0, 4.0)
        top.lineTo(20.0, 8.2)
        top.lineTo(12.0, 12.4)
        top.lineTo(4.0, 8.2)
        top.closeSubpath()
        p.drawPath(top)
        p.drawLine(QPointF(4.0, 12.2), QPointF(12.0, 16.4))
        p.drawLine(QPointF(12.0, 16.4), QPointF(20.0, 12.2))
        p.drawLine(QPointF(4.0, 16.0), QPointF(12.0, 20.2))
        p.drawLine(QPointF(12.0, 20.2), QPointF(20.0, 16.0))

    elif name == "award":
        # SF: rosette / star.circle
        p.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
        chk = QPainterPath()
        chk.moveTo(8.3, 12.1)
        chk.lineTo(10.8, 14.7)
        chk.lineTo(15.8, 9.4)
        p.drawPath(chk)

    p.end()
    icon = QIcon(pm)
    _ICON_CACHE[key] = icon
    return icon


def _build_macos_folder_icon(size: int = 32) -> QIcon:
    """Render an authentic macOS Finder sky-blue folder icon."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = size / 32.0

    # Back folder tab
    back = QPainterPath()
    back.moveTo(3.0 * s, 9.0 * s)
    back.cubicTo(3.0 * s, 7.2 * s, 4.2 * s, 6.0 * s, 6.0 * s, 6.0 * s)
    back.lineTo(12.2 * s, 6.0 * s)
    back.lineTo(14.5 * s, 8.5 * s)
    back.lineTo(26.0 * s, 8.5 * s)
    back.cubicTo(27.8 * s, 8.5 * s, 29.0 * s, 9.7 * s, 29.0 * s, 11.5 * s)
    back.lineTo(29.0 * s, 23.5 * s)
    back.cubicTo(29.0 * s, 25.3 * s, 27.8 * s, 26.5 * s, 26.0 * s, 26.5 * s)
    back.lineTo(6.0 * s, 26.5 * s)
    back.cubicTo(4.2 * s, 26.5 * s, 3.0 * s, 25.3 * s, 3.0 * s, 23.5 * s)
    back.closeSubpath()
    p.fillPath(back, QBrush(QColor("#2B8CE6")))

    # Front folder body
    front_rect = QRectF(3.0 * s, 10.5 * s, 26.0 * s, 16.0 * s)
    grad = QLinearGradient(front_rect.topLeft(), front_rect.bottomLeft())
    grad.setColorAt(0.0, QColor("#67C5FF"))
    grad.setColorAt(1.0, QColor("#369DF5"))
    p.setPen(QPen(QColor(255, 255, 255, 70), max(0.8, 0.8 * s)))
    p.setBrush(QBrush(grad))
    p.drawRoundedRect(front_rect, 3.2 * s, 3.2 * s)

    p.end()
    return QIcon(pm)


def _build_macos_file_icon(size: int = 32) -> QIcon:
    """Render an authentic macOS crisp white document icon with folded corner."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = size / 32.0

    doc = QPainterPath()
    doc.moveTo(6.5 * s, 4.0 * s)
    doc.lineTo(19.5 * s, 4.0 * s)
    doc.lineTo(25.5 * s, 10.0 * s)
    doc.lineTo(25.5 * s, 26.0 * s)
    doc.cubicTo(25.5 * s, 27.2 * s, 24.7 * s, 28.0 * s, 23.5 * s, 28.0 * s)
    doc.lineTo(8.5 * s, 28.0 * s)
    doc.cubicTo(7.3 * s, 28.0 * s, 6.5 * s, 27.2 * s, 6.5 * s, 26.0 * s)
    doc.closeSubpath()

    p.setPen(QPen(QColor("#94A3B8"), max(0.9, 1.0 * s)))
    p.setBrush(QBrush(QColor("#F8FAFC")))
    p.drawPath(doc)

    # Folded ear
    ear = QPainterPath()
    ear.moveTo(19.5 * s, 4.0 * s)
    ear.lineTo(19.5 * s, 10.0 * s)
    ear.lineTo(25.5 * s, 10.0 * s)
    ear.closeSubpath()
    p.setBrush(QBrush(QColor("#CBD5E1")))
    p.drawPath(ear)

    p.end()
    return QIcon(pm)


def _build_badge_glyph_icon(bg_hex: str, glyph: str, shape: str = "circle", size: int = 36) -> QIcon:
    """Render macOS-style alert/message badge icons (info, warning, error, question)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = size / 36.0

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(QColor(bg_hex)))

    if shape == "triangle":
        tri = QPainterPath()
        tri.moveTo(18.0 * s, 3.5 * s)
        tri.lineTo(32.8 * s, 30.5 * s)
        tri.lineTo(3.2 * s, 30.5 * s)
        tri.closeSubpath()
        p.drawPath(tri)
    else:
        p.drawEllipse(QRectF(3.0 * s, 3.0 * s, 30.0 * s, 30.0 * s))

    pen = QPen(QColor("#FFFFFF"), max(1.8, 2.8 * s))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if glyph == "i":
        p.drawLine(QPointF(18.0 * s, 16.0 * s), QPointF(18.0 * s, 25.0 * s))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor("#FFFFFF")))
        p.drawEllipse(QPointF(18.0 * s, 11.2 * s), 1.8 * s, 1.8 * s)
    elif glyph == "!":
        p.drawLine(QPointF(18.0 * s, 12.2 * s), QPointF(18.0 * s, 21.2 * s))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor("#FFFFFF")))
        p.drawEllipse(QPointF(18.0 * s, 25.6 * s), 1.7 * s, 1.7 * s)
    elif glyph == "x":
        p.drawLine(QPointF(12.5 * s, 12.5 * s), QPointF(23.5 * s, 23.5 * s))
        p.drawLine(QPointF(23.5 * s, 12.5 * s), QPointF(12.5 * s, 23.5 * s))
    elif glyph == "?":
        qpath = QPainterPath()
        qpath.moveTo(14.2 * s, 13.5 * s)
        qpath.cubicTo(14.2 * s, 10.2 * s, 21.8 * s, 10.2 * s, 21.8 * s, 14.0 * s)
        qpath.cubicTo(21.8 * s, 16.8 * s, 18.0 * s, 17.4 * s, 18.0 * s, 20.5 * s)
        p.drawPath(qpath)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor("#FFFFFF")))
        p.drawEllipse(QPointF(18.0 * s, 25.0 * s), 1.7 * s, 1.7 * s)

    p.end()
    return QIcon(pm)


class AppleProxyStyle(QProxyStyle):
    """
    Replaces default Windows QStyle standard icons (QMessageBox, QFileDialog,
    QDialogButtonBox, etc.) with crisp Apple macOS / SF Symbols-style vector icons.
    """

    def standardIcon(
        self,
        standard_pixmap: QStyle.StandardPixmap,
        option: QStyleOption | None = None,
        widget: QWidget | None = None,
    ) -> QIcon:
        sp = QStyle.StandardPixmap

        # QStyle enum members differ between Qt/PyQt builds. In particular,
        # SP_FileDialogForward is not available in some PyQt6 releases. Resolve
        # optional members safely instead of raising AttributeError at runtime.
        def matches(*names: str) -> bool:
            return any(
                getattr(sp, name, None) == standard_pixmap
                for name in names
            )

        if matches("SP_MessageBoxInformation"):
            return _build_badge_glyph_icon("#0A84FF", "i", "circle", 36)
        if matches("SP_MessageBoxWarning"):
            return _build_badge_glyph_icon("#FF9F0A", "!", "triangle", 36)
        if matches("SP_MessageBoxCritical"):
            return _build_badge_glyph_icon("#FF453A", "x", "circle", 36)
        if matches("SP_MessageBoxQuestion"):
            return _build_badge_glyph_icon("#5E5CE6", "?", "circle", 36)

        if matches(
            "SP_DirIcon", "SP_DirClosedIcon", "SP_DirOpenIcon",
            "SP_DirHomeIcon", "SP_DialogOpenButton",
        ):
            return _build_macos_folder_icon(24)

        if matches("SP_FileIcon", "SP_FileLinkIcon"):
            return _build_macos_file_icon(24)

        if matches("SP_DialogOkButton", "SP_DialogApplyButton", "SP_DialogYesButton"):
            return sf_icon("check", "#30D158", 16)

        if matches(
            "SP_DialogCancelButton", "SP_DialogCloseButton",
            "SP_DialogNoButton", "SP_DialogDiscardButton",
        ):
            return sf_icon("stop", "#FF453A", 16)

        if matches("SP_DialogSaveButton"):
            return sf_icon("import", "#0A84FF", 16)

        if matches("SP_DialogResetButton", "SP_BrowserReload"):
            return sf_icon("refresh", "#0A84FF", 16)

        if matches("SP_ArrowBack", "SP_FileDialogBack", "SP_ArrowLeft"):
            return sf_icon("chevron_left", "#94A3B8", 16)

        if matches("SP_ArrowForward", "SP_FileDialogForward", "SP_ArrowRight"):
            return sf_icon("chevron_right", "#94A3B8", 16)

        if matches("SP_TrashIcon"):
            return sf_icon("trash", "#FF453A", 16)

        return super().standardIcon(standard_pixmap, option, widget)

    def standardPixmap(
        self,
        standard_pixmap: QStyle.StandardPixmap,
        option: QStyleOption | None = None,
        widget: QWidget | None = None,
    ) -> QPixmap:
        icon = self.standardIcon(standard_pixmap, option, widget)
        if not icon.isNull():
            return icon.pixmap(QSize(24, 24))
        return super().standardPixmap(standard_pixmap, option, widget)
