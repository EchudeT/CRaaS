import {useEffect,useState} from 'react'
import type {Scenario, TopoNode} from '@/lib/types'
import {Button,Field,Input,Modal,Select} from './ui'

export function graphId(prefix:string) {
  return prefix+Array.from(crypto.getRandomValues(new Uint8Array(12)),v=>v.toString(16).padStart(2,'0')).join('')
}

export function GraphEditor({scenario,selected,onSelect,onEdit,edgeId,clearEdge}:{scenario:Scenario;selected?:string|null;onSelect?:(id:string)=>void;onEdit:(s:Scenario)=>void;edgeId:string;clearEdge:()=>void}){
  const [action,setAction]=useState(''),[name,setName]=useState(''),[zone,setZone]=useState(''),[type,setType]=useState<TopoNode['type']>('server')
  const [src,setSrc]=useState(''),[dst,setDst]=useState(''),[label,setLabel]=useState('')
  const node=scenario.nodes.find(n=>n.id===selected),edge=scenario.links.find(e=>e.id===edgeId)
  useEffect(()=>{if(edge){setSrc(edge.source);setDst(edge.target);setLabel(edge.label??'');setAction('edge')}},[edgeId])
  function close(){clearEdge();setAction('')}
  function open(a:string){
    setName(a==='edit'?node?.name??'':'');setZone((a==='edit'?node?.zone:undefined)||scenario.zones[0]?.id||'')
    setType((a==='edit'?node?.type:undefined)||'server')
    setSrc(selected||scenario.nodes[0]?.id||'');setDst(scenario.nodes.find(n=>n.id!==(selected||scenario.nodes[0]?.id))?.id||'');setLabel('');setAction(a)
  }
  function save(){
    if(action==='edge'||action==='link'){
      if(!src||!dst||src===dst)return
      const old=action==='edge'?edge:undefined
      const updated={id:graphId('edge_'),src_port:'',dst_port:'',cidr:'',bandwidth:'',relation_type:'connects_to',directed:false,...old,
        source:src,target:dst,label:label.trim()||'连接'}
      if(old&&(old.source!==src||old.target!==dst)){updated.evidence=''}
      onEdit({...scenario,links:old?scenario.links.map(l=>l.id===old.id?updated:l):[...scenario.links,updated]})
    }else if(action==='edit'&&node){
      onEdit({...scenario,nodes:scenario.nodes.map(n=>n.id===node.id?{...n,name:name.trim(),type,zone}:n)})
    }else{
      const id=graphId('node_')
      const added:TopoNode={id,name:name.trim(),type,zone,origin:'manual',quantity:1,ip:'',image:'',role:'',flavor:'',cpu:0,memory:0,disk:0,ports:0,status:'planned'}
      onEdit({...scenario,nodes:[...scenario.nodes,added]});onSelect?.(id)
    }
    close()
  }
  const edgeForm=action==='edge'||action==='link', options=scenario.nodes.map(n=>({value:n.id,label:n.name}))
  return <>
    <button className="rounded border bg-white px-2 py-1" onClick={()=>open('add')}>添加设备</button>
    <button className="rounded border bg-white px-2 py-1 disabled:opacity-40" disabled={!node} onClick={()=>open('edit')}>编辑设备</button>
    <button className="rounded border bg-white px-2 py-1 disabled:opacity-40" disabled={options.length<2} onClick={()=>open('link')}>添加连线</button>
    <Modal open={!!action} onClose={close} title={edgeForm?'设备连线':action==='edit'?'编辑设备':'添加设备'} footer={<>
      {(action==='edit'&&node||action==='edge'&&edge)&&<Button onClick={()=>{
        if(action==='edge'&&edge)onEdit({...scenario,links:scenario.links.filter(l=>l.id!==edge.id)})
        if(action==='edit'&&node){onEdit({...scenario,nodes:scenario.nodes.filter(n=>n.id!==node.id),links:scenario.links.filter(l=>l.source!==node.id&&l.target!==node.id)});onSelect?.('')}
        close()
      }}>{edgeForm?'删除连线':'删除设备及其连线'}</Button>}
      <Button disabled={edgeForm?(!src||!dst||src===dst):(!name.trim()||!zone)} onClick={save}>应用修改</Button></>}>
      <div className="space-y-3">{edgeForm?<><Field label="起点"><Select value={src} onChange={setSrc} options={options}/></Field><Field label="终点"><Select value={dst} onChange={setDst} options={options}/></Field><Field label="连线名称"><Input value={label} onChange={e=>setLabel(e.target.value)}/></Field></>:<>
      <Field label="设备名称"><Input value={name} onChange={e=>setName(e.target.value)}/></Field><Field label="分区"><Select value={zone} onChange={setZone} options={scenario.zones.map(z=>({value:z.id,label:z.name}))}/></Field>
      <Field label="设备类型"><Select value={type} onChange={v=>setType(v as TopoNode['type'])} options={Object.entries({router:'路由器',switch:'交换机',firewall:'防火墙',server:'服务器 / 网元',cloud:'网络域',transport:'传送设备',pc:'终端',ids:'入侵检测',plc:'控制器',kali:'测试终端'}).map(([value,label])=>({value,label}))}/></Field></>}</div>
    </Modal>
  </>
}

