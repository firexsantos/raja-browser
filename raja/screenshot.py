"""Screenshot ala Firefox + editor anotasi.

1. Pilih area dengan menyeret mouse di atas halaman, atau pilih "Area terlihat" / "Seluruh halaman".
2. Hasil terbuka di editor: panah, kotak, elips, garis, pena, stabilo, teks, nomor urut,
   sensor (pikselasi), potong; warna & ketebalan; undo/redo; salin atau simpan.
"""
import math
import re
import time
from pathlib import Path

from PySide6.QtCore import QLineF, QPointF, QRect, QRectF, QStandardPaths, Qt, Signal
from PySide6.QtGui import (QAction, QColor, QFont, QGuiApplication, QImage, QKeySequence, QPainter,
                           QPainterPath, QPen, QPixmap, QPolygonF, QUndoCommand, QUndoStack)
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFileDialog, QGraphicsEllipseItem, QGraphicsItem,
                               QGraphicsLineItem, QGraphicsPathItem, QGraphicsPixmapItem, QGraphicsRectItem,
                               QGraphicsScene, QGraphicsTextItem, QGraphicsView, QHBoxLayout, QLabel,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

COLORS = ["#ff3b30", "#ff9500", "#ffcc00", "#34c759", "#0a84ff", "#af52de", "#ffffff", "#111111"]
WIDTHS = {"Tipis": 3, "Sedang": 6, "Tebal": 10}


# ====================================================================== pemilih area
class RegionSelector(QWidget):
    """Lapisan di atas halaman: seret untuk memilih area (seperti Firefox Screenshots)."""
    picked = Signal(QImage)
    full_page = Signal()

    def __init__(self, view, parent):
        super().__init__(parent)
        self.view = view
        self.shot = view.grab()                       # pixmap area terlihat (resolusi layar)
        self.setGeometry(QRect(view.mapTo(parent, view.rect().topLeft()), view.size()))
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.origin = self.current = None
        bar = QWidget(self, objectName="shotbar")
        bar.setStyleSheet("""QWidget#shotbar { background: rgba(24,20,44,.94); border-radius: 12px; }
            QPushButton { color: white; background: transparent; border: none; padding: 8px 14px;
                          border-radius: 8px; font-weight: 600; }
            QPushButton:hover { background: rgba(255,255,255,.14); }
            QLabel { color: #d9d4ff; padding: 0 10px; }""")
        h = QHBoxLayout(bar)
        h.setContentsMargins(6, 4, 6, 4)
        h.addWidget(QLabel("Seret untuk memilih area"))
        for text, slot in (("▭  Area terlihat", self._visible), ("⇕  Seluruh halaman", self._full),
                           ("✕  Batal", self.close)):
            b = QPushButton(text)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(slot)
            h.addWidget(b)
        bar.adjustSize()
        bar.move((self.width() - bar.width()) // 2, 14)
        self.bar = bar
        self.show()
        self.raise_()
        self.setFocus()

    def _visible(self):
        self.picked.emit(self.shot.toImage())
        self.close()

    def _full(self):
        self.close()
        self.full_page.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._visible()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.origin = self.current = e.position().toPoint()
            self.bar.hide()

    def mouseMoveEvent(self, e):
        if self.origin is not None:
            self.current = e.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, e):
        if self.origin is None:
            return
        r = QRect(self.origin, e.position().toPoint()).normalized()
        self.origin = None
        if r.width() < 8 or r.height() < 8:
            self.bar.show()
            self.update()
            return
        s = self.shot.devicePixelRatio()
        img = self.shot.toImage().copy(QRect(int(r.x() * s), int(r.y() * s), int(r.width() * s), int(r.height() * s)))
        self.picked.emit(img)
        self.close()

    def paintEvent(self, e):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self.shot)
        p.fillRect(self.rect(), QColor(10, 8, 24, 120))
        if self.origin is not None and self.current is not None:
            r = QRect(self.origin, self.current).normalized()
            s = self.shot.devicePixelRatio()
            p.drawPixmap(r, self.shot, QRect(int(r.x() * s), int(r.y() * s), int(r.width() * s), int(r.height() * s)))
            p.setPen(QPen(QColor("#ffffff"), 2, Qt.PenStyle.DashLine))
            p.drawRect(r)
            label = f"{r.width()} × {r.height()}"
            p.setPen(QColor("white"))
            p.fillRect(QRect(r.left(), max(0, r.top() - 24), 90, 22), QColor(24, 20, 44, 220))
            p.drawText(QRect(r.left(), max(0, r.top() - 24), 90, 22), Qt.AlignmentFlag.AlignCenter, label)


