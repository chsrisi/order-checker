<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { NButton, NResult } from 'naive-ui'
import { allPages } from '../nav'
import { t } from '../i18n'

const route = useRoute()
const page = computed(() => allPages.find((p) => p.name === route.name))
</script>

<template>
  <!-- Parked (CRM, T19.7): planned with no release set; nothing to open elsewhere. -->
  <NResult v-if="page?.parked" status="info" :title="page.label" :description="t('placeholder.parked')" data-test="parked" />
  <NResult v-else status="info" :title="page?.label ?? t('placeholder.title')" :description="t('placeholder.description')">
    <template #footer>
      <NButton tag="a" href="/" type="primary" secondary>
        {{ t('placeholder.open', { page: page?.classic ?? t('placeholder.it') }) }}
      </NButton>
    </template>
  </NResult>
</template>
