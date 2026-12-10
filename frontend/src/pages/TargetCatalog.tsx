import { useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { mobile, mobileScenes, type Catalog } from '@/lib/mobile'
import { Card, Input, Select } from '@/components/ui'
import { ResourceAssociation } from '@/components/SceneContext'
import { TargetDefinition } from '@/components/TargetDefinition'

export default function TargetCatalog(){
  const [params,setParams]=useSearchParams()
  const scene=params.get('scene')||''
  const selected=params.get('target')||''
  const [data,setData]=useState<Catalog|null>(null),[error,setError]=useState('')
  const [q,setQ]=useState('')
  const devices=useLocation().pathname==='/resources/targets'
  const load=()=>mobile.targets().then(setData).catch(e=>setError(String(e)))
  useEffect(()=>{void load()},[])
  const set=(key:string,value:string)=>setParams(prev=>{const next=new URLSearchParams(prev);if(value)next.set(key,value);else next.delete(key);return next})
  const term=q.trim().toLowerCase()
  const defs=data?.definitions.filter(t=>(!scene||t.memberships.some(m=>m.scene===scene))&&(!selected||t.id===selected))??[]
  const bindings=data?.bindings??[]
  return <div className="space-y-4">
    <div className="flex flex-wrap items-center gap-4 text-sm"><Link className="text-brand-700" to="/targets">靶标定义库</Link><Link className="text-brand-700" to="/resources/targets">靶标资源</Link>
    <Input className="max-w-xs" placeholder="搜索名称、编码或别名" value={q} onChange={e=>setQ(e.target.value)}/>
    <Select value={scene} onChange={v=>set('scene',v)} options={[{value:'',label:'全部场景'},...Object.entries(mobileScenes).map(([value,label])=>({value,label}))]}/>
    {selected&&<button onClick={()=>set('target','')}>清除靶标筛选</button>}</div>
    {error&&<p role="alert">{error}</p>}{!data&&!error&&<p>加载中…</p>}
    {data&&devices&&<><Card className="p-4 text-sm">来源设备清单共 {data.resources.length} 条，数量合计 {data.resources.reduce((s,r)=>s+r.quantity,0)}。点开设备查看登记规格与映射。</Card>
      {data.resources.filter(r=>(!scene||r.scene_ids.includes(scene))&&(r.name+r.id+r.type).toLowerCase().includes(term)).map(r=><Card key={r.id} className="p-4">
        <div className="flex items-center justify-between"><b className="text-sm">{r.name}</b><div><ResourceAssociation kind="device" item={r} onSaved={load}/></div></div>
        <div className="my-1 text-xs text-ink-500">{r.id} · 数量 {r.quantity} · {r.location}</div>
        <details className="text-sm"><summary>设备规格与关联靶标</summary><p className="my-2">{r.description}</p>
        {(bindings.find(x=>x.kind==='device'&&x.resource_id===r.id)?.targets??[]).map(id=><Link className="mr-3 text-brand-700" key={id} to={'/targets?target='+encodeURIComponent(id)}>{data.definitions.find(t=>t.id===id)?.name||id}</Link>)}
        <pre className="mt-2 whitespace-pre-wrap text-xs">{JSON.stringify(r.specification,null,2)}</pre></details></Card>)}
      {scene&&!data.resources.some(r=>r.scene_ids.includes(scene))&&<p>该场景暂无关联的设备资源。</p>}</>}
    {data&&!devices&&<><Card className="p-4 text-sm">{data.definitions.length} 个统一靶标 · {data.definitions.reduce((n,t)=>n+t.memberships.length,0)} 个场景实体编码</Card>
      <div className="grid gap-3 lg:grid-cols-2">{defs.filter(t=>(t.name+t.id+t.aliases.join(' ')).toLowerCase().includes(term)).map(t=>{
        const maps=bindings.filter(b=>b.targets.includes(t.id))
        return <Card className="space-y-2 p-4" key={t.id}><h3 className="font-semibold">{t.name}</h3><p className="text-xs text-ink-500">{t.id}</p><p className="text-sm">{t.description}</p>
        <details open={selected===t.id||undefined} className="text-xs"><summary>定义字段与资源映射（{maps.length}）</summary>
        <p className="my-2">{t.attributes.join('、')}</p>{t.memberships.map(m=><div key={m.entity_type_id}>{mobileScenes[m.scene]} · {m.entity_type_id}</div>)}
        {maps.length?maps.map(b=><div key={b.kind+b.resource_id} className="mt-1">{b.name}<TargetDefinition kind={b.kind} id={b.resource_id} onSaved={load}/></div>):<p className="mt-2 text-ink-500">待映射资源</p>}</details></Card>
      })}</div></>}
  </div>
}