# ====================================================================== item anotasi
class ArrowItem(QGraphicsItem):
    def __init__(self, line, color, width):
        super().__init__()
        self.line, self.color, self.width = QLineF(line), QColor(color), width
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable | QGraphicsItem.GraphicsItemFlag.ItemIsMovable)

    def set_end(self, p):
        self.prepareGeometryChange()
        self.line.setP2(p)

    def _head(self):
        ln = self.line
        size = max(14.0, self.width * 4.2)
        ang = math.atan2(ln.dy(), ln.dx())
        p2 = ln.p2()
        left = QPointF(p2.x() - size * math.cos(ang - math.pi / 7), p2.y() - size * math.sin(ang - math.pi / 7))
        right = QPointF(p2.x() - size * math.cos(ang + math.pi / 7), p2.y() - size * math.sin(ang + math.pi / 7))
        return QPolygonF([p2, left, right])

    def boundingRect(self):
        pad = max(16.0, self.width * 5)
        return QRectF(self.line.p1(), self.line.p2()).normalized().adjusted(-pad, -pad, pad, pad)

    def shape(self):
        path = QPainterPath()
        path.moveTo(self.line.p1())
        path.lineTo(self.line.p2())
        from PySide6.QtGui import QPainterPathStroker
        st = QPainterPathStroker()
        st.setWidth(self.width + 12)
        return st.createStroke(path)

    def paint(self, p, opt, w=None):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        head = self._head()
        ln = self.line
        # garis berhenti sedikit sebelum ujung agar kepala panah runcing
        back = max(14.0, self.width * 4.2) * 0.6
        if ln.length() > back:
            short = QLineF(ln)
            short.setLength(ln.length() - back)
        else:
            short = ln
        outline = QColor(0, 0, 0, 90)
        p.setPen(QPen(outline, self.width + 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(short)
        p.setPen(QPen(self.color, self.width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(short)
        p.setPen(QPen(outline, 2))
        p.setBrush(self.color)
        p.drawPolygon(head)
        if self.isSelected():
            p.setPen(QPen(QColor("#0a84ff"), 1, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(self.boundingRect())


class NumberItem(QGraphicsItem):
    def __init__(self, pos, n, color, size):
        super().__init__()
        self.n, self.color, self.r = n, QColor(color), size
        self.setPos(pos)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable | QGraphicsItem.GraphicsItemFlag.ItemIsMovable)

    def boundingRect(self):
        return QRectF(-self.r - 2, -self.r - 2, 2 * self.r + 4, 2 * self.r + 4)

    def paint(self, p, opt, w=None):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("white"), max(2, self.r / 8)))
        p.setBrush(self.color)
        p.drawEllipse(QPointF(0, 0), self.r, self.r)
        f = QFont()
        f.setBold(True)
        f.setPixelSize(int(self.r * 1.1))
        p.setFont(f)
        light = self.color.lightness() > 170
        p.setPen(QColor("#111" if light else "white"))
        p.drawText(self.boundingRect(), Qt.AlignmentFlag.AlignCenter, str(self.n))


class _Add(QUndoCommand):
    def __init__(self, scene, item, text):
        super().__init__(text)
        self.scene, self.item = scene, item

    def redo(self):
        if self.item.scene() is None:
            self.scene.addItem(self.item)

    def undo(self):
        self.scene.removeItem(self.item)


class _Remove(QUndoCommand):
    def __init__(self, scene, items):
        super().__init__("hapus")
        self.scene, self.items = scene, items

    def redo(self):
        for i in self.items:
            self.scene.removeItem(i)

    def undo(self):
        for i in self.items:
            self.scene.addItem(i)


# ====================================================================== kanvas
class Canvas(QGraphicsView):
    def __init__(self, editor):
        super().__init__(editor.scene)
        self.ed = editor
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setBackgroundBrush(QColor("#1a1726"))
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.temp = None
        self.start = None

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
            self.scale(f, f)
        else:
            super().wheelEvent(e)

    def _pen(self, alpha=255, width=None):
        c = QColor(self.ed.color)
        c.setAlpha(alpha)
        return QPen(c, width or self.ed.stroke(), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin)

    def mousePressEvent(self, e):
        tool = self.ed.tool
        if tool == "select" or e.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(e)
        p = self.mapToScene(e.position().toPoint())
        p = QPointF(min(max(p.x(), 0), self.ed.base.width()), min(max(p.y(), 0), self.ed.base.height()))
        self.start = p
        mov = QGraphicsItem.GraphicsItemFlag.ItemIsSelectable | QGraphicsItem.GraphicsItemFlag.ItemIsMovable
        if tool == "arrow":
            self.temp = ArrowItem(QLineF(p, p), self.ed.color, self.ed.stroke())
        elif tool == "rect":
            self.temp = QGraphicsRectItem(QRectF(p, p))
            self.temp.setPen(self._pen())
        elif tool == "ellipse":
            self.temp = QGraphicsEllipseItem(QRectF(p, p))
            self.temp.setPen(self._pen())
        elif tool == "line":
            self.temp = QGraphicsLineItem(QLineF(p, p))
            self.temp.setPen(self._pen())
        elif tool in ("pen", "marker"):
            # simpan path sendiri: QGraphicsPathItem membuang path yang baru berisi moveTo
            self.cur_path = QPainterPath()
            self.cur_path.moveTo(p)
            self.cur_path.lineTo(p)
            self.temp = QGraphicsPathItem(self.cur_path)
            self.temp.setPen(self._pen(90, self.ed.stroke() * 3.2) if tool == "marker" else self._pen())
            if tool == "marker":
                self.temp.setZValue(1)
        elif tool in ("blur", "crop"):
            self.temp = QGraphicsRectItem(QRectF(p, p))
            self.temp.setPen(QPen(QColor("#ffffff"), 2, Qt.PenStyle.DashLine))
            self.temp.setBrush(QColor(255, 255, 255, 40))
        elif tool == "text":
            item = QGraphicsTextItem()
            f = QFont()
            f.setBold(True)
            f.setPixelSize(int(self.ed.stroke() * 3.4 + 12))
            item.setFont(f)
            item.setDefaultTextColor(QColor(self.ed.color))
            item.setPos(p)
            item.setFlags(mov)
            item.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
            self.ed.push(_Add(self.ed.scene, item, "teks"))
            item.setFocus()
            self.start = None
            return
        elif tool == "number":
            self.ed.counter += 1
            item = NumberItem(p, self.ed.counter, self.ed.color, self.ed.stroke() * 2.2 + 10)
            self.ed.push(_Add(self.ed.scene, item, "nomor"))
            self.start = None
            return
        if self.temp is not None:
            if tool not in ("marker",):
                self.temp.setZValue(2)
            self.ed.scene.addItem(self.temp)

    def mouseMoveEvent(self, e):
        if self.temp is None or self.start is None:
            return super().mouseMoveEvent(e)
        p = self.mapToScene(e.position().toPoint())
        tool = self.ed.tool
        shift = e.modifiers() & Qt.KeyboardModifier.ShiftModifier
        if tool == "arrow":
            self.temp.set_end(p)
        elif tool in ("rect", "ellipse", "blur", "crop"):
            r = QRectF(self.start, p).normalized()
            if shift and tool in ("rect", "ellipse"):
                side = max(r.width(), r.height())
                r.setSize(r.size().scaled(side, side, Qt.AspectRatioMode.IgnoreAspectRatio))
            self.temp.setRect(r)
        elif tool == "line":
            self.temp.setLine(QLineF(self.start, p))
        elif tool in ("pen", "marker"):
            if tool == "marker" and shift:
                self.cur_path = QPainterPath()
                self.cur_path.moveTo(self.start)
                self.cur_path.lineTo(QPointF(p.x(), self.start.y()))
            else:
                self.cur_path.lineTo(p)
            self.temp.setPath(self.cur_path)

    def mouseReleaseEvent(self, e):
        if self.temp is None:
            return super().mouseReleaseEvent(e)
        item, self.temp = self.temp, None
        tool = self.ed.tool
        self.ed.scene.removeItem(item)
        br = item.sceneBoundingRect()
        if br.width() < 4 and br.height() < 4:
            return
        if tool == "blur":
            item = self.ed.pixelate(item.rect())
            if item is None:
                return
        elif tool == "crop":
            self.ed.set_crop(item.rect())
            return
        item.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable | QGraphicsItem.GraphicsItemFlag.ItemIsMovable)
        self.ed.push(_Add(self.ed.scene, item, tool))

    def keyPressEvent(self, e):
        focus = self.ed.scene.focusItem()
        if isinstance(focus, QGraphicsTextItem) and focus.textInteractionFlags() & Qt.TextInteractionFlag.TextEditorInteraction:
            return super().keyPressEvent(e)
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            sel = [i for i in self.ed.scene.selectedItems() if i is not self.ed.base_item]
            if sel:
                self.ed.push(_Remove(self.ed.scene, sel))
            return
        super().keyPressEvent(e)


# ====================================================================== editor
class AnnotationEditor(QDialog):
    TOOLS = [("select", "↖", "Pilih & pindahkan (V)"), ("arrow", "➜", "Panah (A)"), ("rect", "▭", "Kotak (R)"),
             ("ellipse", "◯", "Elips (E)"), ("line", "╱", "Garis (L)"), ("pen", "✎", "Pena (P)"),
             ("marker", "▬", "Stabilo (H)"), ("text", "T", "Teks (T)"), ("number", "①", "Nomor urut (N)"),
             ("blur", "▦", "Sensor / pikselasi (B)"), ("crop", "⌗", "Potong (C)")]
    KEYS = {"V": "select", "A": "arrow", "R": "rect", "E": "ellipse", "L": "line", "P": "pen", "H": "marker",
            "T": "text", "N": "number", "B": "blur", "C": "crop"}

    def __init__(self, browser, image, title="screenshot"):
        super().__init__(browser)
        self.browser, self.title = browser, title
        self.setWindowTitle("Screenshot — Raja Browser")
        img = QImage(image)
        # gambar berisi piksel fisik layar (mis. 1.25× di Wayland 125%); editor menampilkannya maksimal 1:1
        # piksel fisik (lihat showEvent) agar tidak diperbesar & kabur
        img.setDevicePixelRatio(1.0)
        self.base = img
        self.tool, self.color, self.width_name, self.counter = "arrow", COLORS[0], "Sedang", 0
        self.crop = None
        self.undo = QUndoStack(self)
        self.scene = QGraphicsScene(self)
        self.base_item = QGraphicsPixmapItem(QPixmap.fromImage(img))
        # bawaan QGraphicsPixmapItem = FastTransformation (nearest-neighbor) → huruf pecah saat diskalakan
        self.base_item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.base_item.setZValue(-10)
        self.scene.addItem(self.base_item)
        self.scene.setSceneRect(QRectF(0, 0, img.width(), img.height()).adjusted(-40, -40, 40, 40))
        self.crop_item = None
        self._scale = max(1.0, img.width() / 1400)

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        bar = QWidget(objectName="annobar")
        pal = browser.palette_colors
        bar.setStyleSheet(f"""QWidget#annobar {{ background: {pal['surface']}; border-bottom: 1px solid {pal['border']}; }}
            QToolButton {{ font-size: 16px; min-width: 34px; min-height: 30px; border-radius: 8px; }}
            QToolButton:checked {{ background: {pal['accent']}; color: white; }}
            QToolButton#swatch {{ min-width: 22px; max-width: 22px; min-height: 22px; max-height: 22px;
                border-radius: 11px; border: 2px solid {pal['border']}; }}
            QToolButton#swatch:checked {{ border: 3px solid {pal['text']}; }}
            QPushButton#widthbtn {{ background: transparent; border: none; padding: 5px 10px; font-size: 12px;
                color: {pal['text']}; border-radius: 8px; }}
            QPushButton#widthbtn:checked {{ background: {pal['accent']}; color: white; }}""")
        h = QHBoxLayout(bar)
        h.setContentsMargins(10, 6, 10, 6)
        h.setSpacing(3)
        self.tool_group = QButtonGroup(self)
        for key, icon, tip in self.TOOLS:
            b = QToolButton(text=icon, toolTip=tip, checkable=True)
            b.clicked.connect(lambda _=False, k=key: self.set_tool(k))
            self.tool_group.addButton(b)
            b.setProperty("tool", key)
            h.addWidget(b)
            if key == self.tool:
                b.setChecked(True)
        h.addSpacing(12)
        self.color_group = QButtonGroup(self)
        for c in COLORS:
            b = QToolButton(objectName="swatch", checkable=True, toolTip=c)
            b.setStyleSheet(f"background:{c};")
            b.clicked.connect(lambda _=False, col=c: self._set_color(col))
            self.color_group.addButton(b)
            h.addWidget(b)
            if c == self.color:
                b.setChecked(True)
        h.addSpacing(12)
        self.width_group = QButtonGroup(self)
        for name in WIDTHS:
            b = QPushButton(name, checkable=True, objectName="widthbtn")
            b.clicked.connect(lambda _=False, n=name: setattr(self, "width_name", n))
            self.width_group.addButton(b)
            h.addWidget(b)
            if name == self.width_name:
                b.setChecked(True)
        h.addSpacing(12)
        for icon, tip, slot, seq in (("↶", "Urungkan (Ctrl+Z)", self.undo.undo, QKeySequence.StandardKey.Undo),
                                     ("↷", "Ulangi (Ctrl+Shift+Z)", self.undo.redo, QKeySequence.StandardKey.Redo)):
            b = QToolButton(text=icon, toolTip=tip)
            b.clicked.connect(slot)
            h.addWidget(b)
            a = QAction(self)
            a.setShortcut(seq)
            a.triggered.connect(slot)
            self.addAction(a)
        h.addStretch()
        self.info = QLabel(f"{img.width()} × {img.height()} px")
        self.info.setStyleSheet(f"color:{pal['muted']};")
        h.addWidget(self.info)
        for text, slot, obj in (("Salin", self.copy, ""), ("Simpan…", self.save_as, ""),
                                ("Salin dan simpan", self.copy_and_save, "primary")):
            b = QPushButton(text, objectName=obj)
            b.clicked.connect(slot)
            h.addWidget(b)
        v.addWidget(bar)
        self.canvas = Canvas(self)
        v.addWidget(self.canvas, 1)
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1280, int(screen.width() * 0.9)), min(860, int(screen.height() * 0.9)))
        self.copy_shortcut = QAction(self)
        self.copy_shortcut.setShortcut(QKeySequence.StandardKey.Copy)
        self.copy_shortcut.triggered.connect(self.copy)
        self.addAction(self.copy_shortcut)

    # ------------------------------------------------------------ alat
    def showEvent(self, e):
        super().showEvent(e)
        self.canvas.fitInView(self.base_item, Qt.AspectRatioMode.KeepAspectRatio)
        native = 1.0 / self.canvas.devicePixelRatioF()   # 1 piksel gambar = 1 piksel fisik layar
        if self.canvas.transform().m11() > native:
            self.canvas.resetTransform()
            self.canvas.scale(native, native)

    def keyPressEvent(self, e):
        focus = self.scene.focusItem()
        typing = isinstance(focus, QGraphicsTextItem) and \
            focus.textInteractionFlags() & Qt.TextInteractionFlag.TextEditorInteraction
        if not typing and not e.modifiers() and e.text().upper() in self.KEYS:
            self.set_tool(self.KEYS[e.text().upper()])
            return
        if e.key() == Qt.Key.Key_Escape and typing:
            focus.clearFocus()
            return
        super().keyPressEvent(e)

    def set_tool(self, key):
        self.tool = key
        for b in self.tool_group.buttons():
            b.setChecked(b.property("tool") == key)
        for it in self.scene.items():
            if isinstance(it, QGraphicsTextItem):
                it.clearFocus()
        self.canvas.setCursor(Qt.CursorShape.ArrowCursor if key == "select" else
                              Qt.CursorShape.IBeamCursor if key == "text" else Qt.CursorShape.CrossCursor)

    def _set_color(self, c):
        self.color = c
        for it in self.scene.selectedItems():   # ubah warna item terpilih
            if isinstance(it, (QGraphicsRectItem, QGraphicsEllipseItem, QGraphicsLineItem, QGraphicsPathItem)):
                pen = it.pen()
                col = QColor(c)
                col.setAlpha(pen.color().alpha())
                pen.setColor(col)
                it.setPen(pen)
            elif isinstance(it, QGraphicsTextItem):
                it.setDefaultTextColor(QColor(c))
            elif isinstance(it, (ArrowItem, NumberItem)):
                it.color = QColor(c)
                it.update()

    def stroke(self):
        return WIDTHS[self.width_name] * self._scale

    def push(self, cmd):
        self.undo.push(cmd)

    def pixelate(self, rect):
        r = rect.intersected(QRectF(0, 0, self.base.width(), self.base.height())).toRect()
        if r.width() < 4 or r.height() < 4:
            return None
        part = self.render_image(r)
        block = max(8, int(min(r.width(), r.height()) / 12))
        small = part.scaled(max(1, r.width() // block), max(1, r.height() // block),
                            Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        big = small.scaled(r.width(), r.height(), Qt.AspectRatioMode.IgnoreAspectRatio,
                           Qt.TransformationMode.FastTransformation)
        item = QGraphicsPixmapItem(QPixmap.fromImage(big))
        item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        item.setPos(r.topLeft())
        item.setZValue(0)
        return item

    def set_crop(self, rect):
        r = rect.intersected(QRectF(0, 0, self.base.width(), self.base.height()))
        if r.width() < 8 or r.height() < 8:
            return
        self.crop = r
        if self.crop_item is None:
            self.crop_item = QGraphicsPathItem()
            self.crop_item.setZValue(50)
            self.crop_item.setPen(QPen(QColor("#ffffff"), 2 * self._scale, Qt.PenStyle.DashLine))
            self.crop_item.setBrush(QColor(0, 0, 0, 140))
            self.scene.addItem(self.crop_item)
        path = QPainterPath()
        path.addRect(QRectF(0, 0, self.base.width(), self.base.height()))
        path.addRect(r)
        path.setFillRule(Qt.FillRule.OddEvenFill)
        self.crop_item.setPath(path)
        self.info.setText(f"Potong: {int(r.width())} × {int(r.height())} px")

    # ------------------------------------------------------------ ekspor
    def render_image(self, rect=None):
        src = QRectF(rect) if rect is not None else (self.crop or QRectF(0, 0, self.base.width(), self.base.height()))
        sel = self.scene.selectedItems()
        for it in sel:
            it.setSelected(False)
        hidden = self.crop_item.isVisible() if self.crop_item else False
        if self.crop_item:
            self.crop_item.setVisible(False)
        out = QImage(int(src.width()), int(src.height()), QImage.Format.Format_ARGB32)
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.scene.render(p, QRectF(0, 0, src.width(), src.height()), src)
        p.end()
        if self.crop_item:
            self.crop_item.setVisible(hidden)
        for it in sel:
            it.setSelected(True)
        return out

    def _default_path(self):
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
                      or Path.home()) / "Raja Browser"
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r'[\\/:*?"<>|]+', " ", self.title or "screenshot").strip()[:70] or "screenshot"
        return folder / f"{time.strftime('%Y-%m-%d %H.%M.%S')} {name}.png"

    def copy(self):
        QGuiApplication.clipboard().setImage(self.render_image())
        self.browser.flash("📋 Screenshot disalin ke clipboard", 5000)

    def save_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Simpan screenshot", str(self._default_path()),
                                              "Gambar PNG (*.png);;JPEG (*.jpg)")
        if path:
            self.render_image().save(path)
            self.browser.flash(f"📸 Screenshot tersimpan: {path}", 8000)
            self.accept()

    def copy_and_save(self):
        img = self.render_image()
        QGuiApplication.clipboard().setImage(img)
        path = self._default_path()
        img.save(str(path))
        self.browser.flash(f"📸 Disalin ke clipboard & tersimpan: {path}", 9000)
        self.accept()


def start(browser, tab):
    """Mulai screenshot ala Firefox pada tab aktif."""
    if tab is None or tab.view is None:
        return
    sel = RegionSelector(tab.view, browser.card)
    sel.picked.connect(lambda img: open_editor(browser, img, tab.title))
    sel.full_page.connect(lambda: _full(browser, tab))


def _full(browser, tab):
    from .capture import FullPageShot
    FullPageShot(browser, tab, on_done=lambda img: open_editor(browser, img, tab.title))


def open_editor(browser, image, title):
    ed = AnnotationEditor(browser, image, title)
    browser._annotation_editor = ed
    ed.show()
    ed.raise_()
    ed.activateWindow()
    return ed
