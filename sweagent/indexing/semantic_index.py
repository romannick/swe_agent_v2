from pathlib import Path
from collections import Counter
import json, math, re
from .repo_tree import should_skip, is_text_candidate
TOKEN_RE = re.compile('[A-Za-z_][A-Za-z0-9_]{1,}')

def tokenize(text):
    return [t.lower() for t in TOKEN_RE.findall(text)]

def chunk_text(text, size, overlap):
    if len(text) <= size:
        return [text]
    chunks = []
    i = 0
    step = max(1, size - overlap)
    while i < len(text):
        chunks.append(text[i:i + size])
        i += step
    return chunks

def vector(text):
    c = Counter(tokenize(text))
    norm = math.sqrt(sum((v * v for v in c.values()))) or 1.0
    return {k: v / norm for k, v in c.items()}

def cosine(a, b):
    if len(a) > len(b):
        a, b = (b, a)
    return sum((v * b.get(k, 0.0) for k, v in a.items()))

def build_semantic_index(root, chunk_size=1200, chunk_overlap=150):
    root = Path(root)
    chunks = []
    for p in sorted(root.rglob('*')):
        if should_skip(p) or not p.is_file() or (not is_text_candidate(p)):
            continue
        try:
            text = p.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            continue
        for i, ch in enumerate(chunk_text(text, chunk_size, chunk_overlap)):
            chunks.append({'path': str(p.relative_to(root)).replace('\\', '/'), 'chunk_id': i, 'text': ch[:chunk_size], 'vector': vector(ch)})
    return {'provider': 'local-token-vector', 'chunks': chunks}

def save_semantic_index(index, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(index, ensure_ascii=False), encoding='utf-8')

def load_semantic_index(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def semantic_search(index, query, top_k=8):
    q = vector(query)
    scored = []
    for ch in index.get('chunks', []):
        score = cosine(q, ch.get('vector', {}))
        if score > 0:
            scored.append({'score': score, 'path': ch['path'], 'chunk_id': ch['chunk_id'], 'preview': ch['text'][:600]})
    return sorted(scored, key=lambda x: x['score'], reverse=True)[:top_k]
