"""China Mobile training library and target definitions with resource bindings."""
from functools import lru_cache
import json
from pathlib import Path
from zipfile import ZipFile

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ComputeNode, Image, NetworkResource, StorageResource, TargetBinding
from ..services.scene_data import resource_contexts, resource_context
from ..services.extraction import CATALOG
from ..services.model_config import load_config
from ..services.recognition import recognize
from ..services.llm_client import ModelError

router=APIRouter(prefix="/api/mobile",tags=["mobile"])
ASSETS=Path(__file__).resolve().parents[1]/"assets"/"mobile"
TYPES={"image":Image,"network":NetworkResource,"storage":StorageResource,"compute":ComputeNode}


@lru_cache
def catalog():
    return json.loads((ASSETS/"targets.json").read_text(encoding="utf8"))


@lru_cache
def training():
    with ZipFile(ASSETS/"training.zip") as archive:
        return {r["id"]:r for r in json.loads(archive.read("index.json"))}


@router.get("/training")
def samples(scene: str="",q: str="",offset: int=Query(0,ge=0),limit: int=Query(24,ge=1,le=100)):
    rows=[r for r in training().values() if (not scene or r["scene"]==scene) and
          q.casefold() in (r["id"]+" "+r["name"]+" "+r["excerpt"]).casefold()]
    return {"items":rows[offset:offset+limit],"total":len(rows)}


@router.get("/training/{sid}")
def sample(sid: str):
    if sid not in training():raise HTTPException(404,"样本不存在")
    with ZipFile(ASSETS/"training.zip") as archive:
        return json.loads(archive.read(sid+".json"))


@router.get("/evaluation")
def evaluation():
    path=ASSETS/"evaluation.json"
    if not path.exists(): raise HTTPException(404,"评测结果尚未发布")
    return json.loads(path.read_text(encoding="utf8"))


class RecognitionRequest(BaseModel):
    engine: str = "aliases"
    scene: str
    text: str=Field(min_length=1,max_length=20000)


@router.post("/recognize")
async def identify(request: RecognitionRequest):
    if request.scene not in CATALOG["scenes"]:raise HTTPException(422,"请指定移动网络场景")
    try:
        if request.engine=="aliases":
            from ..services.alias_recognition import predict_aliases
            return {"model":"训练集别名识别器 v1","entity_ids":predict_aliases(request.text,request.scene)}
        if request.engine!="llm":raise HTTPException(422,"未知识别方式")
        cfg=load_config()
        return {"model":cfg.model,"entity_ids":await recognize(request.text,request.scene,cfg)}
    except (ModelError, ValueError) as exc:
        raise HTTPException(502,str(exc)) from None


def source_resource(kind,rid,db):
    if kind=="device":
        row=next((r for r in catalog()["resources"] if r["id"]==rid),None)
        if row:return row
    elif kind in TYPES:
        row=db.get(TYPES[kind],rid)
        if row:return {"id":rid,"name":row.name,"targets":[]}
    raise HTTPException(404,"资源不存在")


@router.get("/targets")
def targets(db: Session=Depends(get_db)):
    # Source mappings are immutable provenance. Overrides are stored independently.
    base=catalog(); bindings=[]
    stored={(r.kind,r.resource_id):r for r in db.scalars(select(TargetBinding))}
    for row in base["resources"]:
        record=stored.pop(("device",row["id"]),None)
        bindings.append(dict(kind="device",resource_id=row["id"],name=row["name"],
                             targets=record.target_ids if record else row["targets"]))
    for (kind,rid),record in stored.items():
        resource=db.get(TYPES[kind],rid) if kind in TYPES else None
        if resource:bindings.append(dict(kind=kind,resource_id=rid,name=resource.name,targets=record.target_ids))
    contexts=resource_contexts(db,"device")
    scene="new_data_center_network_and_services"
    resources=[{**r,**(resource_context(contexts[r["id"]]) if r["id"] in contexts else
               {"scene_ids":[scene],"scene_names":[CATALOG["scenes"][scene]["scene_name"]],"data_origin":"registered"})}
               for r in base["resources"]]
    return {**base,"resources":resources,"bindings":bindings}


class Program(BaseModel):
    """Non-executable, declarative target configuration."""
    parameters: dict[str,str|int|float|bool]=Field(default_factory=dict,max_length=128)
    interfaces: list[str]=Field(default_factory=list,max_length=64)
    capabilities: list[str]=Field(default_factory=list,max_length=64)
    model_config={"extra":"forbid"}


class BindingUpdate(BaseModel):
    target_ids: list[str]=Field(max_length=156)
    definition: str=Field(max_length=12000)
    program: Program
    revision:int=Field(ge=0)


@router.get("/resources/{kind}/{rid}")
def binding(kind:str,rid:str,db:Session=Depends(get_db)):
    src=source_resource(kind,rid,db); row=db.get(TargetBinding,(kind,rid))
    return dict(name=src["name"],source_targets=src["targets"],
                target_ids=row.target_ids if row else src["targets"],definition=row.definition if row else src.get("description",""),
                program=row.program if row else {"parameters":{},"interfaces":[],"capabilities":[]},
                revision=row.revision if row else 0)


@router.put("/resources/{kind}/{rid}")
def save_binding(kind:str,rid:str,body:BindingUpdate,db:Session=Depends(get_db)):
    source_resource(kind,rid,db)
    ids=list(dict.fromkeys(body.target_ids))
    if set(ids)-{r["id"] for r in catalog()["definitions"]}:raise HTTPException(422,"未知靶标定义")
    values=dict(target_ids=ids,definition=body.definition,program=body.program.model_dump(),revision=body.revision+1)
    if body.revision:
        result=db.execute(update(TargetBinding).where(TargetBinding.kind==kind,TargetBinding.resource_id==rid,
                          TargetBinding.revision==body.revision).values(**values))
        if not result.rowcount:raise HTTPException(409,"其他人已修改资源，请重新打开后保存")
    else:db.add(TargetBinding(kind=kind,resource_id=rid,**values))
    try:db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"其他人已修改资源，请重新打开后保存") from None
    return binding(kind,rid,db)
