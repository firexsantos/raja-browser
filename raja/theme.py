"""Tema dinamis yang dibuat dari mode (dark/light) + warna aksen di settings.json."""
from pathlib import Path

from PySide6.QtGui import QColor, QPalette


def palette(mode, accent):
    if mode == "light":
        return dict(bg="#eceef2", surface="#ffffff", surface2="#f5f6f8", border="#d9dce3",
                    text="#1f2024", muted="#6b6f7a", hover="#e3e6ec", accent=accent)
    return dict(bg="#18191d", surface="#222329", surface2="#2a2b33", border="#33343d",
                text="#e7e7ea", muted="#9a9ba6", hover="#2f3038", accent=accent)


def qpalette(mode, accent):
    """Palet Qt untuk seluruh aplikasi, supaya dialog & widget bawaan ikut tema (bukan tema sistem)."""
    p = palette(mode, accent)
    pal = QPalette()
    R = QPalette.ColorRole
    G = QPalette.ColorGroup
    for role, key in ((R.Window, "bg"), (R.WindowText, "text"), (R.Base, "surface2"),
                      (R.AlternateBase, "surface"), (R.Text, "text"), (R.Button, "surface2"),
                      (R.ButtonText, "text"), (R.ToolTipBase, "surface"), (R.ToolTipText, "text"),
                      (R.PlaceholderText, "muted"), (R.Highlight, "accent"), (R.Link, "accent"),
                      (R.Mid, "border"), (R.Midlight, "hover"), (R.Dark, "border"), (R.Light, "surface")):
        pal.setColor(role, QColor(p[key]))
    pal.setColor(R.HighlightedText, QColor("white"))
    pal.setColor(R.BrightText, QColor("white"))
    for role in (R.WindowText, R.Text, R.ButtonText):
        pal.setColor(G.Disabled, role, QColor(p["muted"]))
    return pal


def _ui_icons(mode, p):
    """SVG kecil (chevron, centang) berwarna sesuai tema, dipakai stylesheet lewat url()."""
    from .config import DATA_DIR
    d = DATA_DIR / "ui" / f"{mode}-{p['accent'].lstrip('#')}"
    d.mkdir(parents=True, exist_ok=True)
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c}" ' \
          'stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    icons = {
        "down": svg.format(c=p["muted"], w=2.4, body='<polyline points="6 9 12 15 18 9"/>'),
        "down_hover": svg.format(c=p["text"], w=2.4, body='<polyline points="6 9 12 15 18 9"/>'),
        "up": svg.format(c=p["muted"], w=2.4, body='<polyline points="6 15 12 9 18 15"/>'),
        "check": svg.format(c="#ffffff", w=3.2, body='<polyline points="5 12.5 10 17.5 19 7"/>'),
        "dot": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="5" fill="#ffffff"/></svg>',
    }
    out = {}
    for name, body in icons.items():
        f = d / f"{name}.svg"
        if not f.exists() or f.read_text() != body:
            f.write_text(body)
        out[name] = Path(f).as_posix()
    return out


