"""Step 5: load the original campus-RAG chunks into the two Dify datasets, 1 chunk = 1 segment.

Run after the openai_api_compatible provider has bge-small-zh-v1.5 (embedding) and
bge-reranker-v2-m3 (rerank) registered.  Usage:
    python load_segments.py            # load both KBs
    python load_segments.py --dry-run  # only print stats
Env: DIFY_EMAIL / DIFY_PW (console login).  One Dify document per original source document.
"""
import json, sys, time, pathlib, collections
HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, r"C:\Users\98429\.gemini\antigravity\brain\96c2f092-e100-4267-b889-15052768ca54\scratch")
from segments import to_segment  # noqa: E402

SEP = "\n\n#####SEG#####\n\n"
PROVIDER = "langgenius/openai_api_compatible/openai_api_compatible"
EMBED, RERANK = "bge-small-zh-v1.5", "bge-reranker-v2-m3"
RETRIEVAL = {
    "search_method": "hybrid_search",
    "reranking_enable": True,
    "reranking_mode": "reranking_model",
    "reranking_model": {"reranking_provider_name": PROVIDER, "reranking_model_name": RERANK},
    "top_k": 5,
    "score_threshold_enabled": False,
    "score_threshold": None,
}


def build_docs(rows):
    """Group chunks by source document, keep original order, only published ones."""
    groups = collections.OrderedDict()
    for r in sorted(rows, key=lambda r: (r["meta"].get("document_id", 0), r["meta"].get("chunk_index", 0))):
        m = r["meta"]
        if m.get("lifecycle_status") != "published":
            continue
        groups.setdefault((m.get("document_id"), m.get("doc_title")), []).append(to_segment(r)["content"])
    return groups


def main():
    dry = "--dry-run" in sys.argv
    data = json.loads((HERE / "data" / "kb_export.json").read_text(encoding="utf-8"))
    state_p = pathlib.Path(r"C:\Users\98429\.gemini\antigravity\brain\96c2f092-e100-4267-b889-15052768ca54\scratch\dify_state.json")
    state = json.loads(state_p.read_text(encoding="utf-8"))
    if not dry:
        from dify import login, api
        login()
    for kb in ("3", "4"):
        ds = state[f"dataset_kb{kb}"]
        groups = build_docs(data[kb])
        print(f"KB{kb} -> dataset {ds}: {len(groups)} docs, {sum(len(v) for v in groups.values())} segments, "
              f"max len {max(len(s) for v in groups.values() for s in v)}")
        if dry:
            continue
        for (doc_id, title), segs in groups.items():
            body = {
                "data_source": {"type": "upload_file", "info_list": {"data_source_type": "upload_file"}},
                "indexing_technique": "high_quality",
                "doc_form": "text_model",
                "doc_language": "Chinese Simplified",
                "embedding_model": EMBED,
                "embedding_model_provider": PROVIDER,
                "retrieval_model": RETRIEVAL,
                "process_rule": {"mode": "custom", "rules": {
                    "pre_processing_rules": [{"id": "remove_extra_spaces", "enabled": False},
                                             {"id": "remove_urls_emails", "enabled": False}],
                    "segmentation": {"separator": SEP.strip("\n"), "max_tokens": 4000, "chunk_overlap": 0}}},
            }
            # text documents go through the file-upload route: upload a .txt then create the document
            from dify import S, BASE
            fname = f"{title}.txt"
            up = S.post(f"{BASE}/console/api/files/upload?source=datasets",
                        files={"file": (fname, SEP.join(segs).encode("utf-8"), "text/plain")}, timeout=120)
            up.raise_for_status()
            body["data_source"]["info_list"]["file_info_list"] = {"file_ids": [up.json()["id"]]}
            c, b = api("POST", f"/datasets/{ds}/documents", json=body, timeout=120)
            print("  create", title, c, (json.dumps(b, ensure_ascii=False)[:200] if c >= 300 else "ok"))
        # wait for indexing
        for _ in range(120):
            c, b = api("GET", f"/datasets/{ds}/documents?page=1&limit=100")
            st = collections.Counter(d.get("indexing_status") for d in b.get("data", []))
            print("  indexing", dict(st))
            if set(st) <= {"completed", "error", "paused"}:
                break
            time.sleep(5)
        c, b = api("GET", f"/datasets/{ds}")
        print("  dataset segments:", b.get("total_segments") or b.get("word_count"), "docs:", b.get("document_count"))


if __name__ == "__main__":
    main()
