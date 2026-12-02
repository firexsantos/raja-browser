"""Tab, tampilan web, dan sidebar tab vertikal."""
import time

from PySide6.QtCore import QObject, QPoint, QRect, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QListWidget, QListWidgetItem, QMenu,
                               QStyle, QStyledItemDelegate)
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView

from . import icons, screenshot
from .pip import open_mini_player
from . import profiles as P

ROLE_TAB = Qt.ItemDataRole.UserRole + 1
LS = QWebEnginePage.LifecycleState


class Tab(QObject):
    """Satu tab. Tampilan web dibuat malas (lazy) sampai tab pertama kali dibuka."""

    def __init__(self, browser, container=None, url=None, html=None, title=None):
        super().__init__(browser)
        self.browser = browser
        self.container = container or P.DEFAULT
        self.url = QUrl(url) if isinstance(url, str) else (url or QUrl())
        self.html = html
        self.title = title or ""
        self.icon = QIcon()
        self.view = None
        self.item = None
        self.last_active = time.monotonic()
        self.progress = 100
        self.pinned = False
        self.workspace = None
        self.has_password_form = False
        self.has_video = False

    @property
    def private(self):
        return self.container == P.PRIVATE

    def ensure_view(self):
        if self.view is None:
            self.view = BrowserView(self, self.browser.profiles.get(self.container))
            self.browser.attach_view(self)
            if self.html is not None:
                self.view.setHtml(self.html, self.url)
            elif not self.url.isEmpty():
                self.view.load(self.url)
        return self.view

    def current_url(self):
        if self.view is not None and not self.view.url().isEmpty() and self.html is None:
            return self.view.url()
        return self.url

    def state(self):
        if self.view is None:
            return "lazy"
        st = self.view.page().lifecycleState()
        return {LS.Active: "active", LS.Frozen: "frozen", LS.Discarded: "sleep"}.get(st, "active")

    def refresh_item(self):
        if self.item is not None:
            lw = self.item.listWidget()
            self.item.setToolTip(f"{self.title}\n{self.current_url().toDisplayString()}"
                                 f"\nContainer: {self.container}")
            if lw:
                lw.viewport().update()


class QuietPage(QWebEnginePage):
    """Halaman tanpa spam log console JavaScript di terminal."""

    def javaScriptConsoleMessage(self, level, message, line, source):
        pass


class BrowserView(QWebEngineView):
    def __init__(self, tab, profile):
        super().__init__()
        self.tab = tab
        self.setPage(QuietPage(profile, self))
        insp = self.page().action(QWebEnginePage.WebAction.InspectElement)
        insp.triggered.connect(lambda: tab.browser.inspect(tab))

    def createWindow(self, wtype):
        bg = wtype == QWebEnginePage.WebWindowType.WebBrowserBackgroundTab
        t = self.tab.browser.new_tab(container=self.tab.container, background=bg,
                                     after=self.tab, blank=True)
        return t.view

    def contextMenuEvent(self, event):
        b = self.tab.browser
        menu = self.createStandardContextMenu()
        req = self.lastContextMenuRequest()
        sel = req.selectedText().strip()
        link = req.linkUrl()
        first = menu.actions()[0] if menu.actions() else None
        extra = []
        if link.isValid():
            sub = QMenu("Buka tautan di container", menu)
            for name in b.profiles.names():
                sub.addAction(name, lambda n=name, u=QUrl(link): b.new_tab(u, container=n))
            extra.append(sub.menuAction())
        if sel:
            a = QAction(f"✨ Tanya AI: “{sel[:30]}{'…' if len(sel) > 30 else ''}”", menu)
            a.triggered.connect(lambda: b.ai_send_selection(sel))
            extra.append(a)
            s = QAction(f"🔎 Cari “{sel[:30]}”", menu)
            s.triggered.connect(lambda: b.new_tab(b.config.search_url(sel), container=self.tab.container,
                                                  after=self.tab))
            extra.append(s)
        for a in extra:
            menu.insertAction(first, a)
        if extra and first:
            menu.insertSeparator(first)
        if sel:
            menu.addAction("🌐 Terjemahkan teks terpilih (AI)", lambda: b.translate_page(text=sel))
        if self.tab.has_password_form:
            menu.addAction("🎲 Buat password kuat", b.generate_password)
        menu.addSeparator()
        menu.addAction("🤖 Kirim halaman ke AI", lambda: b.ai_send_page(self.tab))
        menu.addAction("🌐 Terjemahkan halaman", lambda: b.translate_page(self.tab))
        menu.addAction("◫ Buka tab lain berdampingan", b.toggle_split)
        menu.addAction("▶ Video mengambang", lambda: open_mini_player(b, self.tab))
        menu.addAction("📸 Ambil screenshot…", lambda: screenshot.start(b, self.tab))
        if getattr(self.tab, "has_video", False) or req.mediaType().name in ("MediaTypeVideo", "Video"):
            menu.addAction("🎬 Unduh video ini", lambda: b.download_video(
                req.mediaUrl().toString() if req.mediaUrl().isValid() and not req.mediaUrl().scheme() == "blob"
                and req.mediaUrl().toString().startswith("http") else None))
        menu.addAction("📖 Reader mode", lambda: b.open_reader(self.tab))
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(event.globalPos())


