"""Kartu saran password yang muncul di bawah kolom login/daftar (gaya Chrome/Firefox)."""
import hashlib

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QVBoxLayout, QWidget, QWidgetAction

_AVATAR_COLORS = ["#7c5cff", "#e91e63", "#2196f3", "#009688", "#ff9800", "#795548", "#3f51b5", "#4caf50"]


def _avatar_color(text):
    return _AVATAR_COLORS[int(hashlib.md5(text.encode()).hexdigest(), 16) % len(_AVATAR_COLORS)]


class _Row(QWidget):
    clicked = Signal()

    def __init__(self, pal, title, subtitle, badge, badge_color, mono=False):
        super().__init__(objectName="pwrow")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 7, 14, 7)
        h.setSpacing(10)
        av = QLabel(badge, objectName="pwavatar")
        av.setFixedSize(32, 32)
        av.setAlignment(Qt.AlignmentFlag.AlignCenter)
        av.setStyleSheet(f"background:{badge_color};color:white;border-radius:16px;font-weight:700;font-size:14px;")
        h.addWidget(av)
        v = QVBoxLayout()
        v.setSpacing(1)
        t = QLabel(title, objectName="pwtitle")
        t.setStyleSheet(f"color:{pal['text']};font-weight:600;font-size:13px;background:transparent;")
        s = QLabel(subtitle, objectName="pwsub")
        font = "font-family:monospace;letter-spacing:0.5px;" if mono else ""
        s.setStyleSheet(f"color:{pal['muted']};font-size:11px;background:transparent;{font}")
        v.addWidget(t)
        v.addWidget(s)
        h.addLayout(v, 1)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class PasswordPopup(QMenu):
    """QMenu berisi baris-baris akun (avatar + username + situs), opsi password kuat, dan tautan kelola."""

    def __init__(self, parent, pal, host):
        super().__init__(parent)
        self.pal = pal
        self.setObjectName("pwpopup")
        self.setStyleSheet(f"""
            QMenu#pwpopup {{ background:{pal['surface']}; border:1px solid {pal['border']}; border-radius:12px;
                             padding:6px; }}
            QWidget#pwrow {{ border-radius:8px; background:transparent; }}
            QWidget#pwrow:hover {{ background:{pal['hover']}; }}
            QLabel#pwhead {{ color:{pal['muted']}; font-size:11px; font-weight:600; padding:6px 10px 4px;
                             background:transparent; }}
            QMenu#pwpopup::separator {{ height:1px; background:{pal['border']}; margin:5px 8px; }}
            QMenu#pwpopup::item {{ padding:7px 12px; border-radius:6px; color:{pal['muted']}; }}
            QMenu#pwpopup::item:selected {{ background:{pal['hover']}; color:{pal['text']}; }}""")

    def header(self, text):
        wa = QWidgetAction(self)
        lbl = QLabel(text.upper(), objectName="pwhead")
        wa.setDefaultWidget(lbl)
        wa.setEnabled(False)
        self.addAction(wa)

    def account(self, username, host, on_pick):
        name = username or "(tanpa username)"
        initial = (username or host or "?").strip()[:1].upper()
        self._row(name, host, initial, _avatar_color(host), on_pick)

    def strong_password(self, password, on_pick):
        self._row("Gunakan password kuat", password, "🎲", self.pal["accent"], on_pick, mono=True)

    def _row(self, title, subtitle, badge, color, on_pick, mono=False):
        wa = QWidgetAction(self)
        row = _Row(self.pal, title, subtitle, badge, color, mono)
        row.clicked.connect(lambda: (self.close(), on_pick()))
        wa.setDefaultWidget(row)
        wa.triggered.connect(on_pick)   # Enter dari keyboard
        self.addAction(wa)


def avatar_color(text):
    return QColor(_avatar_color(text))
