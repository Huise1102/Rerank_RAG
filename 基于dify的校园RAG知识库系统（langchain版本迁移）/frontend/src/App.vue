<template>
  <router-view />
  <MaintenanceBanner />
  <AppUpdateDialog />
</template>

<script setup>
import MaintenanceBanner from './components/MaintenanceBanner.vue'
import AppUpdateDialog from './components/AppUpdateDialog.vue'
</script>
