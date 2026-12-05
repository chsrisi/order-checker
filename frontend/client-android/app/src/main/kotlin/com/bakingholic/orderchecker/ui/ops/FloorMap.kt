package com.bakingholic.orderchecker.ui.ops

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.ops.LayoutFloor
import com.bakingholic.orderchecker.ops.LayoutRegion
import com.bakingholic.orderchecker.ops.regionAt

/**
 * One floor of the warehouse, fitted to the width (T13.8, FINDER_MAP_SPEC §3 "Drawing"):
 * clusters light with their name, landmarks tinted, the floor as the background, unnamed
 * clusters as outlines only. A highlighted cluster never relies on colour alone: strong fill,
 * thick outline and its label in bold. Pinch to zoom, drag to pan, tap a cluster for [onTap].
 */
@Composable
fun FloorMap(floor: LayoutFloor, highlighted: Set<String>, onTap: (LayoutRegion) -> Unit, modifier: Modifier = Modifier) {
    val width = floor.grid.colX.last().toFloat()
    val height = floor.grid.rowY.last().toFloat()
    var zoom by remember(floor.index) { mutableFloatStateOf(1f) }
    var pan by remember(floor.index) { mutableStateOf(Offset.Zero) }
    val measurer = rememberTextMeasurer()
    val scheme = MaterialTheme.colorScheme
    val colors = MapColors(
        cluster = scheme.surfaceVariant,
        unnamed = scheme.surface,
        landmark = scheme.tertiaryContainer,
        floor = scheme.surface,
        outline = scheme.outline,
        hit = scheme.primary,
        text = scheme.onSurfaceVariant,
        hitText = scheme.onPrimary,
    )
    val description = stringResource(R.string.map_description, floor.name)
    Canvas(
        modifier
            .fillMaxWidth()
            .aspectRatio(width / height)
            .semantics { contentDescription = description }
            .testTag("floor_map")
            .pointerInput(floor.index) {
                detectTransformGestures { _, move, gesture, _ ->
                    zoom = (zoom * gesture).coerceIn(1f, 5f)
                    pan = clampPan(pan + move, zoom, size.width.toFloat(), size.height.toFloat())
                }
            }
            .pointerInput(floor.index, highlighted) {
                detectTapGestures { tap ->
                    val base = size.width / width
                    val x = (tap.x - pan.x) / (base * zoom)
                    val y = (tap.y - pan.y) / (base * zoom)
                    regionAt(floor, x.toDouble(), y.toDouble())?.takeIf { it.isCluster && it.locations.isNotEmpty() }?.let(onTap)
                }
            },
    ) {
        val base = size.width / width
        clipRect {
            withTransform({
                translate(pan.x, pan.y)
                scale(base * zoom, base * zoom, Offset.Zero)
            }) {
                drawFloor(floor, highlighted, colors, strokeUnit = 1f / (base * zoom))
            }
            // Labels in screen space, so they stay readable at any zoom. A plain label shows only
            // when it fits its region at this zoom (zoom in to read small ones); the highlighted
            // cluster's label always shows, on a tag of its own, drawn last so nothing covers it.
            val scale = base * zoom
            val (hits, others) = floor.regions.partition { it.id in highlighted }
            others.forEach { region ->
                val at = region.labelAt ?: return@forEach
                val text = region.name ?: return@forEach
                val layout = measurer.measure(text, TextStyle(fontSize = 10.sp, color = colors.text))
                if (layout.size.width > regionWidth(floor, region) * scale) return@forEach
                val center = Offset(at[0].toFloat() * scale + pan.x, at[1].toFloat() * scale + pan.y)
                drawText(layout, topLeft = center - Offset(layout.size.width / 2f, layout.size.height / 2f))
            }
            hits.forEach { region ->
                val at = region.labelAt ?: return@forEach
                val text = region.label ?: region.name ?: return@forEach
                val layout = measurer.measure(text, TextStyle(fontSize = 12.sp, fontWeight = FontWeight.Bold, color = colors.hitText))
                val pad = 4.dp.toPx()
                val w = layout.size.width + 2 * pad
                val h = layout.size.height + pad
                // Centred on the cluster, kept inside the canvas.
                val left = (at[0].toFloat() * scale + pan.x - w / 2).coerceIn(0f, (size.width - w).coerceAtLeast(0f))
                val top = (at[1].toFloat() * scale + pan.y - h / 2).coerceIn(0f, (size.height - h).coerceAtLeast(0f))
                drawRoundRect(colors.hit, Offset(left, top), Size(w, h), CornerRadius(h / 2))
                drawRoundRect(colors.outline, Offset(left, top), Size(w, h), CornerRadius(h / 2), style = Stroke(1.dp.toPx()))
                drawText(layout, topLeft = Offset(left + pad, top + pad / 2))
            }
        }
    }
}

