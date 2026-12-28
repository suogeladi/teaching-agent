<script setup lang="ts">
import { computed, reactive, ref, onMounted, nextTick, watch } from 'vue'
import {
  PanelLeft, Plus, LayoutGrid, MessagesSquare, LibraryBig, Feather, FolderClosed,
  Blocks, Moon, Sun, Settings2, Paperclip, ChevronDown, ArrowUp, BookOpen,
  ClipboardList, Lightbulb, Calculator, ArrowUpRight, FileText, Copy, RefreshCw,
  Download, Pencil, Trash2, X, Search, Check, ChevronRight, Clock3, Sparkles,
  GraduationCap, FilePenLine, LoaderCircle, SquarePen, BookMarked, ArrowLeft,
  Square, UploadCloud, FileSpreadsheet, Presentation, FileType, AtSign, Command, Image as ImageIcon,
} from 'lucide-vue-next'
import {
  api, stream, download, downloadFile, render, retrievalLabel,
  type Row, type Turn, type Chunk, type FileInfo, type RefItem,
  type Extensions,
} from './api'
import { t, locale, type MessageKey } from './i18n'
import CourseTree from './components/CourseTree.vue'
import TaskLog from './components/TaskLog.vue'
import DocumentEditor from './components/DocumentEditor.vue'
import type { Space } from './api'
import WorkspaceSearch from './components/WorkspaceSearch.vue'
import { isDark, prefs, toggleHeaderTheme } from './prefs'
import { chatSettings, refreshChatSettings } from './settings'
import Library from './Library.vue'
import Tools from './Tools.vue'
import ModelPicker from './components/ModelPicker.vue'
import Settings from './components/Settings.vue'

const pages = [
  'nav.workbench', 'nav.chat', 'nav.library', 'nav.creation',
  'nav.docs', 'nav.tools', 'nav.settings',
] as const satisfies readonly MessageKey[]
const nav = [LayoutGrid, MessagesSquare, LibraryBig, Feather, FolderClosed, Blocks]

const shortcutDefs = computed(() => [
  { name: t('shortcut.lesson.name'), desc: t('shortcut.lesson.desc'), icon: FilePenLine, color: 'purple', kind: '教案' },
  { name: t('shortcut.lecture.name'), desc: t('shortcut.lecture.desc'), icon: BookOpen, color: 'blue', kind: '讲义' },
  { name: t('shortcut.exam.name'), desc: t('shortcut.exam.desc'), icon: ClipboardList, color: 'orange', kind: '试卷' },
  { name: t('shortcut.points.name'), desc: t('shortcut.points.desc'), icon: Lightbulb, color: 'amber', kind: '知识点' },
  { name: t('shortcut.qa.name'), desc: t('shortcut.qa.desc'), icon: MessagesSquare, color: 'mint', kind: '' },
  { name: t('shortcut.grade.name'), desc: t('shortcut.grade.desc'), icon: Calculator, color: 'pink', kind: '' },
])

const commandDefs: { name: string; key: MessageKey; icon: any }[] = [
  { name: 'word', key: 'cmd.word', icon: FileType },
  { name: 'ppt', key: 'cmd.ppt', icon: Presentation },
  { name: 'excel', key: 'cmd.excel', icon: FileSpreadsheet },
  { name: 'pdf', key: 'cmd.pdf', icon: Download },
  { name: 'lesson', key: 'cmd.lesson', icon: FilePenLine },
  { name: 'lecture', key: 'cmd.lecture', icon: BookOpen },
  { name: 'mark', key: 'cmd.mark', icon: ClipboardList },
  { name: 'quiz', key: 'cmd.quiz', icon: ClipboardList },
  { name: 'knowledge', key: 'cmd.knowledge', icon: MessagesSquare },
  { name: 'grade', key: 'cmd.grade', icon: Calculator },
  { name: 'search', key: 'cmd.search', icon: Search },
]

const kindOptions: { value: string; key: MessageKey }[] = [
  { value: '教案', key: 'kind.lesson' },
  { value: '讲义', key: 'kind.lecture' },
  { value: '试卷', key: 'kind.exam' },
  { value: '知识点', key: 'kind.points' },
]
const KIND_KEYS: Record<string, MessageKey> = {
  '教案': 'kind.lesson',
  '讲义': 'kind.lecture',
  '试卷': 'kind.exam',
  '知识点': 'kind.points',
}
const levelOptions: { value: string; key: MessageKey }[] = [
  { value: '初学者', key: 'level.beginner' },
  { value: '大学一年级', key: 'level.year1' },
  { value: '大学二年级', key: 'level.year2' },
  { value: '大学三年级', key: 'level.year3' },
  { value: '大学四年级', key: 'level.year4' },
  { value: '研究生', key: 'level.postgrad' },
]
const sampleQuestions = computed(() => [t('chat.sample1'), t('chat.sample2')])

function kindLabel(value: string): string {
  const key = KIND_KEYS[value]
  return key ? t(key) : value
}

