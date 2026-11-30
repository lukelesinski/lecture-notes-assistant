"""Track 1: summary notes, contextual concepts, and recall questions with evidence.

All answers use transcript text. Question templates are rules, not generated facts.
Word timestamps are used only when their text aligns; otherwise links use segments.
"""

import re


def sentence_ranges(text):
    # Split at terminal punctuation followed by whitespace, retaining source offsets.
    ranges, start = [], 0
    for boundary in re.finditer(r"(?<=[.!?])\s+", text):
        stop = boundary.start()
        if text[start:stop].strip():
            ranges.append({"text": text[start:stop], "offset": start, "length": stop - start})
        start = boundary.end()
    if text[start:].strip():
        ranges.append({"text": text[start:], "offset": start, "length": len(text) - start})
    return ranges


def segment_ranges(transcript, segments):
    ranges, cursor = [], 0
    for index, segment in enumerate(segments):
        text = segment.get("text", "")
        start = transcript.find(text, cursor) if text else -1
        if start < 0:
            continue
        cursor = start + len(text)
        words, word_cursor = [], 0
        for word in segment.get("words", []):
            token = word.get("word", "")
            if not token:
                continue
            match = re.search(r"(?<!\w)" + re.escape(token) + r"(?!\w)", text[word_cursor:], re.I)
            if not match:
                continue
            left, right = word_cursor + match.start(), word_cursor + match.end()
            word_cursor = right
            words.append({"start_char": start + left, "end_char": start + right,
                          "start_seconds": word.get("offset"),
                          "end_seconds": (word.get("offset", 0) + word.get("duration", 0))})
        ranges.append({"id": index, "text": text, "start_char": start, "end_char": cursor,
                       "offset": segment.get("offset"), "duration": segment.get("duration", 0),
                       "aligned_words": words})
    return ranges


def source_reference(transcript, start, length, segments):
    end = start + length
    matches = [segment for segment in segments
               if segment["start_char"] < end and segment["end_char"] > start]
    source = {"start_char": start, "end_char": end, "excerpt": transcript[start:end],
              "segment_ids": [segment["id"] for segment in matches],
              "start_seconds": None, "end_seconds": None, "timing_precision": "unavailable"}
    words = [word for segment in matches for word in segment["aligned_words"]
             if word["start_char"] < end and word["end_char"] > start
             and isinstance(word["start_seconds"], (float, int))]
    if (words and words[0]["start_char"] - start <= 3
            and end - words[-1]["end_char"] <= 3
            and len(words) >= .6 * max(1, len(transcript[start:end].split()))):
        source.update(start_seconds=round(words[0]["start_seconds"], 3),
                      end_seconds=round(words[-1]["end_seconds"], 3), timing_precision="word")
    elif matches and isinstance(matches[0]["offset"], (float, int)):
        source.update(start_seconds=matches[0]["offset"],
                      end_seconds=matches[-1]["offset"] + matches[-1]["duration"], timing_precision="segment")
    return source


def definition_for(term, sentence):
    pattern = (r"^(?:an? |the )?" + re.escape(term) +
               r"\s+(is|are|means|refers to|represents|describes|involves)\s+(.+)$")
    match = re.match(pattern, sentence, re.I)
    if match:
        return match.group(1).lower(), match.group(2)
    return None


