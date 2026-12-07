"""Tab, tampilan web, dan sidebar tab vertikal."""
import json
import re
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QListWidget, QListWidgetItem, QMenu, QSizePolicy,
                               QStyle, QStyledItemDelegate, QToolTip, QWidget)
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
        if self.pinned:
            grid = getattr(self.browser, "pinned_grid", None)
            if grid is not None:
                grid.update()


class QuietPage(QWebEnginePage):
    """Halaman tanpa spam log console JavaScript di terminal."""

    def javaScriptConsoleMessage(self, level, message, line, source):
        # tombol "Putar di Pemutar Raja" (lihat extplayer.H264_FALLBACK) mengirim pesan khusus
        handler = getattr(self, "ext_play", None)
        if handler and message.startswith("__raja_extplay__ "):
            from .extplayer import host_allowed
            target = QUrl(message.split(" ", 1)[1].strip())
            if host_allowed(self.url().host()) and target.scheme() in ("http", "https") \
                    and host_allowed(target.host()):
                handler(target.toString())


class BrowserView(QWebEngineView):
    def __init__(self, tab, profile):
        super().__init__()
        self.tab = tab
        self.setPage(QuietPage(profile, self))
        self.page().ext_play = lambda url: tab.browser.play_external(url, tab)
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
            tab = index.data(ROLE_TAB)
            return QSize(44 if tab is not None and tab.pinned else 200, 32)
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
        if tab.pinned and self.parent().flow() == QListWidget.Flow.LeftToRight:
            # bilah tab atas: tab sematan hanya ikon (seperti Firefox)
            ir = QRect(r.center().x() - 8, r.center().y() - 8, 16, 16)
            if not tab.icon.isNull():
                tab.icon.paint(painter, ir, mode=QIcon.Mode.Disabled if state in ("sleep", "lazy") else QIcon.Mode.Normal)
            else:
                painter.drawPixmap(ir.topLeft(), icons.pixmap("globe", pal["muted"], 16))
            if has_unread(tab):
                painter.setBrush(QColor(pal["accent"]))
                painter.drawEllipse(QRectF(ir.right() - 1, ir.top() - 3, 7, 7))
            painter.restore()
            return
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
        self.setUniformItemSizes(False)          # tab sematan di bilah atas lebih sempit
        self._shown = []
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        # perbarui badge audio / status tidur secara berkala
        self._tick = QTimer(self, interval=1500, timeout=self.viewport().update)
        self._tick.start()

    def mimeData(self, items):
        """Selain data internal (untuk mengurutkan), bawa URL + judul tab agar bisa dijatuhkan ke bookmark bar."""
        md = super().mimeData(items)
        tabs = [it.data(ROLE_TAB) for it in items if it.data(ROLE_TAB) is not None]
        urls = [t.current_url() for t in tabs if t.current_url().scheme() in ("http", "https", "file", "ftp")]
        if urls:
            md.setUrls(urls)
            md.setText("\n".join(u.toString() for u in urls))
            md.setData("application/x-raja-tab-titles",
                       json.dumps([t.title for t in tabs if t.current_url() in urls]).encode())
        return md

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

    def vertical(self):
        return self.flow() == QListWidget.Flow.TopToBottom

    def visible_tabs(self):
        """Tab yang terlihat (lolos filter), termasuk tab sematan yang tampil di kisi atas."""
        shown = {id(t) for t in self._shown}
        return [t for t in self.tabs() if id(t) in shown]

    def pinned_shown(self):
        return [t for t in self.visible_tabs() if t.pinned]

    def apply_filter(self, workspace, query=""):
        """Tampilkan hanya tab di workspace aktif (dan cocok dengan pencarian, jika ada).
        Di sidebar vertikal, tab sematan disembunyikan dari daftar karena tampil di kisi ikon."""
        q = (query or "").lower().strip()
        vertical = self.vertical()
        shown = []
        for i in range(self.count()):
            t = self.item(i).data(ROLE_TAB)
            show = (t.workspace or workspace) == workspace
            if show and q:
                show = q in (t.title or "").lower() or q in t.current_url().toString().lower()
            if show:
                shown.append(t)
            self.setRowHidden(i, not show or (vertical and t.pinned))
        self._shown = shown
        grid = getattr(self.browser, "pinned_grid", None)
        if grid is not None:
            grid.refresh()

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
            if e.button() == Qt.MouseButton.LeftButton and not (tab.pinned and not self.vertical()):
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
        self.build_menu(item.data(ROLE_TAB) if item is not None else None).exec(self.mapToGlobal(pos))

    def build_menu(self, tab):
        b = self.browser
        m = QMenu(self)
        if tab is None:
            m.addAction("Tab baru", b.new_tab)
            m.addAction("Tab privat", lambda: b.new_tab(container=P.PRIVATE))
        else:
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
        return m


