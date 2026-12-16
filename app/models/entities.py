from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
import uuid


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Choice:
    id: str
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "text": self.text}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Choice:
        return cls(
            id=str(data.get("id") or new_id()),
            text=str(data.get("text", "")),
        )


@dataclass
class Question:
    id: str
    text: str
    question_type: str = "single"
    choices: list[Choice] = field(default_factory=list)
    correct_choice_ids: list[str] = field(default_factory=list)
    category: str = "General"
    difficulty: str = "Medium"
    explanation: str = ""
    marked_for_study: bool = False
    marked_very_difficult: bool = False
    correct_streak: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "question_type": self.question_type,
            "choices": [c.to_dict() for c in self.choices],
            "correct_choice_ids": list(self.correct_choice_ids),
            "category": self.category,
            "difficulty": self.difficulty,
            "explanation": self.explanation,
            "marked_for_study": self.marked_for_study,
            "marked_very_difficult": self.marked_very_difficult,
            "correct_streak": int(self.correct_streak),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Question:
        q_type = str(data.get("question_type", "single")).lower().strip()
        if q_type not in ("single", "multiple"):
            q_type = "single"
        return cls(
            id=str(data.get("id") or new_id()),
            text=str(data.get("text", "")),
            question_type=q_type,
            choices=[Choice.from_dict(c) for c in data.get("choices", [])],
            correct_choice_ids=[str(x) for x in data.get("correct_choice_ids", [])],
            category=str(data.get("category") or "General"),
            difficulty=str(data.get("difficulty") or "Medium"),
            explanation=str(data.get("explanation") or ""),
            marked_for_study=bool(data.get("marked_for_study", False)),
            marked_very_difficult=bool(data.get("marked_very_difficult", False)),
            correct_streak=max(0, int(data.get("correct_streak", 0) or 0)),
        )


@dataclass
class Quiz:
    id: str
    title: str
    description: str = ""
    questions: list[Question] = field(default_factory=list)
    default_time_limit_minutes: int = 60
    passing_score: float = 70.0
    source_file_path: str = ""
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "questions": [q.to_dict() for q in self.questions],
            "default_time_limit_minutes": self.default_time_limit_minutes,
            "passing_score": self.passing_score,
            "source_file_path": self.source_file_path,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Quiz:
        return cls(
            id=str(data.get("id") or new_id()),
            title=str(data.get("title") or "Untitled Quiz"),
            description=str(data.get("description") or ""),
            questions=[Question.from_dict(q) for q in data.get("questions", [])],
            default_time_limit_minutes=int(data.get("default_time_limit_minutes", 60)),
            passing_score=float(data.get("passing_score", 70.0)),
            source_file_path=str(data.get("source_file_path") or ""),
            created_at=str(data.get("created_at") or now_iso()),
            updated_at=str(data.get("updated_at") or now_iso()),
        )


@dataclass
class PresentedQuestion:
    question: Question
    displayed_choices: list[Choice]
    selected_choice_ids: list[str] = field(default_factory=list)
    flagged: bool = False
    time_spent_seconds: float = 0.0

    def is_answered(self) -> bool:
        return len(self.selected_choice_ids) > 0

    def is_correct(self) -> bool:
        return set(self.selected_choice_ids) == set(self.question.correct_choice_ids)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question.to_dict(),
            "displayed_choices": [c.to_dict() for c in self.displayed_choices],
            "selected_choice_ids": list(self.selected_choice_ids),
            "flagged": self.flagged,
            "time_spent_seconds": self.time_spent_seconds,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PresentedQuestion:
        return cls(
            question=Question.from_dict(data["question"]),
            displayed_choices=[Choice.from_dict(c) for c in data.get("displayed_choices", [])],
            selected_choice_ids=[str(x) for x in data.get("selected_choice_ids", [])],
            flagged=bool(data.get("flagged", False)),
            time_spent_seconds=float(data.get("time_spent_seconds", 0.0)),
        )


