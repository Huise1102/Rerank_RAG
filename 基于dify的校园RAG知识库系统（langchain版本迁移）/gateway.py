"""OpenAI-compatible model gateway for Dify.
- /v1/chat/completions, /v1/completions, /v1/models -> proxied to local vLLM
- /v1/embeddings -> bge-small-zh-v1.5 (sentence-transformers)
- /v1/rerank     -> bge-reranker-v2-m3 (CrossEncoder), Jina/Cohere style
All routes require 'Authorization: Bearer <GATEWAY_API_KEY>'.
"""
import os, asyncio
import httpx
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer, CrossEncoder

R = "/root/autodl-tmp/rag"
API_KEY = os.environ["GATEWAY_API_KEY"]
VLLM = os.environ.get("VLLM_URL", "http://127.0.0.1:8000")
DEVICE = os.environ.get("GW_DEVICE", "cuda")
EMB_NAME, RR_NAME = "bge-small-zh-v1.5", "bge-reranker-v2-m3"

emb = SentenceTransformer(f"{R}/models/{EMB_NAME}", device=DEVICE)
rr = CrossEncoder(f"{R}/models/{RR_NAME}", device=DEVICE, max_length=512)
if DEVICE == "cuda":
    rr.model.half()
import torch
_IDENTITY = torch.nn.Identity()  # raw logits; sigmoid applied below
lock = asyncio.Lock()
app = FastAPI(title="campus-rag model gateway")
client = httpx.AsyncClient(base_url=VLLM, timeout=httpx.Timeout(600, connect=10))


def auth(request: Request):
    if request.headers.get("authorization", "") != f"Bearer {API_KEY}":
        raise HTTPException(401, "invalid api key")


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/v1/models", dependencies=[Depends(auth)])
async def models():
    r = await client.get("/v1/models")
    data = r.json()
    for n in (EMB_NAME, RR_NAME):
        data.setdefault("data", []).append({"id": n, "object": "model", "owned_by": "gateway"})
    return data


async def _proxy(path: str, request: Request):
    body = await request.body()
    headers = {"content-type": "application/json"}
    req = client.build_request("POST", path, content=body, headers=headers)
    resp = await client.send(req, stream=True)
    if "text/event-stream" in resp.headers.get("content-type", ""):
        async def gen():
            try:
                async for chunk in resp.aiter_raw():
                    yield chunk
            finally:
                await resp.aclose()
        return StreamingResponse(gen(), status_code=resp.status_code, media_type="text/event-stream")
    content = await resp.aread()
    await resp.aclose()
    return JSONResponse(content=httpx.Response(200, content=content).json(), status_code=resp.status_code)


@app.post("/v1/chat/completions", dependencies=[Depends(auth)])
async def chat(request: Request):
    return await _proxy("/v1/chat/completions", request)


@app.post("/v1/completions", dependencies=[Depends(auth)])
async def completions(request: Request):
    return await _proxy("/v1/completions", request)


class EmbReq(BaseModel):
    input: str | list[str]
    model: str | None = None
    encoding_format: str | None = None


@app.post("/v1/embeddings", dependencies=[Depends(auth)])
async def embeddings(req: EmbReq):
    texts = [req.input] if isinstance(req.input, str) else req.input
    async with lock:
        vecs = await asyncio.to_thread(emb.encode, texts, batch_size=32, normalize_embeddings=True)
    return {
        "object": "list",
        "model": EMB_NAME,
        "data": [{"object": "embedding", "index": i, "embedding": v.tolist()} for i, v in enumerate(vecs)],
        "usage": {"prompt_tokens": sum(len(t) for t in texts), "total_tokens": sum(len(t) for t in texts)},
    }


class RerankReq(BaseModel):
    query: str
    documents: list[str]
    model: str | None = None
    top_n: int | None = None
    return_documents: bool | None = False


@app.post("/v1/rerank", dependencies=[Depends(auth)])
@app.post("/rerank", dependencies=[Depends(auth)])
async def rerank(req: RerankReq):
    if not req.documents:
        return {"model": RR_NAME, "results": []}
    async with lock:
        scores = await asyncio.to_thread(
            rr.predict, [(req.query, d) for d in req.documents], batch_size=16, activation_fct=_IDENTITY
        )
    import math
    probs = [1 / (1 + math.exp(-float(s))) for s in scores]
    order = sorted(range(len(probs)), key=lambda i: probs[i], reverse=True)
    if req.top_n:
        order = order[: req.top_n]
    results = []
    for i in order:
        item = {"index": i, "relevance_score": probs[i]}
        if req.return_documents:
            item["document"] = {"text": req.documents[i]}
        results.append(item)
    return {"model": RR_NAME, "results": results, "usage": {"total_tokens": 0}}