const page = ref(0)
const mobile = () => innerWidth < 800
const folded = ref(mobile() || !prefs.toggles.expandSidebar)
const settingsSection = ref('api')
const rows = ref<Row[]>([])
const finder = ref<InstanceType<typeof WorkspaceSearch>>()
const spaces = ref<Space[]>([])
const spaceId = ref(localStorage.courseSpace || '')
const space = computed(() => spaces.value.find(s => s.id === spaceId.value))
const taskSteps = ref<string[]>([])
const docSteps = ref<string[]>([])
const homeDocs = computed(() => docs.value.filter(d => !spaceId.value || d.space === spaceId.value))
watch(spaceId, id => { localStorage.courseSpace = id })
function findRow() {
  if (!busy.value) finder.value?.show()
}
const state = ref<any>({})
const collections = ref<string[] | null>(null)
const filter = (kind: string) => computed(() => rows.value.filter(row => row.kind === kind))
const chats = filter('chat')
const docs = filter('doc')
const bases = filter('base')
const base = ref(localStorage.base || '')
const baseName = computed(() => bases.value.find(item => item.id === base.value)?.name || t('composer.baseFallback'))
const busy = ref(false)
const stage = ref('')
const error = ref('')
const notice = ref('')
const dialog = ref<'' | 'rename' | 'delete'>('')
const menu = ref<'' | 'mentions' | 'commands'>('')
const extensions = ref<Extensions>()
const enabledSkills = computed(() => Object.values(extensions.value?.skills || {}).filter(s => s.enabled))
const commandsAvailable = computed(() => commandDefs.filter(({ name }) => {
  const tools: Record<string, string> = {
    mark: 'grade_exam', grade: 'calculate_grade', search: 'search_knowledge', knowledge: 'search_knowledge',
    lecture: 'generate_word', lesson: 'generate_word', quiz: 'generate_word',
  }
  return extensions.value?.plugins[tools[name] || 'generate_' + name] !== false
}))
watch(menu, async value => {
  if (value !== 'commands') return
  try { extensions.value = await api('extensions') } catch (error) { fail(error) }
})
const field = ref('')
const target = ref<Row>()
const input = ref('')
const composer = ref<HTMLTextAreaElement>()
const turns = ref<Turn[]>([])
const chat = ref('')
const chosen = ref<Chunk[]>([])
const scroll = ref<HTMLElement>()
const menuBar = ref<HTMLElement>()
const menuBelow = ref(false)
const menuHeight = ref(300)

watch(menu, (open, _, cleanup) => {
  const bar = menuBar.value
  const viewport = scroll.value
  if (!open || !bar || !viewport) return
  function placeMenu() {
    const anchor = bar!.getBoundingClientRect()
    const bounds = viewport!.getBoundingClientRect()
    const above = anchor.top - bounds.top - 16
    const below = bounds.bottom - anchor.bottom - 16
    menuBelow.value = below > above
    menuHeight.value = Math.max(0, Math.floor(Math.max(above, below)))
  }
  placeMenu()
  const observer = new ResizeObserver(placeMenu)
  observer.observe(viewport)
  observer.observe(bar)
  observer.observe(bar.parentElement!)
  viewport.addEventListener('scroll', placeMenu)
  cleanup(() => {
    observer.disconnect()
    viewport.removeEventListener('scroll', placeMenu)
  })
}, { flush: 'post' })
const upload = ref(false)
const uploading = ref(false)
const fileInput = ref<HTMLInputElement>()
const mentions = ref<RefItem[]>([])
const attachments = ref<FileInfo[]>([])
const outputFiles = ref<FileInfo[]>([])
const tool = ref('')
const currentDoc = ref<Row>()
const text = ref('')
const editing = ref(false)
const savedText = ref('')
const search = ref('')
const category = ref('')
const form = reactive({
  topic: '', kind: '教案', level: '大学一年级', count: 4, course: '', sources: true, practice: true,
  requirements: '', outline: '',
})
const en = computed(() => locale.value === 'en')
const creationData = computed(() => {
  const {outline, ...data} = form
  return {...data, headings: ['教案','讲义'].includes(form.kind) ? outline.split('\n').map(s=>s.trim()).filter(Boolean) : [],
    space:spaceId.value, base:base.value}
})
const planSummary = ref('')
const planError = ref('')
watch([creationData,page], ([data, current], _, cleanup) => {
  planSummary.value = planError.value = ''
  if (current !== 3 || data.kind === '知识点') return
  let active = true
  const timer = setTimeout(async () => {
    try {
      const result = await api('create/plan', {...data,topic:data.topic || '主题'})
      if (active) planSummary.value = result.summary
    } catch(e) { if (active) planError.value = e instanceof Error ? e.message : String(e) }
  },240)
  cleanup(()=>{ active=false;clearTimeout(timer) })
})
type Preset = {name:string, data:Omit<typeof form,'topic'>}
const templates = ref<Preset[]>([])
try {
  const stored = JSON.parse(localStorage.getItem('teachingTemplates') || '[]')
  if (Array.isArray(stored)) templates.value = stored.filter(x=>x?.name && x.data?.kind)
} catch { /* Ignore unreadable local preferences. */ }
const templateName = ref('')
const choices = computed(()=>templates.value.filter(x=>x.data.kind===form.kind))
const selectedTemplate = computed(()=>choices.value.find(x=>x.name===templateName.value.trim()))
function storeTemplate(remove=false) {
  const name = templateName.value.trim()
  if (!name) return
  const {topic,...data} = form
  const next = templates.value.filter(x=>x!==selectedTemplate.value)
  if (!remove) next.push({name,data})
  try {
    localStorage.setItem('teachingTemplates',JSON.stringify(next))
    templates.value = next
    if (remove) templateName.value = ''
    toast(remove ? (en.value?'Template removed':'已删除模板') : (en.value?'Template saved':'模板已保存在此浏览器'))
  } catch(e) { fail(e) }
}
function changeKind(kind:string) {
  if (form.kind===kind) return
  Object.assign(form,{kind,requirements:'',outline:'',count:4})
  templateName.value=''
}
const filtered = computed(() => docs.value.filter(doc =>
  doc.name.toLowerCase().includes(search.value.toLowerCase()) && doc.name.includes(category.value),
))
let timer: number
let activeController: AbortController | null = null
let activeRequestId = ''
let stoppedByUser = false

const mentionOptions = computed<RefItem[]>(() => {
  const list: RefItem[] = []
  const seen = new Set<string>()
  const add = (item: RefItem) => {
    if (!seen.has(item.ref)) {
      seen.add(item.ref)
      list.push(item)
    }
  }
  for (const row of bases.value) add({ ref: 'base:' + row.id, name: row.name, type: 'base' })
  for (const row of docs.value) add({ ref: 'doc:' + row.id, name: row.name, type: 'doc' })
  for (const turn of turns.value) {
    for (const item of turn.files || []) {
      add({ ref: 'file:' + item.id, name: item.name, type: 'file' })
    }
  }
  for (const item of attachments.value) {
    add({ ref: 'file:' + item.id, name: item.name, type: 'file' })
  }
  return list
})

