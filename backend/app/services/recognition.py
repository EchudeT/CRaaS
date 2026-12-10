"""Blind entity-type recognition, shared by the UI and the held-out evaluation."""
import json
import re

from .extraction import CATALOG
from .llm_client import call_model, ModelError


async def recognize(text, scene, config):
    types = CATALOG["scenes"][scene]["entities"]
    choices = [[e["entity_type_id"], e["canonical_name"], e["aliases"]] for e in types]
    system = ("识别中国移动网络需求中确实出现的实体类型，支持全名与别名。只输出 JSON 字符串数组，"
              "每个元素为目录中的一个实体编码，去重。接口名称和数量不作为实体。目录如下。\n"
              + json.dumps(choices, ensure_ascii=False, separators=(",", ":")))
    result, _ = await call_model(config, system, [{"role": "user", "content": text}])
    try:
        values = json.loads(re.sub(r"^" + chr(96)*3 + r"(?:json)?\s*|\s*" + chr(96)*3 + r"$", "", result.strip()))
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise ValueError
    except ValueError:
        raise ModelError("识别结果不是实体编码数组") from None
    return sorted(set(values))