class TabDelegate(QStyledItemDelegate):
    def __init__(self, browser, parent):
        super().__init__(parent)
        self.browser = browser
        self.hover_row = -1

    def sizeHint(self, option, index):
        lw = self.parent()
        if lw.flow() == QListWidget.Flow.LeftToRight:
            return QSize(200, 32)
        return QSize(lw.viewport().width(), 34)

    def close_rect(self, rect):
        return QRect(rect.right() - 26, rect.top() + (rect.height() - 20) // 2, 20, 20)

    def paint(self, painter, option, index):
        tab = index.data(ROLE_TAB)
        if tab is None:
            return
        pal = self.browser.palette_colors
        r = option.rect.adjusted(4, 2, -4, -2)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected:
            painter.setBrush(QColor(pal["surface2"]))
        elif hovered:
            painter.setBrush(QColor(pal["hover"]))
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(r, 8, 8)

        color = self.browser.profiles.color(tab.container)
        if color:
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRect(r.left() + 2, r.top() + 6, 3, r.height() - 12), 1.5, 1.5)

        state = tab.state()
        x = r.left() + 12
        icon_rect = QRect(x, r.top() + (r.height() - 16) // 2, 16, 16)
        if not tab.icon.isNull():
            tab.icon.paint(painter, icon_rect,
                           mode=QIcon.Mode.Disabled if state in ("sleep", "lazy") else QIcon.Mode.Normal)
        else:
            painter.drawPixmap(icon_rect.topLeft(), icons.pixmap("globe", pal["muted"], 16))
        x += 24

        badges = []
        if tab.view is not None:
            page = tab.view.page()
            if page.isAudioMuted():
                badges.append("mute")
            elif page.recentlyAudible():
                badges.append("volume")
        if state in ("sleep", "lazy"):
            badges.append("moon")
        elif state == "frozen":
            badges.append("pause")
        if tab.private:
            badges.append("mask")
        if tab is getattr(self.browser, "split_tab", None):
            badges.append("columns")
        if tab.pinned:
            badges.append("pin")

        # tombol tutup selalu terlihat; tab yang disematkan hanya saat kursor di atasnya
        show_close = hovered or not tab.pinned
        right = r.right() - (30 if show_close else 8)
        for name in reversed(badges):
            pm = icons.pixmap(name, pal["muted"], 14)
            right -= 16
            painter.drawPixmap(right, r.top() + (r.height() - 14) // 2, pm)
            right -= 2

        painter.setPen(QColor(pal["text"] if state not in ("sleep", "lazy") else pal["muted"]))
        f = QFont(option.font)
        if selected:
            f.setWeight(QFont.Weight.DemiBold)
        painter.setFont(f)
        title = tab.title or tab.current_url().toDisplayString() or "Tab Baru"
        text_rect = QRect(x, r.top(), max(0, right - x), r.height())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter,
                         painter.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, text_rect.width()))

        if show_close:
            cr = self.close_rect(r)
            if hovered:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(pal["border"]))
                painter.drawRoundedRect(cr, 6, 6)
            painter.setPen(QPen(QColor(pal["text"] if (hovered or selected) else pal["muted"]), 1.6))
            m = 6
            painter.drawLine(cr.left() + m, cr.top() + m, cr.right() - m, cr.bottom() - m)
            painter.drawLine(cr.right() - m, cr.top() + m, cr.left() + m, cr.bottom() - m)
        if tab.progress < 100:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(pal["accent"]))
            w = int((r.width() - 16) * tab.progress / 100)
            painter.drawRoundedRect(QRect(r.left() + 8, r.bottom() - 2, w, 2), 1, 1)
        painter.restore()


