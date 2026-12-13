<script setup lang="ts">
import OverviewPage from '../components/OverviewPage.vue'
import { useOcSignals } from '../lib/overview'
import { useNow } from '../lib/useNow'

/** Order Checker's overview (step 20, T20.2): what Operations needs now, and its numbers. */
const now = useNow(30_000)
const { alerts, figures } = useOcSignals(now)
</script>

<template>
  <OverviewPage app="oc" :alerts="alerts" :figures="figures" />
</template>
