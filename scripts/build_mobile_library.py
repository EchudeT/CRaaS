"""Compile the three training sets and source catalogs for read-only runtime access."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services.extraction import CATALOG, to_scenario, validate_logical

SCENE_NAMES = {s["scene_name"]: k for k,s in CATALOG["scenes"].items()}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def graph(row, scene):
    text = row["text"]
    clauses = list(re.finditer(r"[^；;。\n]+",text))
    entities, links, offsets = [], [], {}
    for e in row["entities"]:
        eid = e["entity_id"]
        mentions = e["mentions"]
        assert mentions and all(text[m["start"]:m["end"]] == m["text"] for m in mentions)
        offsets[eid] = [m["start"] for m in mentions]
        entities.append(dict(entity_type_id=eid, instance_id=eid.lower(), canonical_name=e["canonical_name"],
            raw_name=e["canonical_name"],category=e["category_id"], attributes=e["attributes"],
            quantity=e["attributes"]["quantity"], confidence=None, evidence=mentions[0]["text"]))
    for r in row["relations"]:
        a,b = r["source_entity_id"],r["target_entity_id"]
        interface = r.get("interface_or_link",r.get("link_or_protocol",""))
        parts = [s.group() for s in clauses if interface in s.group() and
                 all(any(s.start() <= i < s.end() for i in offsets[e]) for e in (a,b))]
        assert len(parts)==1, (row["sample_id"],a,b)
        links.append(dict(source=a.lower(),target=b.lower(),relation_type=r["relation_type"],interface=interface,
                     protocol="", directed=r["relation_type"]!="connects_to", evidence=parts[0],confidence=None))
    result = to_scenario(dict(primary_scene=scene,primary_scene_name=row["scene_name"],secondary_scenes=[],
                     scene_confidence=None,entities=entities,relations=links,unresolved_items=[]),text,
                     industry="mobile",business="drill",name=row["intent"]+" · "+row["sample_id"])
    result["meta"].update(generator="annotation",sample_id=row["sample_id"], data_source="训练集原始标注")
    assert validate_logical(result)["passed"]
    return result


def build(data, output):
    output.mkdir(parents=True,exist_ok=True)
    def compact(obj): return json.dumps(obj,ensure_ascii=False,separators=(",",":"))
    index=[]
    surface_types=defaultdict(lambda:defaultdict(set))
    with ZipFile(output/"training.zip","w",compression=ZIP_DEFLATED) as archive:
        for folder in sorted((data/"data").iterdir()):
            scene=SCENE_NAMES[folder.name]
            for line in next(folder.glob("*训练集*.jsonl")).read_text(encoding="utf-8-sig").splitlines():
                row=json.loads(line); sid=row["sample_id"]; topology=graph(row,scene)
                for entity in row["entities"]:
                    for mention in entity["mentions"]:
                        term=mention["text"].strip().casefold()
                        if term:surface_types[scene][term].add(entity["entity_id"])
                archive.writestr(sid+".json",compact(topology))
                index.append(dict(id=sid,name=row["intent"],scene=scene,scene_name=folder.name,
                    nodes=len(topology["nodes"]),links=len(topology["links"]),excerpt=row["text"][:110]))
        assert len(index)==len({r["id"] for r in index})==600
        archive.writestr("index.json",compact(index))
    aliases={scene:sorted((term,next(iter(ids))) for term,ids in terms.items() if len(ids)==1)
             for scene,terms in surface_types.items()}
    (output/"aliases.json").write_text(compact(aliases),encoding="utf8")
    folder=data/"entity"
    master=read(next(folder.glob("*统一实体清单*")))
    ids={}; definitions=[]
    for e in master["entities"]:
        memberships=[dict(scene=SCENE_NAMES[m["scene_name"]],entity_type_id=m["source_entity_id"],
                          category=m["source_category_name"]) for m in e["scene_memberships"]]
        for m in memberships: ids[m["entity_type_id"]]=e["master_entity_id"]
        definitions.append(dict(id=e["master_entity_id"],name=e["canonical_name"],description=e["description"],
                           aliases=e["aliases"],attributes=e["extractable_attributes"],memberships=memberships))
    resources={}
    for r in read(next(folder.glob("设备描述*")))["设备清单"]:
        v=r["场景设备"]
        resources[r["id"]]=dict(id=r["id"],name=r["name"],type=r["type"],description=v["描述"],
                quantity=v["数量"],location=v["部署位置"],specification=v["硬件与规格"],targets=[])
    for e in read(next(folder.glob("新型数据中心*")))["entities"]:
        for rid in e["source_resource_ids"]:
            resources[rid]["targets"].append(ids[e["entity_id"]])
    assert len(definitions)==141 and len(ids)==156 and len(resources)==47 and all(r["targets"] for r in resources.values())
    (output/"targets.json").write_text(compact(dict(definitions=definitions,resources=list(resources.values()))),encoding="utf8")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    build(p.parse_args().source,ROOT/"backend/app/assets/mobile")