def make_source_study_guide(transcript, key_terms, summary, segments):
    ranges = sentence_ranges(transcript)
    mapped_segments = segment_ranges(transcript, segments)

    def evidence(sentence):
        return source_reference(transcript, sentence["offset"], sentence["length"], mapped_segments)

    # Short-input notes are explicitly limited source excerpts, not Azure summaries.
    selected = summary["sentences"] if summary["status"] == "ready" else ranges[:2]
    note_items = [{"text": item["text"], "source": evidence(item)} for item in selected]

    ignored = {"today", "lecture", "example", "examples", "researcher", "researchers",
               "student", "students", "individuals", "one"}
    concepts, seen = [], set()
    for term_index, term in enumerate(key_terms):
        normalized = term.strip().casefold()
        if (normalized in seen or normalized in ignored or len(normalized) < 3
                or not re.search(r"[a-zA-Z]", term)
                or re.match(r"^(many|some|each|their|these|those)\s", normalized)):
            continue
        seen.add(normalized)
        candidates = [item for item in ranges
                      if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", item["text"], re.I)]
        if not candidates:
            continue

        def score(item):
            text = item["text"]
            return (20 * bool(definition_for(term, text))
                    + 10 * bool(re.match(r"^(?:in |an? |the )?" + re.escape(term) + r"\b", text, re.I))
                    + 5 * (item["text"] in [note["text"] for note in note_items])
                    - 20 * bool(re.search(r"\b(today|discussing|talk about)\b", text, re.I)))

        chosen = max(candidates, key=score)
        definition = definition_for(term, chosen["text"])
        procedural = bool(re.search(r"\b(select|choose|calculate|compute|estimate|use)\s+(?:an? |the )?" + re.escape(term) + r"\b", chosen["text"], re.I))
        concept_score = (score(chosen) - 5 * (chosen["text"] in [note["text"] for note in note_items])
                         + 8 * procedural + min(len(term.split()), 3) + 4 / (term_index + 1))
        concepts.append({"term": term.strip(), "definition": definition[1] if definition else None,
                         "source_excerpt": chosen["text"], "source": evidence(chosen),
                         "_score": concept_score})
    concepts.sort(key=lambda item: -item["_score"])
    glossary = [{k: v for k, v in item.items() if k != "_score"} for item in concepts[:6]]

    candidates = []
    for item in ranges:
        text = item["text"]
        matching = [entry for entry in glossary if re.search(
            r"(?<!\w)" + re.escape(entry["term"]) + r"(?!\w)", text, re.I)]
        # Definition questions use a clear subject and a transcript-supported answer.
        for entry in matching:
            definition = definition_for(entry["term"], text)
            if definition:
                verb, answer = definition
                stems = {"is": "What is", "are": "What are", "means": "What does",
                         "refers to": "What does", "represents": "What does",
                         "describes": "What does", "involves": "What does"}
                endings = {"means": " mean", "refers to": " refer to", "represents": " represent",
                           "describes": " describe", "involves": " involve"}
                question = f"{stems[verb]} {entry['term']}{endings.get(verb, '')}?"
                candidates.append((0, "definition", item, question, answer))
                break
        # Conditions and causes produce targeted questions rather than blanking nouns.
        conditional = re.match(r"^(.+?)\s+(can\s+)?(improve|increase|reduce|decrease)(.+?)\s+(when|because)\s+(.+)$", text, re.I)
        if conditional:
            subject, auxiliary, verb, object_, relation, reason = conditional.groups()
            stem = "When" if relation.lower() == "when" else "Why"
            question = f"{stem} {'can' if auxiliary else 'does'} {subject[0].lower() + subject[1:]} {verb}{object_}?"
            candidates.append((1, "explanation", item, question, reason))
        process = re.match(r"^In (.+?),\s+(.+?)\s+(is|are)\s+(.+)$", text, re.I)
        if process:
            topic, subject, _, predicate = process.groups()
            candidates.append((2, "process", item, f"What happens to {subject} in {topic}?", f"{subject[0].upper() + subject[1:]} {process.group(3)} {predicate}"))
        if matching and not re.search(r"\b(today|discussing|talk about)\b", text, re.I):
            term = matching[0]["term"]
            candidates.append((4, "recall", item, f"How does the lecture describe {term}?", text))

    quiz, used_sentences, used_kinds = [], set(), set()
    for priority, kind, item, question, answer in sorted(candidates, key=lambda item: item[0]):
        if item["offset"] in used_sentences or (kind in used_kinds and len(used_kinds) < 3):
            continue
        used_sentences.add(item["offset"])
        used_kinds.add(kind)
        quiz.append({"question": question, "answer": answer, "kind": kind,
                     "source_excerpt": item["text"], "source": evidence(item)})
        if len(quiz) == 3:
            break

    # If a lecture supports only one question type, still return distinct supported items.
    if len(quiz) < 3:
        for _, kind, item, question, answer in sorted(candidates, key=lambda item: item[0]):
            if item["offset"] not in used_sentences:
                used_sentences.add(item["offset"])
                quiz.append({"question": question, "answer": answer, "kind": kind,
                             "source_excerpt": item["text"], "source": evidence(item)})
            if len(quiz) == 3:
                break

    references = [item["source"] for item in note_items + glossary + quiz]
    return {"notes": [item["text"] for item in note_items], "note_items": note_items,
            "glossary": glossary, "quiz": quiz, "summary": summary,
            "quiz_status": "ready" if len(quiz) == 3 else "insufficient_distinct_source_sentences",
            "source_segments": [{k: v for k, v in item.items() if k != "aligned_words"} for item in mapped_segments],
            "source_link_count": sum(ref["start_seconds"] is not None for ref in references),
            "method": "azure_extractive_summary_with_source_links_and_grounded_recall_questions",
            "limitations": "Notes retain the lecture's wording. Definitions are extracted only when explicitly stated; other entries show context. Questions use rules and source answers. Audio links use word timestamps when aligned, otherwise the containing speech segment."}
