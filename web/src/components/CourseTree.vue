<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Folder, FolderOpen, ChevronRight, Plus, Search, Ellipsis, FileText, MessageSquare, SquarePen, Trash2, Pencil } from 'lucide-vue-next'
import { api, type Row, type Space } from '../api'
import { t } from '../i18n'
import { prefs } from '../prefs'

const props = defineProps<{spaces:Space[]; rows:Row[]; active:string; current:string; busy:boolean}>()
const emit = defineEmits<{
  open:[row:Row]; start:[id:string]; find:[]; refresh:[id?:string]
  action:[row:Row,mode:'rename'|'delete']
}>()
const groups = computed(() => [...props.spaces,{id:'',name:t('space.inbox'),base:''}].map(space=>({
  ...space, children: props.rows.filter(r => (r.space || '') === space.id &&
    ((r.kind === 'chat' && prefs.toggles.recentChats) || (r.kind === 'doc' && prefs.toggles.recentDocs)))
})))
const opened = reactive(new Set([props.active]))
watch(()=>props.active, id=>opened.add(id))
const mode = ref<''|'edit'|'remove'|'move'>('')
const draft = ref<Space>({id:'',name:'',base:''})
const row = ref<Row>()
const destination = ref('')
const saving = ref(false)
const error = ref('')
function edit(space?:Space) {
  draft.value = space ? {id:space.id,name:space.name,base:space.base} : {id:'',name:'',base:''}
  error.value=''
  mode.value='edit'
}
function move(item:Row) {
  row.value=item
  destination.value=item.space || ''
  error.value=''
  mode.value='move'
}
async function confirm(){
  if(saving.value || props.busy)return
  saving.value=true
  try{
    if(mode.value==='move' && row.value){
      await api('item/'+row.value.id+'/space',{space:destination.value},'PATCH')
      opened.add(destination.value)
      emit('refresh')
    }else if(mode.value==='remove'){
      await api('spaces/'+draft.value.id,undefined,'DELETE')
      opened.add('')
      emit('refresh')
    }else{
      const id=await api('spaces',draft.value)
      opened.add(id)
      emit('refresh',draft.value.id ? undefined : id)
    }
    mode.value=''
  }catch(e){error.value=String(e)}
  finally{saving.value=false}
}
</script>
<template>
  <div class="space-head">
    {{ t('space.title') }}
    <button :title="t('sidebar.find')" :aria-label="t('sidebar.find')" @click="emit('find')"><Search /></button>
    <button :disabled="busy" :title="t('space.add')" :aria-label="t('space.add')" @click="edit()"><Plus /></button>
  </div>
  <div class="recent course-tree">
    <div v-for="space in groups" :key="space.id">
      <div class="folder" :class="{selected:active===space.id}">
        <button :aria-expanded="opened.has(space.id)" :title="space.name" @click="opened.has(space.id) ? opened.delete(space.id) : opened.add(space.id)">
          <ChevronRight class="arrow" /><FolderOpen v-if="opened.has(space.id)"/><Folder v-else/>
          <span class="truncate">{{ space.name }}</span>
        </button>
        <button v-if="space.id" :disabled="busy" :title="t('space.edit')" @click="edit(space)"><Ellipsis /></button>
        <button :disabled="busy" :title="t('sidebar.newChat')" @click="opened.add(space.id);emit('start',space.id)"><SquarePen /></button>
      </div>
      <div v-if="opened.has(space.id)" class="branch">
        <div v-for="child in space.children" :key="child.id" class="leaf" :class="{active:current===child.id}">
          <button :title="child.name" @click="emit('open',child)">
            <MessageSquare v-if="child.kind==='chat'"/><FileText v-else/><span class="truncate">{{ child.name }}</span>
          </button>
          <button :disabled="busy" :title="t('space.manage')" @click="move(child)"><Ellipsis /></button>
        </div>
        <button v-if="!space.children.length" class="first-chat" :disabled="busy" @click="emit('start',space.id)"><Plus/>{{ t('sidebar.newChat') }}</button>
      </div>
    </div>
  </div>
  <div v-if="mode" class="modal" @click.self="mode=''" @keydown.esc="mode=''">
    <form class="panel fields" @submit.prevent="confirm">
      <template v-if="mode==='move' && row">
        <h3>{{ row.name }}</h3>
        <label>{{ t('space.move') }}
          <select v-model="destination"><option v-for="s in groups" :key="s.id" :value="s.id">{{ s.name }}</option></select>
        </label>
        <div class="line">
          <button type="button" @click="mode='';emit('action',row,'rename')"><Pencil/>{{ t('common.rename') }}</button>
          <button type="button" @click="mode='';emit('action',row,'delete')"><Trash2/>{{ t('common.delete') }}</button>
        </div>
      </template>
      <template v-else-if="mode==='edit'">
        <h3>{{ t(draft.id?'space.edit':'space.add') }}</h3>
        <label>{{ t('space.name') }}<input v-model.trim="draft.name" required maxlength="60" autofocus></label>
        <label>{{ t('space.reference') }}
          <select v-model="draft.base">
            <option value="">{{ t('chat.general') }}</option>
            <option v-for="r in rows.filter(r=>r.kind==='base')" :key="r.id" :value="r.id">{{ r.name }}</option>
          </select>
        </label>
        <button v-if="draft.id" type="button" class="remove" @click="mode='remove'"><Trash2/>{{ t('common.delete') }}</button>
      </template>
      <template v-else><h3>{{ t('common.delete') }} · {{ draft.name }}</h3><p>{{ t('space.keep') }}</p></template>
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="line justify-end"><button type="button" @click="mode=''">{{ t('common.cancel') }}</button>
        <button class="primary" :disabled="saving">{{ t('common.confirm') }}</button></div>
    </form>
  </div>
</template>
<style scoped>
.space-head,.folder,.leaf,.first-chat{display:flex;align-items:center;gap:3px}
.space-head{border-top:1px solid var(--line);padding:11px 4px 6px 9px;margin-top:12px;font-size:.9rem;color:var(--dim)}
.space-head button:first-child{margin-left:auto}
.space-head button,.folder button,.leaf button,.first-chat{padding:5px;min-width:0;border-radius:6px}
.space-head svg,.course-tree svg{width:15px;height:15px}
.course-tree{border:0;margin:0;scrollbar-width:thin}
/* 隐藏的操作按钮以当前行为定位范围，避免长列表撑高整个页面。 */
.folder,.leaf{position:relative;min-height:32px;border-radius:7px;font-size:.94rem}
.folder{font-weight:550}
.folder.selected{color:var(--brand-ink)}
.folder button:first-child,.leaf button:first-child{flex:1;justify-content:flex-start;gap:6px}
.folder button:not(:first-child),.leaf button:last-child{color:var(--dim);padding:4px}
.folder:hover,.leaf:hover,.space-head button:hover,.first-chat:hover{background:var(--line)}
.folder .arrow{width:11px}
.folder [aria-expanded=true] .arrow{transform:rotate(90deg)}
.branch{border-left:1px solid var(--line);margin:0 0 5px 11px;padding-left:6px}
.leaf svg,.first-chat{color:var(--dim);font-size:.9rem}
.leaf svg{width:13px}
.remove,[role=alert]{color:#d14949}
@media(hover:hover){
  .folder:not(:hover,:focus-within) button:not(:first-child),.leaf:not(:hover,:focus-within) button:last-child{position:absolute;opacity:0;pointer-events:none}
}
</style>