CONTROLS = """
/* ---------- kontrol yang elegan (diterapkan terakhir) ---------- */
QPushButton {{ border-radius: 9px; padding: 7px 16px; }}
QDialog QPushButton, QWidget#aibar QPushButton {{ background: {surface2}; border: 1px solid {border}; color: {text}; }}
QDialog QPushButton:hover {{ background: {hover}; border-color: {muted}; }}
QDialog QPushButton:pressed {{ background: {border}; }}
QDialog QPushButton:default, QPushButton#primary {{ background: {accent}; border: 1px solid {accent}; color: white;
    font-weight: 600; }}
QDialog QPushButton:default:hover, QPushButton#primary:hover {{ background: {accent}; border-color: {text}; }}
QDialog QPushButton:disabled {{ color: {muted}; background: {surface2}; border-color: {border}; }}
QDialog QPushButton:flat {{ background: transparent; border: none; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox {{ background: {surface2}; border: 1px solid {border};
    border-radius: 9px; padding: 6px 10px; selection-background-color: {accent}; selection-color: white; }}
QLineEdit:hover, QSpinBox:hover, QPlainTextEdit:hover {{ border-color: {muted}; }}
QLineEdit:focus, QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border: 1px solid {accent};
    background: {surface}; }}

QComboBox {{ background: {surface2}; border: 1px solid {border}; border-radius: 10px;
    padding: 6px 34px 6px 12px; min-height: 20px; color: {text}; }}
QComboBox:hover {{ border-color: {muted}; }}
QComboBox:focus, QComboBox:on {{ border-color: {accent}; background: {surface}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 30px;
    border: none; background: transparent; }}
QComboBox::down-arrow {{ image: url({down}); width: 14px; height: 14px; }}
QComboBox::down-arrow:hover, QComboBox::down-arrow:on {{ image: url({down_hover}); }}
QComboBox QAbstractItemView {{ background: {surface}; border: 1px solid {border}; border-radius: 10px;
    padding: 4px; outline: 0; selection-background-color: {accent}; selection-color: white; }}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 2px 10px; border-radius: 7px; }}
QComboBox QAbstractItemView::item:hover {{ background: {hover}; color: {text}; }}
QComboBox QAbstractItemView::item:selected {{ background: {accent}; color: white; }}

QSpinBox {{ padding-right: 26px; }}
QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin: border; width: 22px; border: none;
    background: transparent; border-radius: 6px; margin: 2px 3px; }}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {hover}; }}
QSpinBox::up-arrow {{ image: url({up}); width: 11px; height: 11px; }}
QSpinBox::down-arrow {{ image: url({down}); width: 11px; height: 11px; }}

QCheckBox, QRadioButton {{ spacing: 9px; padding: 2px 0; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 18px; height: 18px; background: {surface2};
    border: 1.5px solid {muted}; }}
QCheckBox::indicator {{ border-radius: 6px; }}
QRadioButton::indicator {{ border-radius: 10px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {accent}; }}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; image: url({check}); }}
QRadioButton::indicator:checked {{ background: {accent}; border-color: {accent}; image: url({dot}); }}
QCheckBox::indicator:disabled {{ background: {border}; border-color: {border}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {border}; border-radius: 3px; min-height: 32px; margin: 0 1px; }}
QScrollBar::handle:horizontal {{ background: {border}; border-radius: 3px; min-width: 32px; margin: 1px 0; }}
QScrollBar::handle:hover {{ background: {muted}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    width: 0; height: 0; background: transparent; }}

QToolTip {{ background: {surface}; color: {text}; border: 1px solid {border}; border-radius: 8px; padding: 6px 9px; }}
QTabBar::tab {{ padding: 7px 16px; border-radius: 8px; margin: 2px; }}
QTabBar::tab:hover:!selected {{ background: {hover}; }}
QTabWidget::pane {{ border: 1px solid {border}; border-radius: 12px; padding: 8px; background: {surface}; }}
QHeaderView::section {{ font-weight: 600; }}
QToolButton#seg {{ padding: 6px 12px; border-radius: 8px; color: {muted}; font-weight: 600; }}
QToolButton#seg:hover {{ background: {hover}; color: {text}; }}
QToolButton#seg:checked {{ background: {surface}; color: {text}; border: 1px solid {border}; }}
QWidget#segbox {{ background: {surface2}; border: 1px solid {border}; border-radius: 10px; }}
"""


