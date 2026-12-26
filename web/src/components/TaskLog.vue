<script setup lang="ts">
import { Check, LoaderCircle, ChevronRight } from 'lucide-vue-next'
import { t } from '../i18n'
defineProps<{steps:string[]; running?:boolean; model?:string}>()
</script>
<template>
  <details v-if="steps.length" :open="running" class="task-log">
    <summary><ChevronRight/>{{ running ? t('task.running') : t('task.done') }} · {{ steps.length }}
      <span v-if="model" class="truncate">{{ model }}</span>
    </summary>
    <div v-for="(step,index) in steps" :key="index">
      <LoaderCircle v-if="running && index===steps.length-1" class="spin"/><Check v-else/>{{ step }}
    </div>
  </details>
</template>
<style scoped>
.task-log{font-size:.91rem;color:var(--dim);text-align:left;margin:10px 0;max-width:100%}
summary,.task-log div{display:flex;align-items:center;gap:7px;line-height:1.9}
summary{list-style:none;white-space:nowrap}
svg{width:14px;height:14px}
summary span{margin-left:4px}
details[open] summary svg{transform:rotate(90deg)}
.task-log div{padding-left:12px;border-left:1px solid var(--line);margin-left:6px}
.task-log div svg{color:var(--brand)}
</style>
