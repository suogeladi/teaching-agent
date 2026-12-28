import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/core'
import python from 'highlight.js/lib/languages/python'
import javascript from 'highlight.js/lib/languages/javascript'
import sql from 'highlight.js/lib/languages/sql'
import 'highlight.js/styles/github-dark.css'
import { t } from './i18n'

hljs.registerLanguage('python', python)
hljs.registerLanguage('javascript', javascript)
hljs.registerLanguage('sql', sql)
const renderer = new MarkdownIt({
  html: false, breaks: true,
  highlight(code, lang) {
    return hljs.getLanguage(lang) ? hljs.highlight(code, {language:lang}).value : ''
  }
})
renderer.disable('image')
export const render = (text:string) => renderer.render(text)
export type Space = {id:string, name:string, base:string}
export type Row = {space?:string,id:string, name:string, kind:string, updated:number, count?:number}
export type Chunk = {
  source:string, page:number, start_index:number, text:string, score?:number, url?:string,
  retrieval?: 'keyword' | 'semantic' | 'hybrid', semantic_score?: number
}

export function retrievalLabel(chunk: Chunk) {
  if (!chunk.retrieval) return ''
  const method = t(`library.${chunk.retrieval}`)
  return chunk.semantic_score == null ? method
    : method + ' · ' + t('library.similarity', { score: chunk.semantic_score.toFixed(3) })
}

export type FileInfo = {
  id:string, name:string, ext:string, kind?:string, mime?:string, size:number,
  created:number, role?:string, chat?:string, space?:string, meta?:Record<string, any>
}
export type RefItem = {ref:string, name:string, type:'base'|'doc'|'file'}
export type Turn = {
  skill?: string
  question:string, text:string, base:string, refs:Chunk[], steps?:string[],
  model?:string, files?:FileInfo[], command?:string, general?:boolean
}
export type Skill = {
  name: string; description: string; triggers: string; body: string
  enabled: boolean; builtin: boolean
}
export type Extensions = {
  skills: Record<string, Skill>; plugins: Record<string, boolean>; errors: string[]
}

export async function request(path:string, data?:unknown, method=data?'POST':'GET', signal?:AbortSignal) {
  const form = data instanceof FormData
  const response = await fetch('/api/'+path, {
    method, headers: form ? {'X-Teaching':'local'} : {'X-Teaching':'local','Content-Type':'application/json'},
    body: form ? data : JSON.stringify(data), cache: 'no-store', signal
  })
  if (!response.ok) {
    const msg = (await response.json().catch(()=>({}))).detail
    throw Error(typeof msg === 'string' ? msg : t('error.generic'))
  }
  return response
}
export async function api(path:string, data?:unknown, method?:string) {
  return (await request(path,data,method)).json()
}
export async function stream(path:string, data:unknown, handle:(event:any)=>void, options?:{signal?:AbortSignal}) {
  const response = await request(path,data,data?'POST':'GET',options?.signal)
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  while(true) {
    const {value,done} = await reader.read()
    if(done) {
      if (options?.signal?.aborted) throw new DOMException('aborted', 'AbortError')
      throw Error(t('error.connection'))
    }
    buffer += value
    const lines = buffer.split('\n')
    buffer = lines.pop()!
    for(const line of lines) {
      const event = JSON.parse(line)
      if(event.error) throw Error(event.error)
      if(event.result) return event.result as string
      handle(event)
    }
  }
}
export async function download(name:string,text:string,fmt:string) {
  const response=await request('export/'+fmt,{name,text})
  const a=document.createElement('a')
  a.href=URL.createObjectURL(await response.blob())
  a.download=name+'.'+fmt
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),10000)
}

export async function downloadFile(file: FileInfo) {
  const response = await fetch('/api/files/' + file.id + '/download', {cache: 'no-store'})
  if (!response.ok) throw Error(t('error.generic'))
  const a = document.createElement('a')
  a.href = URL.createObjectURL(await response.blob())
  a.download = file.name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10000)
}

export function downloadJson(name:string, data:unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], {type:'application/json;charset=utf-8'})
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href), 10000)
}
