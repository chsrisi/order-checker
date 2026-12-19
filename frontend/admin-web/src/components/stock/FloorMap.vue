<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { NButton, useThemeVars } from 'naive-ui'
import { boxToDrawing, fitScale, isCluster, regionWidth, type MapFloor } from '../../lib/floorMap'
import type { LayoutRegion } from '../../lib/locations'
import { t } from '../../i18n'

/**
 * One floor of the warehouse as SVG (T17.3, P-268): clusters light with their name, landmarks
 * tinted, the floor as the background, unnamed clusters as outlines only. A highlighted cluster
 * never relies on colour alone: strong fill, thick outline and its label in bold on a tag.
 * ＋ −, two-finger pinch, or the wheel once zoomed in (or with Ctrl) zoom 1–5×; zoomed in, a drag
 * pans; at 1× the page scrolls over the map (CONSOLE_FINDER_TRAY_DELTA round 3). Click or Enter
 * on a cluster to select it.
 */
/** `fill`: the drawing fits the box it is given (both sides), letterboxed, instead of taking the
 * full width at its own aspect ratio. */
const props = defineProps<{ floor: MapFloor; highlighted: Set<string>; mobile?: boolean; fill?: boolean }>()
const emit = defineEmits<{ select: [region: LayoutRegion] }>()

const theme = useThemeVars()
const W = computed(() => props.floor.grid.colX[props.floor.grid.colX.length - 1]!)
const H = computed(() => props.floor.grid.rowY[props.floor.grid.rowY.length - 1]!)

const zoom = ref(1)
const pan = ref({ x: 0, y: 0 }) // top-left of the view, in drawing units
watch(() => props.floor.index, reset)
function reset() {
  zoom.value = 1
  pan.value = { x: 0, y: 0 }
}
function clamp() {
  const vw = W.value / zoom.value
  const vh = H.value / zoom.value
  pan.value = { x: Math.min(Math.max(pan.value.x, 0), W.value - vw), y: Math.min(Math.max(pan.value.y, 0), H.value - vh) }
}
function zoomBy(factor: number, at?: { x: number; y: number }) {
  const before = zoom.value
  const next = Math.min(5, Math.max(1, before * factor))
  if (next === before) return
  // Keep the point under the cursor (or the centre) where it is.
  const cx = at?.x ?? pan.value.x + W.value / before / 2
  const cy = at?.y ?? pan.value.y + H.value / before / 2
  pan.value = { x: cx - (cx - pan.value.x) * (before / next), y: cy - (cy - pan.value.y) * (before / next) }
  zoom.value = next
  clamp()
}
const viewBox = computed(() => `${pan.value.x} ${pan.value.y} ${W.value / zoom.value} ${H.value / zoom.value}`)

const svg = ref<SVGSVGElement | null>(null)
const box = ref({ width: 600, height: 0 })
let observer: ResizeObserver | undefined
onMounted(() => {
  if (!svg.value || typeof ResizeObserver === 'undefined') return
  observer = new ResizeObserver(([entry]) => {
    if (entry?.contentRect.width) box.value = { width: entry.contentRect.width, height: entry.contentRect.height }
  })
  observer.observe(svg.value)
})
onBeforeUnmount(() => observer?.disconnect())
/**
 * Screen pixels per drawing unit at 1×. The SVG letterboxes (`xMidYMid meet`): when its box is
 * flatter than the floor the height decides, otherwise the width.
 */
const baseScale = computed(() => fitScale(box.value.width, box.value.height, W.value, H.value))
/** Screen pixels per drawing unit at the current zoom. */
const scale = computed(() => baseScale.value * zoom.value)
/** The drawing's width on screen at 1× (for the label size). */
const drawnWidth = computed(() => W.value * baseScale.value)

