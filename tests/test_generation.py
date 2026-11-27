import json

from hybridrag.core import Chunk
from hybridrag.eval.judges import AnswerJudge
from hybridrag.generate.generator import (
    Generator,
    build_cited_answer,
    extract_markers,
    normalize_citation_placement,
    strip_markers,
)
from hybridrag.generate.prompts import ABSTAIN
from hybridrag.generate.verify import CitationVerifier, enforce, split_claims
from hybridrag.llm.offline import OfflineLLM

CTX = [
    Chunk("a::0", "a", "The bootstrap token expires 30 minutes after the server starts.", 0, 62, "Install"),
    Chunk("b::0", "b", "Port 8428 serves the HTTP write API and the query API.", 0, 54, "Install"),
]


class ScriptedLLM(OfflineLLM):
    """Returns canned chat replies in order, then falls back to the offline heuristics."""

    def __init__(self, *replies):
        super().__init__()
        self.replies = list(replies)
        self.prompts = []

    def chat(self, messages, **kw):
        self.prompts.append(messages)
        if self.replies:
            r = self.replies.pop(0)
            return r if isinstance(r, str) else json.dumps(r)
        return super().chat(messages, **kw)


def test_marker_parsing():
    assert extract_markers("A [1]. B [2][3]. C [1, 4].") == [1, 2, 3, 1, 4]
    assert strip_markers("A fact [1], and more [2][3].") == "A fact, and more."
    assert normalize_citation_placement("Fact one. [1] Fact two. [2][3]") == "Fact one [1]. Fact two [2][3]."


def test_generator_prompt_contains_numbered_sources_and_resolves_citations():
    llm = ScriptedLLM("The token expires after 30 minutes [1]. Also see [7].")
    ans = Generator(llm).answer("How long is the token valid?", CTX)
    user = llm.prompts[0][1]["content"]
    assert "[1] Install" in user and "[2] Install" in user and CTX[0].text in user
    assert [c.chunk_id for c in ans.citations] == ["a::0"]
    assert ans.citations[0].start == 0 and ans.citations[0].end == 62
    assert ans.invalid_markers == [7] and not ans.abstained


def test_generator_abstains_without_context():
    ans = Generator(OfflineLLM()).answer("anything", [])
    assert ans.abstained and ans.text == ABSTAIN


def test_verifier_flags_unsupported_and_uncited_and_enforce_removes_them():
    draft = build_cited_answer(
        "q",
        "The token expires after 30 minutes [1]. It can be renewed twice [1]. "
        "The default port is 8428 [2]. Everyone loves this database.",
        CTX,
    )
    llm = ScriptedLLM({"verdicts": [
        {"id": 0, "verdict": "supported", "reason": "stated"},
        {"id": 1, "verdict": "unsupported", "reason": "renewal is not mentioned"},
        {"id": 2, "verdict": "Supported", "reason": "stated"},
    ]})
    v = CitationVerifier(llm).verify(draft)
    assert [c.verdict for c in v.claims] == ["supported", "unsupported", "supported", "uncited"]
    assert v.citation_precision == 2 / 3 and v.supported_rate == 2 / 4
    # each claim was shown only the source it cites
    prompt = llm.prompts[0][1]["content"]
    assert prompt.count(CTX[0].text) == 2 and prompt.count(CTX[1].text) == 1

    final = enforce(draft, v)
    assert "renewed" not in final.text and "Everyone" not in final.text
    assert final.text == "The token expires after 30 minutes [1]. The default port is 8428 [2]."
    assert [c.marker for c in final.citations] == [1, 2]


def test_verifier_fails_closed_when_judge_omits_a_claim():
    draft = build_cited_answer("q", "Claim one is here [1]. Claim two is here [2].", CTX)
    v = CitationVerifier(ScriptedLLM({"verdicts": [{"id": 0, "verdict": "supported"}]})).verify(draft)
    assert [c.verdict for c in v.claims] == ["supported", "unsupported"]


def test_enforce_abstains_when_nothing_survives():
    draft = build_cited_answer("q", "The moon is made of cheese [1].", CTX)
    v = CitationVerifier(ScriptedLLM({"verdicts": [{"id": 0, "verdict": "unsupported"}]})).verify(draft)
    final = enforce(draft, v)
    assert final.abstained and final.text == ABSTAIN and final.citations == []


def test_abstention_is_not_verified():
    v = CitationVerifier(ScriptedLLM()).verify(build_cited_answer("q", ABSTAIN, CTX))
    assert v.num_claims == 0 and v.citation_precision is None


def test_split_claims_skips_non_claims():
    assert [m for _, m in split_claims("Yes. The token expires after 30 minutes [1].")] == [[1]]


def test_judge_faithfulness_and_fail_closed_parsing():
    llm = ScriptedLLM({"claims": ["c1", "c2", "c3"]},
                      {"verdicts": [{"id": 0, "supported": True}, {"id": 1, "supported": False}]})
    f = AnswerJudge(llm).faithfulness("some answer [1].", ["ctx"])
    assert f.supported == [True, False, False] and f.score == 1 / 3  # missing verdict counts as unsupported
    assert AnswerJudge(ScriptedLLM()).faithfulness(ABSTAIN, ["ctx"]).score is None


def test_judge_relevance_and_correctness_scales():
    j = AnswerJudge(ScriptedLLM({"score": 5}, {"score": "garbage"}, {"verdict": "partial"}, {"verdict": "??"}))
    assert j.relevance("q", "a") == 1.0
    assert j.relevance("q", "a") == 0.0
    assert j.correctness("q", "a", "gold") == 0.5
    assert j.correctness("q", "a", "gold") == 0.0


def test_rewrite_followup_uses_history_and_fails_open():
    from hybridrag.generate.rewrite import Turn, format_history, rewrite_followup

    llm = OfflineLLM()
    history = [Turn("What is a liveness probe?", "It restarts a container that fails its check [1].")]
    assert rewrite_followup(llm, "And readiness?", []) == "And readiness?"  # no history: untouched
    out = rewrite_followup(llm, "And readiness?", history)
    assert out != "And readiness?" and "liveness probe" in out
    assert "[1]" not in format_history(history)  # citation markers are not sent back to the model

    class Broken(OfflineLLM):
        def chat_json(self, messages, **kw):
            raise ValueError("not JSON")

    class Rambling(OfflineLLM):
        def chat_json(self, messages, **kw):
            return {"question": "x" * 5000}

    assert rewrite_followup(Broken(), "And readiness?", history) == "And readiness?"
    assert rewrite_followup(Rambling(), "And readiness?", history) == "And readiness?"