class TabList(QListWidget):
    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self.setObjectName("tablist")
        self.delegate = TabDelegate(browser, self)
        self.setItemDelegate(self.delegate)
        self.setMouseTracking(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setUniformItemSizes(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        # perbarui badge audio / status tidur secara berkala
        self._tick = QTimer(self, interval=1500, timeout=self.viewport().update)
        self._tick.start()

    def set_vertical(self, vertical):
        if vertical:
            self.setFlow(QListWidget.Flow.TopToBottom)
            self.setWrapping(False)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        else:
            self.setFlow(QListWidget.Flow.LeftToRight)
            self.setWrapping(False)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.doItemsLayout()

    def visible_tabs(self):
        return [self.item(i).data(ROLE_TAB) for i in range(self.count()) if not self.isRowHidden(i)]

    def apply_filter(self, workspace, query=""):
        """Tampilkan hanya tab di workspace aktif (dan cocok dengan pencarian, jika ada)."""
        q = (query or "").lower().strip()
        for i in range(self.count()):
            t = self.item(i).data(ROLE_TAB)
            show = (t.workspace or workspace) == workspace
            if show and q:
                show = q in (t.title or "").lower() or q in t.current_url().toString().lower()
            self.setRowHidden(i, not show)

    def tabs(self):
        return [self.item(i).data(ROLE_TAB) for i in range(self.count())]

    def add(self, tab, row=None):
        item = QListWidgetItem()
        item.setData(ROLE_TAB, tab)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsDragEnabled)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
        tab.item = item
        if row is None or row > self.count():
            self.addItem(item)
        else:
            self.insertItem(row, item)
        tab.refresh_item()

    def mousePressEvent(self, e):
        item = self.itemAt(e.position().toPoint())
        if item is not None:
            tab = item.data(ROLE_TAB)
            if e.button() == Qt.MouseButton.MiddleButton and not tab.pinned:
                self.browser.close_tab(tab)
                return
            if e.button() == Qt.MouseButton.LeftButton:
                r = self.visualItemRect(item).adjusted(4, 2, -4, -2)
                if self.delegate.close_rect(r).contains(e.position().toPoint()):
                    self.browser.close_tab(tab)
                    return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if self.itemAt(e.position().toPoint()) is None:
            self.browser.new_tab()
            return
        super().mouseDoubleClickEvent(e)

    def _menu(self, pos: QPoint):
        item = self.itemAt(pos)
        b = self.browser
        m = QMenu(self)
        if item is None:
            m.addAction("Tab baru", b.new_tab)
            m.addAction("Tab privat", lambda: b.new_tab(container=P.PRIVATE))
        else:
            tab = item.data(ROLE_TAB)
            m.addAction("Lepas sematan" if tab.pinned else "📌 Sematkan tab", lambda: b.toggle_pin(tab))
            if tab is getattr(b, "split_tab", None):
                m.addAction("Tutup split view", b.close_split)
            elif tab is not b.current_tab():
                m.addAction("◫ Buka berdampingan (split view)", lambda: b.open_split(tab))
            m.addSeparator()
            m.addAction("Muat ulang", lambda: tab.ensure_view().reload())
            m.addAction("Duplikat", lambda: b.new_tab(QUrl(tab.current_url()), container=tab.container,
                                                      after=tab))
            if tab.view is not None:
                page = tab.view.page()
                m.addAction("Bunyikan" if page.isAudioMuted() else "Bisukan",
                            lambda: page.setAudioMuted(not page.isAudioMuted()))
                if tab is not b.current_tab() and tab.state() != "sleep":
                    m.addAction("💤 Tidurkan sekarang", lambda: b.sleep_tab(tab))
            ws = m.addMenu("Pindah ke workspace")
            for name in b.workspaces():
                if name != (tab.workspace or b.current_workspace()):
                    ws.addAction(name, lambda n=name: b.move_to_workspace(tab, n))
            ws.addSeparator()
            ws.addAction("Workspace baru…", lambda: b.new_workspace(move_tab=tab))
            sub = m.addMenu("Pindah ke container")
            for name in b.profiles.names():
                if name != tab.container:
                    sub.addAction(name, lambda n=name: b.move_to_container(tab, n))
            m.addSeparator()
            m.addAction("Tidurkan tab lain", lambda: [b.sleep_tab(t) for t in self.tabs() if t is not tab])
            m.addAction("Tutup tab lain", lambda: [b.close_tab(t) for t in self.visible_tabs()
                                                   if t is not tab and not t.pinned])
            m.addAction("Tutup", lambda: b.close_tab(tab))
        m.exec(self.mapToGlobal(pos))