function toDrawing(e: { clientX: number; clientY: number }): { x: number; y: number } | undefined {
  const rect = svg.value!.getBoundingClientRect()
  if (!rect.width || !rect.height) return undefined // not laid out: zoom about the centre
  // Same letterboxing as the browser's, from the rendered size.
  const view = { x: pan.value.x, y: pan.value.y, w: W.value / zoom.value, h: H.value / zoom.value }
  return boxToDrawing(e.clientX - rect.left, e.clientY - rect.top, rect.width, rect.height, view)
}
/** The wheel zooms once the map is zoomed in, or with Ctrl; at 1× it scrolls the page. */
function onWheel(e: WheelEvent) {
  if (zoom.value === 1 && !e.ctrlKey) return
  e.preventDefault()
  zoomBy(e.deltaY < 0 ? 1.25 : 0.8, toDrawing(e))
}
/**
 * At 1× a one-finger vertical swipe scrolls the page (there is nothing to pan); zoomed in, a drag
 * pans. Two fingers pinch-zoom at any zoom: `pan-y` leaves pinches to us, not to the browser.
 */
const touchAction = computed(() => (zoom.value === 1 ? 'pan-y' : 'none'))
let drag: { x: number; y: number; moved: boolean } | null = null
let suppressClick = false
/** Pointers down on the map (touch fingers, or the mouse), for the pinch. */
const pointers = new Map<number, { clientX: number; clientY: number }>()
let pinch: { spread: number; zoom: number } | null = null
const two = () => [...pointers.values()] as [{ clientX: number; clientY: number }, { clientX: number; clientY: number }]
function spread() {
  const [a, b] = two()
  return Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY)
}
function centre() {
  const [a, b] = two()
  return { clientX: (a.clientX + b.clientX) / 2, clientY: (a.clientY + b.clientY) / 2 }
}
function onDown(e: PointerEvent) {
  pointers.set(e.pointerId ?? 0, { clientX: e.clientX, clientY: e.clientY })
  if (pointers.size === 2) {
    // A second finger turns the drag into a pinch.
    pinch = { spread: spread(), zoom: zoom.value }
    drag = null
    return
  }
  drag = { x: e.clientX, y: e.clientY, moved: false }
}
function onMove(e: PointerEvent) {
  const id = e.pointerId ?? 0
  if (pointers.has(id)) pointers.set(id, { clientX: e.clientX, clientY: e.clientY })
  if (pinch && pointers.size === 2) {
    if (pinch.spread > 0) zoomBy((pinch.zoom * spread()) / pinch.spread / zoom.value, toDrawing(centre()))
    return
  }
  if (!drag || zoom.value === 1) return
  const dx = e.clientX - drag.x
  const dy = e.clientY - drag.y
  if (!drag.moved && Math.hypot(dx, dy) < 4) return
  drag.moved = true
  const unit = 1 / scale.value
  pan.value = { x: pan.value.x - dx * unit, y: pan.value.y - dy * unit }
  drag.x = e.clientX
  drag.y = e.clientY
  clamp()
}
function onUp(e: PointerEvent) {
  pointers.delete(e.pointerId ?? 0)
  if (pinch) {
    // The pinch ends when a finger lifts; the one left neither pans nor taps.
    if (pointers.size < 2) pinch = null
    suppressClick = true
    drag = null
    return
  }
  if (drag) suppressClick = drag.moved
  drag = null
}
function pick(region: LayoutRegion) {
  if (suppressClick) {
    suppressClick = false
    return
  }
  emit('select', region)
}

const fillOf = (r: LayoutRegion) =>
  props.highlighted.has(r.id) ? theme.value.primaryColor : r.kind === 'floor' ? theme.value.cardColor : r.kind === 'cluster' ? (r.name ? theme.value.textColor3 : theme.value.cardColor) : theme.value.warningColor
/** Landmarks are tinted, not loud: the highlight is the only strong colour on the map. */
const opacityOf = (r: LayoutRegion) => (r.kind === 'stairs' || r.kind === 'lift' || r.kind === 'wc' ? 0.3 : r.kind === 'cluster' && r.name && !props.highlighted.has(r.id) ? 0.16 : 1)
const clickable = (r: LayoutRegion) => isCluster(r) && !!r.locations?.length

