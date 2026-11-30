"""知識庫檢索：直接讀 .md，字符二元組計分，不建向量庫。"""

import pathlib

KB_DIR = pathlib.Path(__file__).resolve().parent.parent / "kb"


def _grams(s, n=2):
    s = "".join(ch for ch in s if not ch.isspace())
    return {s[i:i + n] for i in range(max(0, len(s) - n + 1))}


def _load():
    out = []
    if not KB_DIR.exists():
        return out
    for p in sorted(KB_DIR.glob("*.md")):
        for block in p.read_text(encoding="utf-8").split("\n\n"):
            block = block.strip()
            if len(block) >= 20:
                out.append({"file": p.name, "text": block})
    return out


CHUNKS = _load()


def search(query, top_k=8, per_file=3):
    q = _grams(query)
    if not q:
        return []
    scored = sorted(((len(q & _grams(c["text"])), c) for c in CHUNKS),
                    key=lambda x: -x[0])
    picked, seen = [], {}
    for s, c in scored:
        if s <= 0:
            break
        if seen.get(c["file"], 0) >= per_file:
            continue
        picked.append(c)
        seen[c["file"]] = seen.get(c["file"], 0) + 1
        if len(picked) >= top_k:
            break
    return picked


def render(chunks):
    return "\n\n".join(f"[{c['file']}]\n{c['text']}" for c in chunks)


def stats():
    return {"files": len({c["file"] for c in CHUNKS}), "chunks": len(CHUNKS)}