function toast(value: string) {
  notice.value = value
  clearTimeout(timer)
  timer = window.setTimeout(() => { notice.value = '' }, 2600)
}

function fail(unknown: unknown) {
  error.value = unknown instanceof Error ? unknown.message : String(unknown)
}

async function guard(fn: () => Promise<void>) {
  error.value = ''
  try { await fn() } catch (unknown) { fail(unknown) }
}

async function sync() {
  state.value = await api('state')
  rows.value = state.value.items
  spaces.value = state.value.spaces || []
  if (!space.value) spaceId.value = ''
  if (!localStorage.coursesIntroduced && bases.value.some(row => row.id === 'builtin_courses')) {
    if (base.value === state.value.default) base.value = 'builtin_courses'
    localStorage.coursesIntroduced = '1'
  }
  if (!bases.value.some(item => item.id === base.value)) {
    base.value = bases.value.find(item => item.id === 'builtin_courses')?.id || state.value.default
  }
}

async function health() {
  try { collections.value = (await api('health')).collections } catch { collections.value = null }
}

watch(base, value => { localStorage.base = value })
watch(() => chatSettings.model, value => {
  if (state.value && value) state.value.model = value
})

function go(n: number) {
  if (busy.value) {
    toast(t('toast.taskRunning'))
    return
  }
  menu.value = ''
  dialog.value = ''
  error.value = ''
  page.value = n
  if (n === 1 && chat.value) {
    spaceId.value = chats.value.find(row => row.id === chat.value)?.space || ''
    const last = turns.value.at(-1)
    if (last?.base) base.value = last.base
  }
  if (mobile()) folded.value = true
  if (n === 2) health()
  if (n === 4) { currentDoc.value = undefined; editing.value = false; loadOutputFiles() }
  if (n === 5) tool.value = ''
  if (n !== 2) upload.value = false
  if (scroll.value) scroll.value.scrollTop = 0
}

function openSettings(section: 'api' | 'language' | 'appearance' | 'data' | 'about') {
  settingsSection.value = section
  go(6)
}

function startCourse(id: string) {
  if (busy.value) return
  spaceId.value = id
  base.value = space.value?.base || 'builtin_courses'
  form.course = space.value?.name || ''
  newChat()
}

function freshChat() {
  if (space.value) startCourse(space.value.id)
  else newChat()
}

async function refreshCourses(start?: string) {
  await guard(async () => {
    await sync()
    if (start !== undefined) return startCourse(start)
    const current = rows.value.find(r => r.id === (page.value === 4 ? currentDoc.value?.id : page.value === 1 ? chat.value : ''))
    if (current) spaceId.value = current.space || ''
  })
}

function command(event: KeyboardEvent) {
  if (input.value === '/' && event.key.length === 1) menu.value = ''
  if (input.value || event.isComposing || event.ctrlKey || event.metaKey) return
  if (event.key === '@' || event.key === '/') {
    if (event.key === '@') event.preventDefault()
    menu.value = event.key === '@' ? 'mentions' : 'commands'
  }
}

function newChat() {
  if (busy.value) return
  turns.value = []
  chat.value = ''
  input.value = ''
  chosen.value = []
  mentions.value = []
  attachments.value = []
  menu.value = ''
  go(1)
  nextTick(() => composer.value?.focus())
}

function shortcut(i: number) {
  if (busy.value) return
  if (page.value !== 1) {
    page.value = 1
    turns.value = []
    chat.value = ''
    chosen.value = []
  }
  const commands = ['lesson', 'lecture', 'quiz', 'word', 'knowledge', 'grade']
  input.value = i === 3 ? '/word 知识点 ' : `/${commands[i]} `
  menu.value = ''
  nextTick(() => composer.value?.focus())
}

function attach() {
  if (!busy.value && !uploading.value) fileInput.value?.click()
}

function fileIcon(ext: string) {
  if (['jpg', 'jpeg', 'png'].includes(ext)) return ImageIcon
  if (ext === 'pptx') return Presentation
  if (ext === 'xlsx' || ext === 'csv') return FileSpreadsheet
  return FileType
}

