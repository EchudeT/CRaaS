import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { mobile, mobileScenes, type Evaluation, type Metrics, type TrainingRow } from '@/lib/mobile'
import { Button, Card, Input, Select } from '@/components/ui'
import generationReport from '@/lib/topologyEvaluation.json'

const percent=(v:number)=>(v*100).toFixed(2)+'%'

function GenerationResults(){
  const rows=[['全部场景',generationReport.overall],...Object.entries(generationReport.scenes).map(([scene,metrics])=>[mobileScenes[scene],metrics] as const)] as const
  return <Card className="space-y-3 p-4">
    <h2 className="font-semibold">测试集 · 模型生成拓扑</h2>
    <p className="text-xs text-ink-500">{generationReport.model} · {generationReport.date} · 三类场景各 100 条。输入需求原文和场景目录，经模型生成、后端校验后与测试金标比对；金标不作为模型输入。</p>
    <div className="overflow-x-auto"><table className="w-full text-left text-sm">
      <thead><tr>{['场景','样本','通过','通过率','实体召回率','实体精确率','关系召回率','数量准确率'].map(label=><th key={label} className="whitespace-nowrap p-2">{label}</th>)}</tr></thead>
      <tbody>{rows.map(([scene,metrics])=><tr key={scene} className="border-t border-line"><td className="whitespace-nowrap p-2">{scene}</td>{[metrics.samples,`${metrics.passed}/${metrics.samples}`,percent(metrics.pass_rate),percent(metrics.entity_recall),percent(metrics.entity_precision),percent(metrics.relation_recall),percent(metrics.quantity_accuracy)].map((value,i)=><td key={i} className="p-2">{value}</td>)}</tr>)}</tbody>
    </table></div>
    <p className="text-xs text-ink-500">通过条件：输出有效，且每条样本的实体类型召回率严格大于 90%。四项指标按样本取平均。</p>
    <p className="text-xs text-ink-500">首次通过 {generationReport.first_passed}/300；两条失败样本补测均通过。以上为首次通过的 298 条与补测通过的 2 条合并结果。</p>
  </Card>
}

function Results({report}:{report:Evaluation}){
  const rows:[string,Metrics][]=[['全部场景',report.total],...Object.entries(report.scenes).map(([s,v])=>[mobileScenes[s],v] as [string,Metrics])]
  return <Card className="space-y-3 p-4"><h2 className="font-semibold">测试集 · 实体类型识别</h2>
    <p className="text-xs text-ink-500">{report.model} · 输入需求原文和所属场景目录。按样本将预测编码去重，再与测试金标比对；准确率按所属场景候选类型逐个判断出现与否，完全匹配要求整条样本无误报、无漏报。</p>
    <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr>{['场景','样本','准确率','精确率','召回率','F1','完全匹配率','召回率 >90%','失败'].map(x=><th key={x} className="p-2">{x}</th>)}</tr></thead><tbody>{rows.map(([s,r])=><tr key={s} className="border-t border-line"><td className="p-2">{s}</td>{[r.samples,percent(r.accuracy),percent(r.precision),percent(r.recall),percent(r.f1),percent(r.exact_match),r.over90+'/'+r.samples,r.failed].map((x,i)=><td key={i} className="p-2">{x}</td>)}</tr>)}</tbody></table></div>
    <p className="text-xs text-ink-500">历史离线识别基线，仅评估实体类型识别；模型生成拓扑的最新成绩见上方。</p>
    <p className="text-xs">正确识别 {report.total.tp} · 误报 {report.total.fp} · 漏报 {report.total.fn} · 集合交并比 {percent(report.total.jaccard)}</p>
  </Card>
}

export default function TrainingLibrary(){
  const [params,setParams]=useSearchParams()
  const scene=params.get('scene')||'', q=params.get('q')||'', offset=Math.max(0,Number(params.get('offset'))||0)
  const [rows,setRows]=useState<TrainingRow[]>([]),[total,setTotal]=useState(0),[error,setError]=useState('')
  const [report,setReport]=useState<Evaluation|null>(null)
  useEffect(()=>{mobile.evaluation().then(setReport).catch(e=>setError(String(e)))},[])
  useEffect(()=>{let active=true
    mobile.samples(scene,q,offset).then(r=>{if(active){setRows(r.items);setTotal(r.total)}}).catch(e=>{if(active)setError(String(e))})
    return ()=>{active=false}
  },[scene,q,offset])
  const change=(key:string,v:string)=>setParams(prev=>{const next=new URLSearchParams(prev);next.delete('offset');next.set(key,v);return next},{replace:true})
  return <div className="space-y-4"><GenerationResults/>{report&&<details className="space-y-3"><summary className="cursor-pointer text-sm text-ink-500">历史离线识别基线</summary><Results report={report}/></details>}
    <Card className="flex flex-wrap items-center gap-3 p-4"><h2 className="font-semibold">训练标注 · {total} 条</h2>
      <Select value={scene} onChange={v=>change('scene',v)} options={[{value:'',label:'全部场景'},...Object.entries(mobileScenes).map(([value,label])=>({value,label}))]}/>
      <Input className="max-w-sm" placeholder="搜索样本编号、标题或摘要" value={q} onChange={e=>change('q',e.target.value)}/></Card>
    {error&&<p role="alert">{error}</p>}
    <div className="grid gap-3 lg:grid-cols-2">{rows.map(r=><Card key={r.id} className="space-y-2 p-4">
      <h3 className="text-sm font-semibold">{r.id} · {r.scene_name}</h3><p className="text-xs text-ink-600">{r.excerpt}…</p>
      <div className="flex flex-wrap gap-4 text-xs"><span>{r.nodes} 个实体 · {r.links} 条关系</span><Link className="text-brand-700" to={'/topology?sample='+r.id}>打开标注拓扑</Link>
      <Link className="text-brand-700" to={'/topology?sample='+r.id+'&mode=generate'}>用原文重新生成</Link></div></Card>)}</div>
    <div className="flex items-center gap-3 text-xs"><Button onClick={()=>change('offset',String(offset-24))} disabled={!offset}>上一页</Button>{Math.floor(offset/24)+1} / {Math.max(1,Math.ceil(total/24))}<Button onClick={()=>change('offset',String(offset+24))} disabled={offset+24>=total}>下一页</Button></div>
  </div>
}

