import { useState } from 'react'
import { mobile, type Catalog, type ResourceDefinition } from '@/lib/mobile'
import { Button, Field, Input, Modal, Textarea, toast } from './ui'

export function TargetDefinition({kind,id,onSaved}:{kind:string;id:string;onSaved?:()=>void}) {
  const [record,setRecord]=useState<ResourceDefinition|null>(null)
  const [catalog,setCatalog]=useState<Catalog|null>(null)
  const [code,setCode]=useState('')
  const [query,setQuery]=useState('')
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  async function open(){
    setBusy(true)
    try {
      const [r,c]=await Promise.all([mobile.binding(kind,id),mobile.targets()])
      setCatalog(c);setRecord(r);setCode(JSON.stringify(r.program,null,2));setQuery('');setError('')
    } catch(e){toast(String(e),'error')} finally{setBusy(false)}
  }
  async function save(){
    if(!record)return
    setError('');setBusy(true)
    try {
      const program=JSON.parse(code)
      await mobile.save(kind,id,{target_ids:record.target_ids,definition:record.definition,revision:record.revision,program})
      setRecord(null);onSaved?.();toast('资源定义与靶标映射已保存')
    }catch(e){setError(e instanceof SyntaxError?'声明不是有效 JSON，请检查引号与括号。':String(e))}finally{setBusy(false)}
  }
  return <>
    <button type="button" className="ml-2 text-xs text-brand-700 hover:underline" disabled={busy} onClick={open}>编程与定义</button>
    <Modal open={!!record} onClose={()=>setRecord(null)} title={'编程与定义 · '+(record?.name??'')} footer={<Button disabled={busy} onClick={save}>保存定义</Button>}>
      {record&&catalog&&<div className="max-h-[68vh] space-y-4 overflow-y-auto pr-1">
        <Field label="资源定义"><Textarea rows={3} value={record.definition} onChange={e=>setRecord({...record,definition:e.target.value})}/></Field>
        <Field label={'映射靶标 · 已选 '+record.target_ids.length}><Input value={query} onChange={e=>setQuery(e.target.value)} placeholder="按名称或编码筛选"/></Field>
        <div className="max-h-36 overflow-y-auto rounded border border-line p-2">{catalog.definitions.filter(t=>(t.name+t.id).toLowerCase().includes(query.toLowerCase())).map(t=><label key={t.id} className="flex items-center gap-2 py-1 text-xs">
          <input type="checkbox" checked={record.target_ids.includes(t.id)} onChange={e=>setRecord({...record,target_ids:e.target.checked?[...record.target_ids,t.id]:record.target_ids.filter(id=>id!==t.id)})}/>{t.name} · {t.id}
        </label>)}</div>
        <Field label="声明式编程 · JSON"><Textarea rows={8} className="font-mono" value={code} onChange={e=>setCode(e.target.value)}/></Field>
        <p className="text-xs text-ink-500">parameters 定义参数，interfaces 列出接口，capabilities 描述能力。保存为资源声明。</p>
        {error&&<p role="alert" className="text-sm text-danger">{error}</p>}
      </div>}
    </Modal>
  </>
}

