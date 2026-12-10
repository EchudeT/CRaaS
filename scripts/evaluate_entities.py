"""Evaluate only entity identification. Gold is opened after all predictions."""
import argparse
import asyncio
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services.extraction import CATALOG
from app.services.model_config import load_config
from app.services.recognition import recognize
from app.services.llm_client import ModelError


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def scores(counts):
    tp, fp, fn = (counts[k] for k in ("tp", "fp", "fn"))
    def ratio(n, d):
        return n / d if d else 0
    return dict(counts, accuracy=ratio(tp+counts["tn"], tp+fp+fn+counts["tn"]), precision=ratio(tp, tp+fp), recall=ratio(tp, tp+fn),
                f1=ratio(2*tp, 2*tp+fp+fn), jaccard=ratio(tp, tp+fp+fn),
                exact_match=ratio(counts["exact"], counts["samples"]),
                recall_over_90=ratio(counts["over90"], counts["samples"]))


async def main(args):
    from app.services.alias_recognition import predict_aliases
    cfg = load_config() if args.engine=="llm" else None
    model = cfg.model if cfg else "训练集别名识别器 v1"
    sources = sorted(args.data.glob("*/*输入*.jsonl"))
    scene_names = {s["scene_name"]: key for key,s in CATALOG["scenes"].items()}
    tests = [(scene_names[f.parent.name], r) for f in sources for r in records(f)]
    assert len(tests)==len({r["sample_id"] for _, r in tests})==300
    args.out.mkdir(parents=True,exist_ok=True)
    prediction_path=args.out/"predictions.jsonl"
    saved=records(prediction_path) if prediction_path.exists() else []
    code,asset=("services/recognition.py","assets/topology/catalog.json") if cfg else ("services/alias_recognition.py","assets/mobile/aliases.json")
    version=hashlib.sha256(b"".join((ROOT/"backend/app"/part).read_bytes() for part in (code,asset))).hexdigest()
    cache={r["sample_id"]:r for r in saved if not r.get("error") and r.get("version")==version and r["model"]==model}
    semaphore=asyncio.Semaphore(cfg.concurrency if cfg else 1)
    async def predict(scene, item):
        sid=item["sample_id"]
        digest=hashlib.sha256(item["text"].encode()).hexdigest()
        if sid in cache and cache[sid]["hash"]==digest: return cache[sid]
        async with semaphore:
            row=dict(sample_id=sid, scene=scene, hash=digest, model=model, version=version, predicted=[])
            for attempt in range(3):
                try:
                    row["predicted"]=await recognize(item["text"],scene,cfg) if cfg else predict_aliases(item["text"],scene)
                    row.pop("error",None)
                    break
                except ModelError as exc:
                    row["error"]=str(exc)
                    if any(code in str(exc) for code in ("HTTP 401","HTTP 402","HTTP 403")):raise
                    if attempt<2: await asyncio.sleep(2**attempt)
            with prediction_path.open("a",encoding="utf8") as stream:stream.write(json.dumps(row,ensure_ascii=False)+"\n")
            return row
    predictions=await asyncio.gather(*(predict(scene,item) for scene,item in tests))
    gold={r["sample_id"]:r for f in args.data.glob("*/*gold*.jsonl") for r in records(f)}
    assert set(gold)=={r["sample_id"] for r in predictions}
    counts={scene:Counter() for scene in CATALOG["scenes"]}
    details=[]
    for row in predictions:
        truth=gold[row["sample_id"]]
        assert row["hash"]==truth["text_sha256"]
        expected={e["entity_id"] for e in truth["entities"]}; got=set(row["predicted"])
        tp=len(expected&got); missing=expected-got;extra=got-expected
        universe={e["entity_type_id"] for e in CATALOG["scenes"][row["scene"]]["entities"]}
        counts[row["scene"]].update(tn=len(universe-(got|expected)),tp=tp,fp=len(extra),fn=len(missing),samples=1,exact=int(got==expected),
                                   over90=int(tp*10>len(expected)*9),failed=int(bool(row.get("error"))))
        details.append(dict(row,missed=sorted(missing),extra=sorted(extra),expected=len(expected)))
    total=Counter()
    for c in counts.values(): total.update(c)
    report=dict(model=model,task="entity_type_recognition",version=version,total=scores(total),
                scenes={s:scores(c) for s,c in counts.items()})
    (args.out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    (args.out/"per-sample.json").write_text(json.dumps(details,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--engine",choices=["llm","aliases"],default="llm")
    p.add_argument("data",type=Path)
    p.add_argument("out",type=Path)
    asyncio.run(main(p.parse_args()))

