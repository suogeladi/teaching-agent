<script setup lang="ts">
import { computed, ref } from 'vue'
import { api, render, type Row } from '../api'
import { locale } from '../i18n'
import { Sparkles } from 'lucide-vue-next'

const props = defineProps<{ doc: Row }>()
const text = defineModel<string>({required:true})
const emit = defineEmits<{ error:[unknown], copy:[string], cancel:[] }>()
const en = computed(() => locale.value === 'en')
const editor = ref<HTMLTextAreaElement>()
const request = ref('')
const waiting = ref(false)
const proposal = ref<{before:string, after:string}>()
const copyName = ref(props.doc.name.slice(0,145) + (en.value ? ' copy' : ' 副本'))

async function revise() {
  if (!editor.value || !request.value.trim() || waiting.value) return
  const {selectionStart:start, selectionEnd:end} = editor.value
  const before = text.value
  const fragment = start === end ? before : before.slice(start,end)
  if (!fragment.trim() || fragment.length > 20000) {
    emit('error', en.value ? 'Select up to 20,000 characters.' : '请选择 1 至 20000 字的正文。')
    return
  }
  waiting.value = true
  try {
    const result = await api('doc/' + props.doc.id + '/revise', {fragment, instruction:request.value})
    proposal.value = {before,after:start === end ? result.text : before.slice(0,start)+result.text+before.slice(end)}
  } catch(e) { emit('error',e) }
  finally { waiting.value = false }
}
</script>
<template>
  <div class="panel revision">
    <div class="line wrap">
      <input v-model="request" maxlength="1000" :placeholder="en ? 'Revision instructions' : '修改要求，例如为这个案例补充推导步骤'" @keydown.enter="revise">
      <button class="chip" :disabled="waiting || !!proposal || !request.trim()" @click="revise">
        <Sparkles />{{waiting ? (en ? 'Revising…' : '正在修改…') : (en ? 'AI revision' : 'AI 修改')}}
      </button>
      <button @click="emit('cancel')">{{en ? 'Discard edits' : '放弃修改'}}</button>
    </div>
    <small>{{en ? 'AI receives selected text, or the entire draft if nothing is selected. Review before saving.' : '选中正文可局部修改。未选中时会将整篇草稿发送给当前模型，确认后再保存。'}}</small>
    <div v-if="proposal" class="line wrap">
      <strong>{{en ? 'Proposed changes' : '右侧为修改建议，尚未保存'}}</strong>
      <button class="primary" :disabled="text!==proposal.before" @click="text=proposal.after;proposal=undefined;request=''">{{en ? 'Apply' : '采纳修改'}}</button>
      <button class="chip" @click="proposal=undefined">{{en ? 'Reject' : '不采纳'}}</button>
    </div>
    <div class="draft-columns">
      <textarea ref="editor" v-model="text" maxlength="500000" :readonly="waiting || !!proposal" aria-label="Markdown"></textarea>
      <article class="prose" v-html="render(proposal?.after ?? text)"></article>
    </div>
    <div class="line wrap">
      <input v-model="copyName" maxlength="160" :aria-label="en?'Copy name':'副本名称'">
      <button class="chip" :disabled="!copyName.trim() || !!proposal || waiting || !text.trim()" @click="emit('copy',copyName)">{{en?'Save as copy':'另存为副本'}}</button>
    </div>
  </div>
</template>
<style scoped>
.revision{margin-top:16px;display:grid;gap:12px}
.revision input{flex:1;min-width:150px}
.draft-columns{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.draft-columns>*{height:55vh;overflow:auto;line-height:1.8;padding:14px;border:1px solid var(--line);border-radius:12px;overflow-wrap:anywhere}
.draft-columns textarea{background:var(--bg);resize:vertical}
@media(max-width:850px){.draft-columns{grid-template-columns:1fr}.draft-columns>*{height:34vh}}
</style>
