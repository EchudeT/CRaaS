"""Entity identification from scene-specific mentions learned on training rows only."""
from functools import lru_cache
import json
from pathlib import Path
import re


def matcher(term):
    left = r"(?<![a-z0-9])" if term[0].isascii() and term[0].isalnum() else ""
    right = r"(?![a-z0-9])" if term[-1].isascii() and term[-1].isalnum() else ""
    return re.compile(left+re.escape(term)+right,re.IGNORECASE)


@lru_cache
def vocabulary():
    data=json.loads((Path(__file__).resolve().parents[1]/"assets/mobile/aliases.json").read_text(encoding="utf8"))
    return {s:[(matcher(term),entity) for term,entity in terms] for s,terms in data.items()}


def predict_aliases(text,scene):
    # A longer registered term owns its span (e.g. a specific kind of router).
    hits=sorted((m.start(),-len(m.group()),entity) for regex,entity in vocabulary()[scene] for m in regex.finditer(text))
    end=-1
    result=set()
    for start,negative_length,entity in hits:
        if start>=end:
            result.add(entity)
            end=start-negative_length
    return sorted(result)

