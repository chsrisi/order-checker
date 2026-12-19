<script setup lang="ts">
import type { AppKey } from '../nav'

/**
 * An app's tile in the top bar (T19.7, docs/prototypes/title-bar): a rounded square in the
 * current colour (`color` from the parent) with a white mark. Order Checker: a clipboard with a
 * check; WMS: a warehouse with boxes; CRM: a person on a card; Admin: a gear.
 */
defineProps<{ app: AppKey }>()
const spokes = [0, 45, 90, 135, 180, 225, 270, 315]
</script>

<template>
  <svg viewBox="0 0 24 24" aria-hidden="true" class="app-icon">
    <rect width="24" height="24" rx="5.5" fill="currentColor" />
    <template v-if="app === 'oc'">
      <rect x="7" y="6.2" width="10" height="12.8" rx="1.6" fill="none" stroke="#fff" stroke-width="1.7" />
      <rect x="9.4" y="4.6" width="5.2" height="3.1" rx="1.1" fill="#fff" />
      <path d="M9.5 12.9l1.9 1.9 3.3-3.7" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
    </template>
    <template v-else-if="app === 'wms'">
      <path d="M4.8 10.2L12 5.4l7.2 4.8v8.6H4.8z" fill="none" stroke="#fff" stroke-width="1.7" stroke-linejoin="round" />
      <rect x="8.2" y="14.3" width="3.4" height="3.4" rx="0.5" fill="#fff" />
      <rect x="12.4" y="14.3" width="3.4" height="3.4" rx="0.5" fill="#fff" />
      <rect x="10.3" y="10.2" width="3.4" height="3.4" rx="0.5" fill="#fff" />
    </template>
    <template v-else-if="app === 'crm'">
      <circle cx="12" cy="9.3" r="3.1" fill="#fff" />
      <path d="M6.3 18.6c.6-3.1 2.9-4.9 5.7-4.9s5.1 1.8 5.7 4.9z" fill="#fff" />
    </template>
    <template v-else>
      <g transform="translate(12 12)" fill="#fff">
        <rect v-for="deg in spokes" :key="deg" x="-1.5" y="-7" width="3" height="3.4" rx="0.7" :transform="`rotate(${deg})`" />
        <circle r="4.6" />
      </g>
      <circle cx="12" cy="12" r="1.9" fill="currentColor" />
    </template>
  </svg>
</template>
