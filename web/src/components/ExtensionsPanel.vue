<script setup lang="ts">
import { computed, ref } from 'vue'
import { Plus, Sparkles, Blocks, ArrowUpRight, ChevronRight } from 'lucide-vue-next'
import { api, render, type Extensions, type Skill } from '../api'
import { locale } from '../i18n'

defineProps<{ tab: 'skills' | 'plugins' }>()
const extensions = defineModel<Extensions>({ required: true })
const emit = defineEmits<{ error: [value: unknown]; use: [name: string] }>()
const en = computed(() => locale.value === 'en')
const busy = ref(false)
const draft = ref<Skill>()
const editing = ref(false)
const skills = computed(() => Object.values(extensions.value.skills)
  .sort((a, b) => Number(a.builtin) - Number(b.builtin)))
const labels: Record<string, [string, string]> = {
  exam: ['试卷生成', 'Quiz writer'], lecture: ['课堂讲义', 'Lecture notes'],
  'key-points': ['知识点提取', 'Key points'],
  grade_exam: ['试卷批改', 'Exam marking'],
  calculate_grade: ['加权成绩计算', 'Grade calculator'],
  search_knowledge: ['教材原文检索', 'Textbook search'],
  ask_knowledge: ['知识库问答', 'Knowledge Q&A'],
  generate_word: ['Word 文档', 'Word documents'], generate_ppt: ['PPT 课件', 'Presentations'],
  generate_excel: ['Excel 表格', 'Spreadsheets'], generate_pdf: ['PDF 生成与转换', 'PDF creation and conversion'],
}
function label(name: string) {
  return Object.hasOwn(labels, name) ? labels[name][en.value ? 1 : 0] : name
}
function openEditor(skill?: Skill, copy = false) {
  editing.value = !!skill && !copy
  draft.value = skill ? { ...skill, name: copy ? '' : skill.name } :
    { name: '', description: '', triggers: '', body: '', builtin: false, enabled: true }
}
async function change(path: string, data: unknown, method: string) {
  busy.value = true
  try {
    extensions.value = await api(path, data, method)
    draft.value = undefined
  } catch (error) {
    emit('error', error)
  } finally {
    busy.value = false
  }
}
function save() {
  const skill = draft.value!
  const path = editing.value ? 'skills/' + encodeURIComponent(skill.name) : 'skills'
  change(path, skill, editing.value ? 'PUT' : 'POST')
}
function remove(name: string) {
  if (confirm(en.value ? 'Delete skill “' + name + '”? This cannot be undone.' : '确定删除技能「' + name + '」？删除后无法恢复。')) {
    change('skills/' + encodeURIComponent(name), undefined, 'DELETE')
  }
}
function toggle(kind: string, name: string, enabled: boolean) {
  change('extensions/' + kind + '/' + encodeURIComponent(name), { enabled: !enabled }, 'PUT')
}
</script>