function rects(r: LayoutRegion) {
  const { colX, rowY } = props.floor.grid
  return (r.cells ?? []).map(([row, c0, c1]) => ({ x: colX[c0! - 1]!, y: rowY[row! - 1]!, w: colX[c1!]! - colX[c0! - 1]!, h: rowY[row!]! - rowY[row! - 1]! }))
}
/** Floor first, then everything else; the highlighted last so its edge is on top. */
const ordered = computed(() => {
  const rank = (r: LayoutRegion) => (r.kind === 'floor' ? 0 : props.highlighted.has(r.id) ? 2 : 1)
  return [...props.floor.regions].sort((a, b) => rank(a) - rank(b))
})
const lines = computed(() => {
  const { colX, rowY } = props.floor.grid
  const out: Array<[number, number, number, number]> = []
  for (const [r, c] of props.floor.outlines.below) if (c! >= 1 && c! < colX.length && r! >= 0 && r! < rowY.length) out.push([colX[c! - 1]!, rowY[r!]!, colX[c!]!, rowY[r!]!])
  for (const [c, r] of props.floor.outlines.right) if (r! >= 1 && r! < rowY.length && c! >= 0 && c! < colX.length) out.push([colX[c!]!, rowY[r! - 1]!, colX[c!]!, rowY[r!]!])
  return out
})
/** The edges of the highlighted clusters: a cell side whose neighbour is outside the region. */
const hitEdges = computed(() => {
  const { colX, rowY } = props.floor.grid
  const out: Array<[number, number, number, number]> = []
  for (const region of props.floor.regions) {
    if (!props.highlighted.has(region.id)) continue
    const inside = new Set((region.cells ?? []).flatMap(([r, c0, c1]) => Array.from({ length: c1! - c0! + 1 }, (_, i) => `${r},${c0! + i}`)))
    for (const key of inside) {
      const [r, c] = key.split(',').map(Number) as [number, number]
      const x0 = colX[c - 1]!, x1 = colX[c]!, y0 = rowY[r - 1]!, y1 = rowY[r]!
      if (!inside.has(`${r - 1},${c}`)) out.push([x0, y0, x1, y0])
      if (!inside.has(`${r + 1},${c}`)) out.push([x0, y1, x1, y1])
      if (!inside.has(`${r},${c - 1}`)) out.push([x0, y0, x0, y1])
      if (!inside.has(`${r},${c + 1}`)) out.push([x1, y0, x1, y1])
    }
  }
  return out
})
/**
 * Label size in screen pixels. Android draws 10 / 12 sp on the MT67 (15 / 18 px at 240 dpi) on
 * a map about 370 px wide, so the labels are about 4 % of the map's width. The phone keeps a
 * fixed size (25 % under Android's); the desktop map is much wider, so its labels grow with the
 * map in Android's proportion, cut by 60 %.
 */
const ANDROID_MAP_PX = 370
/** 40 % of Android's proportion (a 60 % cut): the full proportion read as oversized on the wide desktop map. */
const DESKTOP_LABEL_SCALE = 0.4
/** The phone's sizes are also the floor on the desktop: a small drawing (the 30 % strip) must not
 * shrink its labels below what reads. */
const PHONE_LABEL_PX = { hit: 13.5, plain: 11.25 }
function labelPx(hit: boolean): number {
  const phone = hit ? PHONE_LABEL_PX.hit : PHONE_LABEL_PX.plain
  if (props.mobile) return phone
  return Math.max(phone, (hit ? 18 : 15) * (drawnWidth.value / ANDROID_MAP_PX) * DESKTOP_LABEL_SCALE)
}
/** Plain labels show only when they fit their region at this zoom; highlighted ones always. */
const labels = computed(() =>
  props.floor.regions
    .filter((r) => r.labelAt && (r.name || r.label))
    .map((r) => {
      const hit = props.highlighted.has(r.id)
      const text = hit ? (r.label ?? r.name!) : r.name!
      const fontPx = labelPx(hit)
      const widthPx = text.length * fontPx * 0.6
      const half = (widthPx / 2 + fontPx * 0.45) / scale.value
      const x = hit ? Math.min(Math.max(r.labelAt![0]!, pan.value.x + half), pan.value.x + W.value / zoom.value - half) : r.labelAt![0]!
      return { id: r.id, text, hit, x, y: r.labelAt![1]!, fontPx, widthPx, padX: fontPx * 0.45, padY: fontPx * 0.3, show: hit || widthPx <= regionWidth(props.floor, r) * scale.value }
    })
    .filter((l) => l.show),
)
const describe = (r: LayoutRegion) => `${r.label ?? r.name ?? r.id}: ${(r.locations ?? []).join(', ')}`
</script>