function fileSize(bytes: number) {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function downloadTurnFile(file: FileInfo) {
  guard(async () => { await downloadFile(file) })
}

async function loadOutputFiles() {
  try {
    outputFiles.value = await api('files?role=output&space=' + encodeURIComponent(spaceId.value))
  } catch {
    outputFiles.value = []
  }
}

async function uploadAttachment(event: Event) {
  const target = event.target as HTMLInputElement
  const files = Array.from(target.files || [])
  if (!files.length) return
  if (attachments.value.length + files.length > 10) {
    target.value = ''
    return toast(t('mark.limit'))
  }
  uploading.value = true
  await guard(async () => {
    for (const picked of files) {
      const data = new FormData()
      data.append('file', picked)
      data.append('chat', chat.value || '')
      data.append('space', spaceId.value || '')
      const info = await api('attach', data) as FileInfo
      attachments.value.push(info)
    }
    toast(t('files.uploaded') + ' · ' + files.length)
  })
  uploading.value = false
  target.value = ''
}

function addMention(item: RefItem) {
  if (!mentions.value.some(entry => entry.ref === item.ref)) mentions.value.push(item)
  menu.value = ''
  nextTick(() => composer.value?.focus())
}

function removeMention(index: number) {
  mentions.value.splice(index, 1)
}

function removeAttachment(index: number) {
  attachments.value.splice(index, 1)
}

function insertCommand(name: string) {
  const text = input.value === '/' ? '' : input.value
  const prefix = text.match(/^\/skill\s+\S+\s*/)?.[0] || ''
  const rest = text.slice(prefix.length)
  input.value = name.startsWith('skill ') ? `/${name} ${rest}` : `${prefix}/${name} ${rest}`
  menu.value = ''
  nextTick(() => composer.value?.focus())
}

function askFromLibrary() {
  if (busy.value) return
  newChat()
  const row = bases.value.find(item => item.id === base.value)
  if (row) mentions.value = [{ ref: 'base:' + row.id, name: row.name, type: 'base' }]
}

async function stop() {
  if (!busy.value && !activeRequestId) return
  stoppedByUser = true
  if (activeRequestId) {
    api('stop', { request_id: activeRequestId }).catch(() => {})
  }
  activeController?.abort()
}

async function openRow(row: Row) {
  if (busy.value) return
  await guard(async () => {
    const data = await api('item/' + row.id)
    if (row.kind === 'chat') {
      chat.value = ''
      go(1)
      chat.value = row.id
      turns.value = data.content
      chosen.value = []
      input.value = ''
      if (turns.value.length) {
        base.value = turns.value.at(-1)!.base
      }
      bottom()
    } else {
      go(4)
      currentDoc.value = row
      docSteps.value = data.steps || []
      text.value = data.content
      savedText.value = data.content
    }
    spaceId.value = data.space || ''
    form.course = space.value?.name || ''
    if (row.kind === 'doc' && space.value?.base) base.value = space.value.base
  })
}

function bottom() {
  nextTick(() => { if (scroll.value) scroll.value.scrollTop = scroll.value.scrollHeight })
}

function stageText(value: string): string {
  const map: Record<string, string> = {
    '连接知识库': t('chat.stageConnect'),
    '检索课程资料': t('chat.stageRetrieve'),
    '正在回答': t('chat.stageAnswer'),
    '连接教学服务': t('chat.stageCreate'),
    '提取知识点': t('creation.stageExtract'),
    '正在生成大纲': t('creation.stageOutline'),
    '检索教材资料': t('chat.stageRetrieve'),
  }
  const chapter = value.match(/^正在生成第 (\d+)\/(\d+) 章[\s\u3000]*(.*)$/)
  if (chapter) {
    return t('creation.stageChapter', { index: chapter[1], count: chapter[2], title: chapter[3] })
  }
  return map[value] || value
}

async function submit(retry = false) {
  const q = retry ? turns.value.at(-1)?.question : input.value.trim()
  if (!q || busy.value || uploading.value) return
  if (page.value === 0) {
    page.value = 1
    turns.value = []
    chat.value = ''
    chosen.value = []
    menu.value = ''
  }
  const previous = turns.value.slice()
  const original = retry ? turns.value.pop() : undefined
  const previousInput = input.value
  const previousAttachments = retry ? [] : attachments.value.slice()
  const previousMentions = retry ? [] : mentions.value.slice()
  if (!retry) {
    input.value = ''
    attachments.value = []
    mentions.value = []
  }
  chosen.value = []
  menu.value = ''
  busy.value = true
  stoppedByUser = false
  const requestId = globalThis.crypto?.randomUUID?.()
    || `req-${Date.now()}-${Math.random().toString(16).slice(2)}`
  activeRequestId = requestId
  activeController = new AbortController()
  stage.value = t('chat.stageAnswer')
  turns.value.push({
    question: q, text: '', base: original?.base || base.value, refs: [],
    files: previousAttachments.slice(), steps: [], model: chatSettings.model,
  })
  const turn = turns.value.at(-1)!
  bottom()
  try {
    await guard(async () => {
      try {
        chat.value = await stream('chat', {
          question: q, base: turn.base, space: spaceId.value,
          chat: chat.value || null, retry,
          references: previousMentions.map(item => item.ref),
          attachments: previousAttachments.map(item => item.id),
          request_id: requestId,
        }, event => {
          if (event.stage) { stage.value = event.stage; turn.steps!.push(event.stage) }
          if (event.skill) turn.skill = event.skill
          if (event.refs) turn.refs = event.refs
          if (event.token) { turn.text += event.token; bottom() }
          if (event.file) {
            turn.files = turn.files || []
            if (!turn.files.some(item => item.id === event.file.id)) turn.files.push(event.file)
          }
        }, { signal: activeController?.signal })
      } catch (unknown) {
        if (stoppedByUser) {
          if (retry) turns.value = previous
          toast(t('chat.stopped'))
          return
        }
        turns.value = previous
        if (!retry) {
          input.value = previousInput
          attachments.value = previousAttachments
          mentions.value = previousMentions
        }
        throw unknown
      }
      const saved = await api('item/' + chat.value)
      turns.value = saved.content
      await sync()
      bottom()
    })
  } finally {
    busy.value = false
    stage.value = ''
    activeController = null
    activeRequestId = ''
    stoppedByUser = false
  }
}

function selectCreationSpace(id: string) {
  spaceId.value = id
  form.course = space.value?.name || ''
  if (space.value?.base) base.value = space.value.base
}

async function create() {
  if (!form.topic.trim() || busy.value) return
  busy.value = true
  stage.value = t('chat.stageCreate')
  taskSteps.value = []
  await guard(async () => {
    const id = await stream('create', creationData.value, event => { if (event.stage) { stage.value = event.stage; taskSteps.value.push(event.stage) } })
    await sync()
    busy.value = false
    await openRow(rows.value.find(row => row.id === id)!)
    toast(t('creation.saved'))
  })
  busy.value = false
  stage.value = ''
}

function action(row: Row, type: 'rename' | 'delete') {
  target.value = row
  dialog.value = type
  field.value = row.name
}

async function confirmAction() {
  const row = target.value!
  await guard(async () => {
    if (dialog.value === 'delete') {
      await api('item/' + row.id, undefined, 'DELETE')
      if (row.id === chat.value) {
        turns.value = []
        chat.value = ''
        input.value = ''
        chosen.value = []
        mentions.value = []
        attachments.value = []
      }
      if (row.id === currentDoc.value?.id) {
        currentDoc.value = undefined
        editing.value = false
        text.value = ''
      }
    } else {
      await api('item/' + row.id, { name: field.value }, 'PATCH')
    }
    dialog.value = ''
    await sync()
    if (currentDoc.value) currentDoc.value = docs.value.find(doc => doc.id === currentDoc.value?.id)
  })
}

async function openDraft(item:FileInfo) {
  const row = rows.value.find(r=>r.kind==='doc' && r.id===item.meta?.doc_id)
  if (row) await openRow(row)
  else fail(en.value?'Draft not found':'关联的文档已不存在')
}

async function saveCopy(name:string) {
  if (!currentDoc.value) return
  const row = currentDoc.value
  await guard(async()=>{
    const id = await api('doc/'+row.id+'/copy',{name,text:text.value})
    await sync()
    await openRow(rows.value.find(r=>r.id===id)!)
    toast(t('docs.saved'))
  })
}

async function saveDoc() {
  if (!currentDoc.value || !text.value.trim()) return
  const row = currentDoc.value
  await guard(async () => {
    await api('item/' + row.id, { name: row.name, text: text.value }, 'PATCH')
    savedText.value = text.value
    editing.value = false
    await sync()
    toast(t('docs.saved'))
  })
}

function copy(value: string) {
  guard(async () => {
    await navigator.clipboard.writeText(value)
    toast(t('toast.copied'))
  })
}

function file(name: string, content: string, fmt: string) {
  guard(() => download(name, content, fmt))
}

function refreshAll() {
  guard(sync)
  health()
}

function onSettingsChanged() {
  guard(sync)
}

function onDataCleared(payload: { kind: 'chat' | 'doc'; deleted: number }) {
  if (payload.kind === 'chat') {
    turns.value = []
    chat.value = ''
    input.value = ''
    chosen.value = []
    mentions.value = []
    attachments.value = []
    outputFiles.value = []
  } else {
    currentDoc.value = undefined
    editing.value = false
    text.value = ''
  }
  guard(sync)
}

watch(spaceId, () => {
  if (page.value === 4) loadOutputFiles()
})

onMounted(() => {
  window.matchMedia('(max-width: 799px)').addEventListener('change', event => {
    folded.value = event.matches || !prefs.toggles.expandSidebar
  })
  guard(sync)
  health()
  refreshChatSettings().catch(() => {})
  window.addEventListener('keydown', event => {
    if (document.querySelector('dialog[open]')) return
    if ((event.ctrlKey || event.metaKey) && event.shiftKey && event.key.toLowerCase() === 'f') {
      event.preventDefault()
      findRow()
      return
    }
    if (event.key === 'Escape') {
      menu.value = ''
      dialog.value = ''
      chosen.value = []
      if (mobile()) folded.value = true
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault()
      freshChat()
    }
  })
})
</script>

<template>
<div class="layout" :class="{ folded }" @click="menu = ''">
  <WorkspaceSearch ref="finder" :rows="rows" :spaces="spaces" @open="openRow" @start="startCourse" />
  <div v-if="!folded" class="scrim lg:hidden" @click="folded = true"></div>
  <aside class="sidebar">
    <div class="brand-row">
      <button class="brand" @click="go(0)"><img src="/mark.svg" alt="">{{ t('brand.name') }} <strong>{{ t('brand.ai') }}</strong></button>
      <button class="ghost" :title="t('sidebar.find') + ' · Ctrl Shift F'" :aria-label="t('sidebar.find')" @click="findRow"><Search /></button>
    </div>
    <button class="new" @click="freshChat"><SquarePen />{{ t('sidebar.newChat') }}<kbd>Ctrl K</kbd></button>
    <nav>
      <button v-for="(icon, i) in nav" :key="i" :class="{ active: page === i }" @click="go(i)">
        <component :is="icon" />{{ t(pages[i]) }}
      </button>
    </nav>
    <CourseTree :spaces="spaces" :rows="rows" :active="spaceId" :busy="busy"
      :current="page === 1 ? chat : page === 4 ? currentDoc?.id || '' : ''"
      @open="openRow" @start="startCourse" @refresh="refreshCourses" @action="action" @find="findRow" />
    <button class="settings-link" :class="{active:page === 6}" @click="openSettings('api')">
      <Settings2 />{{ t('nav.settings') }}
    </button>
    <button class="profile" @click="openSettings('api')">
      <span class="avatar"><GraduationCap /></span>
      <span>{{ t('sidebar.localTeacher') }}<small>{{ t('sidebar.workspace') }}</small></span>
      <ChevronRight />
    </button>
  </aside>
  <main>
    <header>
      <button class="ghost" :aria-label="t('header.toggleSidebar')" @click="folded = !folded"><PanelLeft /></button>
      <i></i><span v-if="space" class="course-crumb truncate">{{ space.name }}</span><ChevronRight v-if="space" class="course-crumb" />
      <span class="truncate">{{ page === 1 && chat ? chats.find(row => row.id === chat)?.name || t(pages[page]) : t(pages[page]) }}</span>
      <button class="status" @click="openSettings('about'); health()" :class="{ offline: !collections }">
        <b />{{ collections ? t('header.serviceOk') : t('header.checkService') }}
      </button>
      <button class="ghost" :title="t('header.toggleTheme')" @click="toggleHeaderTheme">
        <Sun v-if="isDark" /><Moon v-else />
      </button>
    </header>
    <div ref="scroll" class="scroll" :class="{ home: page === 0, conversation: page === 1 }">
      <section v-if="page < 2" :class="page === 0 ? 'desk' : 'chat'">
        <div v-if="page === 0" class="greeting">
          <img src="/mark.svg" alt="">
          <h1>{{ t('workbench.greetingLead') }}{{ locale === 'en' ? ' ' : '' }}{{ t('workbench.greetingAccent') }}</h1>
        </div>
        <template v-else>
          <div v-if="!turns.length" class="emptychat">
            <img src="/mark.svg">
            <h2>{{ t('chat.emptyTitle') }}</h2>
            <p>{{ t('chat.emptyDesc') }}</p>
            <button v-for="question in sampleQuestions" :key="question" @click="input = question; submit()">
              {{ question }} <ArrowUpRight />
            </button>
          </div>
          <div v-for="(turn, i) in turns" :key="i" class="turn">
            <div class="question">{{ turn.question }}</div>
            <div class="agent"><img src="/mark.svg">{{ t('chat.agent') }}</div>
            <TaskLog :steps="(turn.steps || []).map(stageText)" :model="turn.model" :running="busy && i === turns.length - 1" />
            <div class="prose" v-html="render(turn.text)"></div>
            <div v-if="(turn.files || []).length" class="file-cards">
              <div v-for="item in turn.files || []" :key="item.id" class="file-card" :class="item.ext">
                <component :is="fileIcon(item.ext)" />
                <span class="truncate">{{ item.name }}
                  <small>{{ fileSize(item.size) }} · {{ item.role === 'upload' ? t('files.uploaded') : t('files.generated') }}</small>
                </span>
                <button v-if="item.meta?.doc_id" :disabled="busy" @click="openDraft(item)">{{en?'Preview':'预览'}}</button>
                <button :title="t('files.download')" :aria-label="t('files.download')" @click="downloadTurnFile(item)"><Download /></button>
              </div>
            </div>
            <div v-if="busy && i === turns.length - 1 && stage" class="line">
              <LoaderCircle class="spin" />{{ stageText(stage) }}
            </div>
            <div class="line" v-else-if="!busy || i !== turns.length - 1">
              <span v-if="turn.skill" class="chip"><Sparkles />{{ turn.skill }}</span>
              <button v-if="turn.refs.length" class="chip" @click="chosen = turn.refs">
                <BookMarked />{{ t('chat.references', { count: turn.refs.length }) }}
              </button>
              <button :title="t('chat.copy')" @click="copy(turn.text)"><Copy /></button>
              <button v-if="i === turns.length - 1" :title="t('chat.regenerate')" @click="submit(true)"><RefreshCw /></button>
              <button :title="t('chat.exportWord')" @click="file(t('chat.exportWord'), turn.question + '\n\n' + turn.text, 'docx')"><Download /></button>
            </div>
          </div>
        </template>
        <div class="composer">
          <small v-if="uploading" role="status">{{ t('chat.uploading') }}</small>
          <div v-if="mentions.length || attachments.length" class="composer-chips">
            <span v-for="(item, index) in mentions" :key="item.ref" class="ref-chip">
              <AtSign />{{ item.name }}
              <button type="button" :title="t('composer.remove')" @click="removeMention(index)"><X /></button>
            </span>
            <span v-for="(item, index) in attachments" :key="item.id" class="ref-chip upload">
              <component :is="fileIcon(item.ext)" />{{ item.name }}
              <button type="button" :title="t('composer.remove')" @click="removeAttachment(index)"><X /></button>
            </span>
          </div>
          <small v-if="/^\/mark(?:\s|$)/i.test(input.trim())" class="block px-3 py-1 text-xs text-slate-500">{{ t('mark.help') }}</small>
          <textarea
            v-model="input"
            ref="composer"
            :disabled="busy"
            maxlength="1000"
            :placeholder="t('space.hint')" @keydown="command"
            @keydown.enter="event => { if (!event.shiftKey && !event.isComposing) { event.preventDefault(); submit() } }"
          ></textarea>
          <div ref="menuBar" class="bar" :class="{ 'menu-below': menuBelow }"
            :style="{ '--menu-height': menuHeight + 'px' }">
            <input ref="fileInput" hidden multiple type="file"
              accept=".docx,.pptx,.xlsx,.pdf,.txt,.md,.csv,.jpg,.jpeg,.png"
              :disabled="busy || uploading" @change="uploadAttachment">
            <button class="attach" :title="t('chat.attach')" :aria-label="t('chat.attach')"
              :disabled="busy || uploading" @click="attach">
              <LoaderCircle v-if="uploading" class="spin" /><Paperclip v-else />
            </button>
            <button class="picker compact" :title="t('composer.mentions')" :aria-label="t('composer.mentions')"
              :disabled="busy" @click.stop="menu = menu === 'mentions' ? '' : 'mentions'"><AtSign /></button>
            <button class="picker compact" :title="t('composer.commands')" :aria-label="t('composer.commands')"
              :disabled="busy" @click.stop="menu = menu === 'commands' ? '' : 'commands'"><Command /></button>
            <i></i>
            <div v-if="menu === 'mentions'" class="popover mention-menu">
              <small>{{ t('composer.mentions') }}</small>
              <p v-if="!mentionOptions.length" class="popover-empty">{{ t('library.noMaterials') }}</p>
              <button v-for="item in mentionOptions" :key="item.ref" @click="addMention(item)">
                <component :is="item.type === 'base' ? LibraryBig : item.type === 'file' ? FileType : FileText" />
                <span class="truncate">{{ item.name }}<small>{{ item.type === 'base' ? t('creation.base') : item.type === 'file' ? t('files.title') : t('nav.docs') }}</small></span>
              </button>
            </div>
            <div v-if="menu === 'commands'" class="popover command-menu">
              <small v-if="enabledSkills.length">{{ en ? 'Skills · this message only' : '技能 · 仅本轮使用' }}</small>
              <button v-for="skill in enabledSkills" :key="'skill-' + skill.name" @click="insertCommand('skill ' + skill.name)">
                <Sparkles /><span><b>{{ skill.name }}</b><small>{{ skill.description }}</small></span>
              </button>
              <small>{{ t('cmd.hint') }}</small>
              <button v-for="entry in commandsAvailable" :key="entry.name" @click="insertCommand(entry.name)">
                <component :is="entry.icon" />
                <span><b>/{{ entry.name }}</b> · {{ t(entry.key) }}</span>
              </button>
            </div>
            <ModelPicker
              @error="fail"
              @notice="toast"
              @manage="openSettings('api')"
            />
            <button v-if="busy" class="send stop" :aria-label="t('chat.stop')" :title="t('chat.stop')" @click="stop">
              <Square />
            </button>
            <button v-else class="send" :disabled="uploading" :aria-label="t('composer.send')" @click="input.trim() ? submit() : composer?.focus()">
              <ArrowUp />
            </button>
          </div>
        </div>
        <template v-if="page === 0 && prefs.toggles.quickTools">
          <div class="shortcuts" :aria-label="t('workbench.quickTools')">
            <button v-for="(item, i) in shortcutDefs" :key="item.name" :title="item.desc" @click="shortcut(i)" :class="item.color">
              <component :is="item.icon" />{{ item.name }}
            </button>
          </div>
        </template>
        <section v-if="page === 0 && prefs.toggles.recentDocs && homeDocs.length" class="resume">
          <div class="resume-title">
            <Clock3 />{{ t('sidebar.recentDocs') }}
            <button @click="go(4)">{{ t('workbench.viewAll') }}<ChevronRight /></button>
          </div>
          <div class="resume-list">
            <button v-for="doc in homeDocs.slice(0,3)" :key="doc.id" :title="doc.name" @click="openRow(doc)">
              <span class="sheet" :class="doc.name.includes('试卷') ? 'orange' : doc.name.includes('讲义') ? 'mint' : 'blue'"><FileText /></span>
              <span class="truncate">{{ doc.name }}<small>{{ new Date(doc.updated).toLocaleDateString(locale) }}</small></span>
            </button>
          </div>
        </section>
      </section>
      <section v-else class="workspace">
        <Library
          v-if="page === 2"
          v-model="base"
          :bases="bases"
          :default-id="state.default"
          :upload="upload"
          @refresh="refreshAll"
          @notice="toast"
          @error="fail"
          @ask="askFromLibrary"
        />
        <template v-if="page === 3">
          <h2>{{ t('creation.title') }}</h2>
          <div class="split">
            <form class="panel fields" @submit.prevent="create">
              <label>{{ t('space.current') }}
                <select :value="spaceId" :disabled="busy" @change="selectCreationSpace(($event.target as HTMLSelectElement).value)">
                  <option value="">{{ t('space.inbox') }}</option>
                  <option v-for="s in spaces" :key="s.id" :value="s.id">{{ s.name }}</option>
                </select>
              </label>
              <label>{{ t('creation.docType') }}</label>
              <div class="tabs">
                <button
                  v-for="item in kindOptions"
                  :key="item.value"
                  type="button"
                  :class="{ active: item.value === form.kind }"
                  @click="changeKind(item.value)"
                >{{ t(item.key) }}</button>
              </div>
              <label v-if="form.kind !== '知识点'">{{ t('creation.course') }}
                <input v-model="form.course" :placeholder="t('creation.coursePlaceholder')">
              </label>
              <label>{{ t('creation.topic') }}
                <input v-model="form.topic" required maxlength="1000" :placeholder="t('creation.topicPlaceholder')">
              </label>
              <label>{{ t('creation.base') }}
                <select v-model="base"><option v-for="item in bases" :key="item.id" :value="item.id">{{ item.name }}</option></select>
              </label>
              <template v-if="form.kind !== '知识点'">
                <label>{{ t('creation.level') }}
                  <select v-model="form.level">
                    <option v-for="item in levelOptions" :key="item.value" :value="item.value">{{ t(item.key) }}</option>
                  </select>
                </label>
                <label v-if="choices.length">{{en?'My templates':'我的教学模板'}}
                  <select :value="selectedTemplate?.name || ''" @change="templateName=($event.target as HTMLSelectElement).value;Object.assign(form, selectedTemplate?.data || {})">
                    <option value="">{{en?'Custom':'自定义'}}</option>
                    <option v-for="x in choices" :key="x.name" :value="x.name">{{x.name}}</option>
                  </select>
                </label>
                <label>{{en?'Requirements':'制作要求'}}
                  <textarea class="brief" v-model="form.requirements" maxlength="2000"
                    :placeholder="form.kind==='试卷' ? (en?'10 道选择题，5 道判断题，3 道简答题':'例如 10 道选择题、5 道判断题、3 道简答题，考试 45 分钟') : (en?'Audience, duration, learning goals':'例如 45 分钟，适合零基础学生，结合课堂案例')"></textarea>
                </label>
                <label v-if="form.kind!=='试卷' && !form.outline.trim()">
                  {{form.kind==='教案' ? (en?'Teaching stages':'默认教学环节')+' · '+form.count : t('creation.chapters', { count: form.count })}}
                  <input type="range" min="1" max="20" v-model.number="form.count">
                </label>
                <label v-if="form.kind!=='试卷'">{{en?'Custom headings, one per line':'自定义环节或章节标题，每行一个'}}
                  <textarea v-model="form.outline" class="brief" maxlength="1200" :placeholder="en?'Leave blank to generate automatically': form.kind==='教案'?'例如 导入（5分钟）、实验（30分钟）、讲评（10分钟），每行一个':'留空由模型规划，填写后按此顺序生成'"></textarea>
                </label>
                <details class="preset-actions">
                  <summary>{{en?'Save as reusable template':'保存为教学模板'}}</summary>
                  <small>{{en?'Stored in this browser without the topic.':'保存在当前浏览器，复用制作要求和结构，不包含具体主题。'}}</small>
                  <input v-model="templateName" maxlength="48" :placeholder="en?'Template name':'模板名称'" @keydown.enter.prevent>
                  <div class="line wrap">
                    <button type="button" class="chip" :disabled="!templateName.trim() || !!planError" @click="storeTemplate()">{{selectedTemplate ? (en?'Update':'更新模板') : (en?'Save':'保存模板')}}</button>
                    <button type="button" v-if="selectedTemplate" @click="storeTemplate(true)">{{en?'Delete':'删除模板'}}</button>
                  </div>
                </details>
              </template>
              <label><input type="checkbox" v-model="form.sources"> {{ t('creation.sources') }}</label>
              <label v-if="form.kind === '讲义'"><input type="checkbox" v-model="form.practice"> {{ t('creation.practice') }}</label>
              <button class="primary" :disabled="busy || !!planError">
                <Sparkles />{{ busy ? t('creation.generating') : t('creation.generate', { kind: kindLabel(form.kind) }) }}
              </button>
            </form>
            <div class="panel centered">
              <LoaderCircle v-if="busy" class="spin" /><Feather v-else />
              <TaskLog v-if="busy" :steps="taskSteps.map(stageText)" running />
              <h3>{{ stage ? stageText(stage) : form.kind==='知识点' ? t('creation.preview') : en?'Generation plan':'制作计划' }}</h3>
              <strong v-if="!busy && (planSummary || planError)" class="plan-summary" aria-live="polite">{{ planError || planSummary }}</strong>
              <p>{{ busy ? t('creation.previewBusy') : t('creation.previewIdle', { kind: kindLabel(form.kind) }) }}</p>
              <button v-if="!busy && docs.length" class="chip" @click="openRow(docs[0])">
                {{ t('creation.viewRecent') }} <ChevronRight />
              </button>
            </div>
          </div>
        </template>
        <template v-if="page === 4">
          <template v-if="currentDoc">
            <div class="line wrap">
              <button @click="go(4)"><ArrowLeft />{{ t('docs.back') }}</button>
              <button class="ml-auto" @click="editing ? saveDoc() : editing = true">
                <Pencil />{{ editing ? t('docs.save') : t('docs.edit') }}
              </button>
              <button v-for="fmt in ['md', 'docx', 'pdf']" :key="fmt" class="chip" @click="file(currentDoc.name, text, fmt)">
                <Download />{{ fmt === 'md' ? t('docs.markdown') : fmt === 'docx' ? t('docs.word') : t('docs.pdf') }}
              </button>
            </div>
            <TaskLog :steps="docSteps.map(stageText)" />
            <small>{{en?'Download here for the latest draft. Earlier attachments remain unchanged.':'请从本页下载修改后的文档。对话中的原始附件保持不变。'}}</small>
            <DocumentEditor v-if="editing" :key="currentDoc.id" :doc="currentDoc" v-model="text"
              @error="fail" @copy="saveCopy" @cancel="text=savedText;editing=false"/>
            <article v-else class="panel prose" v-html="render(text)"></article>
          </template>
          <template v-else>
            <h2>{{ t('docs.title') }}</h2>
            <div class="line wrap">
              <input v-model="search" :placeholder="t('docs.searchPlaceholder')">
              <select v-model="category">
                <option value="">{{ t('docs.allTypes') }}</option>
                <option v-for="item in kindOptions" :key="item.value" :value="item.value">{{ t(item.key) }}</option>
              </select>
            </div>
            <div class="panel mt-5">
              <div v-for="doc in filtered" class="row" :key="doc.id">
                <button @click="openRow(doc)" class="grow min-w-0"><FileText /><span class="truncate">{{ doc.name }}</span></button>
                <small>{{ new Date(doc.updated).toLocaleDateString() }}</small>
                <button :title="t('sidebar.rename')" @click="action(doc, 'rename')"><Pencil /></button>
                <button :title="t('docs.downloadWord')" @click="guard(async () => file(doc.name, (await api('item/' + doc.id)).content, 'docx'))"><Download /></button>
                <button :title="t('sidebar.delete')" @click="action(doc, 'delete')"><Trash2 /></button>
              </div>
              <p v-if="!filtered.length">{{ t('docs.empty') }}</p>
            </div>
            <div v-if="outputFiles.length" class="panel mt-5">
              <h3>{{ t('files.title') }}</h3>
              <div v-for="item in outputFiles" :key="item.id" class="row file-row">
                <component :is="fileIcon(item.ext)" />
                <span class="truncate grow">{{ item.name }}</span>
                <small>{{ fileSize(item.size) }}</small>
                <button v-if="item.meta?.doc_id" @click="openDraft(item)">{{en?'Preview':'预览'}}</button>
                <button :title="t('files.download')" @click="downloadTurnFile(item)"><Download /></button>
              </div>
            </div>
          </template>
        </template>
        <Tools v-if="page === 5" :tool="tool" :base="base" :base-name="baseName" @error="fail"
          @use="name => { go(1); insertCommand('skill ' + name) }" />
        <Settings
          v-if="page === 6"
          v-model:section="settingsSection"
          :items="rows"
          @notice="toast"
          @error="fail"
          @changed="onSettingsChanged"
          @cleared="onDataCleared"
        />
      </section>
    </div>
    <footer class="work-status">
      <button @click="go(0)"><FolderClosed />{{ space?.name || t('space.inbox') }}</button>
      <span v-if="busy" class="truncate"><LoaderCircle class="spin" />{{ stageText(stage) }}</span>
      <button @click="go(2)"><LibraryBig />{{ baseName }}</button>
      <button :title="chatSettings.model" @click="openSettings('api')">{{ chatSettings.model?.split('/').pop() }}</button>
    </footer>
  </main>
  <aside class="sources panel" v-if="chosen.length">
    <h3 class="line">{{ t('chat.references', { count: chosen.length }) }}
      <button class="ml-auto" @click="chosen = []"><X /></button>
    </h3>
    <div v-for="chunk in chosen" :key="chunk.source + chunk.start_index">
      <h3>{{ chunk.source }}</h3>
      <small v-if="chunk.retrieval">{{ retrievalLabel(chunk) }}</small>
      <a v-if="chunk.url?.startsWith('https://github.com/')" :href="chunk.url" target="_blank" rel="noopener noreferrer" class="chip">{{ t('library.original') }} ↗</a>
      <small v-else>{{ t('library.pageMeta', { page: chunk.page, index: chunk.start_index }) }}</small>
      <p>{{ chunk.text }}</p>
    </div>
  </aside>
  <div v-if="dialog" class="modal" @click.self="dialog = ''">
    <form class="panel fields" @submit.prevent="confirmAction">
      <h3>{{ dialog === 'rename' ? t('common.rename') : t('common.delete') }} · {{ target?.name }}</h3>
      <input v-if="dialog === 'rename'" v-model="field" maxlength="100" required :placeholder="t('dialog.renamePlaceholder')">
      <p v-else>{{ t('dialog.deleteDesc') }}</p>
      <div class="line justify-end wrap">
        <button type="button" @click="dialog = ''">{{ t('common.cancel') }}</button>
        <button class="primary">{{ t('common.confirm') }}</button>
      </div>
    </form>
  </div>
  <button v-if="error || notice" class="toast" role="status" @click="error = notice = ''">
    {{ error || notice }}<X />
  </button>
</div>
</template>