<template>
  <section v-if="tab === 'plugins'" class="panel">
    <p class="hint">{{ en ? 'Applies to new agent requests and tool tests. Textbook-based generation requires search.' :
      '开关对下一轮对话和 MCP 工具测试生效。按教材生成文档需要启用原文检索。' }}</p>
    <div class="entry" v-for="(enabled, name) in extensions.plugins" :key="name">
      <Blocks class="badge" />
      <div class="grow"><b>{{ label(name) }}</b><p class="hint">{{ name.startsWith('generate_') ? (en ? 'Built-in' : '内置') : 'MCP' }} · {{ name }}</p></div>
      <button class="switch" :class="{on:enabled}" role="switch" :aria-label="label(name)" :aria-checked="enabled"
        :disabled="busy" @click="toggle('plugin', name, enabled)"><span /></button>
    </div>
  </section>

  <form v-else-if="draft" class="panel fields" @submit.prevent="save">
    <strong>{{ editing ? (en ? 'Edit skill' : '编辑技能') : (en ? 'New skill' : '新建技能') }}</strong>
    <label>{{ en ? 'Name · permanent identifier' : '技能名称 · 创建后固定' }}
      <input v-model.trim="draft.name" required maxlength="48" :disabled="editing"
        :placeholder="en ? 'e.g. guided-learning' : '例如 启发式辅导，支持汉字、字母、数字、短横线和下划线'">
    </label>
    <label>{{ en ? 'Description' : '技能描述' }}
      <input v-model="draft.description" maxlength="240" required :placeholder="en ? 'When should this skill be used?' : '例如 通过追问帮助学生理解概念'">
    </label>
    <label>{{ en ? 'Triggers · comma separated, blank for manual only' : '自动触发词 · 逗号分隔，留空仅手动使用' }}
      <input v-model="draft.triggers" maxlength="300" :placeholder="en ? 'guide me, give a hint' : '引导我思考，给我提示'">
    </label>
    <label>{{ en ? 'Instructions · Markdown' : '技能指令 · 支持 Markdown' }}
      <textarea v-model="draft.body" class="brief w-full mt-2" rows="9" required maxlength="12000"
        :placeholder="en ? 'Describe how to teach this lesson.' : '先询问学生的思路。每次只给一条提示，让学生尝试后再继续。'"></textarea>
    </label>
    <div class="line flex-wrap">
      <small class="hint grow">{{ en ? 'Saved locally as SKILL.md' : '保存到本机的 SKILL.md 文件' }}</small>
      <button type="button" :disabled="busy" @click="draft = undefined">{{ en ? 'Cancel' : '取消' }}</button>
      <button class="primary" :disabled="busy || !draft.body.trim() || !draft.description.trim()">{{ en ? 'Save' : '保存技能' }}</button>
    </div>
  </form>

  <section v-else class="panel">
    <div class="line flex-wrap">
      <p class="hint grow">{{ en ? 'Type / in chat to select a skill. The longest trigger wins.' : '在聊天中输入 / 选择技能。自动匹配时优先使用最长的触发词。' }}</p>
      <button class="primary" :disabled="busy" @click="openEditor()"><Plus />{{ en ? 'New skill' : '新建技能' }}</button>
    </div>
    <p v-for="error in extensions.errors" :key="error" class="mt-3">{{ error }}</p>
    <article class="entry" v-for="skill in skills" :key="skill.name">
      <Sparkles class="badge" />
      <div class="grow min-w-0">
        <div class="line">
          <b class="grow">{{ skill.builtin ? label(skill.name) : skill.name }}
            <small>{{ skill.builtin ? (en ? 'Built-in' : '内置') : (en ? 'Personal' : '个人') }}</small>
          </b>
          <button class="switch" :class="{on:skill.enabled}" role="switch" :aria-checked="skill.enabled" :aria-label="skill.name"
            :disabled="busy" @click="toggle('skill', skill.name, skill.enabled)"><span /></button>
        </div>
        <p class="my-2">{{ skill.description }}</p>
        <p class="hint">{{ skill.triggers ? (en ? 'Triggers · ' : '触发词 · ') + skill.triggers.replace(/[|,，]/g, ' / ') : (en ? 'Manual only' : '仅手动使用') }}</p>
        <div class="actions">
          <button :disabled="busy || !skill.enabled" @click="emit('use', skill.name)">{{ en ? 'Use in chat' : '去使用' }}<ArrowUpRight /></button>
          <button :disabled="busy" @click="openEditor(skill, skill.builtin)">{{ skill.builtin ? (en ? 'Duplicate' : '复制为个人技能') : (en ? 'Edit' : '编辑') }}</button>
          <button v-if="!skill.builtin" :disabled="busy" @click="remove(skill.name)">{{ en ? 'Delete' : '删除' }}</button>
        </div>
        <details>
          <summary class="hint"><ChevronRight /> /skill {{ skill.name }} · {{ en ? 'Instructions' : '查看指令' }}</summary>
          <div class="prose" v-html="render(skill.body)"></div>
        </details>
      </div>
    </article>
  </section>
</template>

<style scoped>
.hint {color:var(--dim);font-size:.92em;line-height:1.7}
.entry {display:flex;gap:14px;padding:20px 0;border-bottom:1px solid var(--line);align-items:flex-start}
.entry:last-child {border:none;padding-bottom:0}
.badge {width:36px;height:36px;padding:8px;border-radius:11px;background:var(--pale);color:var(--brand-ink)}
b small {margin-left:6px;color:var(--dim);font-weight:400}
.actions {display:flex;flex-wrap:wrap;gap:16px;margin:12px 0;font-size:.94em}
.actions button:first-child {color:var(--brand-ink);gap:3px;font-weight:600}
summary {display:flex;align-items:center;gap:4px;cursor:pointer}
summary svg,.actions svg {width:15px;height:15px}
details[open] svg {transform:rotate(90deg)}
@media(max-width:540px){.badge{display:none}}
</style>