<template>
  <div :class="['floor-map', { fill }]">
    <svg
      ref="svg"
      shape-rendering="crispEdges"
      :viewBox="viewBox"
      :style="{ aspectRatio: fill ? undefined : `${W} / ${H}`, touchAction }"
      role="group"
      :aria-label="t('finder.map.description', { floor: floor.name })"
      data-testid="floor-map"
      @wheel="onWheel"
      @pointerdown="onDown"
      @pointermove="onMove"
      @pointerup="onUp"
      @pointerleave="onUp"
      @pointercancel="onUp"
    >
      <template v-for="r in ordered" :key="r.id">
        <g
          v-if="clickable(r)"
          class="cluster"
          :data-region="r.id"
          role="button"
          tabindex="0"
          :aria-label="describe(r)"
          :aria-pressed="highlighted.has(r.id)"
          @click="pick(r)"
          @keydown.enter.prevent="emit('select', r)"
          @keydown.space.prevent="emit('select', r)"
        >
          <rect v-for="(c, i) in rects(r)" :key="i" :x="c.x" :y="c.y" :width="c.w" :height="c.h" :fill="fillOf(r)" :fill-opacity="opacityOf(r)" />
        </g>
        <g v-else :data-region="r.id">
          <rect v-for="(c, i) in rects(r)" :key="i" :x="c.x" :y="c.y" :width="c.w" :height="c.h" :fill="fillOf(r)" :fill-opacity="opacityOf(r)" />
        </g>
      </template>
      <g :stroke="theme.textColor3" stroke-opacity="0.7" :stroke-width="1 / scale" pointer-events="none">
        <line v-for="(l, i) in lines" :key="i" :x1="l[0]" :y1="l[1]" :x2="l[2]" :y2="l[3]" />
      </g>
      <g :stroke="theme.textColor3" :stroke-width="4 / scale" stroke-linecap="square" pointer-events="none">
        <line v-for="(l, i) in hitEdges" :key="i" :x1="l[0]" :y1="l[1]" :x2="l[2]" :y2="l[3]" />
      </g>
      <g pointer-events="none" text-anchor="middle">
        <template v-for="l in labels" :key="l.id">
          <rect
            v-if="l.hit"
            :x="l.x - (l.widthPx / 2 + l.padX) / scale"
            :y="l.y - (l.fontPx / 2 + l.padY) / scale"
            :width="(l.widthPx + 2 * l.padX) / scale"
            :height="(l.fontPx + 2 * l.padY) / scale"
            :rx="(l.fontPx / 2 + l.padY) / scale"
            :fill="theme.primaryColor"
            :stroke="theme.textColor3"
            :stroke-width="1 / scale"
          />
          <text :x="l.x" :y="l.y" dominant-baseline="central" :font-size="l.fontPx / scale" :font-weight="l.hit ? 700 : 400" :fill="l.hit ? '#fff' : theme.textColor3">{{ l.text }}</text>
        </template>
      </g>
    </svg>
    <div class="zoom">
      <NButton size="tiny" :aria-label="t('finder.map.zoomIn')" :disabled="zoom >= 5" @click="zoomBy(1.5)">＋</NButton>
      <NButton size="tiny" :aria-label="t('finder.map.zoomOut')" :disabled="zoom <= 1" @click="zoomBy(1 / 1.5)">－</NButton>
      <NButton size="tiny" :aria-label="t('finder.map.reset')" :disabled="zoom === 1" @click="reset">⟲</NButton>
    </div>
  </div>
</template>

<style scoped>
.floor-map {
  position: relative;
}
svg {
  display: block;
  width: 100%;
  max-height: 100%;
  user-select: none;
}
.floor-map.fill {
  height: 100%;
}
.floor-map.fill svg {
  height: 100%;
  max-height: none;
}
.cluster {
  cursor: pointer;
}
.cluster:focus-visible {
  outline: 2px solid currentColor;
}
.zoom {
  position: absolute;
  top: calc(6px * var(--oc-scale, 1));
  right: calc(6px * var(--oc-scale, 1));
  display: flex;
  flex-direction: column;
  gap: calc(4px * var(--oc-scale, 1));
}
</style>