# ---------------------------------------------------------------- BM25 (original campus index, jieba + rank_bm25)
import json as _json, pickle, jieba, numpy as np
from rank_bm25 import BM25Okapi
jieba.setLogLevel(20)
KB_IDS = {"学生管理规定": 3, "综合类文件汇编": 4, "3": 3, "4": 4}
META_KEYS = ["doc_title", "doc_no", "version_label", "effective_date", "article_no", "page", "page_end",
             "document_id", "version_id", "chunk_id", "section_title", "section_doc_no", "table_caption",
             "department_name", "visibility"]
PARENT_SEP = "\n===父块===\n"
MAX_CHARS = 1900  # keep identical to dify迁移/segments.py
_bm25 = {}


def _tok(text: str):
    t = [x.strip().lower() for x in jieba.cut_for_search(text or "")]
    t = [x for x in t if x]
    return t or list((text or "").lower())


def _bm25_index(kb: int):
    if kb not in _bm25:
        with open(f"{R}/project/indexes/bm25/kb_{kb}.pkl", "rb") as fh:
            docs = [d for d in pickle.load(fh) if d.metadata.get("lifecycle_status") == "published"]
        _bm25[kb] = (docs, BM25Okapi([_tok(d.page_content) for d in docs]))
    return _bm25[kb]


def _segment(doc) -> str:
    m = doc.metadata
    meta = {k: m[k] for k in META_KEYS if m.get(k) not in (None, "", 0) or k == "page"}
    text = (doc.page_content or "").strip()
    parent = str(m.get("parent_text") or "").strip()
    content = _json.dumps(meta, ensure_ascii=False, separators=(",", ":")) + "\n" + text
    if parent and text not in parent:
        room = MAX_CHARS - len(content) - len(PARENT_SEP)
        if room > 80:
            content += PARENT_SEP + parent[:room]
    return content


class Bm25Req(BaseModel):
    kb: str | int
    query: str
    top_k: int = 50


@app.post("/v1/bm25", dependencies=[Depends(auth)])
async def bm25(req: Bm25Req):
    kb = KB_IDS.get(str(req.kb))
    if kb is None:
        raise HTTPException(400, f"unknown kb {req.kb}")

    def run():
        docs, idx = _bm25_index(kb)
        scores = np.asarray(idx.get_scores(_tok(req.query)), dtype=np.float64)
        cand = np.flatnonzero(scores > 0)
        top = cand[np.argsort(-scores[cand])[: req.top_k]]
        return [{"chunk_id": docs[int(i)].metadata.get("chunk_id"), "score": float(scores[int(i)]),
                 "content": _segment(docs[int(i)])} for i in top]

    return {"kb": kb, "results": await asyncio.to_thread(run)}

# ---------------------------------------------------------------- hybrid: vector(from Dify) ‖ BM25 → RRF → [post] → rerank
import re as _re
_norm = lambda t: _re.sub(r"\s+", "", t or "")
_text_maps = {}


def _text_map(kb: int):
    if kb not in _text_maps:
        docs, _ = _bm25_index(kb)
        _text_maps[kb] = {_norm(d.page_content): d for d in docs}
    return _text_maps[kb]


_post_ready = {}


def _ensure_src():
    import sys as _sys, os as _os
    p = f"{R}/project/backend"
    if p not in _sys.path:
        _sys.path.insert(0, p)
        _os.environ.setdefault("EMBEDDING_MODEL", f"{R}/models/{EMB_NAME}")
        _os.environ.setdefault("EMBEDDING_DEVICE", DEVICE)


