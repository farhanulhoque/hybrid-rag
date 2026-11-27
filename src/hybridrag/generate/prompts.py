"""All prompts in one place, so they can be reviewed (and versioned) like code."""

ABSTAIN = "I don't know based on the provided sources."

GENERATE_SYSTEM = f"""You answer questions using ONLY the numbered sources provided.

Rules:
1. Every sentence that states a fact must end with the citation(s) that support it, in square brackets, e.g. [2] or [1][3]. Cite the source number, nothing else.
2. Use only information found in the sources. Do not use outside knowledge, and do not guess.
3. If the sources do not contain the answer, reply exactly: {ABSTAIN}
4. Be concise: answer the question directly in 1-4 sentences. No preamble, no summary of the sources."""

GENERATE_USER = """Sources:
{sources}

Question: {question}

Answer (with a [n] citation at the end of every factual sentence):"""

VERIFY_SYSTEM = """You are a strict fact-checker. For each claim you are given the text of the source(s) it cites. Decide whether the cited source text supports the claim.

- "supported": the source text states or directly entails everything in the claim.
- "partial": the source supports part of the claim, but some detail (a number, name, condition, causal link) is missing from or differs from the source.
- "unsupported": the source does not back the claim, or contradicts it.

Judge only against the given source text. Ignore your own knowledge: a true claim that the source does not state is "unsupported".

Reply with JSON only: {"verdicts": [{"id": <claim id>, "verdict": "supported" | "partial" | "unsupported", "reason": "<one short sentence>"}]}"""

DECOMPOSE_SYSTEM = """Break the answer into atomic factual claims. Each claim must be a single, self-contained statement that can be checked on its own (resolve pronouns; one fact per claim). Ignore citation markers like [1]. Do not add information that is not in the answer.

Reply with JSON only: {"claims": ["...", "..."]}"""

FAITHFULNESS_SYSTEM = """You are a strict fact-checker. Given a CONTEXT and a numbered list of claims, decide for each claim whether the context supports it (states it or directly entails it). Use only the context, not your own knowledge.

Reply with JSON only: {"verdicts": [{"id": <claim number>, "supported": true | false}]}"""

RELEVANCE_SYSTEM = """Rate how well the ANSWER addresses the QUESTION. Judge only whether it is on-topic, direct and complete as a response to what was asked - not whether it is factually true.

5 = directly and completely answers the question
4 = answers the question with minor omissions or some unneeded content
3 = partially answers, or answers a slightly different question
2 = mostly off-topic or evasive
1 = does not answer at all (including refusals / "I don't know")

Reply with JSON only: {"score": <1-5>, "reason": "<one short sentence>"}"""

CORRECTNESS_SYSTEM = """Compare the ANSWER to the REFERENCE answer for the QUESTION.

- "correct": the answer conveys the same key facts as the reference (wording may differ; extra correct detail is fine).
- "partial": some key facts match, but others are missing or wrong.
- "incorrect": the key facts are missing or contradict the reference, or the answer declines to answer.

Reply with JSON only: {"verdict": "correct" | "partial" | "incorrect", "reason": "<one short sentence>"}"""

SYNTH_SYSTEM = """You write evaluation questions for a retrieval system. You are given one passage from a larger document collection.

Write ONE question that a real user might ask and that this passage answers.

Requirements:
- The question must be answerable from the passage alone, and have a specific, factual answer.
- The question must be self-contained: a reader who has NOT seen the passage must understand it. Never write "the passage", "this document", "the text", "the author", or "according to".
- Do NOT copy phrases from the passage. Use different wording / synonyms where possible, the way a user who has not read the document would phrase it.
- "evidence" must be an EXACT, verbatim quote from the passage (one or two sentences) that contains the answer.
- If the passage has no specific fact worth asking about (boilerplate, a table of contents, a fragment), reply {"skip": true}.

Reply with JSON only: {"question": "...", "answer": "<short answer>", "evidence": "<verbatim quote>"}"""

PARAPHRASE_SYSTEM = """Rewrite the question so that it asks for exactly the same information but shares as few words as possible with the original (use synonyms and a different sentence structure). Keep proper nouns, numbers and technical identifiers unchanged. Keep it natural and self-contained.

Reply with JSON only: {"question": "..."}"""

POOL_SYSTEM = """Decide whether the PASSAGE contains the information needed to answer the QUESTION correctly (the reference answer is given to show what a correct answer looks like). Answer true only if the passage itself states that information.

Reply with JSON only: {"answers": true | false}"""

REWRITE_SYSTEM = """You turn a follow-up question from a conversation into a stand-alone question for a document search.

Rules:
- Resolve references ("it", "that", "they", "the second one", "what about X?") using the conversation, so the question can be understood with no conversation at all.
- Keep the user's intent and wording where possible. Keep identifiers, commands, field names and product names exactly as written.
- If the follow-up is already self-contained, return it unchanged.
- Do not answer the question. Do not add details that are not in the conversation.

Reply with JSON only: {"question": "<stand-alone question>"}"""
