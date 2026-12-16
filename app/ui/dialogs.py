from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QFontMetricsF
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.core.exam_engine import ExamConfig
from app.models.entities import AppSettings, Choice, GradeRule, Question, Quiz, new_id
from app.storage.repository import QuizFileCodec, QuizRepository


class ExamConfigDialog(QDialog):
    """Configure exam launch options (including font size) before starting a session."""

    def __init__(
        self,
        quiz: Quiz,
        default_font_size: int = 12,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.quiz = quiz
        self.setWindowTitle(f"Start Exam — {quiz.title}")
        self.setMinimumWidth(580)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header = QLabel(f"{quiz.title} ({len(quiz.questions)} questions)")
        header.setObjectName("TitleLabel")
        header.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(header)

        form = QFormLayout()
        form.setSpacing(10)

        self.cmb_mode = QComboBox()
        self.cmb_mode.addItem("Practice Mode (Check Answer & Explanation Anytime)", "practice")
        self.cmb_mode.addItem("Timed Exam Simulation (Score & Review at End)", "exam")
        form.addRow("Session Mode:", self.cmb_mode)

        self.chk_shuffle_q = QCheckBox("Randomize question order")
        self.chk_shuffle_q.setChecked(True)
        form.addRow("Questions:", self.chk_shuffle_q)

        self.chk_shuffle_c = QCheckBox("Randomize answer choices")
        self.chk_shuffle_c.setChecked(True)
        form.addRow("Choices:", self.chk_shuffle_c)

        categories = sorted({q.category for q in quiz.questions if q.category})
        self.cmb_category = QComboBox()
        self.cmb_category.addItem("All Categories", None)
        for cat in categories:
            self.cmb_category.addItem(cat, cat)
        form.addRow("Category Filter:", self.cmb_category)

        difficulties = sorted({q.difficulty for q in quiz.questions if q.difficulty})
        self.cmb_difficulty = QComboBox()
        self.cmb_difficulty.addItem("All Difficulties", None)
        for diff in difficulties:
            self.cmb_difficulty.addItem(diff, diff)
        form.addRow("Difficulty Filter:", self.cmb_difficulty)

        total_q = max(1, len(quiz.questions))
        self._last_range_count = total_q

        range_box = QVBoxLayout()
        range_box.setContentsMargins(0, 0, 0, 0)
        range_box.setSpacing(5)

        range_row = QHBoxLayout()
        range_row.setContentsMargins(0, 0, 0, 0)
        range_row.setSpacing(10)

        lbl_from = QLabel("From:")
        self.spn_start_q = QSpinBox()
        self.spn_start_q.setObjectName("RangeSpinBox")
        self.spn_start_q.setRange(1, total_q)
        self.spn_start_q.setValue(1)
        self.spn_start_q.setToolTip("First question number to include (1-based)")

        lbl_to = QLabel("To:")
        self.spn_end_q = QSpinBox()
        self.spn_end_q.setObjectName("RangeSpinBox")
        self.spn_end_q.setRange(1, total_q)
        self.spn_end_q.setValue(total_q)
        self.spn_end_q.setToolTip("Last question number to include (inclusive)")

        range_row.addWidget(lbl_from)
        range_row.addWidget(self.spn_start_q)
        range_row.addSpacing(4)
        range_row.addWidget(lbl_to)
        range_row.addWidget(self.spn_end_q)
        range_row.addStretch()

        self.lbl_range_info = QLabel(f"(All {total_q} questions)")
        self.lbl_range_info.setObjectName("SubtitleLabel")
        self.lbl_range_info.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_range_info.setWordWrap(True)

        range_box.addLayout(range_row)
        range_box.addWidget(self.lbl_range_info)
        form.addRow("Question Range:", range_box)

        self.spn_max_q = QSpinBox()
        self.spn_max_q.setRange(1, total_q)
        self.spn_max_q.setValue(total_q)
        form.addRow("Question Count:", self.spn_max_q)

        self.spn_start_q.valueChanged.connect(self._on_start_q_changed)
        self.spn_end_q.valueChanged.connect(self._on_end_q_changed)

        self.spn_minutes = QSpinBox()
        self.spn_minutes.setRange(1, 300)
        self.spn_minutes.setValue(max(1, quiz.default_time_limit_minutes))
        form.addRow("Time Limit (mins):", self.spn_minutes)

        self.spn_pass = QDoubleSpinBox()
        self.spn_pass.setRange(1.0, 100.0)
        self.spn_pass.setValue(quiz.passing_score)
        self.spn_pass.setSuffix(" %")
        form.addRow("Passing Score:", self.spn_pass)

        self.spn_font_size = QSpinBox()
        self.spn_font_size.setRange(9, 26)
        self.spn_font_size.setValue(max(9, min(26, int(default_font_size))))
        self.spn_font_size.setSuffix(" pt")
        self.spn_font_size.valueChanged.connect(self._update_font_preview)
        form.addRow("Exam Font Size:", self.spn_font_size)

        layout.addLayout(form)

        self.lbl_font_preview = QLabel("Preview: Sample exam question & choice text size")
        self.lbl_font_preview.setObjectName("QuestionPromptLabel")
        self.lbl_font_preview.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_font_preview.setWordWrap(True)
        layout.addWidget(self.lbl_font_preview)
        self._update_font_preview(self.spn_font_size.value())

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Launch Exam")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("PrimaryButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_start_q_changed(self, start_val: int) -> None:
        if start_val > self.spn_end_q.value():
            self.spn_end_q.blockSignals(True)
            self.spn_end_q.setValue(start_val)
            self.spn_end_q.blockSignals(False)
        self._sync_range_controls()

    def _on_end_q_changed(self, end_val: int) -> None:
        if end_val < self.spn_start_q.value():
            self.spn_start_q.blockSignals(True)
            self.spn_start_q.setValue(end_val)
            self.spn_start_q.blockSignals(False)
        self._sync_range_controls()

    def _sync_range_controls(self) -> None:
        start_val = self.spn_start_q.value()
        end_val = self.spn_end_q.value()
        total_q = max(1, len(self.quiz.questions))
        range_count = max(1, end_val - start_val + 1)

        if start_val == 1 and end_val == total_q:
            self.lbl_range_info.setText(f"(All {total_q} questions)")
        else:
            self.lbl_range_info.setText(f"({range_count} selected: Q{start_val}–Q{end_val})")

        prev_val = self.spn_max_q.value()
        self.spn_max_q.setRange(1, range_count)
        if prev_val == self._last_range_count or prev_val > range_count:
            self.spn_max_q.setValue(range_count)
        self._last_range_count = range_count

    def _update_font_preview(self, size: int) -> None:
        self.lbl_font_preview.setFont(QFont("Segoe UI", size))

    def get_config(self) -> ExamConfig:
        cat = self.cmb_category.currentData()
        diff = self.cmb_difficulty.currentData()
        return ExamConfig(
            mode=self.cmb_mode.currentData(),
            shuffle_questions=self.chk_shuffle_q.isChecked(),
            shuffle_choices=self.chk_shuffle_c.isChecked(),
            categories=[cat] if cat else None,
            difficulties=[diff] if diff else None,
            start_question=self.spn_start_q.value(),
            end_question=self.spn_end_q.value(),
            max_questions=self.spn_max_q.value(),
            time_limit_minutes=self.spn_minutes.value(),
            passing_score=self.spn_pass.value(),
            font_size=self.spn_font_size.value(),
        )


class QuestionEditorDialog(QDialog):
    """Multi-line editor for adding or updating a single question (up to 8 choices)."""

    def __init__(self, question: Question | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.question = question
        self.result_question: Question | None = None
        self.setWindowTitle("Edit Question" if question else "New Question")
        self.setMinimumSize(720, 680)

        mono = QFont("Consolas", 10)
        mono.setStyleHint(QFont.StyleHint.Monospace)

        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setSpacing(10)

        layout.addWidget(QLabel("Question Prompt (supports multi-line SQL, schemas, commands):"))
        tab_px = QFontMetricsF(mono).horizontalAdvance(' ') * 4
        self.txt_prompt = QPlainTextEdit()
        self.txt_prompt.setFont(mono)
        self.txt_prompt.setTabStopDistance(tab_px)
        self.txt_prompt.setMinimumHeight(140)
        layout.addWidget(self.txt_prompt)

        meta_row = QHBoxLayout()
        self.cmb_type = QComboBox()
        self.cmb_type.addItem("Single Choice", "single")
        self.cmb_type.addItem("Multiple Choice", "multiple")

        self.txt_category = QLineEdit("General")
        self.cmb_difficulty = QComboBox()
        self.cmb_difficulty.addItems(["Easy", "Medium", "Hard"])
        self.cmb_difficulty.setCurrentText("Medium")

        meta_row.addWidget(QLabel("Type:"))
        meta_row.addWidget(self.cmb_type)
        meta_row.addWidget(QLabel("Category:"))
        meta_row.addWidget(self.txt_category)
        meta_row.addWidget(QLabel("Difficulty:"))
        meta_row.addWidget(self.cmb_difficulty)
        layout.addLayout(meta_row)

        layout.addWidget(QLabel("Answer Choices (check all correct answers):"))
        self.choice_rows: list[tuple[QCheckBox, QPlainTextEdit, str]] = []
        letters = "ABCDEFGH"
        for letter in letters:
            row = QHBoxLayout()
            chk = QCheckBox(f"{letter})")
            txt = QPlainTextEdit()
            txt.setFont(mono)
            txt.setTabStopDistance(tab_px)
            txt.setMaximumHeight(44)
            txt.setPlaceholderText(f"Choice {letter} text...")
            cid = new_id()
            row.addWidget(chk, 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(txt, 1)
            layout.addLayout(row)
            self.choice_rows.append((chk, txt, cid))

        layout.addWidget(QLabel("Explanation (optional, supports multiple lines):"))
        self.txt_explanation = QPlainTextEdit()
        self.txt_explanation.setFont(mono)
        self.txt_explanation.setTabStopDistance(tab_px)
        self.txt_explanation.setMinimumHeight(90)
        layout.addWidget(self.txt_explanation)

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        if question:
            self.txt_prompt.setPlainText(question.text)
            idx_t = self.cmb_type.findData(question.question_type)
            if idx_t >= 0:
                self.cmb_type.setCurrentIndex(idx_t)
            self.txt_category.setText(question.category)
            self.cmb_difficulty.setCurrentText(question.difficulty)
            self.txt_explanation.setPlainText(question.explanation)

            for idx, ch in enumerate(question.choices[:8]):
                chk, txt, _old_id = self.choice_rows[idx]
                txt.setPlainText(ch.text)
                chk.setChecked(ch.id in question.correct_choice_ids)
                self.choice_rows[idx] = (chk, txt, ch.id)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    def _validate_and_accept(self) -> None:
        prompt = self.txt_prompt.toPlainText().strip("\n")
        if not prompt.strip():
            QMessageBox.warning(self, "Validation Error", "Question prompt cannot be empty.")
            return

        choices: list[Choice] = []
        correct_ids: list[str] = []
        for chk, txt, cid in self.choice_rows:
            val = txt.toPlainText().strip("\n")
            if val.strip():
                choices.append(Choice(id=cid, text=val))
                if chk.isChecked():
                    correct_ids.append(cid)

        if len(choices) < 2:
            QMessageBox.warning(self, "Validation Error", "Provide at least two choices.")
            return
        if not correct_ids:
            QMessageBox.warning(self, "Validation Error", "Select at least one correct choice.")
            return

        q_type = self.cmb_type.currentData()
        if q_type == "single" and len(correct_ids) > 1:
            q_type = "multiple"

        self.result_question = Question(
            id=self.question.id if self.question else new_id(),
            text=prompt,
            question_type=q_type,
            choices=choices,
            correct_choice_ids=correct_ids,
            category=self.txt_category.text().strip() or "General",
            difficulty=self.cmb_difficulty.currentText(),
            explanation=self.txt_explanation.toPlainText().strip("\n"),
            marked_for_study=self.question.marked_for_study if self.question else False,
            marked_very_difficult=self.question.marked_very_difficult if self.question else False,
            correct_streak=self.question.correct_streak if self.question else 0,
        )
        self.accept()


class BulkPasteQuestionsDialog(QDialog):
    """Paste one or more formatted TXT question blocks to append directly into a quiz."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Paste Question Blocks (TXT Format)")
        self.setMinimumSize(700, 560)
        self.parsed_questions: list[Question] = []

        mono = QFont("Consolas", 10)
        mono.setStyleHint(QFont.StyleHint.Monospace)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        hint = QLabel(
            "Paste one or more questions below (end each question with {QB} or start each question with Q1:, Q2:, etc.):"
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.txt_bulk = QPlainTextEdit()
        self.txt_bulk.setFont(mono)
        self.txt_bulk.setTabStopDistance(QFontMetricsF(mono).horizontalAdvance(' ') * 4)
        self.txt_bulk.setPlaceholderText(
            "Q1: Your question text...\n"
            "A) Choice 1\n"
            "B) Choice 2\n"
            "ANSWER: A\n"
            "EXPLANATION: Optional explanation\n"
            "{QB}\n"
            "Q2: Second question...\n"
            "A) Option A\n"
            "B) Option B\n"
            "ANSWER: B"
        )
        layout.addWidget(self.txt_bulk, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Add Questions")
        buttons.accepted.connect(self._parse_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _parse_and_accept(self) -> None:
        raw = self.txt_bulk.toPlainText()
        if not raw.strip():
            QMessageBox.warning(self, "Empty Input", "Paste at least one question block first.")
            return
        try:
            quiz = QuizFileCodec.parse_txt_content(raw, title="Pasted")
            self.parsed_questions = quiz.questions
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Format Error", str(exc))


class ClipboardImportDialog(QDialog):
    """Import {QB} / Q: formatted question blocks directly from clipboard into a new or existing quiz."""

    def __init__(self, repo: QuizRepository, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.repo = repo
        self.result_quiz: Quiz | None = None
        self.result_summary: str = ""
        self.setWindowTitle("Paste Questions from Clipboard ({QB} / TXT)")
        self.setMinimumSize(740, 620)

        mono = QFont("Consolas", 10)
        mono.setStyleHint(QFont.StyleHint.Monospace)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        hint = QLabel(
            "Paste or review {QB}-delimited question blocks below to create a new quiz or append into an existing quiz:"
        )
        hint.setWordWrap(True)
        top_bar.addWidget(hint, 1)

        btn_reload_clip = QPushButton("Paste from Clipboard")
        btn_reload_clip.clicked.connect(self._load_from_clipboard)
        top_bar.addWidget(btn_reload_clip)
        layout.addLayout(top_bar)

        self.txt_content = QPlainTextEdit()
        self.txt_content.setFont(mono)
        self.txt_content.setTabStopDistance(QFontMetricsF(mono).horizontalAdvance(' ') * 4)
        self.txt_content.setPlaceholderText(
            "Q: Which command displays the current database instance status?\n"
            "A) SELECT status FROM v$instance;\n"
            "B) SHOW PARAMETER status;\n"
            "ANSWER: A\n"
            "EXPLANATION: V$INSTANCE exposes the STATUS column (OPEN, MOUNTED, STARTED).\n"
            "{QB}"
        )
        self.txt_content.textChanged.connect(self._update_parse_preview)
        layout.addWidget(self.txt_content, 1)

        self.lbl_parse_status = QLabel("Paste question blocks above to preview.")
        self.lbl_parse_status.setObjectName("BadgeLabel")
        self.lbl_parse_status.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_parse_status.setWordWrap(True)
        layout.addWidget(self.lbl_parse_status)

        dest_card = QFrame()
        dest_card.setObjectName("Card")
        dest_layout = QVBoxLayout(dest_card)
        dest_layout.setContentsMargins(14, 12, 14, 12)
        dest_layout.setSpacing(8)

        self.rad_new_quiz = QRadioButton("Create a New Quiz:")
        self.rad_new_quiz.setChecked(True)
        new_row = QHBoxLayout()
        new_row.addWidget(self.rad_new_quiz)
        default_title = f"Clipboard Study Pack ({datetime.now().strftime('%Y-%m-%d %H:%M')})"
        self.txt_new_title = QLineEdit(default_title)
        new_row.addWidget(self.txt_new_title, 1)
        dest_layout.addLayout(new_row)

        existing_quizzes = self.repo.list_quizzes()
        self.rad_append_quiz = QRadioButton("Append / Merge into Existing Quiz:")
        append_row = QHBoxLayout()
        append_row.addWidget(self.rad_append_quiz)
        self.cmb_target_quiz = QComboBox()
        for qz in existing_quizzes:
            self.cmb_target_quiz.addItem(f"{qz.title} ({len(qz.questions)} questions)", qz.id)
        append_row.addWidget(self.cmb_target_quiz, 1)
        dest_layout.addLayout(append_row)

        self.chk_skip_dups = QCheckBox("Skip duplicate question prompts when appending")
        self.chk_skip_dups.setChecked(True)
        dest_layout.addWidget(self.chk_skip_dups)

        if not existing_quizzes:
            self.rad_append_quiz.setEnabled(False)
            self.cmb_target_quiz.setEnabled(False)
            self.chk_skip_dups.setEnabled(False)

        self.rad_new_quiz.toggled.connect(self._sync_destination_controls)
        self._sync_destination_controls()
        layout.addWidget(dest_card)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Import Questions")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("PrimaryButton")
        buttons.accepted.connect(self._import_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._load_from_clipboard()

    def _sync_destination_controls(self) -> None:
        is_new = self.rad_new_quiz.isChecked()
        self.txt_new_title.setEnabled(is_new)
        has_existing = self.cmb_target_quiz.count() > 0
        self.cmb_target_quiz.setEnabled((not is_new) and has_existing)
        self.chk_skip_dups.setEnabled((not is_new) and has_existing)

    def _load_from_clipboard(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            clip_text = cb.text() or ""
            if clip_text.strip():
                self.txt_content.setPlainText(clip_text)

    def _update_parse_preview(self) -> None:
        raw = self.txt_content.toPlainText()
        if not raw.strip():
            self.lbl_parse_status.setText("Paste question blocks above to preview.")
            return
        try:
            parsed = QuizFileCodec.parse_txt_content(raw, title="Preview")
            self.lbl_parse_status.setText(
                f"Ready: {len(parsed.questions)} valid question(s) detected."
            )
        except Exception as exc:
            self.lbl_parse_status.setText(f"Format check: {exc}")

    def _import_and_accept(self) -> None:
        raw = self.txt_content.toPlainText()
        if not raw.strip():
            QMessageBox.warning(self, "Empty Input", "Paste at least one formatted question first.")
            return

        try:
            parsed_quiz = QuizFileCodec.parse_txt_content(
                raw,
                title=self.txt_new_title.text().strip() or "Clipboard Study Pack",
                source_name="clipboard",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Format Error", str(exc))
            return

        if self.rad_new_quiz.isChecked():
            title = self.txt_new_title.text().strip()
            if not title:
                QMessageBox.warning(self, "Validation Error", "Enter a title for the new quiz.")
                return
            parsed_quiz.title = title
            self.repo.save_quiz(parsed_quiz)
            self.result_quiz = parsed_quiz
            self.result_summary = (
                f"Created '{parsed_quiz.title}' with {len(parsed_quiz.questions)} question(s)."
            )
            self.accept()
            return

        target_id = self.cmb_target_quiz.currentData()
        target_quiz = self.repo.get_quiz(str(target_id)) if target_id else None
        if target_quiz is None:
            QMessageBox.warning(self, "Select a Quiz", "Choose an existing quiz to append into.")
            return

        if self.chk_skip_dups.isChecked():
            merged, report = QuizFileCodec.analyze_and_merge_banks(
                target_quiz.questions,
                parsed_quiz.questions,
                conflict_policy="keep_primary",
            )
            target_quiz.questions = merged
            self.repo.save_quiz(target_quiz)
            self.result_quiz = target_quiz
            self.result_summary = (
                f"Appended {report['added']} new question(s) to '{target_quiz.title}' "
                f"(skipped {report['duplicates_skipped']} duplicate(s), "
                f"{report['conflict_count']} conflict(s) kept as existing)."
            )
        else:
            for q in parsed_quiz.questions:
                target_quiz.questions.append(
                    QuizFileCodec._clone_question_fresh_ids(q, preserve_marks=False)
                )
            self.repo.save_quiz(target_quiz)
            self.result_quiz = target_quiz
            self.result_summary = (
                f"Appended {len(parsed_quiz.questions)} question(s) to '{target_quiz.title}'."
            )
        self.accept()


class MergeQuizzesDialog(QDialog):
    """Compare, deduplicate, and merge two question banks (from Library or File) with conflict control."""

    def __init__(
        self,
        repo: QuizRepository,
        preselected_quiz_id: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.repo = repo
        self.quizzes = self.repo.list_quizzes()
        self.external_incoming_quiz: Quiz | None = None
        self.result_quiz: Quiz | None = None
        self.result_summary: str = ""

        self.setWindowTitle("Merge & Deduplicate Question Banks")
        self.setMinimumSize(760, 620)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        intro = QLabel(
            "Combine two question banks while automatically removing duplicate prompts, "
            "preserving your Study List and Very Difficult marks, and resolving any answer differences."
        )
        intro.setWordWrap(True)
        intro.setObjectName("SubtitleLabel")
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)

        self.cmb_base = QComboBox()
        for qz in self.quizzes:
            self.cmb_base.addItem(f"{qz.title} ({len(qz.questions)} questions)", qz.id)
        if preselected_quiz_id:
            idx = self.cmb_base.findData(preselected_quiz_id)
            if idx >= 0:
                self.cmb_base.setCurrentIndex(idx)
        form.addRow("Primary (Base) Quiz:", self.cmb_base)

        sec_row = QHBoxLayout()
        self.cmb_secondary = QComboBox()
        self._populate_secondary_combo()
        btn_load_file = QPushButton("Load File...")
        btn_load_file.setToolTip("Compare and merge directly against a .txt, .json, or .csv file")
        btn_load_file.clicked.connect(self._load_secondary_file)
        sec_row.addWidget(self.cmb_secondary, 1)
        sec_row.addWidget(btn_load_file)
        form.addRow("Secondary Source:", sec_row)

        self.cmb_conflict = QComboBox()
        self.cmb_conflict.addItem(
            "Keep Primary Quiz Answer (Skip Conflicting Prompts)", "keep_primary"
        )
        self.cmb_conflict.addItem(
            "Use Secondary Quiz Answer (Overwrite Content, Keep Marks)", "use_incoming"
        )
        self.cmb_conflict.addItem(
            "Keep Both Versions (Append Conflicting Prompt)", "keep_both"
        )
        form.addRow("When Answers Differ:", self.cmb_conflict)

        self.rad_in_place = QRadioButton("Update Primary Quiz In-Place (preserves history & marks)")
        self.rad_in_place.setChecked(True)
        self.rad_new_copy = QRadioButton("Save as a New Combined Quiz:")
        new_title_row = QHBoxLayout()
        new_title_row.addWidget(self.rad_new_copy)
        self.txt_merged_title = QLineEdit()
        new_title_row.addWidget(self.txt_merged_title, 1)

        dest_box = QVBoxLayout()
        dest_box.setSpacing(4)
        dest_box.addWidget(self.rad_in_place)
        dest_box.addLayout(new_title_row)
        form.addRow("Destination:", dest_box)

        layout.addLayout(form)

        self.lbl_diff_summary = QLabel("Select two sources to preview merge results.")
        self.lbl_diff_summary.setObjectName("BadgeLabel")
        self.lbl_diff_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_diff_summary.setWordWrap(True)
        layout.addWidget(self.lbl_diff_summary)

        layout.addWidget(QLabel("Detected Answer / Choice Conflicts (Same Prompt, Different Answer):"))
        mono = QFont("Consolas", 9.5)
        mono.setStyleHint(QFont.StyleHint.Monospace)
        self.txt_conflicts = QPlainTextEdit()
        self.txt_conflicts.setReadOnly(True)
        self.txt_conflicts.setFont(mono)
        self.txt_conflicts.setMinimumHeight(170)
        layout.addWidget(self.txt_conflicts, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.btn_merge_ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.btn_merge_ok.setText("Merge Question Banks")
        self.btn_merge_ok.setObjectName("PrimaryButton")
        buttons.accepted.connect(self._execute_merge)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.cmb_base.currentIndexChanged.connect(self._on_base_changed)
        self.cmb_secondary.currentIndexChanged.connect(self._refresh_preview)
        self.cmb_conflict.currentIndexChanged.connect(self._refresh_preview)
        self.rad_in_place.toggled.connect(self._sync_dest_inputs)

        self._sync_default_merged_title()
        self._sync_dest_inputs()
        self._refresh_preview()

    def _populate_secondary_combo(self) -> None:
        base_id = self.cmb_base.currentData()
        self.cmb_secondary.blockSignals(True)
        self.cmb_secondary.clear()
        for qz in self.quizzes:
            if qz.id != base_id:
                self.cmb_secondary.addItem(
                    f"[Library] {qz.title} ({len(qz.questions)} questions)",
                    ("quiz", qz.id),
                )
        if self.external_incoming_quiz is not None:
            eq = self.external_incoming_quiz
            self.cmb_secondary.addItem(
                f"[File] {eq.title} ({len(eq.questions)} questions)",
                ("file", eq.id),
            )
            self.cmb_secondary.setCurrentIndex(self.cmb_secondary.count() - 1)
        self.cmb_secondary.blockSignals(False)

    def _on_base_changed(self) -> None:
        self._populate_secondary_combo()
        self._sync_default_merged_title()
        self._refresh_preview()

    def _sync_default_merged_title(self) -> None:
        base_quiz = self._get_base_quiz()
        if base_quiz is not None:
            self.txt_merged_title.setText(f"{base_quiz.title} (Merged)")

    def _sync_dest_inputs(self) -> None:
        self.txt_merged_title.setEnabled(self.rad_new_copy.isChecked())

    def _load_secondary_file(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Select Secondary Quiz File to Merge",
            "",
            "Quiz Files (*.txt *.json *.csv);;Text Files (*.txt);;JSON Files (*.json);;CSV Files (*.csv)",
        )
        if not path_str:
            return
        try:
            self.external_incoming_quiz = QuizFileCodec.import_from_file(Path(path_str))
            self._populate_secondary_combo()
            self._refresh_preview()
        except Exception as exc:
            QMessageBox.critical(self, "Import Failed", str(exc))

    def _get_base_quiz(self) -> Quiz | None:
        base_id = self.cmb_base.currentData()
        if not base_id:
            return None
        return self.repo.get_quiz(str(base_id))

    def _get_secondary_quiz(self) -> Quiz | None:
        sec_data = self.cmb_secondary.currentData()
        if not sec_data:
            return None
        kind, ident = sec_data
        if kind == "file":
            return self.external_incoming_quiz
        return self.repo.get_quiz(str(ident))

    def _refresh_preview(self) -> None:
        base_qz = self._get_base_quiz()
        sec_qz = self._get_secondary_quiz()
        if base_qz is None or sec_qz is None:
            self.lbl_diff_summary.setText(
                "Select a second quiz from your library or click 'Load File...' to preview."
            )
            self.txt_conflicts.setPlainText("")
            self.btn_merge_ok.setEnabled(False)
            return

        self.btn_merge_ok.setEnabled(True)
        policy = str(self.cmb_conflict.currentData() or "keep_primary")
        _merged, report = QuizFileCodec.analyze_and_merge_banks(
            base_qz.questions, sec_qz.questions, conflict_policy=policy
        )
        self.lbl_diff_summary.setText(
            f"Primary: {report['primary_count']}  |  Incoming: {report['incoming_count']}  |  "
            f"Duplicates Skipped: {report['duplicates_skipped']}  |  "
            f"Conflicts: {report['conflict_count']}  |  "
            f"New Added: {report['added']}  |  Merged Total: {report['merged_total']}"
        )

        conflicts = report["conflicts"]
        if not conflicts:
            self.txt_conflicts.setPlainText(
                "No answer conflicts detected between these two question banks."
            )
        else:
            lines: list[str] = []
            for idx, item in enumerate(conflicts, start=1):
                lines.append(f"{idx}. {item['prompt_preview']}")
                lines.append(f"   Primary Answer  : {item['base_answer']}")
                lines.append(f"   Secondary Answer: {item['incoming_answer']}")
                lines.append("")
            self.txt_conflicts.setPlainText("\n".join(lines).strip())

    def _execute_merge(self) -> None:
        base_qz = self._get_base_quiz()
        sec_qz = self._get_secondary_quiz()
        if base_qz is None or sec_qz is None:
            QMessageBox.warning(self, "Missing Source", "Choose both a primary and secondary source.")
            return

        policy = str(self.cmb_conflict.currentData() or "keep_primary")
        merged_questions, report = QuizFileCodec.analyze_and_merge_banks(
            base_qz.questions, sec_qz.questions, conflict_policy=policy
        )

        if self.rad_in_place.isChecked():
            base_qz.questions = merged_questions
            self.repo.save_quiz(base_qz)
            self.result_quiz = base_qz
            self.result_summary = (
                f"Merged into '{base_qz.title}': {report['merged_total']} total questions "
                f"(+{report['added']} added, {report['duplicates_skipped']} duplicate(s) skipped, "
                f"{report['conflict_count']} conflict(s))."
            )
        else:
            new_title = self.txt_merged_title.text().strip()
            if not new_title:
                QMessageBox.warning(self, "Validation Error", "Enter a title for the new combined quiz.")
                return
            cloned_questions = [
                QuizFileCodec._clone_question_fresh_ids(q, preserve_marks=True)
                for q in merged_questions
            ]
            new_quiz = Quiz(
                id=new_id(),
                title=new_title,
                description=f"Merged from '{base_qz.title}' + '{sec_qz.title}' ({len(cloned_questions)} questions)",
                questions=cloned_questions,
                default_time_limit_minutes=max(30, len(cloned_questions) * 2),
                passing_score=base_qz.passing_score,
            )
            self.repo.save_quiz(new_quiz)
            self.result_quiz = new_quiz
            self.result_summary = (
                f"Created combined quiz '{new_quiz.title}' with {len(cloned_questions)} questions "
                f"({report['duplicates_skipped']} duplicate(s) skipped, {report['conflict_count']} conflict(s))."
            )

        self.accept()


class QuizEditorDialog(QDialog):
    """Create or edit a full quiz and manage its question list."""

    def __init__(self, quiz: Quiz | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.quiz = quiz or Quiz(id=new_id(), title="New Quiz")
        self.questions: list[Question] = [Question.from_dict(q.to_dict()) for q in self.quiz.questions]
        self._visible_question_indices: list[int] = []
        self.setWindowTitle("Quiz Editor")
        self.setMinimumSize(760, 620)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.txt_title = QLineEdit(self.quiz.title)
        self.txt_desc = QLineEdit(self.quiz.description)
        self.spn_time = QSpinBox()
        self.spn_time.setRange(1, 300)
        self.spn_time.setValue(self.quiz.default_time_limit_minutes)
        self.spn_pass = QDoubleSpinBox()
        self.spn_pass.setRange(1.0, 100.0)
        self.spn_pass.setValue(self.quiz.passing_score)
        self.spn_pass.setSuffix(" %")

        self.lbl_source_file = QLabel(
            self.quiz.source_file_path if self.quiz.source_file_path else "Not linked to a file yet"
        )
        self.lbl_source_file.setObjectName("SubtitleLabel")
        self.lbl_source_file.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_source_file.setWordWrap(True)

        form.addRow("Quiz Title:", self.txt_title)
        form.addRow("Description:", self.txt_desc)
        form.addRow("Default Time (mins):", self.spn_time)
        form.addRow("Passing Score:", self.spn_pass)
        form.addRow("Source File:", self.lbl_source_file)
        layout.addLayout(form)

        q_header_row = QHBoxLayout()
        self.lbl_q_list_header = QLabel("Questions:")
        self.lbl_q_list_header.setStyleSheet("font-weight: 700;")
        q_header_row.addWidget(self.lbl_q_list_header)
        q_header_row.addStretch()

        self.txt_search_q = QLineEdit()
        self.txt_search_q.setPlaceholderText("Search prompt, choices, or explanation...")
        self.txt_search_q.setFixedWidth(300)
        self.txt_search_q.textChanged.connect(self._refresh_list)
        q_header_row.addWidget(self.txt_search_q)
        layout.addLayout(q_header_row)

        self.lst_questions = QListWidget()
        layout.addWidget(self.lst_questions, 1)

        btn_row = QHBoxLayout()
        btn_add = QPushButton("+ Add Question")
        btn_add.setObjectName("PrimaryButton")
        btn_paste = QPushButton("Paste Questions (TXT)")
        btn_update_file = QPushButton("Update from File...")
        btn_update_file.setToolTip(
            "Reload questions from an updated TXT/JSON/CSV file while preserving marked study questions"
        )
        btn_edit = QPushButton("Edit Selected")
        btn_del = QPushButton("Remove Selected")
        btn_del.setObjectName("DangerButton")

        btn_add.clicked.connect(self._add_question)
        btn_paste.clicked.connect(self._bulk_paste_questions)
        btn_update_file.clicked.connect(self._update_from_file)
        btn_edit.clicked.connect(self._edit_question)
        btn_del.clicked.connect(self._delete_question)
        self.lst_questions.itemDoubleClicked.connect(lambda _item=None: self._edit_question())

        btn_row.addWidget(btn_add)
        btn_row.addWidget(btn_paste)
        btn_row.addWidget(btn_update_file)
        btn_row.addWidget(btn_edit)
        btn_row.addWidget(btn_del)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._refresh_list()

    @staticmethod
    def _matches_query(q: Question, tokens: list[str]) -> bool:
        if not tokens:
            return True
        haystack = " ".join(
            [
                q.text,
                q.category,
                q.difficulty,
                q.explanation,
                " ".join(c.text for c in q.choices),
            ]
        ).lower()
        return all(tok in haystack for tok in tokens)

    def _refresh_list(self) -> None:
        self.lst_questions.clear()
        self._visible_question_indices.clear()
        raw_query = self.txt_search_q.text().strip().lower() if hasattr(self, "txt_search_q") else ""
        tokens = [t for t in raw_query.split() if t]

        for orig_idx, q in enumerate(self.questions):
            if not self._matches_query(q, tokens):
                continue
            self._visible_question_indices.append(orig_idx)
            first_line = q.text.splitlines()[0] if q.text else "(empty)"
            preview = first_line[:75] + ("..." if len(first_line) > 75 else "")
            item = QListWidgetItem(
                f"Q{orig_idx + 1:02d} [{q.category} | {q.difficulty} | {q.question_type}] — {preview}"
            )
            self.lst_questions.addItem(item)

        if tokens:
            self.lbl_q_list_header.setText(
                f"Questions ({len(self._visible_question_indices)} of {len(self.questions)} matching):"
            )
        else:
            self.lbl_q_list_header.setText(f"Questions ({len(self.questions)}):")

    def _selected_original_index(self) -> int | None:
        row = self.lst_questions.currentRow()
        if 0 <= row < len(self._visible_question_indices):
            return self._visible_question_indices[row]
        return None

    def _add_question(self) -> None:
        dlg = QuestionEditorDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_question is not None:
            self.questions.append(dlg.result_question)
            self._refresh_list()

    def _bulk_paste_questions(self) -> None:
        dlg = BulkPasteQuestionsDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.parsed_questions:
            self.questions.extend(dlg.parsed_questions)
            self._refresh_list()
            QMessageBox.information(
                self,
                "Questions Added",
                f"Added {len(dlg.parsed_questions)} question(s) to this quiz.",
            )

    def _update_from_file(self) -> None:
        start_dir = ""
        if self.quiz.source_file_path:
            linked_p = Path(self.quiz.source_file_path)
            if linked_p.parent.exists():
                start_dir = str(linked_p.parent)

        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Select Updated Quiz File",
            start_dir,
            "Quiz Files (*.txt *.json *.csv);;Text Files (*.txt);;JSON Files (*.json);;CSV Files (*.csv)",
        )
        if not path_str:
            return
        file_path = Path(path_str)
        try:
            parsed_quiz = QuizFileCodec.import_from_file(file_path, title=self.quiz.title)
            merged_questions, stats = QuizFileCodec.merge_updated_questions(
                self.questions, parsed_quiz.questions
            )
            self.questions = merged_questions
            self.quiz.source_file_path = str(file_path.resolve())
            self.lbl_source_file.setText(self.quiz.source_file_path)
            self._refresh_list()
            QMessageBox.information(
                self,
                "Questions Updated",
                f"Loaded {stats['total']} question(s) from '{file_path.name}'.\n"
                f"• Modified: {stats['modified']}  |  Added: {stats['added']}  |  Removed: {stats['removed']}\n"
                f"• Preserved study marks: {stats['preserved_marked']}  |  "
                f"Preserved very difficult marks: {stats.get('preserved_very_difficult', 0)}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Update Failed", str(exc))

    def _edit_question(self) -> None:
        orig_idx = self._selected_original_index()
        if orig_idx is None:
            return
        dlg = QuestionEditorDialog(self.questions[orig_idx], parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_question is not None:
            self.questions[orig_idx] = dlg.result_question
            self._refresh_list()

    def _delete_question(self) -> None:
        orig_idx = self._selected_original_index()
        if orig_idx is not None:
            self.questions.pop(orig_idx)
            self._refresh_list()

    def _save(self) -> None:
        title = self.txt_title.text().strip()
        if not title:
            QMessageBox.warning(self, "Validation Error", "Quiz title cannot be empty.")
            return
        self.quiz.title = title
        self.quiz.description = self.txt_desc.text().strip()
        self.quiz.default_time_limit_minutes = self.spn_time.value()
        self.quiz.passing_score = self.spn_pass.value()
        self.quiz.questions = self.questions
        self.accept()


class SettingsDialog(QDialog):
    """Configure application preferences and show application ownership/use information."""

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Application Settings")
        self.setMinimumSize(540, 590)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(12)

        tabs = QTabWidget()
        general_page = QWidget()
        general_layout = QVBoxLayout(general_page)
        general_layout.setContentsMargins(12, 14, 12, 12)
        form = QFormLayout()
        form.setSpacing(10)

        self.cmb_theme = QComboBox()
        self.cmb_theme.addItem("Dark Mode (Soft Slate)", "dark")
        self.cmb_theme.addItem("Light Mode (Daylight)", "light")
        idx = self.cmb_theme.findData(settings.theme)
        if idx >= 0:
            self.cmb_theme.setCurrentIndex(idx)
        form.addRow("Appearance Theme:", self.cmb_theme)

        self.spn_font = QSpinBox()
        self.spn_font.setRange(9, 26)
        self.spn_font.setValue(settings.default_font_size)
        self.spn_font.setSuffix(" pt")
        form.addRow("Default Exam Font Size:", self.spn_font)

        self.spn_pass = QDoubleSpinBox()
        self.spn_pass.setRange(1.0, 100.0)
        self.spn_pass.setValue(settings.default_passing_score)
        self.spn_pass.setSuffix(" %")
        form.addRow("Default Passing Score:", self.spn_pass)

        self.chk_auto_vd = QCheckBox(
            "Auto-add wrong questions from Study List revision to Very Difficult"
        )
        self.chk_auto_vd.setChecked(settings.auto_mark_very_difficult_on_study_wrong)
        form.addRow("Study Revision:", self.chk_auto_vd)

        grad_row = QHBoxLayout()
        self.chk_auto_grad = QCheckBox("Auto-graduate Very Difficult marks after")
        self.chk_auto_grad.setToolTip(
            "Automatically unmarks 'Very Difficult' after consecutive correct answers. "
            "Questions marked 'For Study' are never auto-removed and can only be removed manually."
        )
        self.chk_auto_grad.setChecked(settings.auto_graduate_enabled)
        self.spn_grad_streak = QSpinBox()
        self.spn_grad_streak.setRange(1, 10)
        self.spn_grad_streak.setValue(settings.auto_graduate_streak_target)
        self.spn_grad_streak.setSuffix(" correct in a row")
        self.spn_grad_streak.setEnabled(settings.auto_graduate_enabled)
        self.chk_auto_grad.toggled.connect(self.spn_grad_streak.setEnabled)
        grad_row.addWidget(self.chk_auto_grad)
        grad_row.addWidget(self.spn_grad_streak)
        grad_row.addStretch()
        form.addRow("Auto-Graduation:", grad_row)

        self.spn_pace_warn = QSpinBox()
        self.spn_pace_warn.setRange(15, 600)
        self.spn_pace_warn.setValue(settings.question_pace_warning_seconds)
        self.spn_pace_warn.setSuffix(" sec / question")
        self.spn_pace_warn.setToolTip(
            "Highlight the per-question timer badge when a single question exceeds this target pace"
        )
        form.addRow("Pace Warning Target:", self.spn_pace_warn)

        general_layout.addLayout(form)
        general_layout.addWidget(QLabel("Grading Thresholds:"))
        self.tbl_grades = QTableWidget(len(settings.grade_rules), 2)
        self.tbl_grades.setFrameShape(QFrame.Shape.NoFrame)
        self.tbl_grades.setShowGrid(False)
        self.tbl_grades.setAlternatingRowColors(True)
        self.tbl_grades.setMouseTracking(True)
        if self.tbl_grades.verticalHeader() is not None:
            self.tbl_grades.verticalHeader().setVisible(False)
            self.tbl_grades.verticalHeader().setDefaultSectionSize(36)
        self.tbl_grades.setHorizontalHeaderLabels(["Min Score (%)", "Grade Label"])
        for row_idx, rule in enumerate(settings.grade_rules):
            self.tbl_grades.setItem(row_idx, 0, QTableWidgetItem(str(rule.min_percent)))
            self.tbl_grades.setItem(row_idx, 1, QTableWidgetItem(rule.label))
        self.tbl_grades.horizontalHeader().setStretchLastSection(True)
        general_layout.addWidget(self.tbl_grades, 1)
        tabs.addTab(general_page, "General")

        about_page = QWidget()
        about_layout = QVBoxLayout(about_page)
        about_layout.setContentsMargins(18, 22, 18, 18)
        about_layout.setSpacing(12)

        about_title = QLabel("QuizMaster Pro")
        about_title.setObjectName("TitleLabel")
        about_title.setStyleSheet("font-size: 24px; font-weight: 750;")
        about_title.setTextFormat(Qt.TextFormat.PlainText)
        about_subtitle = QLabel("Desktop Examination & Study Simulator · v31.6")
        about_subtitle.setObjectName("SubtitleLabel")
        about_subtitle.setTextFormat(Qt.TextFormat.PlainText)
        about_layout.addWidget(about_title)
        about_layout.addWidget(about_subtitle)

        about_card = QFrame()
        about_card.setObjectName("Card")
        card_layout = QVBoxLayout(about_card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(8)

        creator_heading = QLabel("Created by")
        creator_heading.setObjectName("SubtitleLabel")
        creator_heading.setTextFormat(Qt.TextFormat.PlainText)
        creator_name = QLabel("Hewr Abbas")
        creator_name.setStyleSheet("font-size: 17px; font-weight: 700;")
        creator_name.setTextFormat(Qt.TextFormat.PlainText)
        card_layout.addWidget(creator_heading)
        card_layout.addWidget(creator_name)
        card_layout.addSpacing(8)

        use_heading = QLabel("Personal-use notice")
        use_heading.setStyleSheet("font-weight: 700;")
        use_heading.setTextFormat(Qt.TextFormat.PlainText)
        use_copy = QLabel(
            "QuizMaster Pro is free to use for your personal study and examination practice. "
            "You may not resell this application, repackage it, or distribute it as a paid product."
        )
        use_copy.setWordWrap(True)
        use_copy.setTextFormat(Qt.TextFormat.PlainText)
        card_layout.addWidget(use_heading)
        card_layout.addWidget(use_copy)
        about_layout.addWidget(about_card)
        about_layout.addStretch(1)
        tabs.addTab(about_page, "About")

        layout.addWidget(tabs, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        rules: list[GradeRule] = []
        for r in range(self.tbl_grades.rowCount()):
            pct_item = self.tbl_grades.item(r, 0)
            lbl_item = self.tbl_grades.item(r, 1)
            if pct_item and lbl_item and lbl_item.text().strip():
                try:
                    pct = float(pct_item.text())
                    rules.append(GradeRule(min_percent=pct, label=lbl_item.text().strip()))
                except ValueError:
                    pass
        if rules:
            self.settings.grade_rules = rules
        self.settings.theme = self.cmb_theme.currentData()
        self.settings.default_font_size = self.spn_font.value()
        self.settings.default_passing_score = self.spn_pass.value()
        self.settings.auto_mark_very_difficult_on_study_wrong = self.chk_auto_vd.isChecked()
        self.settings.auto_graduate_enabled = self.chk_auto_grad.isChecked()
        self.settings.auto_graduate_streak_target = self.spn_grad_streak.value()
        self.settings.question_pace_warning_seconds = self.spn_pace_warn.value()
        self.accept()


class StudyQuizBankSelectDialog(QDialog):
    """Multi-select question banks to launch a combined 'For Study' quiz session."""

    def __init__(
        self,
        repo: QuizRepository,
        preselected_quiz_ids: list[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.repo = repo
        self.quizzes = self.repo.list_quizzes()
        self.selected_quiz_ids: list[str] = []

        self.setWindowTitle("Study Quiz Mode — Select Question Banks")
        self.setMinimumSize(600, 480)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header = QLabel("Create Combined Study Quiz")
        header.setObjectName("TitleLabel")
        header.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(header)

        subtitle = QLabel(
            "Select one or more question banks below. All questions marked 'For Study' "
            "from the checked banks will be combined into a single quiz session."
        )
        subtitle.setObjectName("SubtitleLabel")
        subtitle.setTextFormat(Qt.TextFormat.PlainText)
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        quick_row = QHBoxLayout()
        quick_row.setSpacing(8)
        btn_select_marked = QPushButton("Select All With Study Questions")
        btn_select_marked.clicked.connect(self._select_all_with_marked)
        btn_select_all = QPushButton("Select All")
        btn_select_all.clicked.connect(self._select_all)
        btn_clear = QPushButton("Clear Selection")
        btn_clear.clicked.connect(self._clear_selection)
        quick_row.addWidget(btn_select_marked)
        quick_row.addWidget(btn_select_all)
        quick_row.addWidget(btn_clear)
        quick_row.addStretch()
        layout.addLayout(quick_row)

        self.lst_banks = QListWidget()
        preselect_set = set(preselected_quiz_ids or [])
        has_any_marked = any(
            any(q.marked_for_study and q.choices and q.correct_choice_ids for q in qz.questions)
            for qz in self.quizzes
        )

        for qz in self.quizzes:
            marked_cnt = sum(
                1
                for q in qz.questions
                if q.marked_for_study and q.choices and q.correct_choice_ids
            )
            total_cnt = len(qz.questions)
            label = (
                f"{qz.title}  —  {marked_cnt} For Study / {total_cnt} total"
                if marked_cnt > 0
                else f"{qz.title}  —  0 For Study ({total_cnt} total)"
            )
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, qz.id)
            item.setData(Qt.ItemDataRole.UserRole + 1, marked_cnt)
            item.setFlags(
                item.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            should_check = (
                qz.id in preselect_set
                if preselect_set
                else (marked_cnt > 0 if has_any_marked else False)
            )
            item.setCheckState(
                Qt.CheckState.Checked if should_check else Qt.CheckState.Unchecked
            )
            self.lst_banks.addItem(item)

        self.lst_banks.itemChanged.connect(self._update_summary)
        self.lst_banks.itemDoubleClicked.connect(self._toggle_item_check)
        layout.addWidget(self.lst_banks, 1)

        self.lbl_summary = QLabel("0 bank(s) selected | 0 For Study question(s)")
        self.lbl_summary.setObjectName("BadgeLabel")
        self.lbl_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_summary.setWordWrap(True)
        layout.addWidget(self.lbl_summary)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.btn_start = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.btn_start.setText("Configure & Start Study Quiz")
        self.btn_start.setObjectName("WarningButton")
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._update_summary()

    def _toggle_item_check(self, item: QListWidgetItem) -> None:
        new_state = (
            Qt.CheckState.Unchecked
            if item.checkState() == Qt.CheckState.Checked
            else Qt.CheckState.Checked
        )
        item.setCheckState(new_state)

    def _select_all_with_marked(self) -> None:
        self.lst_banks.blockSignals(True)
        for i in range(self.lst_banks.count()):
            item = self.lst_banks.item(i)
            marked_cnt = int(item.data(Qt.ItemDataRole.UserRole + 1) or 0)
            item.setCheckState(
                Qt.CheckState.Checked if marked_cnt > 0 else Qt.CheckState.Unchecked
            )
        self.lst_banks.blockSignals(False)
        self._update_summary()

    def _select_all(self) -> None:
        self.lst_banks.blockSignals(True)
        for i in range(self.lst_banks.count()):
            self.lst_banks.item(i).setCheckState(Qt.CheckState.Checked)
        self.lst_banks.blockSignals(False)
        self._update_summary()

    def _clear_selection(self) -> None:
        self.lst_banks.blockSignals(True)
        for i in range(self.lst_banks.count()):
            self.lst_banks.item(i).setCheckState(Qt.CheckState.Unchecked)
        self.lst_banks.blockSignals(False)
        self._update_summary()

    def _checked_stats(self) -> tuple[list[str], int, int]:
        ids: list[str] = []
        total_marked = 0
        zero_marked_banks = 0
        for i in range(self.lst_banks.count()):
            item = self.lst_banks.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                qid = str(item.data(Qt.ItemDataRole.UserRole) or "")
                cnt = int(item.data(Qt.ItemDataRole.UserRole + 1) or 0)
                if qid:
                    ids.append(qid)
                    total_marked += cnt
                    if cnt == 0:
                        zero_marked_banks += 1
        return ids, total_marked, zero_marked_banks

    def _update_summary(self) -> None:
        ids, total_marked, zero_marked_banks = self._checked_stats()
        if not ids:
            self.lbl_summary.setText("No question banks selected. Check at least one bank above.")
            return
        note = (
            f" ({zero_marked_banks} selected bank(s) have 0 marked)"
            if zero_marked_banks > 0
            else ""
        )
        self.lbl_summary.setText(
            f"Selected: {len(ids)} bank(s)  |  Total 'For Study' questions: {total_marked}{note}"
        )

    def _validate_and_accept(self) -> None:
        ids, total_marked, _zero = self._checked_stats()
        if not ids:
            QMessageBox.warning(
                self,
                "No Question Banks Selected",
                "Please select at least one question bank to build a Study Quiz.",
            )
            return
        if total_marked == 0:
            QMessageBox.information(
                self,
                "No Marked 'For Study' Questions",
                "The selected question bank(s) do not have any questions marked 'For Study'.\n\n"
                "Mark questions using 'Mark for Study (S)' during an exam or on the Results screen, "
                "or select a bank that has marked questions.",
            )
            return
        self.selected_quiz_ids = ids
        self.accept()

