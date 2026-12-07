from src.generation.chain import (
    SOURCE_BLOCK_MARKER,
    append_sources_block,
    build_sources_block,
)


def _citation(index, document_id, title, doc_no="校教〔2024〕1号", version="v1", effective="2024-09-01"):
    return {
        "index": index,
        "document_id": document_id,
        "doc_title": title,
        "filename": f"{title}.pdf",
        "doc_no": doc_no,
        "version_label": version,
        "effective_date": effective,
    }


def test_no_citations_returns_empty_block():
    assert build_sources_block([], "回答内容") == ""


def test_lists_only_cited_document():
    citations = [
        _citation(1, 10, "学生手册"),
        _citation(2, 20, "教务管理规定"),
    ]
    block = build_sources_block(citations, "结论见 [2]")
    assert "教务管理规定" in block
    assert "学生手册" not in block


def test_parses_multiple_citation_indices():
    citations = [
        _citation(1, 10, "学生手册"),
        _citation(2, 20, "教务管理规定"),
    ]
    block = build_sources_block(citations, "结论见 [1,2]")
    assert "学生手册" in block
    assert "教务管理规定" in block


def test_deduplicates_same_document():
    citations = [
        _citation(1, 10, "学生手册"),
        _citation(2, 10, "学生手册"),
    ]
    block = build_sources_block(citations, "结论见 [1][2]")
    assert block.count("《学生手册》") == 1


def test_falls_back_to_all_when_answer_has_no_marker():
    citations = [
        _citation(1, 10, "学生手册"),
        _citation(2, 20, "教务管理规定"),
    ]
    block = build_sources_block(citations, "回答没有标注引用编号")
    assert "学生手册" in block
    assert "教务管理规定" in block


def test_missing_fields_use_placeholder():
    citations = [
        _citation(1, 10, "学生手册", doc_no=None, version=None, effective=None),
    ]
    block = build_sources_block(citations, "结论见 [1]")
    assert "文号：未标注" in block
    assert "版本：未标注" in block
    assert "生效日期：未标注" in block


def test_append_is_idempotent():
    citations = [_citation(1, 10, "学生手册")]
    answer = append_sources_block("结论见 [1]", citations)
    assert SOURCE_BLOCK_MARKER in answer
    assert append_sources_block(answer, citations) == answer


def test_multiple_documents_are_numbered():
    citations = [
        _citation(1, 10, "学生手册"),
        _citation(2, 20, "教务管理规定"),
    ]
    block = build_sources_block(citations, "结论见 [1][2]")
    assert "1. 《学生手册》" in block
    assert "2. 《教务管理规定》" in block
