<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NButton, NText } from 'naive-ui'
import FloorMap from './FloorMap.vue'
import { drawableFloors, mapPlan, type PlanLocation } from '../../lib/floorMap'
import type { Layout, LayoutRegion } from '../../lib/locations'
import { t } from '../../i18n'

/**
 * The map under the tables (T17.4, delta Q2): a head bar that opens and closes it, floor chips
 * when the selection is on several floors, the floor, and what is on no cluster. The head
 * says where the selection is while the map is closed.
 */
/** `fill`: the desktop Stock tab, where the open map is 30 % of the window height under the table. */
const props = defineProps<{ layout: Layout; open: boolean; locations: PlanLocation[]; mobile: boolean; fill?: boolean }>()
const emit = defineEmits<{ toggle: []; cluster: [region: LayoutRegion] }>()

const floors = computed(() => drawableFloors(props.layout))
const plan = computed(() => mapPlan(props.layout, props.locations))

const chosen = ref<number | null>(null)
// A new selection starts on the floor with the most stock; a stale choice falls back. Keyed on
// what is highlighted, not on the plan itself: a live stock frame rebuilds the plan with the
// same clusters and must keep the floor the user picked.
const planKey = computed(() => JSON.stringify([[...plan.value.highlighted].sort(), plan.value.notOnMap]))
watch(
  () => [planKey.value, plan.value] as const,
  ([key, next], [oldKey, old]) => {
    if (key === oldKey) return
    // Cleared (nothing highlighted any more): stay on the floor that was showing, not floor 1.
    if (!next.floors.length) chosen.value = chosen.value ?? old.floors[0]?.floor.index ?? null
    else chosen.value = null
  },
)
const floor = computed(() => {
  const wanted = chosen.value ?? plan.value.floors[0]?.floor.index ?? floors.value[0]?.index
  return floors.value.find((f) => f.index === wanted) ?? floors.value[0] ?? null
})
const chips = computed(() => (plan.value.floors.length > 1 ? plan.value.floors : []))

/** *L2 Cluster 3, L1 Cluster 1 +2* while closed, so a highlight is discoverable. */
const summary = computed(() => {
  const labels = [...plan.value.highlighted].map((id) => {
    for (const f of floors.value) {
      const r = f.regions.find((x) => x.id === id)
      if (r) return r.label ?? r.name ?? id
    }
    return id
  })
  if (!labels.length) return ''
  return labels.length > 2 ? `${labels.slice(0, 2).join(', ')} +${labels.length - 2}` : labels.join(', ')
})
</script>

<template>
  <section class="finder-map" :class="{ open, mobile, fill }" data-testid="finder-map">
    <button class="head" type="button" :aria-expanded="open" aria-controls="finder-map-body" data-testid="map-head" @click="emit('toggle')">
      <span class="caret">{{ open ? '▾' : '▸' }}</span>
      <strong>{{ t('finder.head') }}</strong>
      <NText v-if="open && floor" depth="3">{{ floor.name }}</NText>
      <NText v-else-if="summary" depth="3">· {{ summary }}</NText>
    </button>
    <div v-if="open && floor" id="finder-map-body" class="body">
      <div v-if="chips.length || (fill && plan.notOnMap.length)" class="chips">
        <NButton
          v-for="c in chips"
          :key="c.floor.index"
          size="tiny"
          :type="c.floor.index === floor.index ? 'primary' : 'default'"
          :secondary="c.floor.index === floor.index"
          :data-testid="`map-floor-${c.floor.index}`"
          @click="chosen = c.floor.index"
        >
          {{ t('finder.map.floorChip', { floor: c.floor.name, n: c.locations }) }}
        </NButton>
        <!-- desktop strip: one line beside the chips, so the drawing keeps the height -->
        <NText v-if="fill && plan.notOnMap.length" type="warning" data-testid="not-on-map">{{ t('finder.map.notOnMap', { location: plan.notOnMap.join(', ') }) }}</NText>
      </div>
      <div v-else-if="!plan.highlighted.size && !plan.notOnMap.length" class="chips">
        <NButton v-for="f in floors" :key="f.index" size="tiny" :type="f.index === floor.index ? 'primary' : 'default'" :secondary="f.index === floor.index" @click="chosen = f.index">
          {{ f.name }}
        </NButton>
        <NText depth="3">{{ t('finder.head.hint') }}</NText>
      </div>
      <FloorMap class="floor" :floor="floor" :highlighted="plan.highlighted" :mobile="mobile" :fill="fill" @select="(r) => emit('cluster', r)" />
      <div v-for="l in fill ? [] : plan.notOnMap" :key="l" class="off" data-testid="not-on-map">
        <NText type="warning">{{ t('finder.map.notOnMap', { location: l }) }}</NText>
      </div>
    </div>
  </section>
</template>

<style scoped>
.finder-map {
  border-top: 1px solid var(--oc-line);
  margin-top: calc(8px * var(--oc-scale, 1));
}
.head {
  all: unset;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
  width: 100%;
  min-height: calc(36px * var(--oc-scale, 1));
  padding: 0 calc(4px * var(--oc-scale, 1));
  cursor: pointer;
}
.head:focus-visible {
  outline: 2px solid currentColor;
}
.caret {
  width: calc(12px * var(--oc-scale, 1));
}
.body {
  padding-bottom: calc(8px * var(--oc-scale, 1));
  display: flex;
  flex-direction: column;
  gap: calc(6px * var(--oc-scale, 1));
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: calc(6px * var(--oc-scale, 1));
  align-items: center;
}
.mobile .body :deep(svg) {
  max-height: 50vh;
}
/* Desktop Stock tab: the open map (head included) is 30 % of the window height; the drawing
   fits the space left, the not-on-map lines scroll if there are many. */
.finder-map.fill {
  flex: none;
}
.finder-map.fill.open {
  height: 30vh;
  display: flex;
  flex-direction: column;
}
.fill .body {
  flex: 1;
  min-height: 0;
  padding-bottom: calc(4px * var(--oc-scale, 1));
}
.fill .body .floor {
  flex: 1;
  min-height: 0;
}

</style>