def _build_scope(role: str = "admin", department_id: int | None = None, now: str | None = None):
    _ensure_src()
    from datetime import datetime, timezone
    from src.retrieval.scope import DEPARTMENT_ROLES, RetrievalScope

    role_norm = (role or "student").strip().lower()
    if now:
        dt = datetime.fromisoformat(now.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    else:
        dt = datetime.now(timezone.utc).replace(tzinfo=None)
    allow_dept = role_norm == "admin" or (role_norm in DEPARTMENT_ROLES and department_id is not None)
    return RetrievalScope(
        user_id=None,
        role=role_norm,
        department_id=department_id,
        now=dt,
        allow_public=True,
        allow_department=allow_dept,
    )


def _post_chain(kb: int, docs, query: str, scope):
    """Step 2 + B1: reuse the original project's CanonicalizeRetriever + PinpointRetriever with caller scope."""
    _ensure_src()
    from langchain_core.retrievers import BaseRetriever
    from src.retrieval.canonical import CanonicalizeRetriever
    from src.retrieval.pinpoint import PinpointRetriever

    class _Static(BaseRetriever):
        items: list = []

        def _get_relevant_documents(self, q, *, run_manager):
            return list(self.items)

    chain = PinpointRetriever(inner=CanonicalizeRetriever(inner=_Static(items=docs), kb_id=kb), kb_id=kb, scope=scope)
    return chain.invoke(query)


class _CE:
    def score(self, pairs):
        return [float(x) for x in rr.predict(pairs, batch_size=16)]


class HybridReq(BaseModel):
    kb: str | int
    query: str
    vector: list[str] = []
    bm25_k: int = 50
    rrf_k: int = 60
    keep: int = 12
    top_n: int = 5
    post: bool = False
    role: str = "admin"
    department_id: int | None = None
    now: str | None = None


@app.post("/v1/bm25/reload", dependencies=[Depends(auth)])
async def bm25_reload(kb: int | None = None):
    if kb is None:
        _bm25.clear()
        _text_maps.clear()
    else:
        _bm25.pop(kb, None)
        _text_maps.pop(kb, None)
    return {"reloaded": kb or "all"}


@app.post("/v1/hybrid", dependencies=[Depends(auth)])
async def hybrid(req: HybridReq):
    kb = KB_IDS.get(str(req.kb))
    if kb is None:
        raise HTTPException(400, f"unknown kb {req.kb}")

    def run():
        _ensure_src()
        from src.retrieval.scope import metadata_allowed

        scope = _build_scope(req.role, req.department_id, req.now)
        docs, idx = _bm25_index(kb)
        tmap = _text_map(kb)
        vec_docs, miss = [], 0
        for t in req.vector:
            d = tmap.get(_norm(t))
            if d is None:
                miss += 1
                continue
            if not metadata_allowed(d.metadata or {}, scope):
                continue
            vec_docs.append(d)
        s = np.asarray(idx.get_scores(_tok(req.query)), dtype=np.float64)
        allowed_mask = np.array([metadata_allowed(d.metadata or {}, scope) for d in docs], dtype=bool)
        s = np.where(allowed_mask, s, -np.inf)
        cand = np.flatnonzero(np.isfinite(s) & (s > 0))
        bm_docs = [docs[int(i)] for i in cand[np.argsort(-s[cand])[: req.bm25_k]]]
        score, store = {}, {}
        for lst in (vec_docs, bm_docs):
            for rank, d in enumerate(lst, start=1):
                k = d.metadata.get("chunk_id")
                score[k] = score.get(k, 0.0) + 0.5 / (rank + req.rrf_k)
                store.setdefault(k, d)
        fused = [store[k] for k in sorted(score, key=score.get, reverse=True)[: req.keep]]
        if req.post and fused:
            from src.retrieval.rerank import MetadataBoostReranker
            fused = _post_chain(kb, fused, req.query, scope)
            fused = [d for d in fused if metadata_allowed(d.metadata or {}, scope)]
            top = list(MetadataBoostReranker(model=_CE(), top_n=req.top_n).compress_documents(fused, req.query))
            scored = [(d, None) for d in top]
        else:
            ps = rr.predict([(req.query, d.page_content) for d in fused], batch_size=16) if fused else []
            order = sorted(range(len(fused)), key=lambda i: float(ps[i]), reverse=True)[: req.top_n]
            scored = [(fused[i], float(ps[i])) for i in order]
        scored = [(d, sc) for d, sc in scored if metadata_allowed(d.metadata or {}, scope)]
        return {
            "kb": kb,
            "scope": scope.description,
            "vector_in": len(req.vector),
            "vector_allowed": len(vec_docs),
            "vector_unmatched": miss,
            "bm25": len(bm_docs),
            "fused": len(fused),
            "results": [
                {"content": _segment(d), "metadata": {"score": sc, "pinned": bool(d.metadata.get("retrieval_pin"))}}
                for d, sc in scored
            ],
        }

    async with lock:
        return await asyncio.to_thread(run)