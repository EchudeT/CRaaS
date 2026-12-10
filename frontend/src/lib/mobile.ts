import type { Scenario } from './types'

export interface TrainingRow {id:string;name:string;scene:string;scene_name:string;nodes:number;links:number;excerpt:string}
export interface Target {id:string;name:string;description:string;aliases:string[];attributes:string[];memberships:{scene:string;entity_type_id:string;category:string}[]}
export interface DeviceResource {scene_ids:string[];scene_names:string[];data_origin:string;id:string;name:string;type:string;description:string;quantity:number;location:string;specification:Record<string,unknown>;targets:string[]}
export interface Binding {kind:string;resource_id:string;name:string;targets:string[]}
export interface Catalog {definitions:Target[];resources:DeviceResource[];bindings:Binding[]}
export interface ResourceDefinition {name:string;definition:string;target_ids:string[];source_targets:string[];revision:number;program:{parameters:Record<string,string|number|boolean>;interfaces:string[];capabilities:string[]}}
export interface Metrics {samples:number;accuracy:number;tp:number;fp:number;fn:number;precision:number;recall:number;f1:number;jaccard:number;exact_match:number;over90:number;failed:number}
export interface Evaluation {model:string;total:Metrics;scenes:Record<string,Metrics>}

async function request<T>(path:string,method='GET',body?:unknown):Promise<T> {
  const response=await fetch('/api/mobile/'+path,{method,headers:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)})
  if(!response.ok){
    const error=await response.json().catch(()=>({}))
    throw new Error(typeof error.detail==='string'?error.detail:'请求失败，请检查输入格式（'+response.status+'）')
  }
  return response.json()
}
const resourcePath=(kind:string,id:string)=>'resources/'+encodeURIComponent(kind)+'/'+encodeURIComponent(id)
export const mobile={
  samples:(scene:string,q:string,offset:number)=>request<{items:TrainingRow[];total:number}>('training?'+new URLSearchParams({scene,q,offset:String(offset)})),
  sample:(id:string)=>request<Scenario>('training/'+encodeURIComponent(id)),
  evaluation:()=>request<Evaluation>('evaluation'),
  recognize:(scene:string,text:string)=>request<{model:string;entity_ids:string[]}>('recognize','POST',{scene,text}),
  targets:()=>request<Catalog>('targets'),
  binding:(kind:string,id:string)=>request<ResourceDefinition>(resourcePath(kind,id)),
  save:(kind:string,id:string,body:Pick<ResourceDefinition,'target_ids'|'definition'|'program'|'revision'>)=>request<ResourceDefinition>(resourcePath(kind,id),'PUT',body),
}
export const mobileScenes:Record<string,string>={
  communication_network_and_services:'通信网络及服务',
  new_data_center_network_and_services:'新型数据中心网络及服务',
  new_metropolitan_network_and_services:'新型城域网及服务',
}
