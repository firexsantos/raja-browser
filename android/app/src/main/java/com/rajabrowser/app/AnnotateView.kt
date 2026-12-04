package com.rajabrowser.app

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.*
import android.view.MotionEvent
import android.view.View
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.sin

/** Kanvas anotasi screenshot: pena, stabilo, panah, kotak, teks. Bentuk disimpan dalam koordinat gambar. */
class AnnotateView(ctx: Context, val image: Bitmap) : View(ctx) {
    enum class Tool { PEN, MARKER, ARROW, RECT, TEXT }

    sealed class Shape(val color: Int, val width: Float)
    class Stroke(color: Int, width: Float, val path: Path, val alpha: Int) : Shape(color, width)
    class Arrow(color: Int, width: Float, var x1: Float, var y1: Float, var x2: Float, var y2: Float) : Shape(color, width)
    class Box(color: Int, width: Float, var r: RectF) : Shape(color, width)
    class Label(color: Int, width: Float, val x: Float, val y: Float, val text: String) : Shape(color, width)

    var tool = Tool.PEN
    var color = Color.parseColor("#FF3B30")
    var onTextRequest: ((Float, Float) -> Unit)? = null
    private val shapes = ArrayList<Shape>()
    private var drawing: Shape? = null
    private val toImage = Matrix(); private val toView = Matrix()
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { strokeCap = Paint.Cap.ROUND; strokeJoin = Paint.Join.ROUND }
    private val base get() = image.width / 220f   // ketebalan relatif terhadap ukuran gambar

    override fun onSizeChanged(w: Int, h: Int, ow: Int, oh: Int) {
        val s = minOf(w.toFloat() / image.width, h.toFloat() / image.height)
        toView.setScale(s, s)
        toView.postTranslate((w - image.width * s) / 2f, (h - image.height * s) / 2f)
        toView.invert(toImage)
    }

    override fun onDraw(c: Canvas) {
        c.save(); c.concat(toView)
        c.drawBitmap(image, 0f, 0f, null)
        render(c)
        c.restore()
    }

    /** Gambar semua bentuk ke kanvas berkoordinat gambar (dipakai juga saat menyimpan). */
    fun render(c: Canvas) {
        (shapes + listOfNotNull(drawing)).forEach { draw(c, it) }
    }

    private fun draw(c: Canvas, s: Shape) {
        paint.color = s.color; paint.strokeWidth = s.width; paint.alpha = 255; paint.style = Paint.Style.STROKE
        when (s) {
            is Stroke -> { paint.alpha = s.alpha; c.drawPath(s.path, paint) }
            is Box -> c.drawRect(s.r, paint)
            is Arrow -> {
                c.drawLine(s.x1, s.y1, s.x2, s.y2, paint)
                val a = atan2(s.y2 - s.y1, s.x2 - s.x1); val len = s.width * 4.5f
                val p = Path().apply {
                    moveTo(s.x2, s.y2)
                    lineTo(s.x2 - len * cos(a - 0.5f), s.y2 - len * sin(a - 0.5f))
                    lineTo(s.x2 - len * cos(a + 0.5f), s.y2 - len * sin(a + 0.5f)); close()
                }
                paint.style = Paint.Style.FILL; c.drawPath(p, paint)
            }
            is Label -> {
                paint.style = Paint.Style.FILL; paint.textSize = s.width * 7f; paint.isFakeBoldText = true
                val bg = Paint(paint).apply { color = Color.argb(150, 0, 0, 0) }
                val tw = paint.measureText(s.text)
                c.drawRoundRect(s.x - 8, s.y - paint.textSize, s.x + tw + 8, s.y + paint.textSize * 0.3f, 8f, 8f, bg)
                c.drawText(s.text, s.x, s.y, paint)
            }
        }
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(e: MotionEvent): Boolean {
        val pt = floatArrayOf(e.x, e.y); toImage.mapPoints(pt)
        val (x, y) = pt[0] to pt[1]
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> { downX = x; downY = y; drawing = when (tool) {
                Tool.PEN -> Stroke(color, base, Path().apply { moveTo(x, y); lineTo(x + 0.1f, y) }, 255)
                Tool.MARKER -> Stroke(Color.parseColor("#FFE600"), base * 5, Path().apply { moveTo(x, y); lineTo(x + 0.1f, y) }, 110)
                Tool.ARROW -> Arrow(color, base * 1.2f, x, y, x, y)
                Tool.RECT -> Box(color, base, RectF(x, y, x, y))
                Tool.TEXT -> { onTextRequest?.invoke(x, y); null }
            } }
            MotionEvent.ACTION_MOVE -> when (val d = drawing) {
                is Stroke -> d.path.lineTo(x, y)
                is Arrow -> { d.x2 = x; d.y2 = y }
                is Box -> d.r = RectF(minOf(downX, x), minOf(downY, y), maxOf(downX, x), maxOf(downY, y))
                else -> {}
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                drawing?.let { d ->
                    val tiny = (d is Arrow && hypot(d.x2 - d.x1, d.y2 - d.y1) < base * 2) ||
                               (d is Box && (d.r.width() < base * 2 || d.r.height() < base * 2))
                    if (!tiny) shapes.add(d)
                }
                drawing = null
            }
        }
        invalidate(); return true
    }

    // titik awal sentuhan (kotak bisa ditarik ke segala arah)
    private var downX = 0f
    private var downY = 0f

    fun addText(x: Float, y: Float, text: String) { shapes.add(Label(color, base, x, y, text)); invalidate() }
    fun undo() { if (shapes.isNotEmpty()) { shapes.removeAt(shapes.size - 1); invalidate() } }

    fun export(): Bitmap {
        val out = image.copy(Bitmap.Config.ARGB_8888, true)
        render(Canvas(out)); return out
    }
}
