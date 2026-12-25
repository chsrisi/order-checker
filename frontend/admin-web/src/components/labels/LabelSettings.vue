<script setup lang="ts">
import { computed } from 'vue'
import { NButton, NCheckbox, NInput, NInputNumber, NSelect, NSpace, NText } from 'naive-ui'
import { settingsJson, type LabelElement } from '../../lib/labels'
import { saveBlob } from '../../lib/download'
import { useLabels } from '../../stores/labels'
import { t } from '../../i18n'

/**
 * The settings panel (T22.5, P-305): edits a copy of the layout and its stock for this page's
 * preview and output only. "Download JSON" gives the values to commit to
 * `backend/src/domain/labels/` (the server never saves them).
 */
const store = useLabels()
store.editSettings()

const align = [
  { label: t('labels.align.left'), value: 'left' },
  { label: t('labels.align.center'), value: 'center' },
  { label: t('labels.align.right'), value: 'right' },
]

type NumberKey = 'x' | 'y' | 'w' | 'h' | 'size' | 'min_size' | 'max_lines' | 'max_module' | 'gap'
const numbers: Record<LabelElement['kind'], NumberKey[]> = {
  text: ['x', 'y', 'w', 'h', 'size', 'min_size', 'max_lines'],
  qr: ['x', 'y', 'size'],
  code128: ['x', 'y', 'w', 'h', 'max_module'],
  rule: ['x', 'y', 'w', 'h'],
}
/** A text element placed `below` another also offers its gap. */
const numbersOf = (el: LabelElement): NumberKey[] =>
  el.kind === 'text' && el.below ? [...numbers.text, 'gap'] : numbers[el.kind]
const stockNumbers = ['label_w', 'label_h', 'column_gap', 'left_offset', 'darkness', 'speed'] as const

function get(el: LabelElement, key: NumberKey): number | null {
  return ((el as Record<string, unknown>)[key] as number | null | undefined) ?? null
}
function set(el: LabelElement, key: NumberKey, value: number | null) {
  ;(el as Record<string, unknown>)[key] = value
}
const step = (key: NumberKey) => (key === 'max_lines' || key === 'max_module' ? 1 : 0.5)

const layout = computed(() => store.layoutOverride)
const stock = computed(() => store.stockOverride)

function download() {
  if (!layout.value) return
  saveBlob(new Blob([settingsJson(layout.value, stock.value)], { type: 'application/json' }), `${layout.value.id}.json`)
}

function reset() {
  store.resetSettings()
  store.editSettings()
}
</script>

<template>
  <div v-if="layout && stock" class="settings" data-testid="label-settings">
    <NText depth="3" tag="p" style="margin-top: 0">{{ t('labels.settings.note') }}</NText>
    <div class="stock">
      <label v-for="key in stockNumbers" :key="key" class="field">
        <span>{{ t(`labels.stock.${key}` as never) }}</span>
        <NInputNumber v-model:value="stock[key]" size="small" :step="key === 'darkness' || key === 'speed' ? 1 : 0.5" clearable placeholder="—" />
      </label>
    </div>
    <div v-for="el in layout.elements" :key="el.id" class="element">
      <div class="element-head">
        <NCheckbox v-model:checked="el.enabled">
          <strong>{{ el.id }}</strong> <span class="kind">{{ el.kind }}</span>
        </NCheckbox>
      </div>
      <div class="element-fields">
        <label v-if="el.kind === 'text'" class="field wide">
          <span>{{ t('labels.element.format') }}</span>
          <NInput v-model:value="el.format" size="small" />
        </label>
        <label v-for="key in numbersOf(el)" :key="key" class="field">
          <span>{{ t(`labels.element.${key}` as never) }}</span>
          <NInputNumber :value="get(el, key)" size="small" :step="step(key)" :min="0" @update:value="(v: number | null) => set(el, key, v)" />
        </label>
        <label v-if="el.kind === 'text' || el.kind === 'code128'" class="field">
          <span>{{ t('labels.element.align') }}</span>
          <NSelect v-model:value="el.align" :options="align" size="small" />
        </label>
        <label v-if="el.kind === 'text'" class="field">
          <span>{{ t('labels.element.bold') }}</span>
          <NCheckbox v-model:checked="el.bold" />
        </label>
      </div>
    </div>
    <NSpace>
      <NButton size="small" @click="download">{{ t('labels.settings.download') }}</NButton>
      <NButton size="small" @click="reset">{{ t('labels.settings.reset') }}</NButton>
    </NSpace>
  </div>
</template>

<style scoped>
.settings {
  display: grid;
  gap: calc(10px * var(--oc-scale, 1));
}
.stock,
.element-fields {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(calc(110px * var(--oc-scale, 1)), 1fr));
  gap: calc(6px * var(--oc-scale, 1));
}
.element {
  border-top: 1px solid var(--oc-line-soft);
  padding-top: calc(8px * var(--oc-scale, 1));
}
.field {
  display: grid;
  gap: calc(2px * var(--oc-scale, 1));
  font-size: var(--oc-font-small);
}
.field.wide {
  grid-column: 1 / -1;
}
.kind {
  opacity: 0.6;
  font-size: var(--oc-font-small);
}
</style>
