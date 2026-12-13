<script setup lang="ts">
import OverviewPage from '../components/OverviewPage.vue'
import { t } from '../i18n'

/** CRM's overview (step 20, delta Q6): CRM is parked, with no release planned; nothing else yet. */
</script>

<template>
  <OverviewPage app="crm" :note="t('overview.crm.parked')" />
</template>
