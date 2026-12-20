<script setup lang="ts">
import { computed } from 'vue'
import { NTag } from 'naive-ui'
import { marketplaceName } from '../../lib/orders'
import { useTheme } from '../../lib/theme'

/**
 * Where the buyer ordered (T18.9): a small outlined tag in the marketplace's colour, readable in
 * both themes. An unfamiliar platform shows as it came, in grey.
 */
const props = defineProps<{ platform: string | null | undefined }>()
const COLORS: Record<string, string> = { shopee: '#ee4d2d', tokopedia: '#03ac0e' }
// TikTok Shop is black, white in the dark theme, where black wouldn't show (T19.1, P-289).
const theme = useTheme()
const color = computed(() =>
  props.platform === 'tiktok_shop' ? (theme.resolved.value === 'dark' ? '#fff' : '#000') : (COLORS[props.platform ?? ''] ?? '#8a8a8a'),
)
</script>

<template>
  <NTag v-if="platform" size="small" :bordered="true" :color="{ color: 'transparent', textColor: color, borderColor: color }" class="mark" :data-test="`mark-${platform}`">
    {{ marketplaceName(platform) }}
  </NTag>
</template>

<style scoped>
.mark {
  font-weight: 600;
}
</style>
