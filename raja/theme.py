"""Tema dinamis yang dibuat dari mode (dark/light) + warna aksen di settings.json."""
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
""".format(**p)