@dataclass
class ExamSession:
    session_id: str
    quiz_id: str
    quiz_title: str
    mode: str = "practice"
    presented_questions: list[PresentedQuestion] = field(default_factory=list)
    current_index: int = 0
    time_limit_seconds: int = 3600
    elapsed_seconds: int = 0
    passing_score: float = 70.0
    font_size: int = 12
    started_at: str = field(default_factory=now_iso)
    completed: bool = False
    source_start_question: int | None = None
    source_end_question: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "quiz_id": self.quiz_id,
            "quiz_title": self.quiz_title,
            "mode": self.mode,
            "presented_questions": [pq.to_dict() for pq in self.presented_questions],
            "current_index": self.current_index,
            "time_limit_seconds": self.time_limit_seconds,
            "elapsed_seconds": self.elapsed_seconds,
            "passing_score": self.passing_score,
            "font_size": self.font_size,
            "started_at": self.started_at,
            "completed": self.completed,
            "source_start_question": self.source_start_question,
            "source_end_question": self.source_end_question,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ExamSession:
        raw_start = data.get("source_start_question")
        raw_end = data.get("source_end_question")
        return cls(
            session_id=str(data.get("session_id") or new_id()),
            quiz_id=str(data.get("quiz_id") or ""),
            quiz_title=str(data.get("quiz_title") or "Exam"),
            mode=str(data.get("mode") or "practice"),
            presented_questions=[
                PresentedQuestion.from_dict(pq) for pq in data.get("presented_questions", [])
            ],
            current_index=int(data.get("current_index", 0)),
            time_limit_seconds=int(data.get("time_limit_seconds", 3600)),
            elapsed_seconds=int(data.get("elapsed_seconds", 0)),
            passing_score=float(data.get("passing_score", 70.0)),
            font_size=max(9, min(26, int(data.get("font_size", 12)))),
            started_at=str(data.get("started_at") or now_iso()),
            completed=bool(data.get("completed", False)),
            source_start_question=int(raw_start) if raw_start is not None else None,
            source_end_question=int(raw_end) if raw_end is not None else None,
        )


@dataclass
class ExamResult:
    result_id: str
    quiz_id: str
    quiz_title: str
    mode: str
    total_questions: int
    correct_count: int
    incorrect_count: int
    unanswered_count: int
    score_percent: float
    grade_label: str
    passed: bool
    duration_seconds: int
    completed_at: str = field(default_factory=now_iso)
    passing_score: float = 70.0
    time_limit_seconds: int = 3600
    font_size: int = 12
    source_start_question: int | None = None
    source_end_question: int | None = None
    question_ids: list[str] = field(default_factory=list)
    category_breakdown: dict[str, dict[str, int]] = field(default_factory=dict)
    question_reviews: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "result_id": self.result_id,
            "quiz_id": self.quiz_id,
            "quiz_title": self.quiz_title,
            "mode": self.mode,
            "total_questions": self.total_questions,
            "correct_count": self.correct_count,
            "incorrect_count": self.incorrect_count,
            "unanswered_count": self.unanswered_count,
            "score_percent": self.score_percent,
            "grade_label": self.grade_label,
            "passed": self.passed,
            "duration_seconds": self.duration_seconds,
            "completed_at": self.completed_at,
            "passing_score": self.passing_score,
            "time_limit_seconds": self.time_limit_seconds,
            "font_size": self.font_size,
            "source_start_question": self.source_start_question,
            "source_end_question": self.source_end_question,
            "question_ids": list(self.question_ids),
            "category_breakdown": self.category_breakdown,
            "question_reviews": self.question_reviews,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ExamResult:
        reviews = list(data.get("question_reviews", []))
        q_ids = [str(x) for x in data.get("question_ids", [])]
        if not q_ids and reviews:
            q_ids = [str(r.get("question_id") or "") for r in reviews if r.get("question_id")]
        raw_start = data.get("source_start_question")
        raw_end = data.get("source_end_question")
        return cls(
            result_id=str(data.get("result_id") or new_id()),
            quiz_id=str(data.get("quiz_id") or ""),
            quiz_title=str(data.get("quiz_title") or "Exam"),
            mode=str(data.get("mode") or "practice"),
            total_questions=int(data.get("total_questions", 0)),
            correct_count=int(data.get("correct_count", 0)),
            incorrect_count=int(data.get("incorrect_count", 0)),
            unanswered_count=int(data.get("unanswered_count", 0)),
            score_percent=float(data.get("score_percent", 0.0)),
            grade_label=str(data.get("grade_label") or "F"),
            passed=bool(data.get("passed", False)),
            duration_seconds=int(data.get("duration_seconds", 0)),
            completed_at=str(data.get("completed_at") or now_iso()),
            passing_score=float(data.get("passing_score", 70.0)),
            time_limit_seconds=int(data.get("time_limit_seconds", 3600)),
            font_size=max(9, min(26, int(data.get("font_size", 12)))),
            source_start_question=int(raw_start) if raw_start is not None else None,
            source_end_question=int(raw_end) if raw_end is not None else None,
            question_ids=q_ids,
            category_breakdown=dict(data.get("category_breakdown", {})),
            question_reviews=reviews,
        )