private data class MapColors(
    val cluster: Color,
    val unnamed: Color,
    val landmark: Color,
    val floor: Color,
    val outline: Color,
    val hit: Color,
    val text: Color,
    val hitText: Color,
)

/** The region's width in drawing units, from its leftmost to its rightmost cell. */
private fun regionWidth(floor: LayoutFloor, region: LayoutRegion): Float {
    val xs = floor.grid.colX
    val left = region.cells.minOf { it[1] }
    val right = region.cells.maxOf { it[2] }
    return (xs[right] - xs[left - 1]).toFloat()
}

/** Keeps the zoomed map covering the canvas. */
private fun clampPan(pan: Offset, zoom: Float, w: Float, h: Float): Offset =
    Offset(pan.x.coerceIn(w - w * zoom, 0f), pan.y.coerceIn(h - h * zoom, 0f))

private fun DrawScope.drawFloor(floor: LayoutFloor, highlighted: Set<String>, c: MapColors, strokeUnit: Float) {
    val xs = floor.grid.colX
    val ys = floor.grid.rowY
    fun cells(region: LayoutRegion, color: Color) = region.cells.forEach { (r, c0, c1) ->
        drawRect(color, Offset(xs[c0 - 1].toFloat(), ys[r - 1].toFloat()), Size((xs[c1] - xs[c0 - 1]).toFloat(), (ys[r] - ys[r - 1]).toFloat()))
    }
    floor.regions.forEach { region ->
        val fill = when {
            region.id in highlighted -> c.hit
            region.kind == "floor" -> c.floor
            region.isLandmark -> c.landmark
            region.name == null -> c.unnamed
            else -> c.cluster
        }
        cells(region, fill)
    }
    val thin = strokeUnit
    floor.outlines.below.forEach { (r, col) ->
        if (col in 1 until xs.size && r in 0 until ys.size) {
            drawLine(c.outline, Offset(xs[col - 1].toFloat(), ys[r].toFloat()), Offset(xs[col].toFloat(), ys[r].toFloat()), thin)
        }
    }
    floor.outlines.right.forEach { (col, r) ->
        if (r in 1 until ys.size && col in 0 until xs.size) {
            drawLine(c.outline, Offset(xs[col].toFloat(), ys[r - 1].toFloat()), Offset(xs[col].toFloat(), ys[r].toFloat()), thin)
        }
    }
    // The highlighted clusters' edges, thick: an edge is a cell side whose neighbour is outside.
    floor.regions.filter { it.id in highlighted }.forEach { region ->
        val inside = region.cells.flatMap { (r, c0, c1) -> (c0..c1).map { r to it } }.toSet()
        inside.forEach { (r, col) ->
            val x0 = xs[col - 1].toFloat()
            val x1 = xs[col].toFloat()
            val y0 = ys[r - 1].toFloat()
            val y1 = ys[r].toFloat()
            val w = 4 * strokeUnit
            if ((r - 1 to col) !in inside) drawLine(c.outline, Offset(x0, y0), Offset(x1, y0), w)
            if ((r + 1 to col) !in inside) drawLine(c.outline, Offset(x0, y1), Offset(x1, y1), w)
            if ((r to col - 1) !in inside) drawLine(c.outline, Offset(x0, y0), Offset(x0, y1), w)
            if ((r to col + 1) !in inside) drawLine(c.outline, Offset(x1, y0), Offset(x1, y1), w)
        }
    }
}
