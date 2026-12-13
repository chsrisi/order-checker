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
  <NResult status="info" :title="page?.label ?? t('placeholder.title')" :description="t('placeholder.description')">
    <template #footer>
      <NButton tag="a" href="/" type="primary" secondary>
        {{ t('placeholder.open', { page: page?.classic ?? t('placeholder.it') }) }}
      </NButton>
    </template>
  </NResult>
</template>