@dataclass
class GradeRule:
    min_percent: float
    label: str

    def to_dict(self) -> dict[str, Any]:
        return {"min_percent": self.min_percent, "label": self.label}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GradeRule:
        return cls(
            min_percent=float(data.get("min_percent", 0.0)),
            label=str(data.get("label", "F")),
        )


@dataclass
class AppSettings:
    theme: str = "dark"
    default_passing_score: float = 70.0
    default_font_size: int = 12
    auto_mark_very_difficult_on_study_wrong: bool = True
    auto_graduate_enabled: bool = True
    auto_graduate_streak_target: int = 2
    question_pace_warning_seconds: int = 90
    grade_rules: list[GradeRule] = field(
        default_factory=lambda: [
            GradeRule(90.0, "A (Distinction)"),
            GradeRule(80.0, "B (Merit)"),
            GradeRule(70.0, "C (Pass)"),
            GradeRule(60.0, "D (Marginal)"),
            GradeRule(0.0, "F (Fail)"),
        ]
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "theme": self.theme,
            "default_passing_score": self.default_passing_score,
            "default_font_size": self.default_font_size,
            "auto_mark_very_difficult_on_study_wrong": self.auto_mark_very_difficult_on_study_wrong,
            "auto_graduate_enabled": self.auto_graduate_enabled,
            "auto_graduate_streak_target": int(self.auto_graduate_streak_target),
            "question_pace_warning_seconds": int(self.question_pace_warning_seconds),
            "grade_rules": [g.to_dict() for g in self.grade_rules],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppSettings:
        rules_raw = data.get("grade_rules")
        rules = (
            [GradeRule.from_dict(r) for r in rules_raw]
            if rules_raw
            else cls().grade_rules
        )
        return cls(
            theme=str(data.get("theme") or "dark"),
            default_passing_score=float(data.get("default_passing_score", 70.0)),
            default_font_size=max(9, min(26, int(data.get("default_font_size", 12)))),
            auto_mark_very_difficult_on_study_wrong=bool(
                data.get("auto_mark_very_difficult_on_study_wrong", True)
            ),
            auto_graduate_enabled=bool(data.get("auto_graduate_enabled", True)),
            auto_graduate_streak_target=max(
                1, min(10, int(data.get("auto_graduate_streak_target", 2) or 2))
            ),
            question_pace_warning_seconds=max(
                15, min(600, int(data.get("question_pace_warning_seconds", 90) or 90))
            ),
            grade_rules=rules,
        )
