import pytest

from hybridrag.core import Document
from hybridrag.ingest.chunkers import parse_chunker
from hybridrag.text import count_words

TEXT = (
    "# Guide\n\nIntro paragraph one. It has two sentences.\n\n"
    "## Section A\nFirst line after the heading. More text here!\nSame paragraph continues.\n\n"
    "Second paragraph of A.\n\n## Section B\n\n"
    + " ".join(f"Sentence number {i} is here." for i in range(40))
)
DOC = Document("guide", TEXT, "Guide")
SPECS = ["fixed:20:0", "fixed:20:5", "sentence:25:1", "structural:30"]


@pytest.mark.parametrize("spec", SPECS)
def test_chunks_are_exact_slices_with_stable_ids(spec):
    chunks = parse_chunker(spec).split(DOC)
    assert chunks
    for i, c in enumerate(chunks):
        assert c.text == TEXT[c.start : c.end]
        assert c.id == f"guide::{i}" and c.doc_id == "guide" and c.title == "Guide"


def test_fixed_without_overlap_partitions_every_word():
    chunks = parse_chunker("fixed:20:0").split(DOC)
    assert sum(count_words(c.text) for c in chunks) == count_words(TEXT)
    assert all(count_words(c.text) == 20 for c in chunks[:-1])
    assert all(a.end <= b.start for a, b in zip(chunks, chunks[1:]))


def test_fixed_overlap_shares_words_between_neighbours():
    chunks = parse_chunker("fixed:20:5").split(DOC)
    for a, b in zip(chunks, chunks[1:]):
        assert b.start < a.end
        assert count_words(TEXT[b.start : a.end]) == 5


def test_sentence_chunker_never_cuts_a_sentence():
    chunks = parse_chunker("sentence:25:1").split(DOC)
    for c in chunks:
        assert count_words(c.text) <= 25
        assert c.text.rstrip()[-1] in ".!?" or c is chunks[0] or "\n" in c.text
    body = [c for c in chunks if c.text.startswith("Sentence number")]
    assert all(c.text.endswith("is here.") for c in body)


def test_structural_chunker_respects_headings():
    chunks = parse_chunker("structural:30").split(DOC)
    for c in chunks:
        assert c.text.count("\n## ") == 0  # a heading only ever appears at the start of a chunk
    sections = [c.meta.get("section") for c in chunks]
    assert sections[0] == "Guide" and "Section A" in sections and "Section B" in sections
    assert sum(1 for c in chunks if c.meta.get("section") == "Section B") > 1  # long section was split
    assert all(count_words(c.text) <= 30 for c in chunks)


def test_structural_chunker_ignores_comments_inside_code_fences():
    text = (
        "# Deploy\n\nRun the following.\n\n"
        "```shell\n# Cancel this with Ctrl-C\nkubectl apply -f app.yaml\n\n# and watch it\nkubectl get pods -w\n```\n\n"
        "## Verify\n\nCheck the pods are running.\n"
    )
    chunks = parse_chunker("structural:200").split(Document("d", text, "Deploy"))
    assert {c.meta.get("section") for c in chunks} == {"Deploy", "Verify"}  # no section named after a comment
    code = [c for c in chunks if "kubectl apply" in c.text]
    assert len(code) == 1 and "kubectl get pods -w" in code[0].text and code[0].text.rstrip().endswith("```")
    for c in chunks:
        assert text[c.start:c.end] == c.text


def test_bad_specs():
    for spec in ["nope:1", "fixed:10:10", "fixed:a"]:
        with pytest.raises(ValueError):
            parse_chunker(spec)


def test_index_built_by_an_older_chunker_version_is_rebuilt(settings, llm, store):
    import json

    from hybridrag.ingest.index import index_dir, ingest
    from tests.conftest import SAMPLE_CORPUS

    idx = ingest(SAMPLE_CORPUS, "structural:150", settings=settings, llm=llm, store=store)
    assert idx.manifest["chunker_version"] == 2
    path = index_dir(settings, idx.name) / "manifest.json"
    stale = json.loads(path.read_text(encoding="utf-8"))
    stale["chunker_version"] = 1
    stale["created_at"] = "stale"
    path.write_text(json.dumps(stale), encoding="utf-8")
    again = ingest(SAMPLE_CORPUS, "structural:150", settings=settings, llm=llm, store=store)
    assert again.manifest["chunker_version"] == 2 and again.manifest["created_at"] != "stale"
    # an up-to-date index is reused, not rebuilt
    third = ingest(SAMPLE_CORPUS, "structural:150", settings=settings, llm=llm, store=store)
    assert third.manifest["created_at"] == again.manifest["created_at"]
