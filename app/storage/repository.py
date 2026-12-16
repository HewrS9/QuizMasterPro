from __future__ import annotations

from collections import deque
import csv
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
from typing import Any

from app.models.entities import (
    AppSettings,
    Choice,
    ExamResult,
    ExamSession,
    Question,
    Quiz,
    new_id,
    now_iso,
)


class QuizFormatError(Exception):
    """Raised when an imported quiz file has invalid syntax or missing required fields."""


class QuizFileCodec:
    """
    Codec for importing and exporting Quiz objects across TXT, JSON, and CSV formats.
    """

    QUESTION_HEADER_RE = re.compile(
        r"^(?:Q(?:UESTION)?\s*\d*\s*[:\.\)]|\d+[\)\.])\s*(.*)$", re.IGNORECASE
    )
    CHOICE_LINE_RE = re.compile(r"^[\(\[]?([A-H])[\)\]\.]\s*(.*)$", re.IGNORECASE)
    ANSWER_LINE_RE = re.compile(
        r"^(?:CORRECT\s+)?ANS(?:WER)?S?\s*[:\-]\s*(.+)$", re.IGNORECASE
    )
    QUESTION_BREAKER_RE = re.compile(r"\{QB\}", re.IGNORECASE)

    @classmethod
    def _read_text_with_fallback(cls, file_path: Path) -> str:
        raw_bytes = file_path.read_bytes()
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                return raw_bytes.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw_bytes.decode("utf-8", errors="replace")

    @classmethod
    def parse_txt_content(
        cls, raw_text: str, title: str = "Imported Quiz", source_name: str = "text"
    ) -> Quiz:
        raw_text = raw_text.replace("\r\n", "\n").replace("\r", "\n")

        lines = raw_text.split("\n")
        blocks: list[list[str]] = []
        current_block: list[str] = []
        saw_answer_in_block = False

        for line in lines:
            if cls.QUESTION_BREAKER_RE.search(line):
                segments = cls.QUESTION_BREAKER_RE.split(line)
                for seg_idx, seg in enumerate(segments):
                    if seg.strip():
                        current_block.append(seg.rstrip())
                    if seg_idx < len(segments) - 1:
                        if any(l.strip() for l in current_block):
                            blocks.append(current_block)
                        current_block = []
                        saw_answer_in_block = False
                continue

            stripped = line.strip()
            if (
                saw_answer_in_block
                and stripped
                and cls.QUESTION_HEADER_RE.match(stripped)
            ):
                if any(l.strip() for l in current_block):
                    blocks.append(current_block)
                current_block = [line]
                saw_answer_in_block = False
                continue

            if stripped and cls.ANSWER_LINE_RE.match(stripped):
                saw_answer_in_block = True

            current_block.append(line)

        if any(l.strip() for l in current_block):
            blocks.append(current_block)

        if not blocks:
            raise QuizFormatError(
                "No valid question blocks found. Format questions with Q:, A), B), and ANSWER:."
            )

        questions: list[Question] = []
        for idx, block_lines in enumerate(blocks, start=1):
            questions.append(cls._parse_txt_block(block_lines, idx))

        return Quiz(
            id=new_id(),
            title=title.strip() or "Imported Quiz",
            description=f"Imported from {source_name} ({len(questions)} questions)",
            questions=questions,
            default_time_limit_minutes=max(30, len(questions) * 2),
            passing_score=70.0,
        )

    @classmethod
    def import_from_txt(cls, file_path: Path, title: str | None = None) -> Quiz:
        raw_text = cls._read_text_with_fallback(file_path)
        quiz_title = title or file_path.stem.replace("_", " ").strip() or "Imported Quiz"
        quiz = cls.parse_txt_content(raw_text, title=quiz_title, source_name=file_path.name)
        quiz.source_file_path = str(file_path.resolve())
        return quiz

    @classmethod
    def _parse_txt_block(cls, block_lines: list[str], block_num: int) -> Question:
        q_text_parts: list[str] = []
        explanation_parts: list[str] = []
        raw_choices: dict[str, list[str]] = {}
        choice_order: list[str] = []

        q_type: str | None = None
        category: str = "General"
        difficulty: str = "Medium"
        answer_raw: str = ""

        active_field: str | None = None  # "Q", "CHOICE", "EXPLANATION", or None
        active_choice_letter: str | None = None

        for raw_line in block_lines:
            clean_line = raw_line.rstrip()
            stripped = clean_line.strip()

            if not stripped:
                if active_field == "Q" and q_text_parts:
                    q_text_parts.append("")
                elif active_field == "CHOICE" and active_choice_letter:
                    raw_choices[active_choice_letter].append("")
                elif active_field == "EXPLANATION" and explanation_parts:
                    explanation_parts.append("")
                continue

            upper = stripped.upper()

            if active_field != "EXPLANATION" and upper.startswith("TYPE:"):
                active_field = None
                active_choice_letter = None
                val = stripped[5:].strip().lower()
                if val in ("single", "multiple"):
                    q_type = val
                else:
                    raise QuizFormatError(
                        f"Question #{block_num}: Invalid TYPE '{val}'. Expected 'single' or 'multiple'."
                    )
                continue

            if active_field != "EXPLANATION" and upper.startswith("CATEGORY:"):
                active_field = None
                active_choice_letter = None
                val = stripped[9:].strip()
                if val:
                    category = val
                continue

            if active_field != "EXPLANATION" and upper.startswith("DIFFICULTY:"):
                active_field = None
                active_choice_letter = None
                val = stripped[11:].strip()
                if val:
                    difficulty = val.capitalize()
                continue

            if active_field != "EXPLANATION":
                ans_match = cls.ANSWER_LINE_RE.match(stripped)
                if ans_match:
                    active_field = None
                    active_choice_letter = None
                    answer_raw = ans_match.group(1).strip()
                    continue

            if upper.startswith("EXPLANATION:"):
                active_field = "EXPLANATION"
                active_choice_letter = None
                first_exp = stripped[12:].lstrip(" ")
                if first_exp:
                    explanation_parts.append(first_exp)
                continue

            if active_field is None and not q_text_parts and not choice_order:
                q_match = cls.QUESTION_HEADER_RE.match(stripped)
                if q_match:
                    active_field = "Q"
                    first_line = q_match.group(1).strip()
                    if first_line:
                        q_text_parts.append(first_line)
                    continue
                else:
                    active_field = "Q"
                    q_text_parts.append(clean_line)
                    continue

            choice_match = (
                cls.CHOICE_LINE_RE.match(stripped)
                if active_field != "EXPLANATION"
                else None
            )
            if choice_match:
                letter = choice_match.group(1).upper()
                c_first = choice_match.group(2).strip()
                active_field = "CHOICE"
                active_choice_letter = letter
                if letter not in raw_choices:
                    raw_choices[letter] = []
                    choice_order.append(letter)
                if c_first:
                    raw_choices[letter].append(c_first)
                continue

            if active_field == "Q":
                q_text_parts.append(clean_line)
            elif active_field == "CHOICE" and active_choice_letter:
                raw_choices[active_choice_letter].append(clean_line)
            elif active_field == "EXPLANATION":
                explanation_parts.append(clean_line)

        while q_text_parts and q_text_parts[-1] == "":
            q_text_parts.pop()
        while explanation_parts and explanation_parts[-1] == "":
            explanation_parts.pop()

        question_text = "\n".join(q_text_parts).strip("\n")
        explanation_text = "\n".join(explanation_parts).strip("\n")

        if not question_text:
            raise QuizFormatError(f"Question #{block_num}: Missing question prompt text.")

        if len(choice_order) < 2:
            raise QuizFormatError(
                f"Question #{block_num}: Must define at least two choices (A), B), ...)."
            )

        if not answer_raw:
            raise QuizFormatError(f"Question #{block_num}: Missing 'ANSWER:' field.")

        cleaned_ans = re.sub(r"\bAND\b", " ", answer_raw.upper())
        answer_letters = re.findall(r"[A-H]", cleaned_ans)
        if not answer_letters:
            raise QuizFormatError(
                f"Question #{block_num}: Invalid ANSWER '{answer_raw}'. Expected letters like A or A, D."
            )

        letter_to_choice: dict[str, Choice] = {}
        choices: list[Choice] = []
        for letter in choice_order:
            c_lines = raw_choices[letter]
            while c_lines and c_lines[-1] == "":
                c_lines.pop()
            c_text = "\n".join(c_lines).strip("\n")
            ch = Choice(id=new_id(), text=c_text)
            letter_to_choice[letter] = ch
            choices.append(ch)

        correct_ids: list[str] = []
        for ans_letter in answer_letters:
            if ans_letter not in letter_to_choice:
                raise QuizFormatError(
                    f"Question #{block_num}: ANSWER '{ans_letter}' does not match any choice ({', '.join(choice_order)})."
                )
            cid = letter_to_choice[ans_letter].id
            if cid not in correct_ids:
                correct_ids.append(cid)

        if q_type is None:
            q_type = "multiple" if len(correct_ids) > 1 else "single"

        return Question(
            id=new_id(),
            text=question_text,
            question_type=q_type,
            choices=choices,
            correct_choice_ids=correct_ids,
            category=category,
            difficulty=difficulty,
            explanation=explanation_text,
        )

    @classmethod
    def export_to_txt(cls, quiz: Quiz, file_path: Path) -> None:
        letters = "ABCDEFGH"
        blocks: list[str] = []
        for q in quiz.questions:
            lines: list[str] = []
            q_lines = q.text.splitlines() or [""]
            lines.append(f"Q: {q_lines[0]}")
            for extra in q_lines[1:]:
                lines.append(extra)

            lines.append(f"TYPE: {q.question_type}")
            lines.append(f"CATEGORY: {q.category}")
            lines.append(f"DIFFICULTY: {q.difficulty}")

            ans_letters: list[str] = []
            for idx, ch in enumerate(q.choices):
                letter = letters[idx] if idx < len(letters) else str(idx + 1)
                c_lines = ch.text.splitlines() or [""]
                lines.append(f"{letter}) {c_lines[0]}")
                for extra_c in c_lines[1:]:
                    lines.append(extra_c)
                if ch.id in q.correct_choice_ids:
                    ans_letters.append(letter)

            lines.append(f"ANSWER: {', '.join(ans_letters)}")
            if q.explanation:
                exp_lines = q.explanation.splitlines()
                lines.append(f"EXPLANATION: {exp_lines[0]}")
                for extra_e in exp_lines[1:]:
                    lines.append(extra_e)

            blocks.append("\n".join(lines))

        file_path.write_text("\n{QB}\n\n".join(blocks) + "\n{QB}\n", encoding="utf-8")

    @classmethod
    def import_from_json(cls, file_path: Path) -> Quiz:
        raw_text = cls._read_text_with_fallback(file_path)
        data = json.loads(raw_text)
        resolved_path = str(file_path.resolve())
        if isinstance(data, list):
            questions = [Question.from_dict(item) for item in data]
            return Quiz(
                id=new_id(),
                title=file_path.stem.replace("_", " ").strip() or "Imported JSON Quiz",
                description=f"Imported from {file_path.name}",
                questions=questions,
                source_file_path=resolved_path,
            )
        if isinstance(data, dict):
            quiz = Quiz.from_dict(data)
            quiz.id = new_id()
            quiz.source_file_path = resolved_path
            return quiz
        raise QuizFormatError("Invalid JSON structure. Expected a quiz object or array of questions.")

    @classmethod
    def export_to_json(cls, quiz: Quiz, file_path: Path) -> None:
        file_path.write_text(
            json.dumps(quiz.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    @classmethod
    def import_from_csv(cls, file_path: Path, title: str | None = None) -> Quiz:
        raw_text = cls._read_text_with_fallback(file_path)
        questions: list[Question] = []
        reader = csv.DictReader(raw_text.splitlines())
        if not reader.fieldnames:
            raise QuizFormatError("CSV file is empty or missing headers.")

        for row_num, row in enumerate(reader, start=2):
            norm = {k.strip().lower(): (v or "") for k, v in row.items() if k}
            q_text = norm.get("question", "").strip("\r\n")
            if not q_text.strip():
                continue

            choices: list[Choice] = []
            letter_map: dict[str, Choice] = {}
            for letter in "abcdefgh":
                col_key = f"choice_{letter}"
                if col_key in norm and norm[col_key].strip():
                    ch = Choice(id=new_id(), text=norm[col_key].strip("\r\n"))
                    choices.append(ch)
                    letter_map[letter.upper()] = ch

            if len(choices) < 2:
                raise QuizFormatError(f"CSV Row {row_num}: Requires at least choice_a and choice_b.")

            ans_raw = norm.get("answer", "").strip()
            ans_letters = re.findall(r"[A-H]", ans_raw.upper())
            correct_ids = [
                letter_map[a].id for a in ans_letters if a in letter_map
            ]
            if not correct_ids:
                raise QuizFormatError(f"CSV Row {row_num}: Invalid or missing 'answer' column.")

            q_type = norm.get("type", "").strip().lower()
            if q_type not in ("single", "multiple"):
                q_type = "multiple" if len(correct_ids) > 1 else "single"

            questions.append(
                Question(
                    id=new_id(),
                    text=q_text,
                    question_type=q_type,
                    choices=choices,
                    correct_choice_ids=correct_ids,
                    category=norm.get("category", "").strip() or "General",
                    difficulty=(norm.get("difficulty", "").strip() or "Medium").capitalize(),
                    explanation=norm.get("explanation", "").strip("\r\n"),
                )
            )

        if not questions:
            raise QuizFormatError("No valid questions found in the CSV file.")

        return Quiz(
            id=new_id(),
            title=title or file_path.stem.replace("_", " ").strip() or "Imported CSV Quiz",
            description=f"Imported from {file_path.name}",
            questions=questions,
            source_file_path=str(file_path.resolve()),
        )

    @classmethod
    def export_to_csv(cls, quiz: Quiz, file_path: Path) -> None:
        headers = [
            "question",
            "type",
            "category",
            "difficulty",
            "choice_a",
            "choice_b",
            "choice_c",
            "choice_d",
            "choice_e",
            "choice_f",
            "choice_g",
            "choice_h",
            "answer",
            "explanation",
        ]
        letters = "ABCDEFGH"
        with file_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            for q in quiz.questions:
                row: dict[str, Any] = {
                    "question": q.text,
                    "type": q.question_type,
                    "category": q.category,
                    "difficulty": q.difficulty,
                    "explanation": q.explanation,
                }
                ans_letters: list[str] = []
                for idx, ch in enumerate(q.choices[:8]):
                    letter = letters[idx]
                    row[f"choice_{letter.lower()}"] = ch.text
                    if ch.id in q.correct_choice_ids:
                        ans_letters.append(letter)
                row["answer"] = ",".join(ans_letters)
                writer.writerow(row)

    @classmethod
    def import_from_file(cls, file_path: Path, title: str | None = None) -> Quiz:
        ext = file_path.suffix.lower()
        if ext == ".txt":
            return cls.import_from_txt(file_path, title=title)
        if ext == ".json":
            return cls.import_from_json(file_path)
        if ext == ".csv":
            return cls.import_from_csv(file_path, title=title)
        raise QuizFormatError(f"Unsupported file extension: {ext}")

    @staticmethod
    def _normalize_prompt_key(text: str) -> str:
        return " ".join(text.split()).strip().lower()

    @staticmethod
    def _extract_leading_number(text: str) -> str | None:
        m = re.match(r"^(?:Q(?:UESTION)?\s*)?(\d+)\s*[:\.\)]", text.strip(), re.IGNORECASE)
        return m.group(1) if m else None

    @staticmethod
    def _question_content_changed(old_q: Question, new_q: Question) -> bool:
        if old_q.text != new_q.text:
            return True
        if old_q.question_type != new_q.question_type:
            return True
        if old_q.category != new_q.category or old_q.difficulty != new_q.difficulty:
            return True
        if old_q.explanation != new_q.explanation:
            return True
        if [c.text for c in old_q.choices] != [c.text for c in new_q.choices]:
            return True
        old_correct_texts = [
            c.text for c in old_q.choices if c.id in set(old_q.correct_choice_ids)
        ]
        new_correct_texts = [
            c.text for c in new_q.choices if c.id in set(new_q.correct_choice_ids)
        ]
        return old_correct_texts != new_correct_texts

    @staticmethod
    def _clone_question_fresh_ids(q: Question, preserve_marks: bool = False) -> Question:
        id_map: dict[str, str] = {}
        new_choices: list[Choice] = []
        for ch in q.choices:
            nid = new_id()
            id_map[ch.id] = nid
            new_choices.append(Choice(id=nid, text=ch.text))
        new_correct = [id_map[cid] for cid in q.correct_choice_ids if cid in id_map]
        return Question(
            id=new_id(),
            text=q.text,
            question_type=q.question_type,
            choices=new_choices,
            correct_choice_ids=new_correct,
            category=q.category,
            difficulty=q.difficulty,
            explanation=q.explanation,
            marked_for_study=q.marked_for_study if preserve_marks else False,
            marked_very_difficult=q.marked_very_difficult if preserve_marks else False,
            correct_streak=q.correct_streak if preserve_marks else 0,
        )

    @staticmethod
    def _format_answer_letters_and_texts(q: Question) -> str:
        letters = "ABCDEFGH"
        correct_set = set(q.correct_choice_ids)
        parts: list[str] = []
        for idx, ch in enumerate(q.choices):
            if ch.id in correct_set:
                letter = letters[idx] if idx < len(letters) else str(idx + 1)
                first_line = (ch.text.splitlines() or [""])[0].strip()
                if len(first_line) > 55:
                    first_line = first_line[:52] + "..."
                parts.append(f"{letter}) {first_line}")
        return ", ".join(parts) if parts else "(none)"

    @classmethod
    def analyze_and_merge_banks(
        cls,
        primary_questions: list[Question],
        incoming_questions: list[Question],
        conflict_policy: str = "keep_primary",
    ) -> tuple[list[Question], dict[str, Any]]:
        """
        Compare incoming_questions against primary_questions, skipping exact/normalized
        duplicates, flagging prompt matches whose choices/answers differ, and appending
        unique questions.

        conflict_policy:
          - "keep_primary": keep the primary question unchanged
          - "use_incoming": replace primary question content with incoming while keeping ID & marks
          - "keep_both": keep primary question and append incoming question as a separate item
        """
        merged: list[Question] = [
            Question.from_dict(q.to_dict()) for q in primary_questions
        ]
        by_norm: dict[str, int] = {}
        for idx, q in enumerate(merged):
            key = cls._normalize_prompt_key(q.text)
            if key and key not in by_norm:
                by_norm[key] = idx

        duplicates_skipped = 0
        added_count = 0
        conflicts: list[dict[str, str]] = []

        for inc_q in incoming_questions:
            key = cls._normalize_prompt_key(inc_q.text)
            if key and key in by_norm:
                base_idx = by_norm[key]
                base_q = merged[base_idx]
                base_choice_texts = [c.text.strip() for c in base_q.choices]
                inc_choice_texts = [c.text.strip() for c in inc_q.choices]
                base_corr_texts = sorted(
                    c.text.strip() for c in base_q.choices if c.id in set(base_q.correct_choice_ids)
                )
                inc_corr_texts = sorted(
                    c.text.strip() for c in inc_q.choices if c.id in set(inc_q.correct_choice_ids)
                )

                is_same_core = (
                    base_choice_texts == inc_choice_texts
                    and base_corr_texts == inc_corr_texts
                )
                if is_same_core:
                    duplicates_skipped += 1
                    continue

                prompt_preview = " ".join(base_q.text.split())
                if len(prompt_preview) > 95:
                    prompt_preview = prompt_preview[:92] + "..."
                conflicts.append(
                    {
                        "prompt_preview": prompt_preview,
                        "base_answer": cls._format_answer_letters_and_texts(base_q),
                        "incoming_answer": cls._format_answer_letters_and_texts(inc_q),
                    }
                )

                if conflict_policy == "use_incoming":
                    cloned = cls._clone_question_fresh_ids(inc_q, preserve_marks=False)
                    cloned.id = base_q.id
                    cloned.marked_for_study = base_q.marked_for_study
                    cloned.marked_very_difficult = base_q.marked_very_difficult
                    cloned.correct_streak = base_q.correct_streak
                    merged[base_idx] = cloned
                elif conflict_policy == "keep_both":
                    cloned = cls._clone_question_fresh_ids(inc_q, preserve_marks=False)
                    merged.append(cloned)
                    added_count += 1
                else:
                    pass
            else:
                cloned = cls._clone_question_fresh_ids(inc_q, preserve_marks=False)
                if key:
                    by_norm[key] = len(merged)
                merged.append(cloned)
                added_count += 1

        report: dict[str, Any] = {
            "primary_count": len(primary_questions),
            "incoming_count": len(incoming_questions),
            "merged_total": len(merged),
            "duplicates_skipped": duplicates_skipped,
            "conflicts": conflicts,
            "conflict_count": len(conflicts),
            "added": added_count,
        }
        return merged, report

    @classmethod
    def merge_updated_questions(
        cls,
        existing_questions: list[Question],
        incoming_questions: list[Question],
    ) -> tuple[list[Question], dict[str, int]]:
        """
        Merge newly parsed questions onto an existing question list while preserving
        existing Question IDs, study marks, very difficult marks, and streaks across edits.
        """
        used_old_indices: set[int] = set()
        matched_old_for_new: dict[int, int] = {}

        # Pass 1: Exact normalized prompt text match (preserves order for duplicate prompts)
        by_norm_text: dict[str, deque[int]] = {}
        for old_idx, old_q in enumerate(existing_questions):
            key = cls._normalize_prompt_key(old_q.text)
            if key:
                by_norm_text.setdefault(key, deque()).append(old_idx)

        for new_idx, new_q in enumerate(incoming_questions):
            key = cls._normalize_prompt_key(new_q.text)
            if key and key in by_norm_text and by_norm_text[key]:
                old_idx = by_norm_text[key].popleft()
                used_old_indices.add(old_idx)
                matched_old_for_new[new_idx] = old_idx

        # Pass 2: Leading question number match (e.g., Q12: / 12.) when prompt wording was edited
        by_q_num: dict[str, list[int]] = {}
        for old_idx, old_q in enumerate(existing_questions):
            if old_idx in used_old_indices:
                continue
            q_num = cls._extract_leading_number(old_q.text)
            if q_num:
                by_q_num.setdefault(q_num, []).append(old_idx)

        for new_idx, new_q in enumerate(incoming_questions):
            if new_idx in matched_old_for_new:
                continue
            q_num = cls._extract_leading_number(new_q.text)
            if q_num and len(by_q_num.get(q_num, [])) == 1:
                cand_old_idx = by_q_num[q_num][0]
                if cand_old_idx not in used_old_indices:
                    old_q = existing_questions[cand_old_idx]
                    sim = SequenceMatcher(
                        None,
                        cls._normalize_prompt_key(old_q.text),
                        cls._normalize_prompt_key(new_q.text),
                    ).ratio()
                    if sim >= 0.45:
                        used_old_indices.add(cand_old_idx)
                        matched_old_for_new[new_idx] = cand_old_idx

        # Pass 3: Same-position similarity fallback for unnumbered edited questions
        for new_idx, new_q in enumerate(incoming_questions):
            if new_idx in matched_old_for_new:
                continue
            if new_idx < len(existing_questions) and new_idx not in used_old_indices:
                old_q = existing_questions[new_idx]
                sim = SequenceMatcher(
                    None,
                    cls._normalize_prompt_key(old_q.text),
                    cls._normalize_prompt_key(new_q.text),
                ).ratio()
                if sim >= 0.60:
                    used_old_indices.add(new_idx)
                    matched_old_for_new[new_idx] = new_idx

        merged: list[Question] = []
        unchanged_count = 0
        modified_count = 0
        added_count = 0
        preserved_marked = 0
        preserved_very_difficult = 0

        for new_idx, new_q in enumerate(incoming_questions):
            if new_idx in matched_old_for_new:
                old_q = existing_questions[matched_old_for_new[new_idx]]
                new_q.id = old_q.id
                new_q.marked_for_study = old_q.marked_for_study
                new_q.marked_very_difficult = old_q.marked_very_difficult
                new_q.correct_streak = old_q.correct_streak
                if old_q.marked_for_study:
                    preserved_marked += 1
                if old_q.marked_very_difficult:
                    preserved_very_difficult += 1
                if cls._question_content_changed(old_q, new_q):
                    modified_count += 1
                else:
                    unchanged_count += 1
            else:
                added_count += 1
            merged.append(new_q)

        removed_count = len(existing_questions) - len(used_old_indices)
        stats = {
            "total": len(merged),
            "previous_total": len(existing_questions),
            "unchanged": unchanged_count,
            "modified": modified_count,
            "added": added_count,
            "removed": max(0, removed_count),
            "preserved_marked": preserved_marked,
            "preserved_very_difficult": preserved_very_difficult,
        }
        return merged, stats


class QuizRepository:
    """JSON-backed repository for quizzes, settings, exam history, and session recovery."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or (Path(__file__).resolve().parents[2] / "data")
        self.quizzes_dir = self.base_dir / "quizzes"
        self.settings_file = self.base_dir / "settings.json"
        self.history_file = self.base_dir / "history.json"
        self.active_session_file = self.base_dir / "active_session.json"

        self.quizzes_dir.mkdir(parents=True, exist_ok=True)
        self._seed_sample_if_empty()

    def _seed_sample_if_empty(self) -> None:
        existing = list(self.quizzes_dir.glob("*.json"))
        if existing:
            return
        sample_txt = Path(__file__).resolve().parents[2] / "sample_data" / "sample_questions.txt"
        if sample_txt.exists():
            try:
                quiz = QuizFileCodec.import_from_txt(
                    sample_txt, title="Sample Question Pack"
                )
                self.save_quiz(quiz)
            except Exception:
                pass

    def list_quizzes(self) -> list[Quiz]:
        quizzes: list[Quiz] = []
        for path in sorted(self.quizzes_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                quizzes.append(Quiz.from_dict(data))
            except Exception:
                continue
        quizzes.sort(key=lambda q: q.updated_at, reverse=True)
        return quizzes

    def get_quiz(self, quiz_id: str) -> Quiz | None:
        path = self.quizzes_dir / f"{quiz_id}.json"
        if not path.exists():
            return None
        return Quiz.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def save_quiz(self, quiz: Quiz) -> None:
        quiz.updated_at = now_iso()
        path = self.quizzes_dir / f"{quiz.id}.json"
        path.write_text(
            json.dumps(quiz.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def delete_quiz(self, quiz_id: str) -> None:
        path = self.quizzes_dir / f"{quiz_id}.json"
        if path.exists():
            path.unlink()

    def update_question(self, quiz_id: str, updated_q: Question) -> bool:
        """Persist an edited Question in-place inside its parent quiz."""
        if not updated_q.id:
            return False

        candidates: list[Quiz] = []
        if quiz_id:
            primary = self.get_quiz(quiz_id)
            if primary is not None:
                candidates.append(primary)
        if not candidates:
            candidates = self.list_quizzes()

        for quiz in candidates:
            updated = False
            for idx, q in enumerate(quiz.questions):
                if q.id == updated_q.id:
                    quiz.questions[idx] = Question.from_dict(updated_q.to_dict())
                    updated = True
            if updated:
                self.save_quiz(quiz)
                return True

        for quiz in self.list_quizzes():
            updated = False
            for idx, q in enumerate(quiz.questions):
                if q.id == updated_q.id:
                    quiz.questions[idx] = Question.from_dict(updated_q.to_dict())
                    updated = True
            if updated:
                self.save_quiz(quiz)
                return True
        return False

    def record_question_outcome(
        self,
        quiz_id: str,
        question_id: str,
        is_correct: bool,
        auto_graduate_enabled: bool = True,
        streak_target: int = 2,
    ) -> dict[str, Any]:
        """
        Update consecutive correct streak for a question and auto-graduate mastered
        questions out of Very Difficult once streak_target consecutive correct answers
        are reached. Questions marked 'For Study' are NEVER auto-unmarked and can only
        be removed manually by the user.
        """
        outcome: dict[str, Any] = {
            "graduated_study": False,
            "graduated_vd": False,
            "new_streak": 0,
        }
        if not question_id:
            return outcome

        candidates: list[Quiz] = []
        if quiz_id:
            primary = self.get_quiz(quiz_id)
            if primary is not None:
                candidates.append(primary)
        all_quizzes = self.list_quizzes()
        seen_qids = {q.id for q in candidates}
        for qz in all_quizzes:
            if qz.id not in seen_qids:
                candidates.append(qz)

        for quiz in candidates:
            updated = False
            for q in quiz.questions:
                if q.id == question_id:
                    if is_correct:
                        q.correct_streak = max(0, int(q.correct_streak)) + 1
                        if (
                            auto_graduate_enabled
                            and streak_target >= 1
                            and q.correct_streak >= streak_target
                        ):
                            if q.marked_very_difficult:
                                q.marked_very_difficult = False
                                q.correct_streak = 0
                                outcome["graduated_vd"] = True
                    else:
                        q.correct_streak = 0
                    outcome["new_streak"] = q.correct_streak
                    updated = True
            if updated:
                self.save_quiz(quiz)
                return outcome
        return outcome

    def record_exam_outcomes(
        self,
        quiz_id: str,
        outcomes: list[tuple[str, bool]],
        auto_graduate_enabled: bool = True,
        streak_target: int = 2,
        auto_mark_very_difficult_ids: set[str] | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Apply all exam outcomes in memory and persist each affected quiz once.

        The single-question API remains available for callers that need it. Exam
        completion uses this batch form to avoid reloading and rewriting the same
        quiz-bank JSON file for every answered question.
        """
        pending_auto_marks = {
            str(question_id)
            for question_id in (auto_mark_very_difficult_ids or set())
            if question_id
        }
        outcome_by_id: dict[str, dict[str, Any]] = {}
        if not outcomes and not pending_auto_marks:
            return outcome_by_id

        quizzes = self.list_quizzes()
        # Preserve the old lookup preference: use the explicitly supplied source bank
        # first, then search the remaining banks in their normal repository order.
        if quiz_id:
            quizzes.sort(key=lambda quiz: quiz.id != quiz_id)

        question_lookup: dict[str, tuple[Quiz, list[Question]]] = {}
        for quiz in quizzes:
            for question in quiz.questions:
                existing = question_lookup.get(question.id)
                if existing is None:
                    question_lookup[question.id] = (quiz, [question])
                elif existing[0] is quiz:
                    existing[1].append(question)

        changed_quizzes: dict[str, Quiz] = {}
        for question_id, is_correct in outcomes:
            qid = str(question_id or "")
            outcome: dict[str, Any] = {
                "graduated_study": False,
                "graduated_vd": False,
                "new_streak": 0,
            }
            target = question_lookup.get(qid) if qid else None
            if target is not None:
                quiz, matching_questions = target
                for question in matching_questions:
                    if is_correct:
                        question.correct_streak = max(0, int(question.correct_streak)) + 1
                        if (
                            auto_graduate_enabled
                            and streak_target >= 1
                            and question.correct_streak >= streak_target
                            and question.marked_very_difficult
                        ):
                            question.marked_very_difficult = False
                            question.correct_streak = 0
                            outcome["graduated_vd"] = True
                    else:
                        question.correct_streak = 0
                    outcome["new_streak"] = question.correct_streak
                changed_quizzes[quiz.id] = quiz
            outcome_by_id[qid] = outcome

        # Apply study-revision auto-marks after streak evaluation, matching the
        # original order of operations in MainWindow._finalize_exam.
        for question_id in pending_auto_marks:
            target = question_lookup.get(question_id)
            if target is None:
                continue
            quiz, matching_questions = target
            changed = False
            for question in matching_questions:
                if not question.marked_very_difficult:
                    question.marked_very_difficult = True
                    changed = True
            if changed:
                changed_quizzes[quiz.id] = quiz

        for quiz in changed_quizzes.values():
            self.save_quiz(quiz)

        return outcome_by_id

    def update_quiz_from_file(self, quiz_id: str, file_path: Path) -> tuple[Quiz, dict[str, int]]:
        """
        Reload questions from an updated TXT/JSON/CSV file into an existing Quiz in-place,
        preserving the quiz ID, settings, and marked_for_study flags on matched questions.
        """
        quiz = self.get_quiz(quiz_id)
        if quiz is None:
            raise ValueError("Selected quiz no longer exists in the library.")

        parsed_quiz = QuizFileCodec.import_from_file(file_path, title=quiz.title)
        merged_questions, stats = QuizFileCodec.merge_updated_questions(
            quiz.questions, parsed_quiz.questions
        )
        quiz.questions = merged_questions
        quiz.source_file_path = str(file_path.resolve())
        if not quiz.description or quiz.description.startswith("Imported from ") or quiz.description.startswith("Updated from "):
            quiz.description = f"Updated from {file_path.name} ({len(merged_questions)} questions)"
        self.save_quiz(quiz)
        return quiz, stats

    def set_question_study_mark(self, quiz_id: str, question_id: str, marked: bool) -> bool:
        """Persist the marked_for_study flag on a question inside its parent quiz."""
        if not question_id:
            return False

        candidates: list[Quiz] = []
        if quiz_id:
            primary = self.get_quiz(quiz_id)
            if primary is not None:
                candidates.append(primary)
        if not candidates:
            candidates = self.list_quizzes()

        for quiz in candidates:
            updated = False
            for q in quiz.questions:
                if q.id == question_id:
                    q.marked_for_study = marked
                    if not marked:
                        q.correct_streak = 0
                    updated = True
            if updated:
                self.save_quiz(quiz)
                return True

        # Fallback search across all quizzes if quiz_id pointed to a virtual study quiz
        for quiz in self.list_quizzes():
            updated = False
            for q in quiz.questions:
                if q.id == question_id:
                    q.marked_for_study = marked
                    if not marked:
                        q.correct_streak = 0
                    updated = True
            if updated:
                self.save_quiz(quiz)
                return True
        return False

    def clear_study_marks_for_quiz(self, quiz_id: str) -> int:
        """Manually remove all 'For Study' marks from every question in a specific question bank."""
        if not quiz_id:
            return 0
        quiz = self.get_quiz(quiz_id)
        if quiz is None:
            return 0
        cleared = 0
        for q in quiz.questions:
            if q.marked_for_study:
                q.marked_for_study = False
                q.correct_streak = 0
                cleared += 1
        if cleared > 0:
            self.save_quiz(quiz)
        return cleared

    def get_study_questions(self, quiz_id: str | None = None) -> list[tuple[Quiz, Question]]:
        """Return (quiz, question) pairs for all questions marked for future study."""
        results: list[tuple[Quiz, Question]] = []
        quizzes = [self.get_quiz(quiz_id)] if quiz_id else self.list_quizzes()
        for quiz in quizzes:
            if quiz is None:
                continue
            for q in quiz.questions:
                if q.marked_for_study:
                    results.append((quiz, q))
        return results

    def build_study_quiz(self, quiz_id: str | None = None) -> Quiz:
        """Construct a runnable Quiz containing only questions marked for future study."""
        pairs = self.get_study_questions(quiz_id=quiz_id)
        if not pairs:
            raise ValueError("No questions are currently marked for future study.")

        if quiz_id and pairs:
            base_quiz = pairs[0][0]
            title = f"{base_quiz.title} — Study List"
            passing = base_quiz.passing_score
            target_quiz_id = base_quiz.id
        else:
            title = "Saved Study List (All Marked Questions)"
            passing = 70.0
            target_quiz_id = f"study_{new_id()}"

        questions = [q for _qz, q in pairs]
        return Quiz(
            id=target_quiz_id,
            title=title,
            description=f"{len(questions)} hard question(s) marked for future study",
            questions=questions,
            default_time_limit_minutes=max(10, len(questions) * 2),
            passing_score=passing,
        )

    def get_study_questions_for_quizzes(
        self, quiz_ids: list[str] | tuple[str, ...]
    ) -> tuple[list[Quiz], list[tuple[Quiz, Question]], list[Quiz]]:
        """
        Retrieve all `marked_for_study` questions across the given quiz IDs.
        Returns (selected_quizzes, marked_pairs, empty_marked_quizzes).
        """
        seen_quiz_ids: set[str] = set()
        seen_question_ids: set[str] = set()
        selected_quizzes: list[Quiz] = []
        marked_pairs: list[tuple[Quiz, Question]] = []
        empty_marked_quizzes: list[Quiz] = []

        for qid in quiz_ids:
            if not qid or qid in seen_quiz_ids:
                continue
            seen_quiz_ids.add(qid)
            quiz = self.get_quiz(qid)
            if quiz is None:
                continue
            selected_quizzes.append(quiz)
            quiz_marked = [
                q
                for q in quiz.questions
                if q.marked_for_study and q.choices and q.correct_choice_ids
            ]
            if quiz_marked:
                for q in quiz_marked:
                    if q.id not in seen_question_ids:
                        seen_question_ids.add(q.id)
                        marked_pairs.append((quiz, q))
            else:
                empty_marked_quizzes.append(quiz)

        return selected_quizzes, marked_pairs, empty_marked_quizzes

    def build_multi_bank_study_quiz(self, quiz_ids: list[str] | tuple[str, ...]) -> Quiz:
        """Combine all `For Study` questions from the selected question banks into one Quiz."""
        selected_quizzes, pairs, _empty = self.get_study_questions_for_quizzes(quiz_ids)
        if not selected_quizzes:
            raise ValueError("Please select at least one question bank.")
        if not pairs:
            names = ", ".join(qz.title for qz in selected_quizzes)
            raise ValueError(
                f"No questions marked 'For Study' were found in the selected bank(s): {names}."
            )

        if len(selected_quizzes) == 1:
            base_quiz = selected_quizzes[0]
            title = f"{base_quiz.title} — Study Quiz"
            passing = base_quiz.passing_score
            target_quiz_id = base_quiz.id
        else:
            bank_names = " + ".join(qz.title for qz in selected_quizzes[:3])
            if len(selected_quizzes) > 3:
                bank_names += f" (+{len(selected_quizzes) - 3} more)"
            title = f"Study Quiz — {bank_names}"
            passing = 70.0
            target_quiz_id = f"study_multi_{new_id()}"

        questions = [q for _qz, q in pairs]
        return Quiz(
            id=target_quiz_id,
            title=title,
            description=(
                f"{len(questions)} 'For Study' question(s) combined from "
                f"{len(selected_quizzes)} question bank(s)"
            ),
            questions=questions,
            default_time_limit_minutes=max(10, len(questions) * 2),
            passing_score=passing,
        )

    def set_question_very_difficult_mark(
        self, quiz_id: str, question_id: str, marked: bool
    ) -> bool:
        """Persist the marked_very_difficult flag on a question inside its parent quiz."""
        if not question_id:
            return False

        candidates: list[Quiz] = []
        if quiz_id:
            primary = self.get_quiz(quiz_id)
            if primary is not None:
                candidates.append(primary)
        if not candidates:
            candidates = self.list_quizzes()

        for quiz in candidates:
            updated = False
            for q in quiz.questions:
                if q.id == question_id:
                    q.marked_very_difficult = marked
                    if not marked:
                        q.correct_streak = 0
                    updated = True
            if updated:
                self.save_quiz(quiz)
                return True

        # Fallback search across all quizzes if quiz_id pointed to a virtual study/revision quiz
        for quiz in self.list_quizzes():
            updated = False
            for q in quiz.questions:
                if q.id == question_id:
                    q.marked_very_difficult = marked
                    if not marked:
                        q.correct_streak = 0
                    updated = True
            if updated:
                self.save_quiz(quiz)
                return True
        return False

    def get_very_difficult_questions(
        self, quiz_id: str | None = None
    ) -> list[tuple[Quiz, Question]]:
        """Return (quiz, question) pairs for all questions marked as Very Difficult."""
        results: list[tuple[Quiz, Question]] = []
        quizzes = [self.get_quiz(quiz_id)] if quiz_id else self.list_quizzes()
        for quiz in quizzes:
            if quiz is None:
                continue
            for q in quiz.questions:
                if q.marked_very_difficult:
                    results.append((quiz, q))
        return results

    def build_very_difficult_quiz(self, quiz_id: str | None = None) -> Quiz:
        """Construct a runnable Quiz containing only questions marked as Very Difficult."""
        pairs = self.get_very_difficult_questions(quiz_id=quiz_id)
        if not pairs:
            raise ValueError("No questions are currently marked as Very Difficult.")

        if quiz_id and pairs:
            base_quiz = pairs[0][0]
            title = f"{base_quiz.title} — Very Difficult List"
            passing = base_quiz.passing_score
            target_quiz_id = base_quiz.id
        else:
            title = "Very Difficult List (All Marked Questions)"
            passing = 70.0
            target_quiz_id = f"very_difficult_{new_id()}"

        questions = [q for _qz, q in pairs]
        return Quiz(
            id=target_quiz_id,
            title=title,
            description=f"{len(questions)} very difficult question(s) marked for focused drill",
            questions=questions,
            default_time_limit_minutes=max(10, len(questions) * 2),
            passing_score=passing,
        )

    def load_settings(self) -> AppSettings:
        if not self.settings_file.exists():
            settings = AppSettings()
            self.save_settings(settings)
            return settings
        try:
            data = json.loads(self.settings_file.read_text(encoding="utf-8"))
            return AppSettings.from_dict(data)
        except Exception:
            return AppSettings()

    def save_settings(self, settings: AppSettings) -> None:
        self.settings_file.write_text(
            json.dumps(settings.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def load_history(self) -> list[ExamResult]:
        if not self.history_file.exists():
            return []
        try:
            raw = json.loads(self.history_file.read_text(encoding="utf-8"))
            results = [ExamResult.from_dict(item) for item in raw]
            results.sort(key=lambda r: r.completed_at, reverse=True)
            return results
        except Exception:
            return []

    def append_result(self, result: ExamResult) -> None:
        history = self.load_history()
        history.insert(0, result)
        self.history_file.write_text(
            json.dumps([r.to_dict() for r in history], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def clear_history(self) -> None:
        self.history_file.write_text("[]", encoding="utf-8")

    def save_active_session(self, session: ExamSession) -> None:
        self.active_session_file.write_text(
            json.dumps(session.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def load_active_session(self) -> ExamSession | None:
        if not self.active_session_file.exists():
            return None
        try:
            data = json.loads(self.active_session_file.read_text(encoding="utf-8"))
            session = ExamSession.from_dict(data)
            return None if session.completed else session
        except Exception:
            return None

    def clear_active_session(self) -> None:
        if self.active_session_file.exists():
            self.active_session_file.unlink()
