package uk.jimtec.fittingroom.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Matrix
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/** What you can add, and the outline the camera shows for each, in a 100 x 100 box. */
val KINDS = listOf(
    "top" to "Top", "jacket" to "Jacket or coat", "trousers" to "Trousers", "shorts" to "Shorts",
    "skirt" to "Skirt", "dress" to "Dress", "shoes" to "Shoes", "other" to "Other",
)

private val SHAPES = mapOf(
    "top" to "M34 14 L20 20 L6 40 L18 48 L26 38 L26 88 L74 88 L74 38 L82 48 L94 40 L80 20 L66 14 Q50 26 34 14 Z",
    "jacket" to "M36 10 L20 16 L10 40 L6 88 L18 88 L22 46 L24 92 L76 92 L78 46 L82 88 L94 88 L90 40 L80 16 L64 10 L50 34 Z",
    "trousers" to "M28 6 L72 6 L78 94 L58 94 L50 34 L42 94 L22 94 Z",
    "shorts" to "M24 20 L76 20 L84 76 L56 80 L50 48 L44 80 L16 76 Z",
    "skirt" to "M32 14 L68 14 L84 86 L16 86 Z",
    "dress" to "M38 6 L40 20 L32 24 L34 46 L16 94 L84 94 L66 46 L68 24 L60 20 L62 6 Q50 14 38 6 Z",
    "shoes" to "M14 40 L40 40 L46 54 L50 60 L48 70 L12 70 Z M54 40 L80 40 L86 54 L90 60 L88 70 L52 70 Z",
    "other" to "M20 20 L80 20 L80 80 L20 80 Z",
    "person" to "M50 4 A8 9 0 1 0 50.1 4 Z M38 22 L62 22 L74 30 L82 58 L76 60 L68 36 L66 56 L66 96 L54 96 L50 62 L46 96 L34 96 L34 56 L32 36 L24 60 L18 58 L26 30 Z",
)

fun shapePath(kind: String): Path = PathParser().parsePathString(SHAPES[kind] ?: SHAPES.getValue("other")).toPath()

/** The outline scaled to fill [box] as far as its own proportions allow, centred. */
fun shapeIn(kind: String, box: Rect): Path {
    val p = shapePath(kind)
    val b = p.getBounds()
    val s = minOf(box.width / b.width, box.height / b.height)
    val m = Matrix().apply {
        translate(box.left + (box.width - b.width * s) / 2f, box.top + (box.height - b.height * s) / 2f)
        scale(s, s)
        translate(-b.left, -b.top)
    }
    p.transform(m)
    return p
}

@Composable
fun KindIcon(kind: String, color: Color, size: Dp = 40.dp) {
    Canvas(Modifier.size(size)) {
        drawPath(shapeIn(kind, Rect(0f, 0f, this.size.width, this.size.height)), color,
            style = Stroke(width = 2.dp.toPx(), join = StrokeJoin.Round))
    }
}