_UNREAD = re.compile(r"^\s*[(\[]\s*\d+\+?\s*[)\]]")


def has_unread(tab):
    """Judul seperti "(47) YouTube" atau "Kotak Masuk (3)"? → tampilkan titik notifikasi."""
    t = tab.title or ""
    return bool(_UNREAD.match(t) or re.search(r"\(\d[\d.,]*\+?\)", t))


class PinnedGrid(QWidget):
    """Kisi ikon tab sematan di atas sidebar (seperti tab vertikal Firefox).
    Klik untuk membuka, seret untuk mengurutkan, klik kanan untuk menu tab."""

    TILE_H = 40
    MIN_W = 46
    GAP = 6

    def __init__(self, browser, tablist):
        super().__init__()
        self.browser = browser
        self.tablist = tablist
        self.setObjectName("pinnedgrid")
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self._hover = -1
        self._press = None            # (indeks, posisi) saat tombol kiri ditekan
        self._drop = None             # indeks tujuan saat menyeret
        self.setFixedHeight(0)
        self.hide()

    # ---- tata letak
    def tabs(self):
        return self.tablist.pinned_shown()

    def cols(self):
        return max(1, (self.width() - 4 + self.GAP) // (self.MIN_W + self.GAP))

    def rects(self, n=None):
        n = len(self.tabs()) if n is None else n
        c = self.cols()
        tw = (self.width() - 4 - (c - 1) * self.GAP) / c
        return [QRectF(2 + (i % c) * (tw + self.GAP), 2 + (i // c) * (self.TILE_H + self.GAP), tw, self.TILE_H)
                for i in range(n)]

    def refresh(self):
        n = len(self.tabs())
        show = n > 0 and self.tablist.vertical()
        rows = -(-n // self.cols()) if show else 0
        self.setFixedHeight(rows * self.TILE_H + max(0, rows - 1) * self.GAP + 8 if rows else 0)
        self.setVisible(show)
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.oldSize().width() != e.size().width():
            self.refresh()

    def index_at(self, pos):
        for i, r in enumerate(self.rects()):
            if r.contains(pos):
                return i
        return -1

    # ---- gambar
    def paintEvent(self, _e):
        pal = self.browser.palette_colors
        tabs = self.tabs()
        cur = self.browser.current_tab()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        order = list(range(len(tabs)))
        if self._press is not None and self._drop is not None and self._drop != self._press[0]:
            order.insert(self._drop, order.pop(self._press[0]))        # pratinjau urutan baru saat menyeret
        for slot, (i, r) in enumerate(zip(order, self.rects(len(tabs)))):
            tab = tabs[i]
            selected = tab is cur
            dragging = self._press is not None and self._drop is not None and i == self._press[0]
            bg = QColor(pal["surface"] if selected else (pal["hover"] if slot == self._hover else pal["surface2"]))
            p.setPen(QPen(QColor(pal["accent"]), 1.6) if selected else QPen(QColor(pal["border"]), 1))
            p.setBrush(bg)
            p.setOpacity(0.55 if dragging else 1.0)
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
            state = tab.state()
            ir = QRect(int(r.center().x()) - 9, int(r.center().y()) - 9, 18, 18)
            # tab sematan yang belum/tidak dimuat tetap berwarna, hanya sedikit transparan (seperti Firefox)
            if state in ("sleep", "lazy") and not dragging:
                p.setOpacity(0.7)
            if not tab.icon.isNull():
                tab.icon.paint(p, ir)
            else:
                p.drawPixmap(ir.topLeft(), icons.pixmap("globe", pal["muted"], 18))
            p.setOpacity(0.55 if dragging else 1.0)
            p.setPen(Qt.PenStyle.NoPen)
            # titik notifikasi (judul memuat jumlah belum dibaca)
            if has_unread(tab):
                p.setBrush(QColor(pal["bg"]))
                p.drawEllipse(QRectF(ir.right() - 2, ir.top() - 5, 11, 11))
                p.setBrush(QColor(pal["accent"]))
                p.drawEllipse(QRectF(ir.right(), ir.top() - 3, 7, 7))
            # suara / bisu
            if tab.view is not None:
                page = tab.view.page()
                name = "mute" if page.isAudioMuted() else ("volume" if page.recentlyAudible() else None)
                if name:
                    p.drawPixmap(int(r.right()) - 15, int(r.bottom()) - 15, icons.pixmap(name, pal["muted"], 12))
            # warna container + progres muat
            color = self.browser.profiles.color(tab.container)
            if color:
                p.setBrush(QColor(color))
                p.drawRoundedRect(QRectF(r.center().x() - 7, r.bottom() - 4, 14, 2.5), 1.2, 1.2)
            if tab.progress < 100:
                p.setBrush(QColor(pal["accent"]))
                p.drawRoundedRect(QRectF(r.left() + 6, r.bottom() - 3, (r.width() - 12) * tab.progress / 100, 2), 1, 1)
            p.setOpacity(1.0)
        p.end()

    # ---- mouse
    def event(self, e):
        if e.type() == QEvent.Type.ToolTip:
            i = self.index_at(e.position() if hasattr(e, "position") else e.pos())
            tabs = self.tabs()
            if 0 <= i < len(tabs):
                t = tabs[i]
                QToolTip.showText(e.globalPos(), f"{t.title or 'Tab'}\n{t.current_url().toDisplayString()}", self)
            else:
                QToolTip.hideText()
            return True
        return super().event(e)

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._press is not None and not self.rect().adjusted(-6, -6, 6, 6).contains(pos.toPoint()):
            # diseret keluar kisi → seret sistem berisi URL (mis. ke bookmark bar)
            tabs = self.tabs()
            src = self._press[0]
            self._press = self._drop = None
            self.unsetCursor()
            self.update()
            if src < len(tabs):
                from PySide6.QtGui import QDrag
                drag = QDrag(self)
                drag.setMimeData(self.tablist.mimeData([tabs[src].item]))
                drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.LinkAction)
            return
        if self._press is not None and (pos - self._press[1]).manhattanLength() > 8:
            i = self.index_at(pos)
            self._drop = i if i >= 0 else len(self.tabs()) - 1
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        else:
            self._hover = self.index_at(pos)
        self.update()

    def leaveEvent(self, _e):
        self._hover = -1
        self.update()

    def mousePressEvent(self, e):
        i = self.index_at(e.position())
        if i < 0:
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = (i, e.position())
            self._drop = None

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        src, _ = self._press
        drop = self._drop
        self._press = self._drop = None
        self.unsetCursor()
        tabs = self.tabs()
        if src >= len(tabs):
            return
        if drop is not None and drop != src:
            self._move(tabs[src], drop)
        elif drop is None:
            self.tablist.setCurrentItem(tabs[src].item)
        self.update()

    def _move(self, tab, to):
        """Pindahkan tab sematan ke posisi ke-`to` di antara tab sematan yang terlihat."""
        others = [t for t in self.tabs() if t is not tab]
        lw = self.tablist
        cur = self.browser.current_tab()
        item = lw.takeItem(lw.row(tab.item))
        row = lw.row(others[to].item) if to < len(others) else lw.row(others[-1].item) + 1
        lw.insertItem(row, item)
        tab.item = item
        self.browser.apply_tab_filter()
        if cur is not None and cur.item is not None:
            lw.setCurrentItem(cur.item)

    def _menu(self, pos):
        i = self.index_at(pos)
        tabs = self.tabs()
        if 0 <= i < len(tabs):
            self.tablist.build_menu(tabs[i]).exec(self.mapToGlobal(pos))
