"""Citation verification: is each cited claim actually supported by the chunk it cites?

Generation with citations only makes an answer *look* grounded. A model can attach [2]
to a sentence that source 2 does not support. This module checks, per sentence:

    sentence  ->  the sources it cites  ->  LLM entailment verdict

and yields three failure types you can count and act on:
    unsupported   cited, but the cited text does not back the claim
    uncited       a factual sentence with no citation at all
    invalid       cites a source number that was never provided

`enforce()` then removes what failed, so the final answer only contains sentences that
survived verification (or abstains if nothing did).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hybridrag.generate.generator import CitedAnswer, build_cited_answer, extract_markers, strip_markers
from hybridrag.generate.prompts import ABSTAIN, VERIFY_SYSTEM
from hybridrag.llm.base import LLM
from hybridrag.text import content_tokens, sentence_spans

VERDICTS = ("supported", "partial", "unsupported", "uncited")


@dataclass
class ClaimCheck:
    id: int
    sentence: str  # as written in the answer, with markers
    claim: str  # the sentence without markers
    markers: list[int]
    verdict: str  # supported | partial | unsupported | uncited
    reason: str = ""


@dataclass
class Verification:
    claims: list[ClaimCheck] = field(default_factory=list)

    def _n(self, verdict: str) -> int:
        return sum(1 for c in self.claims if c.verdict == verdict)

    @property
    def num_claims(self) -> int:
        return len(self.claims)

    @property
    def citation_precision(self) -> float | None:
        """Of the claims that carry a citation, the fraction fully supported by it."""
        cited = [c for c in self.claims if c.verdict != "uncited"]
        return (sum(1 for c in cited if c.verdict == "supported") / len(cited)) if cited else None

    @property
    def supported_rate(self) -> float | None:
        """Of all factual claims, the fraction that are cited AND fully supported."""
        return (self._n("supported") / len(self.claims)) if self.claims else None

    def summary(self) -> dict:
        return {
            "num_claims": self.num_claims,
            **{v: self._n(v) for v in VERDICTS},
            "citation_precision": self.citation_precision,
            "supported_rate": self.supported_rate,
        }


def split_claims(answer_text: str) -> list[tuple[str, list[int]]]:
    """Sentences of the answer that make a factual claim, with their citation markers."""
    out = []
    for s, e in sentence_spans(answer_text):
        sent = answer_text[s:e]
        if len(content_tokens(strip_markers(sent))) < 2:  # "Yes." / stray punctuation
            continue
        out.append((sent, extract_markers(sent)))
    return out


class CitationVerifier:
    def __init__(self, llm: LLM, model: str | None = None):
        self.llm = llm
        self.model = model

    def verify(self, answer: CitedAnswer) -> Verification:
        if answer.abstained:
            return Verification()
        n_ctx = len(answer.contexts)
        checks: list[ClaimCheck] = []
        to_judge: list[dict] = []
        for i, (sent, markers) in enumerate(split_claims(answer.text)):
            valid = [m for m in dict.fromkeys(markers) if 1 <= m <= n_ctx]
            claim = strip_markers(sent)
            if not valid:
                reason = "cites a source that was not provided" if markers else "no citation"
                checks.append(ClaimCheck(i, sent, claim, markers, "uncited", reason))
                continue
            checks.append(ClaimCheck(i, sent, claim, valid, "unsupported", "not judged"))
            to_judge.append({"id": i, "text": claim, "sources": [answer.contexts[m - 1].text for m in valid]})

        if to_judge:
            # One LLM call for all claims of an answer keeps verification to +1 call per query.
            blocks = []
            for c in to_judge:
                src = "\n---\n".join(c["sources"])
                blocks.append(f"Claim id {c['id']}: {c['text']}\nCited source text:\n{src}")
            reply = self.llm.chat_json(
                [
                    {"role": "system", "content": VERIFY_SYSTEM},
                    {"role": "user", "content": "\n\n=====\n\n".join(blocks)},
                ],
                model=self.model,
                temperature=0.0,
                meta={"task": "verify_citations", "claims": to_judge},
            )
            by_id = {}
            for v in (reply.get("verdicts") if isinstance(reply, dict) else None) or []:
                try:
                    by_id[int(v["id"])] = v
                except (KeyError, TypeError, ValueError):
                    continue
            for chk in checks:
                v = by_id.get(chk.id)
                if chk.verdict == "uncited" or v is None:
                    continue  # a claim the judge skipped stays "unsupported": fail closed
                verdict = str(v.get("verdict", "")).lower()
                chk.verdict = verdict if verdict in ("supported", "partial", "unsupported") else "unsupported"
                chk.reason = str(v.get("reason", ""))
        return Verification(checks)


def enforce(answer: CitedAnswer, verification: Verification, keep_partial: bool = False) -> CitedAnswer:
    """Return an answer containing only sentences that passed verification.

    Trade-off, stated plainly: this buys precision (no unsupported sentences reach the
    user) at the cost of recall (a correct-but-badly-cited sentence is dropped too) and
    can produce an abstention. Whether that is right depends on the product; the eval
    harness reports faithfulness and answer relevance for both modes so you can see it.
    """
    if answer.abstained:
        return answer
    keep = {"supported", "partial"} if keep_partial else {"supported"}
    kept = [c.sentence.strip() for c in verification.claims if c.verdict in keep]
    if not kept:
        return CitedAnswer(answer.question, ABSTAIN, [], answer.contexts, abstained=True)
    return build_cited_answer(answer.question, " ".join(kept), answer.contexts)
