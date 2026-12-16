from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Any

from app.models.entities import (
    AppSettings,
    Choice,
    ExamResult,
    ExamSession,
    PresentedQuestion,
    Question,
    Quiz,
    new_id,
    now_iso,
)


@dataclass
class ExamConfig:
    mode: str = "practice"
    shuffle_questions: bool = True
    shuffle_choices: bool = True
    categories: list[str] | None = None
    difficulties: list[str] | None = None
    start_question: int | None = None
    end_question: int | None = None
    max_questions: int | None = None
    time_limit_minutes: int | None = None
    passing_score: float | None = None
    font_size: int = 12


class ExamEngine:
    """Stateless-friendly examination engine managing session lifecycle & grading."""

    @staticmethod
    def start_session(quiz: Quiz, config: ExamConfig) -> ExamSession:
        pool = [q for q in quiz.questions if q.choices and q.correct_choice_ids]
        original_total = len(pool)
        recorded_start: int | None = None
        recorded_end: int | None = None

        if config.start_question is not None or config.end_question is not None:
            if original_total == 0:
                raise ValueError("This quiz has no valid questions.")
            start_q = config.start_question if config.start_question is not None else 1
            end_q = config.end_question if config.end_question is not None else original_total
            if start_q < 1 or end_q > original_total or start_q > end_q:
                raise ValueError(
                    f"Invalid question range ({start_q} to {end_q}). Choose between 1 and {original_total}."
                )
            pool = pool[start_q - 1 : end_q]
            if start_q > 1 or end_q < original_total:
                recorded_start = start_q
                recorded_end = end_q

        if config.categories:
            allowed_cats = set(config.categories)
            pool = [q for q in pool if q.category in allowed_cats]

        if config.difficulties:
            allowed_diffs = set(config.difficulties)
            pool = [q for q in pool if q.difficulty in allowed_diffs]

        if not pool:
            raise ValueError("No valid questions match the selected filter criteria.")

        if config.shuffle_questions:
            random.shuffle(pool)

        if config.max_questions and config.max_questions > 0:
            pool = pool[: config.max_questions]

        presented: list[PresentedQuestion] = []
        for q in pool:
            choices = list(q.choices)
            if config.shuffle_choices:
                random.shuffle(choices)
            presented.append(
                PresentedQuestion(
                    question=q,
                    displayed_choices=choices,
                    selected_choice_ids=[],
                    flagged=False,
                    time_spent_seconds=0.0,
                )
            )

        time_mins = (
            config.time_limit_minutes
            if config.time_limit_minutes is not None
            else quiz.default_time_limit_minutes
        )
        passing = (
            config.passing_score
            if config.passing_score is not None
            else quiz.passing_score
        )
        font_sz = max(9, min(26, int(config.font_size)))

        return ExamSession(
            session_id=new_id(),
            quiz_id=quiz.id,
            quiz_title=quiz.title,
            mode=config.mode,
            presented_questions=presented,
            current_index=0,
            time_limit_seconds=max(60, int(time_mins) * 60),
            elapsed_seconds=0,
            passing_score=float(passing),
            font_size=font_sz,
            started_at=now_iso(),
            completed=False,
            source_start_question=recorded_start,
            source_end_question=recorded_end,
        )

    @staticmethod
    def select_choice(session: ExamSession, choice_id: str, selected: bool = True) -> None:
        if not session.presented_questions:
            return
        pq = session.presented_questions[session.current_index]
        if pq.question.question_type == "single":
            pq.selected_choice_ids = [choice_id] if selected else []
        else:
            current = set(pq.selected_choice_ids)
            if selected:
                current.add(choice_id)
            else:
                current.discard(choice_id)
            pq.selected_choice_ids = [
                c.id for c in pq.displayed_choices if c.id in current
            ]

    @staticmethod
    def toggle_flag(session: ExamSession) -> bool:
        if not session.presented_questions:
            return False
        pq = session.presented_questions[session.current_index]
        pq.flagged = not pq.flagged
        return pq.flagged

    @staticmethod
    def evaluate_session(session: ExamSession, settings: AppSettings) -> ExamResult:
        session.completed = True
        total = len(session.presented_questions)
        correct = 0
        incorrect = 0
        unanswered = 0

        cat_stats: dict[str, dict[str, int]] = {}
        reviews: list[dict[str, Any]] = []

        for idx, pq in enumerate(session.presented_questions, start=1):
            q = pq.question
            cat = q.category or "General"
            if cat not in cat_stats:
                cat_stats[cat] = {"total": 0, "correct": 0}
            cat_stats[cat]["total"] += 1

            is_ans = pq.is_answered()
            is_corr = pq.is_correct()

            if not is_ans:
                unanswered += 1
                status = "unanswered"
            elif is_corr:
                correct += 1
                cat_stats[cat]["correct"] += 1
                status = "correct"
            else:
                incorrect += 1
                status = "incorrect"

            letters = "ABCDEFGH"
            choice_rows = []
            for c_idx, ch in enumerate(pq.displayed_choices):
                letter = letters[c_idx] if c_idx < len(letters) else str(c_idx + 1)
                choice_rows.append(
                    {
                        "id": ch.id,
                        "letter": letter,
                        "text": ch.text,
                        "is_selected": ch.id in pq.selected_choice_ids,
                        "is_correct": ch.id in q.correct_choice_ids,
                    }
                )

            reviews.append(
                {
                    "number": idx,
                    "question_id": q.id,
                    "question_text": q.text,
                    "question_type": q.question_type,
                    "category": cat,
                    "difficulty": q.difficulty,
                    "status": status,
                    "flagged": pq.flagged,
                    "marked_for_study": q.marked_for_study,
                    "marked_very_difficult": q.marked_very_difficult,
                    "correct_streak": q.correct_streak,
                    "time_spent_seconds": round(float(pq.time_spent_seconds), 1),
                    "choices": choice_rows,
                    "explanation": q.explanation,
                }
            )

        score_pct = round((correct / total) * 100.0, 2) if total > 0 else 0.0
        passed = score_pct >= session.passing_score

        grade_label = "F"
        sorted_rules = sorted(
            settings.grade_rules, key=lambda r: r.min_percent, reverse=True
        )
        for rule in sorted_rules:
            if score_pct >= rule.min_percent:
                grade_label = rule.label
                break

        return ExamResult(
            result_id=new_id(),
            quiz_id=session.quiz_id,
            quiz_title=session.quiz_title,
            mode=session.mode,
            total_questions=total,
            correct_count=correct,
            incorrect_count=incorrect,
            unanswered_count=unanswered,
            score_percent=score_pct,
            grade_label=grade_label,
            passed=passed,
            duration_seconds=session.elapsed_seconds,
            completed_at=now_iso(),
            passing_score=session.passing_score,
            time_limit_seconds=session.time_limit_seconds,
            font_size=session.font_size,
            source_start_question=session.source_start_question,
            source_end_question=session.source_end_question,
            question_ids=[pq.question.id for pq in session.presented_questions],
            category_breakdown=cat_stats,
            question_reviews=reviews,
        )

    @staticmethod
    def _resolve_question_from_review(
        rev: dict[str, Any], q_lookup: dict[str, Question]
    ) -> Question | None:
        qid = str(rev.get("question_id") or "")
        if qid and qid in q_lookup:
            return q_lookup[qid]
        rev_choices = rev.get("choices") or []
        rebuilt_choices: list[Choice] = []
        rebuilt_correct: list[str] = []
        for c in rev_choices:
            cid = str(c.get("id") or new_id())
            rebuilt_choices.append(Choice(id=cid, text=str(c.get("text", ""))))
            if c.get("is_correct"):
                rebuilt_correct.append(cid)
        if not rebuilt_choices or not rebuilt_correct:
            return None
        return Question(
            id=qid or new_id(),
            text=str(rev.get("question_text", "")),
            question_type=str(
                rev.get("question_type")
                or ("multiple" if len(rebuilt_correct) > 1 else "single")
            ),
            choices=rebuilt_choices,
            correct_choice_ids=rebuilt_correct,
            category=str(rev.get("category") or "General"),
            difficulty=str(rev.get("difficulty") or "Medium"),
            explanation=str(rev.get("explanation") or ""),
            marked_for_study=bool(rev.get("marked_for_study", False)),
            marked_very_difficult=bool(rev.get("marked_very_difficult", False)),
            correct_streak=int(rev.get("correct_streak", 0) or 0),
        )

    @staticmethod
    def build_wrong_questions_quiz(result: ExamResult, repo: Any = None) -> Quiz:
        """Build a runnable Quiz containing only the incorrectly answered questions from an ExamResult."""
        q_lookup: dict[str, Question] = {}
        if repo is not None:
            for qz in repo.list_quizzes():
                for q in qz.questions:
                    q_lookup[q.id] = q

        wrong_questions: list[Question] = []
        seen_ids: set[str] = set()
        for rev in result.question_reviews:
            if rev.get("status") != "incorrect":
                continue
            q_obj = ExamEngine._resolve_question_from_review(rev, q_lookup)
            if q_obj is not None and q_obj.id not in seen_ids:
                seen_ids.add(q_obj.id)
                wrong_questions.append(q_obj)

        if not wrong_questions:
            raise ValueError("No incorrectly answered questions were found in that exam attempt.")

        return Quiz(
            id=result.quiz_id or f"wrong_{new_id()}",
            title=f"{result.quiz_title} — Wrong Answers Drill",
            description=f"{len(wrong_questions)} missed question(s) from {result.quiz_title}",
            questions=wrong_questions,
            default_time_limit_minutes=max(10, len(wrong_questions) * 2),
            passing_score=result.passing_score or 70.0,
        )

    @staticmethod
    def build_weakest_category_quiz(
        history: list[ExamResult], quizzes: list[Quiz]
    ) -> tuple[Quiz, str, float]:
        """
        Identify the category with the lowest historical accuracy across available quizzes
        and build a focused drill Quiz for that category.
        """
        available_by_cat: dict[str, list[Question]] = {}
        for qz in quizzes:
            for q in qz.questions:
                if q.choices and q.correct_choice_ids:
                    cat = (q.category or "General").strip() or "General"
                    available_by_cat.setdefault(cat, []).append(q)

        if not available_by_cat:
            raise ValueError("No quizzes with valid questions are available in your library.")

        cat_totals: dict[str, dict[str, int]] = {}
        for res in history:
            for cat_name, stats in (res.category_breakdown or {}).items():
                if cat_name not in available_by_cat:
                    continue
                tot = int(stats.get("total", 0) or 0)
                corr = int(stats.get("correct", 0) or 0)
                if tot > 0:
                    entry = cat_totals.setdefault(cat_name, {"total": 0, "correct": 0})
                    entry["total"] += tot
                    entry["correct"] += corr

        if not cat_totals:
            raise ValueError("Complete at least one exam attempt to identify your weakest category.")

        weakest_cat = ""
        weakest_pct = 101.0
        for cat_name, stats in cat_totals.items():
            pct = (stats["correct"] / stats["total"]) * 100.0
            if pct < weakest_pct or (
                abs(pct - weakest_pct) < 1e-6 and stats["total"] > cat_totals.get(weakest_cat, {}).get("total", 0)
            ):
                weakest_pct = pct
                weakest_cat = cat_name

        cat_questions = available_by_cat[weakest_cat]
        drill_quiz = Quiz(
            id=f"weakcat_{new_id()}",
            title=f"Weakest Category Drill — {weakest_cat}",
            description=f"{len(cat_questions)} question(s) in {weakest_cat} (historical accuracy: {weakest_pct:.1f}%)",
            questions=cat_questions,
            default_time_limit_minutes=max(15, len(cat_questions) * 2),
            passing_score=70.0,
        )
        return drill_quiz, weakest_cat, round(weakest_pct, 1)

    @staticmethod
    def start_retake_session(
        result: ExamResult,
        repo: Any = None,
        shuffle_questions: bool = True,
        shuffle_choices: bool = True,
    ) -> ExamSession:
        """
        Build a brand-new ExamSession containing the exact same set of questions
        from a completed ExamResult, with answers reset and both questions and
        answer choices shuffled.
        """
        q_lookup: dict[str, Question] = {}
        if repo is not None:
            if result.quiz_id:
                parent_quiz = repo.get_quiz(result.quiz_id)
                if parent_quiz is not None:
                    for q in parent_quiz.questions:
                        q_lookup[q.id] = q
            if not q_lookup:
                for qz in repo.list_quizzes():
                    for q in qz.questions:
                        q_lookup[q.id] = q

        presented: list[PresentedQuestion] = []

        if result.question_reviews:
            for rev in result.question_reviews:
                qid = str(rev.get("question_id") or "")
                saved_q = q_lookup.get(qid)

                rev_choices = rev.get("choices") or []
                if saved_q is not None:
                    choice_by_id = {c.id: c for c in saved_q.choices}
                    ordered_choices = [
                        choice_by_id[str(c["id"])]
                        for c in rev_choices
                        if str(c.get("id")) in choice_by_id
                    ]
                    if len(ordered_choices) != len(saved_q.choices):
                        ordered_choices = list(saved_q.choices)
                    q_obj = saved_q
                else:
                    q_obj = ExamEngine._resolve_question_from_review(rev, q_lookup)
                    if q_obj is None:
                        continue
                    ordered_choices = list(q_obj.choices)

                if shuffle_choices:
                    random.shuffle(ordered_choices)

                presented.append(
                    PresentedQuestion(
                        question=q_obj,
                        displayed_choices=ordered_choices,
                        selected_choice_ids=[],
                        flagged=False,
                        time_spent_seconds=0.0,
                    )
                )
        elif result.question_ids and q_lookup:
            for qid in result.question_ids:
                q_obj = q_lookup.get(qid)
                if q_obj and q_obj.choices and q_obj.correct_choice_ids:
                    choices = list(q_obj.choices)
                    if shuffle_choices:
                        random.shuffle(choices)
                    presented.append(
                        PresentedQuestion(
                            question=q_obj,
                            displayed_choices=choices,
                            selected_choice_ids=[],
                            flagged=False,
                            time_spent_seconds=0.0,
                        )
                    )

        if not presented:
            raise ValueError(
                "Could not rebuild the questions for this exam attempt because the source questions are unavailable."
            )

        if shuffle_questions:
            random.shuffle(presented)

        time_limit = max(60, int(getattr(result, "time_limit_seconds", 3600) or 3600))
        font_sz = max(9, min(26, int(getattr(result, "font_size", 12) or 12)))

        return ExamSession(
            session_id=new_id(),
            quiz_id=result.quiz_id,
            quiz_title=result.quiz_title,
            mode=result.mode or "practice",
            presented_questions=presented,
            current_index=0,
            time_limit_seconds=time_limit,
            elapsed_seconds=0,
            passing_score=float(getattr(result, "passing_score", 70.0) or 70.0),
            font_size=font_sz,
            started_at=now_iso(),
            completed=False,
            source_start_question=result.source_start_question,
            source_end_question=result.source_end_question,
        )