def stylesheet(mode, accent):
    p = palette(mode, accent)
    return """
QMainWindow, QWidget#root, QWidget#sidebar, QWidget#toolbar {{ background: {bg}; color: {text}; }}
QDialog, QMessageBox, QFileDialog, QColorDialog, QInputDialog {{ background: {bg}; color: {text}; }}
QLabel, QCheckBox, QRadioButton, QGroupBox {{ color: {text}; background: transparent; }}
QDialog QPushButton {{ background: {surface2}; border: 1px solid {border}; padding: 6px 14px; }}
QDialog QPushButton:hover {{ background: {hover}; }}
QDialog QPushButton:default, QPushButton#primary {{ background: {accent}; color: white; border: 1px solid {accent}; }}
QTreeWidget, QTreeView, QListWidget, QListView, QTextBrowser, QTextEdit, QTableView {{
    background: {surface2}; color: {text}; border: 1px solid {border}; border-radius: 8px;
    alternate-background-color: {surface}; selection-background-color: {accent}; selection-color: white; }}
QHeaderView::section {{ background: {surface}; color: {muted}; border: none;
    border-bottom: 1px solid {border}; padding: 6px 8px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QWidget#dlrow {{ background: {surface}; border-radius: 8px; }}
QProgressBar {{ background: {surface2}; border: none; border-radius: 2px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 2px; }}
QTabBar::tab {{ color: {muted}; }}
QTabBar::tab:hover {{ color: {text}; }}
QCheckBox::indicator, QRadioButton::indicator {{ background: {surface2}; border: 1px solid {border}; border-radius: 4px; }}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; image: none; }}
QSpinBox::up-button, QSpinBox::down-button {{ background: transparent; border: none; width: 16px; }}
QWidget {{ color: {text}; font-size: 13px; }}
QToolTip {{ background: {surface}; color: {text}; border: 1px solid {border}; padding: 4px; }}
QToolButton, QPushButton {{ background: transparent; border: none; border-radius: 8px; padding: 5px 8px; color: {text}; }}
QToolButton:hover, QPushButton:hover {{ background: {hover}; }}
QToolButton:pressed, QPushButton:pressed {{ background: {border}; }}
QToolButton:checked {{ background: {accent}; color: white; }}
QToolButton:disabled {{ color: {muted}; }}
QToolButton::menu-indicator {{ image: none; }}
QPushButton#primary {{ background: {accent}; color: white; padding: 6px 14px; }}
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {{
    background: {surface2}; border: 1px solid {border}; border-radius: 8px; padding: 5px 8px;
    selection-background-color: {accent}; }}
QLineEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {accent}; }}
QWidget#toolbar {{ padding: 0; }}
QFrame#omnibox {{ background: {surface2}; border: 1px solid {border}; border-radius: 18px; }}
QFrame#omnibox:hover {{ border-color: {muted}; }}
QFrame#omnibox[focused="true"] {{ background: {surface}; border: 2px solid {accent}; }}
QLineEdit#urlbar {{ background: transparent; border: none; padding: 0 6px; font-size: 14px;
    selection-background-color: {accent}; }}
QLineEdit#urlbar:focus {{ border: none; }}
QToolButton#lock, QToolButton#inbox {{ padding: 4px 6px; border-radius: 13px; color: {muted}; }}
QToolButton#lock:hover, QToolButton#inbox:hover {{ background: {hover}; }}
QLabel#containertag {{ color: white; border-radius: 9px; padding: 1px 9px; margin: 0 4px;
    font-size: 11px; font-weight: 600; }}
QWidget#contentwrap {{ background: {bg}; }}
QFrame#promptbar {{ background: {surface}; border: 1px solid {border}; border-left: 4px solid {accent};
    border-radius: 10px; margin: 0 8px 6px 8px; }}
QFrame#promptbar QPushButton#primary {{ background: {accent}; color: white; border: none; border-radius: 8px;
    padding: 7px 18px; font-weight: 600; }}
QFrame#promptbar QPushButton#ghost {{ background: transparent; color: {muted}; border: none; border-radius: 8px;
    padding: 7px 12px; }}
QFrame#promptbar QPushButton#ghost:hover {{ background: {hover}; color: {text}; }}
QPushButton#workspace {{ text-align: left; padding: 6px 8px; border-radius: 8px; color: {text};
    background: {surface2}; border: 1px solid {border}; font-weight: 600; }}
QPushButton#workspace::menu-indicator {{ subcontrol-position: right center; right: 8px; }}
QLineEdit#tabsearch {{ border-radius: 8px; padding: 4px 8px; font-size: 12px; }}
QWidget#splitpane {{ border-left: 1px solid {border}; }}
QFrame#card {{ background: {surface}; border: 1px solid {border}; border-right: none; border-bottom: none;
    border-top-left-radius: 10px; }}
QFrame#card[horizontal="true"] {{ border-left: none; border-top-left-radius: 0; }}
QToolButton#newtab, QPushButton#newtab {{ padding: 7px 10px; border-radius: 8px; color: {muted};
    background: transparent; border: none; text-align: left; }}
QToolButton#newtab:hover, QPushButton#newtab:hover {{ background: {hover}; color: {text}; }}
QComboBox QAbstractItemView {{ background: {surface}; border: 1px solid {border}; selection-background-color: {accent}; }}
QListWidget#tablist {{ background: transparent; border: none; outline: none; }}
QMenu {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {accent}; color: white; }}
QMenu::separator {{ height: 1px; background: {border}; margin: 4px 6px; }}
QProgressBar#loadbar {{ background: transparent; border: none; max-height: 2px; }}
QProgressBar#loadbar::chunk {{ background: {accent}; }}
QStatusBar {{ background: {bg}; color: {muted}; }}
QToolButton#sidetool {{ padding: 6px; border-radius: 8px; border: none; background: transparent; }}
QToolButton#sidetool:hover {{ background: {hover}; }}
QLabel#statustip {{ background: {surface}; color: {text}; border: 1px solid {border}; border-radius: 6px;
    padding: 3px 8px; }}
QStatusBar QLabel {{ color: {muted}; padding: 0 6px; }}
QDockWidget {{ color: {text}; titlebar-close-icon: none; }}
QDockWidget::title {{ background: {bg}; padding: 6px; }}
QSplitter::handle {{ background: {bg}; }}
QTabWidget::pane {{ border: 1px solid {border}; border-radius: 8px; }}
QTabBar::tab {{ background: transparent; padding: 6px 14px; border-radius: 6px; }}
QTabBar::tab:selected {{ background: {accent}; color: white; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {border}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QToolBar#bookmarkbar {{ background: {bg}; border: none; padding: 0 6px 4px; spacing: 2px; }}
QToolBar#bookmarkbar QToolButton {{ padding: 3px 8px; font-size: 12px; }}
QToolBar#bookmarkbar::separator {{ background: {border}; width: 1px; margin: 5px 4px; }}
QWidget#findbar, QWidget#aibar {{ background: {surface}; border-top: 1px solid {border}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
QListWidget#tablist {{ background: transparent; border: none; }}
""".format(**p) + CONTROLS.format(**p, **_ui_icons(mode, p))
