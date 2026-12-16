from __future__ import annotations

from pathlib import Path
import ctypes
import sys

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QKeySequence, QPalette, QShortcut
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.core.exam_engine import ExamEngine
from app.models.entities import Choice, ExamResult, ExamSession, Question, Quiz
from app.storage.repository import QuizFileCodec, QuizRepository
from app.ui.dialogs import (
    ClipboardImportDialog,
    ExamConfigDialog,
    MergeQuizzesDialog,
    QuestionEditorDialog,
    QuizEditorDialog,
    SettingsDialog,
    StudyQuizBankSelectDialog,
)
from app.ui.icons import sf_icon
from app.ui.theme import build_stylesheet, get_palette
from app.ui.widgets import (
    ChoiceOptionWidget,
    KPICard,
    LoadingOverlay,
    PreformattedTextView,
    QuestionNavigatorSidebar,
    RoundedProgressBar,
    clear_layout,
    format_choice_text,
    has_tabular_or_code_layout,
)


class MainWindow(QMainWindow):
    """Main application window orchestrating Dashboard, Library, Exam Runner, Results, and History."""

    PAGE_DASHBOARD = 0
    PAGE_LIBRARY = 1
    PAGE_STUDY = 2
    PAGE_VERY_DIFFICULT = 3
    PAGE_EXAM = 4
    PAGE_RESULTS = 5
    PAGE_HISTORY = 6

    def __init__(self, repo: QuizRepository) -> None:
        super().__init__()
        self.repo = repo
        self.settings = self.repo.load_settings()
        self.current_session: ExamSession | None = None
        self.last_result: ExamResult | None = None
        self.choice_widgets: list[ChoiceOptionWidget] = []
        self._practice_revealed = False
        self._displayed_quizzes: list[Quiz] = []
        self._study_items: list[tuple[Quiz, Question]] = []
        self._very_difficult_items: list[tuple[Quiz, Question]] = []
        self._history_items: list[ExamResult] = []
        self._results_filter_mode: str = "all"
        self._res_filter_buttons: dict[str, QPushButton] = {}
        self._last_auto_added_very_difficult: int = 0
        self._last_graduated_vd: int = 0
        self._last_graduated_study: int = 0

        # Cached Next-Best-Action state
        self._nba_wrong_result: ExamResult | None = None
        self._nba_next_range_info: tuple[Quiz, int, int] | None = None
        self._nba_weak_cat_info: tuple[Quiz, str, float] | None = None

        self.setWindowTitle("QuizMaster Pro — Desktop Examination & Study Simulator")
        self.resize(1240, 820)

        self.exam_timer = QTimer(self)
        self.exam_timer.setInterval(1000)
        self.exam_timer.timeout.connect(self._on_timer_tick)

        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.setInterval(400)
        self._autosave_timer.timeout.connect(self._flush_active_session)

        self._setup_ui()
        self.loading_overlay = LoadingOverlay(self)
        self._setup_shortcuts()
        self._apply_theme()
        self._apply_native_glass_backdrop()
        self._refresh_all_views()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "loading_overlay"):
            self.loading_overlay.setGeometry(self.rect())

    def _schedule_autosave(self) -> None:
        if self.current_session is not None:
            self._autosave_timer.start()

    def _flush_active_session(self) -> None:
        if self.current_session is not None and not self.current_session.completed:
            try:
                self.repo.save_active_session(self.current_session)
            except Exception:
                pass

    @staticmethod
    def _format_duration(total_seconds: int) -> str:
        secs_total = max(0, int(total_seconds))
        hours, rem = divmod(secs_total, 3600)
        mins, secs = divmod(rem, 60)
        if hours > 0:
            return f"{hours}h {mins:02d}m {secs:02d}s"
        if mins > 0:
            return f"{mins}m {secs:02d}s"
        return f"{secs}s"

    @staticmethod
    def _format_mmss(total_seconds: int) -> str:
        secs_total = max(0, int(total_seconds))
        mins, secs = divmod(secs_total, 60)
        return f"{mins:02d}:{secs:02d}"

    @staticmethod
    def _configure_modern_table(table: QTableWidget) -> None:
        """Apply clean rounded table styling with no vertical gutter or cell focus boxes."""
        table.setFrameShape(QFrame.Shape.NoFrame)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table.setMouseTracking(True)
        vh = table.verticalHeader()
        if vh is not None:
            vh.setVisible(False)
            vh.setDefaultSectionSize(42)
        hh = table.horizontalHeader()
        if hh is not None:
            hh.setHighlightSections(False)
            hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    def _apply_theme(self) -> None:
        app = QApplication.instance()
        palette = get_palette(self.settings.theme)
        if app:
            app.setStyleSheet(build_stylesheet(self.settings.theme))
            app_palette = app.palette()
            app_palette.setColor(QPalette.ColorRole.Window, QColor(palette["bg"]))
            app_palette.setColor(QPalette.ColorRole.Base, QColor(palette["bg"]))
            app_palette.setColor(QPalette.ColorRole.AlternateBase, QColor(palette["surface_alt"]))
            app_palette.setColor(QPalette.ColorRole.Text, QColor(palette["text"]))
            app.setPalette(app_palette)

        # Keep the actual workspace opaque and theme-aware. Transparent top-level
        # surfaces were letting the Windows backdrop leak through as black.
        for widget in (self.centralWidget(), getattr(self, "stack", None)):
            if widget is None:
                continue
            widget_palette = widget.palette()
            widget_palette.setColor(QPalette.ColorRole.Window, QColor(palette["bg"]))
            widget_palette.setColor(QPalette.ColorRole.Base, QColor(palette["bg"]))
            widget.setPalette(widget_palette)
            widget.setAutoFillBackground(True)
            widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        if hasattr(self, "progress_bar"):
            self.progress_bar.set_progress_colors(
                palette["surface_alt"], palette["primary"], palette["text"]
            )
        if hasattr(self, "nav_buttons"):
            self._refresh_sidebar_icons()

    def _apply_native_glass_backdrop(self) -> None:
        """Opt into Windows 11 Mica when available; retain the stylesheet fallback elsewhere."""
        if sys.platform != "win32":
            return
        try:
            # Preserve an opaque Qt workspace; Mica remains an optional native
            # backdrop behind the window rather than the source of its fill color.
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            hwnd = int(self.winId())
            backdrop_type = ctypes.c_int(2)  # DWMSBT_MAINWINDOW (Mica)
            dwm_set_window_attribute = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
            dwm_set_window_attribute.argtypes = [
                ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint
            ]
            dwm_set_window_attribute.restype = ctypes.c_long
            result = dwm_set_window_attribute(
                ctypes.c_void_p(hwnd), 38, ctypes.byref(backdrop_type), ctypes.sizeof(backdrop_type)
            )
            if result != 0:
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        except Exception:
            try:
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            except Exception:
                pass

    def _refresh_sidebar_icons(self) -> None:
        is_dark = self.settings.theme == "dark"
        inactive_color = "#E2E8F0" if is_dark else "#475569"
        active_color = "#FFFFFF"
        active_idx = self.stack.currentIndex() if hasattr(self, "stack") else self.PAGE_DASHBOARD

        for idx, btn in enumerate(self.nav_buttons):
            is_active = idx == active_idx
            icon_name = self._nav_icon_names[idx]
            if is_active and icon_name == "study":
                icon_name = "study_filled"
            elif is_active and icon_name == "very_difficult":
                icon_name = "flame_filled"
            btn.setIcon(sf_icon(icon_name, active_color if is_active else inactive_color, 17))

        if hasattr(self, "btn_theme"):
            self.btn_theme.setIcon(sf_icon("sun" if is_dark else "moon", inactive_color, 16))
        if hasattr(self, "btn_settings"):
            self.btn_settings.setIcon(sf_icon("settings", inactive_color, 16))

    def _setup_ui(self) -> None:
        central = QWidget()
        central.setObjectName("CentralWidget")
        central.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        central.setAutoFillBackground(True)
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(230)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 18, 14, 18)
        sb_layout.setSpacing(8)

        brand = QLabel("QuizMaster Pro")
        brand.setObjectName("TitleLabel")
        brand.setTextFormat(Qt.TextFormat.PlainText)
        sb_layout.addWidget(brand)

        sub = QLabel("Exam Simulator v31.6")
        sub.setObjectName("SubtitleLabel")
        sub.setTextFormat(Qt.TextFormat.PlainText)
        sb_layout.addWidget(sub)
        sb_layout.addSpacing(12)

        self.nav_buttons: list[QPushButton] = []
        self._nav_icon_names: list[str] = []
        nav_items = [
            ("Dashboard", self.PAGE_DASHBOARD, "dashboard"),
            ("Quiz Library", self.PAGE_LIBRARY, "library"),
            ("Study List (Hard)", self.PAGE_STUDY, "study"),
            ("Very Difficult", self.PAGE_VERY_DIFFICULT, "very_difficult"),
            ("Active Exam", self.PAGE_EXAM, "exam"),
            ("Last Result", self.PAGE_RESULTS, "results"),
            ("Exam History", self.PAGE_HISTORY, "history"),
        ]
        for label, page_idx, icon_name in nav_items:
            btn = QPushButton(f"  {label}")
            btn.setObjectName("NavButton")
            btn.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
            btn.setIconSize(QSize(17, 17))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, idx=page_idx: self._switch_page(idx))
            sb_layout.addWidget(btn)
            self.nav_buttons.append(btn)
            self._nav_icon_names.append(icon_name)

        sb_layout.addStretch()

        self.btn_theme = QPushButton(" Toggle Dark / Light")
        self.btn_theme.setIconSize(QSize(16, 16))
        self.btn_theme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme.clicked.connect(self._toggle_theme)
        sb_layout.addWidget(self.btn_theme)

        self.btn_settings = QPushButton(" Settings")
        self.btn_settings.setIconSize(QSize(16, 16))
        self.btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_settings.clicked.connect(self._open_settings)
        sb_layout.addWidget(self.btn_settings)

        root.addWidget(sidebar)

        self.stack = QStackedWidget()
        self.stack.setObjectName("PageStack")
        self.stack.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.stack.setAutoFillBackground(True)
        root.addWidget(self.stack, 1)

        self.stack.addWidget(self._build_dashboard_page())
        self.stack.addWidget(self._build_library_page())
        self.stack.addWidget(self._build_study_page())
        self.stack.addWidget(self._build_very_difficult_page())
        self.stack.addWidget(self._build_exam_page())
        self.stack.addWidget(self._build_results_page())
        self.stack.addWidget(self._build_history_page())

        self._switch_page(self.PAGE_DASHBOARD)

    def _can_trigger_exam_shortcut(self) -> bool:
        if self.stack.currentIndex() != self.PAGE_EXAM or self.current_session is None:
            return False
        if QApplication.activeModalWidget() is not None:
            return False
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox)):
            return False
        return True

    def _setup_shortcuts(self) -> None:
        sc_next = QShortcut(QKeySequence("Right"), self)
        sc_next.activated.connect(self._next_question)

        sc_prev = QShortcut(QKeySequence("Left"), self)
        sc_prev.activated.connect(self._prev_question)

        sc_flag = QShortcut(QKeySequence("F"), self)
        sc_flag.activated.connect(self._toggle_flag)

        sc_study = QShortcut(QKeySequence("S"), self)
        sc_study.activated.connect(self._toggle_study_mark)

        sc_vd = QShortcut(QKeySequence("V"), self)
        sc_vd.activated.connect(self._toggle_very_difficult_mark)

        sc_edit = QShortcut(QKeySequence("E"), self)
        sc_edit.activated.connect(self._edit_current_exam_question)

        for idx in range(8):
            num_key = str(idx + 1)
            letter_key = "ABCDEFGH"[idx]
            sc_num = QShortcut(QKeySequence(num_key), self)
            sc_num.activated.connect(lambda i=idx: self._select_choice_by_index(i))
            sc_let = QShortcut(QKeySequence(letter_key), self)
            sc_let.activated.connect(lambda i=idx: self._select_choice_by_index(i))

        for enter_seq in ("Return", "Enter"):
            sc_enter = QShortcut(QKeySequence(enter_seq), self)
            sc_enter.activated.connect(self._handle_exam_enter_key)

        sc_paste_clip = QShortcut(QKeySequence("Ctrl+V"), self)
        sc_paste_clip.activated.connect(self._handle_global_paste_shortcut)

    def _select_choice_by_index(self, choice_idx: int) -> None:
        if not self._can_trigger_exam_shortcut():
            return
        if 0 <= choice_idx < len(self.choice_widgets):
            self.choice_widgets[choice_idx]._activate_choice()

    def _handle_exam_enter_key(self) -> None:
        if not self._can_trigger_exam_shortcut() or not self.current_session:
            return
        total = len(self.current_session.presented_questions)
        if total == 0:
            return
        is_last = self.current_session.current_index >= total - 1
        if self.current_session.mode == "practice" and not self._practice_revealed:
            self._check_current_answer()
            return
        if not is_last:
            self._next_question()
        else:
            self._submit_exam()

    def _handle_global_paste_shortcut(self) -> None:
        if QApplication.activeModalWidget() is not None:
            return
        if self.stack.currentIndex() not in (self.PAGE_DASHBOARD, self.PAGE_LIBRARY):
            return
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox)):
            return
        self._open_clipboard_import()

    def _switch_page(self, page_idx: int) -> None:
        if page_idx == self.PAGE_EXAM and self.current_session is None:
            QMessageBox.information(
                self,
                "No Active Exam",
                "Select a quiz from Quiz Library and click 'Take Exam' to start a session.",
            )
            page_idx = self.PAGE_LIBRARY
        if page_idx == self.PAGE_RESULTS and self.last_result is None:
            QMessageBox.information(
                self,
                "No Results Yet",
                "Complete an exam session to view your detailed score report.",
            )
            page_idx = self.PAGE_DASHBOARD

        self.stack.setCurrentIndex(page_idx)
        for idx, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", "true" if idx == page_idx else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._refresh_sidebar_icons()

        if page_idx == self.PAGE_DASHBOARD:
            self._refresh_dashboard()
        elif page_idx == self.PAGE_LIBRARY:
            self._refresh_library()
        elif page_idx == self.PAGE_STUDY:
            self._refresh_study_page()
        elif page_idx == self.PAGE_VERY_DIFFICULT:
            self._refresh_very_difficult_page()
        elif page_idx == self.PAGE_HISTORY:
            self._refresh_history()

    # ---------------- DASHBOARD PAGE ----------------
    def _build_dashboard_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        header_row = QHBoxLayout()
        header_row.setSpacing(10)
        title = QLabel("Study & Exam Dashboard")
        title.setObjectName("TitleLabel")
        title.setTextFormat(Qt.TextFormat.PlainText)
        header_row.addWidget(title)
        header_row.addStretch()

        btn_paste_clip = QPushButton("Paste Questions (Clipboard)")
        btn_paste_clip.setToolTip("Paste {QB}-formatted question blocks directly from your clipboard (Ctrl+V)")
        btn_paste_clip.clicked.connect(self._open_clipboard_import)
        header_row.addWidget(btn_paste_clip)

        btn_import = QPushButton("Import Exam File (TXT / JSON / CSV)")
        btn_import.setObjectName("PrimaryButton")
        btn_import.clicked.connect(self._import_quiz)
        header_row.addWidget(btn_import)
        layout.addLayout(header_row)

        self.resume_banner = QFrame()
        self.resume_banner.setObjectName("Card")
        rb_layout = QHBoxLayout(self.resume_banner)
        self.lbl_resume = QLabel("An unfinished exam session was found.")
        self.lbl_resume.setTextFormat(Qt.TextFormat.PlainText)
        btn_resume = QPushButton("Resume Session")
        btn_resume.setObjectName("SuccessButton")
        btn_resume.clicked.connect(self._resume_saved_session)
        btn_discard = QPushButton("Discard")
        btn_discard.clicked.connect(self._discard_saved_session)
        rb_layout.addWidget(self.lbl_resume, 1)
        rb_layout.addWidget(btn_resume)
        rb_layout.addWidget(btn_discard)
        self.resume_banner.hide()
        layout.addWidget(self.resume_banner)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(14)
        self.kpi_quizzes = KPICard("Saved Quizzes", "0", "Available in library")
        self.kpi_questions = KPICard("Total Questions", "0", "Across all question banks")
        self.kpi_attempts = KPICard("Exams Completed", "0", "Recorded attempts")
        self.kpi_avg = KPICard("Average Score", "0%", "Pass rate: 0%")
        for card in (self.kpi_quizzes, self.kpi_questions, self.kpi_attempts, self.kpi_avg):
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        # Next Best Action Quick-Launch Card
        nba_card = QFrame()
        nba_card.setObjectName("Card")
        nba_layout = QVBoxLayout(nba_card)
        nba_layout.setContentsMargins(16, 12, 16, 12)
        nba_layout.setSpacing(8)

        nba_hdr = QHBoxLayout()
        lbl_nba_title = QLabel("Quick Study — Next Best Action")
        lbl_nba_title.setStyleSheet("font-size: 14px; font-weight: 700;")
        lbl_nba_title.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_nba_hint = QLabel("One-click targeted drills based on your recent attempts")
        self.lbl_nba_hint.setObjectName("SubtitleLabel")
        self.lbl_nba_hint.setTextFormat(Qt.TextFormat.PlainText)
        nba_hdr.addWidget(lbl_nba_title)
        nba_hdr.addSpacing(8)
        nba_hdr.addWidget(self.lbl_nba_hint, 1)
        nba_layout.addLayout(nba_hdr)

        nba_btn_row = QHBoxLayout()
        nba_btn_row.setSpacing(10)

        self.btn_nba_wrong = QPushButton("Drill Last Wrong Answers")
        self.btn_nba_wrong.setObjectName("WarningButton")
        self.btn_nba_wrong.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_nba_wrong.clicked.connect(self._launch_nba_wrong)

        self.btn_nba_range = QPushButton("Continue Next Range")
        self.btn_nba_range.setObjectName("PrimaryButton")
        self.btn_nba_range.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_nba_range.clicked.connect(self._launch_nba_next_range)

        self.btn_nba_weak_cat = QPushButton("Weakest Category Drill")
        self.btn_nba_weak_cat.setObjectName("SuccessButton")
        self.btn_nba_weak_cat.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_nba_weak_cat.clicked.connect(self._launch_nba_weakest_category)

        nba_btn_row.addWidget(self.btn_nba_wrong, 1)
        nba_btn_row.addWidget(self.btn_nba_range, 1)
        nba_btn_row.addWidget(self.btn_nba_weak_cat, 1)
        nba_layout.addLayout(nba_btn_row)
        layout.addWidget(nba_card)

        recent_lbl = QLabel("Recent Exam Attempts")
        recent_lbl.setStyleSheet("font-size: 16px; font-weight: 700;")
        recent_lbl.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(recent_lbl)

        self.tbl_recent = QTableWidget(0, 6)
        self._configure_modern_table(self.tbl_recent)
        self.tbl_recent.setHorizontalHeaderLabels(
            ["Date", "Quiz", "Mode", "Score", "Time Taken", "Status"]
        )
        self.tbl_recent.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_recent.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_recent.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tbl_recent, 1)

        return page

    def _refresh_next_best_actions(self, quizzes: list[Quiz], history: list[ExamResult]) -> None:
        # 1. Drill Last Wrong Answers
        wrong_res: ExamResult | None = None
        for res in history:
            if any(r.get("status") == "incorrect" for r in res.question_reviews):
                wrong_res = res
                break
        self._nba_wrong_result = wrong_res
        if wrong_res is not None:
            wrong_cnt = sum(1 for r in wrong_res.question_reviews if r.get("status") == "incorrect")
            short_title = wrong_res.quiz_title[:28] + ("..." if len(wrong_res.quiz_title) > 28 else "")
            self.btn_nba_wrong.setText(f"Drill Last Wrong ({wrong_cnt} from {short_title})")
            self.btn_nba_wrong.setEnabled(True)
        else:
            self.btn_nba_wrong.setText("Drill Last Wrong (None Yet)")
            self.btn_nba_wrong.setEnabled(False)

        # 2. Continue Next Range
        next_range: tuple[Quiz, int, int] | None = None
        quiz_by_id = {q.id: q for q in quizzes}
        for res in history:
            if (
                res.source_start_question is not None
                and res.source_end_question is not None
                and res.quiz_id in quiz_by_id
            ):
                qz = quiz_by_id[res.quiz_id]
                tot = len(qz.questions)
                if res.source_end_question < tot:
                    batch_sz = max(1, res.source_end_question - res.source_start_question + 1)
                    nxt_start = res.source_end_question + 1
                    nxt_end = min(tot, nxt_start + batch_sz - 1)
                    next_range = (qz, nxt_start, nxt_end)
                break
        if next_range is None and quizzes:
            primary_qz = quizzes[0]
            tot = len(primary_qz.questions)
            if tot > 0:
                next_range = (primary_qz, 1, min(50, tot))

        self._nba_next_range_info = next_range
        if next_range is not None:
            qz, s_q, e_q = next_range
            short_t = qz.title[:24] + ("..." if len(qz.title) > 24 else "")
            self.btn_nba_range.setText(f"Continue Range: {short_t} (Q{s_q}–Q{e_q})")
            self.btn_nba_range.setEnabled(True)
        else:
            self.btn_nba_range.setText("Continue Next Range")
            self.btn_nba_range.setEnabled(False)

        # 3. Weakest Category
        try:
            weak_quiz, weak_cat, weak_pct = ExamEngine.build_weakest_category_quiz(history, quizzes)
            self._nba_weak_cat_info = (weak_quiz, weak_cat, weak_pct)
            self.btn_nba_weak_cat.setText(
                f"Weakest Category: {weak_cat} ({weak_pct:.0f}%)"
            )
            self.btn_nba_weak_cat.setEnabled(True)
        except Exception:
            self._nba_weak_cat_info = None
            self.btn_nba_weak_cat.setText("Weakest Category (Take 1 Exam First)")
            self.btn_nba_weak_cat.setEnabled(False)

    def _launch_nba_wrong(self) -> None:
        if not self._nba_wrong_result:
            return
        try:
            drill_quiz = ExamEngine.build_wrong_questions_quiz(
                self._nba_wrong_result, repo=self.repo
            )
            self._launch_exam_for_quiz(drill_quiz)
        except Exception as exc:
            QMessageBox.information(self, "Cannot Start Drill", str(exc))

    def _launch_nba_next_range(self) -> None:
        if not self._nba_next_range_info:
            return
        qz, start_q, end_q = self._nba_next_range_info
        self._launch_exam_for_quiz(qz, prefill_range=(start_q, end_q))

    def _launch_nba_weakest_category(self) -> None:
        if not self._nba_weak_cat_info:
            return
        drill_quiz, _cat, _pct = self._nba_weak_cat_info
        self._launch_exam_for_quiz(drill_quiz)

    def _refresh_dashboard(
        self, quizzes: list[Quiz] | None = None, history: list[ExamResult] | None = None
    ) -> None:
        if quizzes is None:
            quizzes = self.repo.list_quizzes()
        if history is None:
            history = self.repo.load_history()
        total_q = sum(len(q.questions) for q in quizzes)

        self.kpi_quizzes.set_data(str(len(quizzes)), "Available in library")
        self.kpi_questions.set_data(str(total_q), "Across all question banks")
        self.kpi_attempts.set_data(str(len(history)), "Recorded attempts")

        if history:
            avg = sum(r.score_percent for r in history) / len(history)
            passed = sum(1 for r in history if r.passed)
            pass_rate = (passed / len(history)) * 100.0
            self.kpi_avg.set_data(f"{avg:.1f}%", f"Pass rate: {pass_rate:.0f}%")
        else:
            self.kpi_avg.set_data("—", "No attempts yet")

        self._refresh_next_best_actions(quizzes, history)

        saved = self.repo.load_active_session()
        if saved and saved.presented_questions and self.current_session is None:
            idx_disp = min(saved.current_index + 1, len(saved.presented_questions))
            self.lbl_resume.setText(
                f"Unfinished session: '{saved.quiz_title}' (Question {idx_disp} of {len(saved.presented_questions)})"
            )
            self.resume_banner.show()
        else:
            self.resume_banner.hide()

        self.tbl_recent.setUpdatesEnabled(False)
        try:
            self.tbl_recent.setRowCount(min(10, len(history)))
            for row_idx, res in enumerate(history[:10]):
                self.tbl_recent.setItem(row_idx, 0, QTableWidgetItem(res.completed_at.replace("T", " ")))
                self.tbl_recent.setItem(row_idx, 1, QTableWidgetItem(res.quiz_title))
                self.tbl_recent.setItem(row_idx, 2, QTableWidgetItem(res.mode.capitalize()))
                self.tbl_recent.setItem(
                    row_idx,
                    3,
                    QTableWidgetItem(f"{res.score_percent:.1f}% ({res.correct_count}/{res.total_questions})"),
                )
                self.tbl_recent.setItem(
                    row_idx,
                    4,
                    QTableWidgetItem(self._format_duration(res.duration_seconds)),
                )
                self.tbl_recent.setItem(
                    row_idx, 5, QTableWidgetItem("PASSED" if res.passed else "FAILED")
                )
        finally:
            self.tbl_recent.setUpdatesEnabled(True)

    def _resume_saved_session(self) -> None:
        saved = self.repo.load_active_session()
        if not saved or not saved.presented_questions:
            self.repo.clear_active_session()
            self.resume_banner.hide()
            return
        saved.current_index = max(0, min(saved.current_index, len(saved.presented_questions) - 1))
        self.loading_overlay.start(
            f"Resuming {len(saved.presented_questions)} questions...",
            "Restoring your exam session...",
        )
        QApplication.processEvents()
        try:
            self.current_session = saved
            self.resume_banner.hide()
            self._load_exam_session_ui()
            self._switch_page(self.PAGE_EXAM)
        finally:
            self.loading_overlay.stop()

    def _discard_saved_session(self) -> None:
        self.repo.clear_active_session()
        self.resume_banner.hide()

    # ---------------- LIBRARY PAGE ----------------
    def _build_library_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel("Quiz Library")
        title.setObjectName("TitleLabel")
        title.setTextFormat(Qt.TextFormat.PlainText)
        top.addWidget(title)
        top.addStretch()

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Search quizzes...")
        self.txt_search.setFixedWidth(220)
        # Debounce disk-backed search to avoid rebuilding the table on every keystroke.
        self._library_search_timer = QTimer(self)
        self._library_search_timer.setSingleShot(True)
        self._library_search_timer.setInterval(180)
        self._library_search_timer.timeout.connect(self._refresh_library)
        self.txt_search.textChanged.connect(
            lambda _text: self._library_search_timer.start()
        )
        top.addWidget(self.txt_search)

        btn_merge = QPushButton("Merge / Deduplicate...")
        btn_merge.setToolTip("Combine two question banks and remove duplicate questions")
        btn_merge.clicked.connect(self._open_merge_dialog)
        top.addWidget(btn_merge)

        btn_paste_clip = QPushButton("Paste Clipboard ({QB})")
        btn_paste_clip.setToolTip("Paste {QB}-delimited questions directly from your clipboard")
        btn_paste_clip.clicked.connect(self._open_clipboard_import)
        top.addWidget(btn_paste_clip)

        btn_new = QPushButton("+ Create Quiz")
        btn_new.clicked.connect(self._create_quiz)
        top.addWidget(btn_new)

        btn_import = QPushButton("Import File...")
        btn_import.setObjectName("PrimaryButton")
        btn_import.clicked.connect(self._import_quiz)
        top.addWidget(btn_import)
        layout.addLayout(top)

        self.tbl_quizzes = QTableWidget(0, 7)
        self._configure_modern_table(self.tbl_quizzes)
        self.tbl_quizzes.setHorizontalHeaderLabels(
            [
                "Quiz Title",
                "Questions",
                "Study List",
                "Very Difficult",
                "Time Limit",
                "Passing",
                "Updated",
            ]
        )
        self.tbl_quizzes.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_quizzes.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_quizzes.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.tbl_quizzes.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_quizzes.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tbl_quizzes.customContextMenuRequested.connect(self._show_library_context_menu)
        self.tbl_quizzes.doubleClicked.connect(lambda _idx=None: self._take_selected_quiz())
        layout.addWidget(self.tbl_quizzes, 1)

        actions = QHBoxLayout()
        btn_take = QPushButton("Take Exam")
        btn_take.setObjectName("SuccessButton")
        btn_take.clicked.connect(self._take_selected_quiz)

        btn_take_study = QPushButton("Take Study Exam (Marked)")
        btn_take_study.setObjectName("WarningButton")
        btn_take_study.setToolTip("Start a separate exam containing only the hard questions marked for future study")
        btn_take_study.clicked.connect(self._take_selected_quiz_study_exam)

        btn_multi_study = QPushButton("Study Quiz (Multi-Bank)...")
        btn_multi_study.setToolTip(
            "Select multiple question banks and combine all 'For Study' questions into one quiz session"
        )
        btn_multi_study.clicked.connect(self._open_multi_bank_study_quiz_dialog)

        btn_take_vd = QPushButton("Take Very Difficult Exam")
        btn_take_vd.setStyleSheet(
            "background-color: #E11D48; border: 1px solid #E11D48; color: #FFFFFF; font-weight: 700;"
        )
        btn_take_vd.setToolTip("Start a separate exam containing only your Very Difficult questions")
        btn_take_vd.clicked.connect(self._take_selected_quiz_very_difficult_exam)

        btn_update_file = QPushButton("Update from File...")
        btn_update_file.setObjectName("PrimaryButton")
        btn_update_file.setToolTip(
            "Reload questions from your updated TXT/JSON/CSV file into the selected exam without losing marked study questions"
        )
        btn_update_file.clicked.connect(self._update_selected_quiz_from_file)

        btn_edit = QPushButton("Edit / Add Questions")
        btn_edit.clicked.connect(self._edit_selected_quiz)

        btn_clear_bank_study = QPushButton("Clear Study Marks...")
        btn_clear_bank_study.setToolTip(
            "Remove all 'For Study' marks from the selected question bank(s)"
        )
        btn_clear_bank_study.clicked.connect(self._clear_study_marks_for_selected_quizzes)

        btn_export = QPushButton("Export Quiz...")
        btn_export.clicked.connect(self._export_selected_quiz)

        btn_delete = QPushButton("Delete")
        btn_delete.setObjectName("DangerButton")
        btn_delete.clicked.connect(self._delete_selected_quiz)

        actions.addWidget(btn_take)
        actions.addWidget(btn_take_study)
        actions.addWidget(btn_multi_study)
        actions.addWidget(btn_take_vd)
        actions.addWidget(btn_clear_bank_study)
        actions.addWidget(btn_update_file)
        actions.addWidget(btn_edit)
        actions.addWidget(btn_export)
        actions.addStretch()
        actions.addWidget(btn_delete)
        layout.addLayout(actions)

        return page

    def _refresh_library(self, quizzes: list[Quiz] | None = None) -> None:
        query = self.txt_search.text().strip().lower()
        if quizzes is None:
            quizzes = self.repo.list_quizzes()
        if query:
            quizzes = [
                q
                for q in quizzes
                if query in q.title.lower() or query in q.description.lower()
            ]
        self._displayed_quizzes = quizzes
        self.tbl_quizzes.setUpdatesEnabled(False)
        try:
            self.tbl_quizzes.setRowCount(len(quizzes))
            for r, q in enumerate(quizzes):
                marked_count = sum(1 for item in q.questions if item.marked_for_study)
                vd_count = sum(1 for item in q.questions if item.marked_very_difficult)
                self.tbl_quizzes.setItem(r, 0, QTableWidgetItem(q.title))
                self.tbl_quizzes.setItem(r, 1, QTableWidgetItem(str(len(q.questions))))
                self.tbl_quizzes.setItem(r, 2, QTableWidgetItem(str(marked_count)))
                self.tbl_quizzes.setItem(r, 3, QTableWidgetItem(str(vd_count)))
                self.tbl_quizzes.setItem(r, 4, QTableWidgetItem(f"{q.default_time_limit_minutes} min"))
                self.tbl_quizzes.setItem(r, 5, QTableWidgetItem(f"{q.passing_score:.0f}%"))
                self.tbl_quizzes.setItem(r, 6, QTableWidgetItem(q.updated_at.replace("T", " ")))
        finally:
            self.tbl_quizzes.setUpdatesEnabled(True)
        if quizzes and self.tbl_quizzes.currentRow() < 0:
            self.tbl_quizzes.selectRow(0)

    def _selected_quiz(self) -> Quiz | None:
        row = self.tbl_quizzes.currentRow()
        if 0 <= row < len(self._displayed_quizzes):
            return self._displayed_quizzes[row]
        QMessageBox.information(self, "Select a Quiz", "Please select a quiz row first.")
        return None

    def _select_quiz_in_table(self, quiz_id: str) -> None:
        for r, q in enumerate(self._displayed_quizzes):
            if q.id == quiz_id:
                self.tbl_quizzes.selectRow(r)
                break

    def _open_clipboard_import(self) -> None:
        dlg = ClipboardImportDialog(self.repo, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_quiz is not None:
            self._refresh_all_views()
            self._switch_page(self.PAGE_LIBRARY)
            self._select_quiz_in_table(dlg.result_quiz.id)
            QMessageBox.information(self, "Clipboard Import Complete", dlg.result_summary)

    def _open_merge_dialog(self) -> None:
        if not self.repo.list_quizzes():
            QMessageBox.information(
                self, "No Quizzes", "Import or create at least one quiz first."
            )
            return
        pre_id = None
        row = self.tbl_quizzes.currentRow()
        if 0 <= row < len(self._displayed_quizzes):
            pre_id = self._displayed_quizzes[row].id
        dlg = MergeQuizzesDialog(self.repo, preselected_quiz_id=pre_id, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_quiz is not None:
            self._refresh_all_views()
            self._switch_page(self.PAGE_LIBRARY)
            self._select_quiz_in_table(dlg.result_quiz.id)
            QMessageBox.information(self, "Merge Complete", dlg.result_summary)

    def _show_library_context_menu(self, pos) -> None:
        idx = self.tbl_quizzes.indexAt(pos)
        if not idx.isValid():
            return
        selected_rows = {
            r.row() for r in self.tbl_quizzes.selectionModel().selectedRows()
        }
        if idx.row() not in selected_rows:
            self.tbl_quizzes.selectRow(idx.row())
        quiz = self._selected_quiz()
        if not quiz:
            return

        selected_quiz_objs = [
            self._displayed_quizzes[r]
            for r in sorted({r.row() for r in self.tbl_quizzes.selectionModel().selectedRows()})
            if 0 <= r < len(self._displayed_quizzes)
        ]
        if not selected_quiz_objs:
            selected_quiz_objs = [quiz]
        sel_study_total = sum(
            sum(1 for item in qz.questions if item.marked_for_study)
            for qz in selected_quiz_objs
        )
        clear_study_label = (
            f"Remove All Study Marks in Selected Banks ({sel_study_total})..."
            if len(selected_quiz_objs) > 1
            else f"Remove All Study Marks in This Bank ({sel_study_total})..."
        )

        menu = QMenu(self)
        act_take = menu.addAction("Take Exam")
        act_study = menu.addAction("Take Study Exam (Marked)")
        act_multi_study = menu.addAction("Study Quiz (Multi-Bank)...")
        act_vd = menu.addAction("Take Very Difficult Exam")
        act_clear_study = menu.addAction(clear_study_label)
        act_clear_study.setEnabled(sel_study_total > 0)
        menu.addSeparator()
        act_update = menu.addAction("Update Questions from File...")
        act_merge = menu.addAction("Merge / Deduplicate with Another Bank...")
        act_edit = menu.addAction("Edit / Add Questions")
        act_export = menu.addAction("Export Quiz...")
        menu.addSeparator()
        act_delete = menu.addAction("Delete")

        chosen = menu.exec(self.tbl_quizzes.viewport().mapToGlobal(pos))
        if chosen == act_take:
            self._take_selected_quiz()
        elif chosen == act_study:
            self._take_selected_quiz_study_exam()
        elif chosen == act_multi_study:
            self._open_multi_bank_study_quiz_dialog()
        elif chosen == act_vd:
            self._take_selected_quiz_very_difficult_exam()
        elif chosen == act_clear_study:
            self._clear_study_marks_for_selected_quizzes()
        elif chosen == act_update:
            self._update_selected_quiz_from_file()
        elif chosen == act_merge:
            self._open_merge_dialog()
        elif chosen == act_edit:
            self._edit_selected_quiz()
        elif chosen == act_export:
            self._export_selected_quiz()
        elif chosen == act_delete:
            self._delete_selected_quiz()

    def _apply_quiz_file_update(self, quiz: Quiz, file_path: Path) -> None:
        if (
            self.current_session is not None
            and not self.current_session.completed
            and self.current_session.quiz_id == quiz.id
        ):
            reply = QMessageBox.question(
                self,
                "Active Exam Session in Progress",
                f"You currently have an unfinished exam session for '{quiz.title}'.\n\n"
                "Updating questions now will clear that unfinished session. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            self.current_session = None
            self.repo.clear_active_session()

        self.loading_overlay.start(
            f"Updating '{quiz.title}'...",
            f"Parsing {file_path.name} and syncing questions...",
        )
        QApplication.processEvents()
        try:
            updated_quiz, stats = self.repo.update_quiz_from_file(quiz.id, file_path)
            self._refresh_all_views()
            self._switch_page(self.PAGE_LIBRARY)
            self._select_quiz_in_table(updated_quiz.id)
        finally:
            self.loading_overlay.stop()

        QMessageBox.information(
            self,
            "Exam Updated Successfully",
            f"Updated '{updated_quiz.title}' from '{file_path.name}'.\n\n"
            f"• Total questions: {stats['total']} (was {stats['previous_total']})\n"
            f"• Unchanged: {stats['unchanged']}  |  Modified: {stats['modified']}  |  "
            f"Added: {stats['added']}  |  Removed: {stats['removed']}\n"
            f"• Preserved marked study questions: {stats['preserved_marked']}",
        )

    def _update_selected_quiz_from_file(self) -> None:
        quiz = self._selected_quiz()
        if not quiz:
            return

        chosen_path: Path | None = None
        start_dir = ""

        if quiz.source_file_path:
            linked_path = Path(quiz.source_file_path)
            if linked_path.parent.exists():
                start_dir = str(linked_path.parent)
            if linked_path.is_file():
                marked_count = sum(1 for q in quiz.questions if q.marked_for_study)
                box = QMessageBox(self)
                box.setWindowTitle("Update Exam Questions from File")
                box.setIcon(QMessageBox.Icon.Question)
                box.setText(
                    f"Update '{quiz.title}' from its linked file?\n\n"
                    f"Linked file:\n{linked_path}\n\n"
                    f"All {marked_count} marked study question(s) will be preserved."
                )
                btn_linked = box.addButton(
                    "Update from Linked File", QMessageBox.ButtonRole.AcceptRole
                )
                btn_browse = box.addButton(
                    "Choose Different File...", QMessageBox.ButtonRole.ActionRole
                )
                btn_cancel = box.addButton(QMessageBox.StandardButton.Cancel)
                box.setDefaultButton(btn_linked)
                box.exec()

                clicked = box.clickedButton()
                if clicked == btn_cancel or clicked is None:
                    return
                if clicked == btn_linked:
                    chosen_path = linked_path

        if chosen_path is None:
            path_str, _ = QFileDialog.getOpenFileName(
                self,
                f"Select Updated File for '{quiz.title}'",
                start_dir,
                "Quiz Files (*.txt *.json *.csv);;Text Files (*.txt);;JSON Files (*.json);;CSV Files (*.csv)",
            )
            if not path_str:
                return
            chosen_path = Path(path_str)

        try:
            self._apply_quiz_file_update(quiz, chosen_path)
        except Exception as exc:
            QMessageBox.critical(self, "Update Failed", str(exc))

    def _find_matching_existing_quiz(self, file_path: Path) -> Quiz | None:
        resolved_str = str(file_path.resolve()).lower()
        stem_title = file_path.stem.replace("_", " ").strip().lower()
        existing = self.repo.list_quizzes()
        for q in existing:
            if q.source_file_path and str(Path(q.source_file_path)).lower() == resolved_str:
                return q
        for q in existing:
            if stem_title and q.title.strip().lower() == stem_title:
                return q
        return None

    def _import_quiz(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Import Quiz File",
            "",
            "Quiz Files (*.txt *.json *.csv);;Text Files (*.txt);;JSON Files (*.json);;CSV Files (*.csv)",
        )
        if not path_str:
            return
        path = Path(path_str)
        try:
            existing_match = self._find_matching_existing_quiz(path)
            if existing_match is not None:
                marked_count = sum(1 for q in existing_match.questions if q.marked_for_study)
                box = QMessageBox(self)
                box.setWindowTitle("Existing Exam Found")
                box.setIcon(QMessageBox.Icon.Question)
                box.setText(
                    f"'{existing_match.title}' already exists in your Quiz Library "
                    f"({len(existing_match.questions)} questions, {marked_count} marked for study).\n\n"
                    "Do you want to update the existing exam in-place (preserving your marked questions) "
                    "or import it as a separate new exam?"
                )
                btn_update = box.addButton(
                    "Update Existing Exam (Keep Marks)", QMessageBox.ButtonRole.AcceptRole
                )
                btn_new = box.addButton(
                    "Import as New Copy", QMessageBox.ButtonRole.ActionRole
                )
                btn_cancel = box.addButton(QMessageBox.StandardButton.Cancel)
                box.setDefaultButton(btn_update)
                box.exec()

                clicked = box.clickedButton()
                if clicked == btn_cancel or clicked is None:
                    return
                if clicked == btn_update:
                    self._apply_quiz_file_update(existing_match, path)
                    return

            self.loading_overlay.start(
                f"Importing '{path.name}'...",
                "Parsing questions and saving to library...",
            )
            QApplication.processEvents()
            try:
                quiz = QuizFileCodec.import_from_file(path)
                self.repo.save_quiz(quiz)
                self._refresh_all_views()
            finally:
                self.loading_overlay.stop()
            QMessageBox.information(
                self,
                "Import Successful",
                f"Imported '{quiz.title}' with {len(quiz.questions)} questions.",
            )
            self._switch_page(self.PAGE_LIBRARY)
            self._select_quiz_in_table(quiz.id)
        except Exception as exc:
            QMessageBox.critical(self, "Import Failed", str(exc))

    def _export_quiz_object(self, quiz: Quiz, default_stem: str) -> None:
        path_str, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export Quiz",
            f"{default_stem}.txt",
            "Text File (*.txt);;JSON File (*.json);;CSV File (*.csv)",
        )
        if not path_str:
            return
        path = Path(path_str)
        try:
            ext = path.suffix.lower()
            if ext == ".json" or ("JSON" in selected_filter and not ext):
                if not ext:
                    path = path.with_suffix(".json")
                QuizFileCodec.export_to_json(quiz, path)
            elif ext == ".csv" or ("CSV" in selected_filter and not ext):
                if not ext:
                    path = path.with_suffix(".csv")
                QuizFileCodec.export_to_csv(quiz, path)
            else:
                if not ext:
                    path = path.with_suffix(".txt")
                QuizFileCodec.export_to_txt(quiz, path)
            QMessageBox.information(
                self,
                "Export Complete",
                f"Exported {len(quiz.questions)} question(s) to {path.name}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))

    def _export_selected_quiz(self) -> None:
        quiz = self._selected_quiz()
        if not quiz:
            return
        self._export_quiz_object(quiz, quiz.title.replace(" ", "_"))

    def _create_quiz(self) -> None:
        dlg = QuizEditorDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.repo.save_quiz(dlg.quiz)
            self._refresh_all_views()
            self._switch_page(self.PAGE_LIBRARY)

    def _edit_selected_quiz(self) -> None:
        quiz = self._selected_quiz()
        if not quiz:
            return
        dlg = QuizEditorDialog(quiz, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.repo.save_quiz(dlg.quiz)
            self._refresh_all_views()

    def _sync_in_memory_cleared_study_ids(self, cleared_qids: set[str]) -> None:
        if not cleared_qids:
            return
        if self.current_session is not None:
            for pq in self.current_session.presented_questions:
                if pq.question.id in cleared_qids:
                    pq.question.marked_for_study = False
            if self.current_session.presented_questions:
                cur_pq = self.current_session.presented_questions[self.current_session.current_index]
                self._sync_study_mark_button(cur_pq.question.marked_for_study)
                self.nav_grid.refresh(
                    self.current_session.presented_questions,
                    self.current_session.current_index,
                )
        if self.last_result is not None:
            for rev in self.last_result.question_reviews:
                if str(rev.get("question_id") or "") in cleared_qids:
                    rev["marked_for_study"] = False

    def _clear_study_marks_for_selected_quizzes(self) -> None:
        selected_rows = sorted(
            {idx.row() for idx in self.tbl_quizzes.selectionModel().selectedRows()}
        )
        target_quizzes: list[Quiz] = [
            self._displayed_quizzes[r]
            for r in selected_rows
            if 0 <= r < len(self._displayed_quizzes)
        ]
        if not target_quizzes:
            single = self._selected_quiz()
            if not single:
                return
            target_quizzes = [single]

        fresh_quizzes: list[Quiz] = []
        for qz in target_quizzes:
            loaded = self.repo.get_quiz(qz.id)
            if loaded is not None:
                fresh_quizzes.append(loaded)
        if not fresh_quizzes:
            return

        total_marked = sum(
            sum(1 for q in qz.questions if q.marked_for_study)
            for qz in fresh_quizzes
        )
        if total_marked == 0:
            if len(fresh_quizzes) == 1:
                msg = f"'{fresh_quizzes[0].title}' has no questions marked 'For Study'."
            else:
                msg = "None of the selected question banks have questions marked 'For Study'."
            QMessageBox.information(self, "No Study Marks to Remove", msg)
            return

        if len(fresh_quizzes) == 1:
            prompt = (
                f"Remove all {total_marked} 'For Study' mark(s) from '{fresh_quizzes[0].title}'?\n\n"
                "All questions will stay in the question bank; only their 'For Study' marks will be removed."
            )
        else:
            prompt = (
                f"Remove all {total_marked} 'For Study' mark(s) across the {len(fresh_quizzes)} "
                "selected question banks?\n\n"
                "All questions will stay in their question banks; only their 'For Study' marks will be removed."
            )

        reply = QMessageBox.question(
            self,
            "Remove All Study Marks in Question Bank",
            prompt,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        cleared_qids: set[str] = set()
        total_cleared = 0
        for qz in fresh_quizzes:
            for q in qz.questions:
                if q.marked_for_study:
                    cleared_qids.add(q.id)
            total_cleared += self.repo.clear_study_marks_for_quiz(qz.id)

        self._sync_in_memory_cleared_study_ids(cleared_qids)
        keep_id = fresh_quizzes[0].id
        self._refresh_all_views()
        self._select_quiz_in_table(keep_id)

        if len(fresh_quizzes) == 1:
            done_msg = f"Removed 'For Study' marks from {total_cleared} question(s) in '{fresh_quizzes[0].title}'."
        else:
            done_msg = f"Removed 'For Study' marks from {total_cleared} question(s) across {len(fresh_quizzes)} question banks."
        QMessageBox.information(self, "Study Marks Removed", done_msg)

    def _delete_selected_quiz(self) -> None:
        quiz = self._selected_quiz()
        if not quiz:
            return
        reply = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Delete '{quiz.title}' permanently?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.repo.delete_quiz(quiz.id)
            self._refresh_all_views()

    def _launch_exam_for_quiz(
        self,
        quiz: Quiz,
        prefill_range: tuple[int, int] | None = None,
    ) -> None:
        if not quiz.questions:
            QMessageBox.warning(self, "Empty Quiz", "This quiz has no questions yet.")
            return
        dlg = ExamConfigDialog(
            quiz,
            default_font_size=self.settings.default_font_size,
            parent=self,
        )
        if prefill_range is not None:
            s_q, e_q = prefill_range
            total_q = max(1, len(quiz.questions))
            s_q = max(1, min(s_q, total_q))
            e_q = max(s_q, min(e_q, total_q))
            dlg.spn_start_q.setValue(s_q)
            dlg.spn_end_q.setValue(e_q)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            config = dlg.get_config()
            q_count = max(1, config.end_question - config.start_question + 1)
            self.loading_overlay.start(
                f"Loading {q_count} questions...",
                "Preparing exam session and question navigator...",
            )
            QApplication.processEvents()
            try:
                self.settings.default_font_size = config.font_size
                self.repo.save_settings(self.settings)

                self.current_session = ExamEngine.start_session(quiz, config)
                self.repo.save_active_session(self.current_session)
                self._load_exam_session_ui()
                self._switch_page(self.PAGE_EXAM)
            except Exception as exc:
                QMessageBox.warning(self, "Cannot Start Exam", str(exc))
            finally:
                self.loading_overlay.stop()

    def _take_selected_quiz(self) -> None:
        quiz = self._selected_quiz()
        if not quiz:
            return
        self._launch_exam_for_quiz(quiz)

    def _take_selected_quiz_study_exam(self) -> None:
        selected_rows = sorted(
            {idx.row() for idx in self.tbl_quizzes.selectionModel().selectedRows()}
        )
        if len(selected_rows) > 1:
            selected_ids = [
                self._displayed_quizzes[r].id
                for r in selected_rows
                if 0 <= r < len(self._displayed_quizzes)
            ]
            self._start_multi_bank_study_quiz(selected_ids)
            return
        quiz = self._selected_quiz()
        if not quiz:
            return
        marked_in_quiz = [q for q in quiz.questions if q.marked_for_study]
        if marked_in_quiz:
            study_quiz = self.repo.build_study_quiz(quiz_id=quiz.id)
            self._launch_exam_for_quiz(study_quiz)
            return

        all_marked = self.repo.get_study_questions()
        if not all_marked:
            QMessageBox.information(
                self,
                "No Study Questions Marked",
                "You haven't marked any hard questions for future study yet.\n\n"
                "During an exam or on the Results screen, click 'Mark for Study (S)' "
                "on any difficult question to add it here.",
            )
            return

        reply = QMessageBox.question(
            self,
            "No Marked Questions in Selected Quiz",
            f"'{quiz.title}' has 0 marked questions, but you have {len(all_marked)} marked "
            "question(s) across your other quizzes.\n\n"
            "Start a Study Exam with all your marked questions?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            study_quiz = self.repo.build_study_quiz(quiz_id=None)
            self._launch_exam_for_quiz(study_quiz)

    def _open_multi_bank_study_quiz_dialog(self) -> None:
        if not self.repo.list_quizzes():
            QMessageBox.information(
                self, "No Question Banks", "Import or create at least one question bank first."
            )
            return
        preselected_ids: list[str] = []
        if hasattr(self, "tbl_quizzes") and self.tbl_quizzes.selectionModel() is not None:
            for idx in self.tbl_quizzes.selectionModel().selectedRows():
                r = idx.row()
                if 0 <= r < len(self._displayed_quizzes):
                    preselected_ids.append(self._displayed_quizzes[r].id)
        dlg = StudyQuizBankSelectDialog(
            self.repo, preselected_quiz_ids=preselected_ids, parent=self
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_quiz_ids:
            self._start_multi_bank_study_quiz(dlg.selected_quiz_ids)

    def _start_multi_bank_study_quiz(self, quiz_ids: list[str]) -> None:
        if not quiz_ids:
            QMessageBox.warning(
                self,
                "No Question Banks Selected",
                "Please select at least one question bank first.",
            )
            return
        selected_quizzes, pairs, _empty_banks = self.repo.get_study_questions_for_quizzes(quiz_ids)
        if not selected_quizzes:
            QMessageBox.warning(
                self, "Invalid Selection", "None of the selected question banks could be loaded."
            )
            return
        if not pairs:
            QMessageBox.information(
                self,
                "No Marked 'For Study' Questions",
                "None of the selected question bank(s) contain questions marked 'For Study'.\n\n"
                "Mark hard questions with 'Mark for Study (S)' during an exam or on the Results screen first.",
            )
            return
        try:
            combined_quiz = self.repo.build_multi_bank_study_quiz(quiz_ids)
            self._launch_exam_for_quiz(combined_quiz)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Start Study Quiz", str(exc))

    # ---------------- STUDY LIST (HARD QUESTIONS) PAGE ----------------
    def _build_study_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel("Study List — Hard Questions Marked for Future")
        title.setObjectName("TitleLabel")
        title.setTextFormat(Qt.TextFormat.PlainText)
        top.addWidget(title)
        top.addStretch()

        self.txt_study_search = QLineEdit()
        self.txt_study_search.setPlaceholderText("Search prompt, choices, explanation...")
        self.txt_study_search.setFixedWidth(240)
        self._study_search_timer = QTimer(self)
        self._study_search_timer.setSingleShot(True)
        self._study_search_timer.setInterval(180)
        self._study_search_timer.timeout.connect(self._populate_study_table)
        self.txt_study_search.textChanged.connect(
            lambda _text: self._study_search_timer.start()
        )
        top.addWidget(self.txt_study_search)

        self.cmb_study_quiz_filter = QComboBox()
        self.cmb_study_quiz_filter.setMinimumWidth(210)
        self.cmb_study_quiz_filter.currentIndexChanged.connect(
            lambda _index: self._populate_study_table()
        )
        top.addWidget(self.cmb_study_quiz_filter)

        self.btn_start_study_exam = QPushButton("Take Study Exam (Marked Questions)")
        self.btn_start_study_exam.setObjectName("WarningButton")
        self.btn_start_study_exam.clicked.connect(self._start_filtered_study_exam)
        top.addWidget(self.btn_start_study_exam)

        btn_study_multi_banks = QPushButton("Study Quiz (Select Banks)...")
        btn_study_multi_banks.setToolTip(
            "Choose multiple question banks to combine their 'For Study' questions into a single quiz session"
        )
        btn_study_multi_banks.clicked.connect(self._open_multi_bank_study_quiz_dialog)
        top.addWidget(btn_study_multi_banks)
        layout.addLayout(top)

        self.lbl_study_summary = QLabel("0 questions marked for study.")
        self.lbl_study_summary.setObjectName("BadgeLabel")
        self.lbl_study_summary.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.lbl_study_summary)

        self.tbl_study = QTableWidget(0, 5)
        self._configure_modern_table(self.tbl_study)
        self.tbl_study.setHorizontalHeaderLabels(
            ["Quiz", "Category", "Difficulty", "Streak", "Question Preview"]
        )
        self.tbl_study.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tbl_study.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_study.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tbl_study.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tbl_study, 1)

        actions = QHBoxLayout()
        btn_unmark = QPushButton("Remove Selected from Study List")
        btn_unmark.clicked.connect(self._unmark_selected_study_question)

        btn_clear_bank_study_page = QPushButton("Remove All Study Marks in Bank...")
        btn_clear_bank_study_page.setToolTip(
            "Remove all 'For Study' marks from a specific question bank"
        )
        btn_clear_bank_study_page.clicked.connect(self._clear_study_marks_for_bank_from_study_page)

        btn_export_study = QPushButton("Export Study List ({QB} / JSON / CSV)...")
        btn_export_study.setObjectName("PrimaryButton")
        btn_export_study.clicked.connect(self._export_filtered_study_list)

        btn_clear_all = QPushButton("Clear All Study Marks (All Banks)")
        btn_clear_all.setObjectName("DangerButton")
        btn_clear_all.clicked.connect(self._clear_all_study_marks)

        actions.addWidget(btn_unmark)
        actions.addWidget(btn_clear_bank_study_page)
        actions.addWidget(btn_export_study)
        actions.addStretch()
        actions.addWidget(btn_clear_all)
        layout.addLayout(actions)

        return page

    @staticmethod
    def _question_matches_search(q: Question, tokens: list[str]) -> bool:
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

    def _refresh_study_page(self, quizzes: list[Quiz] | None = None) -> None:
        if quizzes is None:
            quizzes = self.repo.list_quizzes()
        prev_quiz_id = self.cmb_study_quiz_filter.currentData()
        self.cmb_study_quiz_filter.blockSignals(True)
        self.cmb_study_quiz_filter.clear()
        self.cmb_study_quiz_filter.addItem("All Quizzes", None)
        for qz in quizzes:
            cnt = sum(1 for item in qz.questions if item.marked_for_study)
            self.cmb_study_quiz_filter.addItem(f"{qz.title} ({cnt} marked)", qz.id)
        if prev_quiz_id is not None:
            idx = self.cmb_study_quiz_filter.findData(prev_quiz_id)
            if idx >= 0:
                self.cmb_study_quiz_filter.setCurrentIndex(idx)
        self.cmb_study_quiz_filter.blockSignals(False)
        self._populate_study_table(quizzes)

    def _populate_study_table(self, quizzes: list[Quiz] | None = None) -> None:
        selected_quiz_id = self.cmb_study_quiz_filter.currentData()
        raw_query = (
            self.txt_study_search.text().strip().lower()
            if hasattr(self, "txt_study_search")
            else ""
        )
        tokens = [t for t in raw_query.split() if t]

        if quizzes is None:
            if selected_quiz_id is None:
                quizzes = self.repo.list_quizzes()
            else:
                selected_quiz = self.repo.get_quiz(selected_quiz_id)
                quizzes = [selected_quiz] if selected_quiz is not None else []
        all_pairs = [
            (qz, q)
            for qz in quizzes
            if selected_quiz_id is None or qz.id == selected_quiz_id
            for q in qz.questions
            if q.marked_for_study
        ]
        pairs = [
            (qz, q)
            for qz, q in all_pairs
            if self._question_matches_search(q, tokens)
        ]
        self._study_items = pairs

        self.lbl_study_summary.setText(
            f"{len(pairs)} hard question(s) shown in Study List (kept until you manually remove them)."
        )
        self.btn_start_study_exam.setEnabled(len(pairs) > 0)

        self.tbl_study.setUpdatesEnabled(False)
        try:
            self.tbl_study.setRowCount(len(pairs))
            for r, (qz, q) in enumerate(pairs):
                preview = " ".join(q.text.split())
                if len(preview) > 110:
                    preview = preview[:107] + "..."
                streak_disp = str(q.correct_streak)
                self.tbl_study.setItem(r, 0, QTableWidgetItem(qz.title))
                self.tbl_study.setItem(r, 1, QTableWidgetItem(q.category))
                self.tbl_study.setItem(r, 2, QTableWidgetItem(q.difficulty))
                self.tbl_study.setItem(r, 3, QTableWidgetItem(streak_disp))
                self.tbl_study.setItem(r, 4, QTableWidgetItem(preview))
        finally:
            self.tbl_study.setUpdatesEnabled(True)

    def _start_filtered_study_exam(self) -> None:
        if not self._study_items:
            QMessageBox.information(self, "Study List Empty", "No matching questions in Study List.")
            return
        selected_quiz_id = self.cmb_study_quiz_filter.currentData()
        questions = [q for _qz, q in self._study_items]
        if selected_quiz_id:
            study_quiz_id = str(selected_quiz_id)
        else:
            existing_quizzes = self.repo.list_quizzes()
            first_quiz_id = existing_quizzes[0].id if existing_quizzes else "all"
            study_quiz_id = f"study_{first_quiz_id}"
        study_quiz = Quiz(
            id=study_quiz_id,
            title="Study List — Filtered Drill",
            description=f"{len(questions)} hard question(s) marked for future study",
            questions=questions,
            default_time_limit_minutes=max(10, len(questions) * 2),
            passing_score=self.settings.default_passing_score,
        )
        self._launch_exam_for_quiz(study_quiz)

    def _export_filtered_study_list(self) -> None:
        if not self._study_items:
            QMessageBox.information(self, "Nothing to Export", "No questions in Study List to export.")
            return
        export_quiz = Quiz(
            id="export_study",
            title="Study_List_Hard_Questions",
            description=f"{len(self._study_items)} hard questions marked for study",
            questions=[q for _qz, q in self._study_items],
        )
        self._export_quiz_object(export_quiz, "Study_List_Hard_Questions")

    def _unmark_selected_study_question(self) -> None:
        row = self.tbl_study.currentRow()
        if not (0 <= row < len(self._study_items)):
            QMessageBox.information(self, "Select a Question", "Select a question row first.")
            return
        qz, q = self._study_items[row]
        self.repo.set_question_study_mark(qz.id, q.id, False)
        self._sync_in_memory_cleared_study_ids({q.id})
        self._refresh_all_views()

    def _clear_study_marks_for_bank_from_study_page(self) -> None:
        selected_quiz_id = self.cmb_study_quiz_filter.currentData()
        target_quiz: Quiz | None = None

        if selected_quiz_id:
            target_quiz = self.repo.get_quiz(str(selected_quiz_id))
        else:
            banks_with_marks: list[tuple[Quiz, int]] = []
            for qz in self.repo.list_quizzes():
                cnt = sum(1 for item in qz.questions if item.marked_for_study)
                if cnt > 0:
                    banks_with_marks.append((qz, cnt))
            if not banks_with_marks:
                QMessageBox.information(
                    self,
                    "No Study Marks to Remove",
                    "None of your question banks currently have questions marked 'For Study'.",
                )
                return
            labels = [f"{qz.title} ({cnt} marked)" for qz, cnt in banks_with_marks]
            choice, ok = QInputDialog.getItem(
                self,
                "Remove All Study Marks in Bank",
                "Select the question bank whose 'For Study' marks you want to remove:",
                labels,
                0,
                False,
            )
            if not ok or not choice:
                return
            chosen_idx = labels.index(choice)
            target_quiz = banks_with_marks[chosen_idx][0]

        if target_quiz is None:
            return

        marked_qids = {q.id for q in target_quiz.questions if q.marked_for_study}
        if not marked_qids:
            QMessageBox.information(
                self,
                "No Study Marks to Remove",
                f"'{target_quiz.title}' has no questions marked 'For Study'.",
            )
            return

        reply = QMessageBox.question(
            self,
            "Remove All Study Marks in Question Bank",
            f"Remove all {len(marked_qids)} 'For Study' mark(s) from '{target_quiz.title}'?\n\n"
            "All questions will stay in the question bank; only their 'For Study' marks will be removed.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        cleared = self.repo.clear_study_marks_for_quiz(target_quiz.id)
        self._sync_in_memory_cleared_study_ids(marked_qids)
        self._refresh_all_views()
        QMessageBox.information(
            self,
            "Study Marks Removed",
            f"Removed 'For Study' marks from {cleared} question(s) in '{target_quiz.title}'.",
        )

    def _clear_all_study_marks(self) -> None:
        # Load each bank once and persist each changed bank once, rather than
        # reading/writing the same JSON file for every marked question.
        quizzes = self.repo.list_quizzes()
        marked_by_quiz = {
            quiz.id: [question for question in quiz.questions if question.marked_for_study]
            for quiz in quizzes
        }
        total_marked = sum(len(items) for items in marked_by_quiz.values())
        if not total_marked:
            return
        reply = QMessageBox.question(
            self,
            "Clear Study List",
            f"Unmark all {total_marked} question(s) from your Study List?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            cleared_ids: set[str] = set()
            for quiz in quizzes:
                changed = False
                for question in marked_by_quiz.get(quiz.id, []):
                    question.marked_for_study = False
                    question.correct_streak = 0
                    cleared_ids.add(question.id)
                    changed = True
                if changed:
                    self.repo.save_quiz(quiz)
            self._sync_in_memory_cleared_study_ids(cleared_ids)
            self._refresh_all_views()

    def _take_selected_quiz_very_difficult_exam(self) -> None:
        quiz = self._selected_quiz()
        if not quiz:
            return
        vd_in_quiz = [q for q in quiz.questions if q.marked_very_difficult]
        if vd_in_quiz:
            vd_quiz = self.repo.build_very_difficult_quiz(quiz_id=quiz.id)
            self._launch_exam_for_quiz(vd_quiz)
            return

        all_vd = self.repo.get_very_difficult_questions()
        if not all_vd:
            QMessageBox.information(
                self,
                "No Very Difficult Questions Marked",
                "You don't have any questions in your Very Difficult list yet.\n\n"
                "Wrong answers during a Study List revision are automatically added here, "
                "or you can click 'Mark Very Difficult' on any Results card or during an exam (Shortcut: V).",
            )
            return

        reply = QMessageBox.question(
            self,
            "No Very Difficult Questions in Selected Quiz",
            f"'{quiz.title}' has 0 Very Difficult questions, but you have {len(all_vd)} Very Difficult "
            "question(s) across your other quizzes.\n\n"
            "Start a Very Difficult Exam with all of them?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            vd_quiz = self.repo.build_very_difficult_quiz(quiz_id=None)
            self._launch_exam_for_quiz(vd_quiz)

    # ---------------- VERY DIFFICULT LIST PAGE ----------------
    def _build_very_difficult_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel("Very Difficult List — Wrong Questions in Study Revision")
        title.setObjectName("TitleLabel")
        title.setTextFormat(Qt.TextFormat.PlainText)
        top.addWidget(title)
        top.addStretch()

        self.txt_vd_search = QLineEdit()
        self.txt_vd_search.setPlaceholderText("Search prompt, choices, explanation...")
        self.txt_vd_search.setFixedWidth(240)
        self._vd_search_timer = QTimer(self)
        self._vd_search_timer.setSingleShot(True)
        self._vd_search_timer.setInterval(180)
        self._vd_search_timer.timeout.connect(self._populate_very_difficult_table)
        self.txt_vd_search.textChanged.connect(
            lambda _text: self._vd_search_timer.start()
        )
        top.addWidget(self.txt_vd_search)

        self.cmb_vd_quiz_filter = QComboBox()
        self.cmb_vd_quiz_filter.setMinimumWidth(210)
        self.cmb_vd_quiz_filter.currentIndexChanged.connect(
            lambda _index: self._populate_very_difficult_table()
        )
        top.addWidget(self.cmb_vd_quiz_filter)

        self.btn_start_vd_exam = QPushButton("Take Very Difficult Exam")
        self.btn_start_vd_exam.setStyleSheet(
            "background-color: #E11D48; border: 1px solid #E11D48; color: #FFFFFF; font-weight: 700;"
        )
        self.btn_start_vd_exam.clicked.connect(self._start_filtered_very_difficult_exam)
        top.addWidget(self.btn_start_vd_exam)
        layout.addLayout(top)

        self.lbl_vd_summary = QLabel("0 questions marked as Very Difficult.")
        self.lbl_vd_summary.setObjectName("BadgeLabel")
        self.lbl_vd_summary.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.lbl_vd_summary)

        self.tbl_very_difficult = QTableWidget(0, 5)
        self._configure_modern_table(self.tbl_very_difficult)
        self.tbl_very_difficult.setHorizontalHeaderLabels(
            ["Quiz", "Category", "Difficulty", "Streak", "Question Preview"]
        )
        self.tbl_very_difficult.horizontalHeader().setSectionResizeMode(
            4, QHeaderView.ResizeMode.Stretch
        )
        self.tbl_very_difficult.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_very_difficult.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tbl_very_difficult.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tbl_very_difficult, 1)

        actions = QHBoxLayout()
        btn_unmark = QPushButton("Remove Selected from Very Difficult")
        btn_unmark.clicked.connect(self._unmark_selected_very_difficult_question)

        btn_export_vd = QPushButton("Export Very Difficult ({QB} / JSON / CSV)...")
        btn_export_vd.setObjectName("PrimaryButton")
        btn_export_vd.clicked.connect(self._export_filtered_very_difficult_list)

        btn_clear_all = QPushButton("Clear All Very Difficult Marks")
        btn_clear_all.setObjectName("DangerButton")
        btn_clear_all.clicked.connect(self._clear_all_very_difficult_marks)

        actions.addWidget(btn_unmark)
        actions.addWidget(btn_export_vd)
        actions.addStretch()
        actions.addWidget(btn_clear_all)
        layout.addLayout(actions)

        return page

    def _refresh_very_difficult_page(self, quizzes: list[Quiz] | None = None) -> None:
        if quizzes is None:
            quizzes = self.repo.list_quizzes()
        prev_quiz_id = self.cmb_vd_quiz_filter.currentData()
        self.cmb_vd_quiz_filter.blockSignals(True)
        self.cmb_vd_quiz_filter.clear()
        self.cmb_vd_quiz_filter.addItem("All Quizzes", None)
        for qz in quizzes:
            cnt = sum(1 for item in qz.questions if item.marked_very_difficult)
            self.cmb_vd_quiz_filter.addItem(f"{qz.title} ({cnt} very difficult)", qz.id)
        if prev_quiz_id is not None:
            idx = self.cmb_vd_quiz_filter.findData(prev_quiz_id)
            if idx >= 0:
                self.cmb_vd_quiz_filter.setCurrentIndex(idx)
        self.cmb_vd_quiz_filter.blockSignals(False)
        self._populate_very_difficult_table(quizzes)

    def _populate_very_difficult_table(self, quizzes: list[Quiz] | None = None) -> None:
        selected_quiz_id = self.cmb_vd_quiz_filter.currentData()
        raw_query = (
            self.txt_vd_search.text().strip().lower()
            if hasattr(self, "txt_vd_search")
            else ""
        )
        tokens = [t for t in raw_query.split() if t]

        if quizzes is None:
            if selected_quiz_id is None:
                quizzes = self.repo.list_quizzes()
            else:
                selected_quiz = self.repo.get_quiz(selected_quiz_id)
                quizzes = [selected_quiz] if selected_quiz is not None else []
        all_pairs = [
            (qz, q)
            for qz in quizzes
            if selected_quiz_id is None or qz.id == selected_quiz_id
            for q in qz.questions
            if q.marked_very_difficult
        ]
        pairs = [
            (qz, q)
            for qz, q in all_pairs
            if self._question_matches_search(q, tokens)
        ]
        self._very_difficult_items = pairs

        target_streak = self.settings.auto_graduate_streak_target
        grad_note = (
            f" (auto-graduates after {target_streak} consecutive correct)"
            if self.settings.auto_graduate_enabled
            else ""
        )
        self.lbl_vd_summary.setText(
            f"{len(pairs)} very difficult question(s) shown{grad_note}."
        )
        self.btn_start_vd_exam.setEnabled(len(pairs) > 0)

        self.tbl_very_difficult.setUpdatesEnabled(False)
        try:
            self.tbl_very_difficult.setRowCount(len(pairs))
            for r, (qz, q) in enumerate(pairs):
                preview = " ".join(q.text.split())
                if len(preview) > 110:
                    preview = preview[:107] + "..."
                streak_disp = (
                    f"{q.correct_streak} / {target_streak}"
                    if self.settings.auto_graduate_enabled
                    else str(q.correct_streak)
                )
                self.tbl_very_difficult.setItem(r, 0, QTableWidgetItem(qz.title))
                self.tbl_very_difficult.setItem(r, 1, QTableWidgetItem(q.category))
                self.tbl_very_difficult.setItem(r, 2, QTableWidgetItem(q.difficulty))
                self.tbl_very_difficult.setItem(r, 3, QTableWidgetItem(streak_disp))
                self.tbl_very_difficult.setItem(r, 4, QTableWidgetItem(preview))
        finally:
            self.tbl_very_difficult.setUpdatesEnabled(True)

    def _start_filtered_very_difficult_exam(self) -> None:
        if not self._very_difficult_items:
            QMessageBox.information(
                self, "Very Difficult List Empty", "No matching questions in Very Difficult list."
            )
            return
        selected_quiz_id = self.cmb_vd_quiz_filter.currentData()
        questions = [q for _qz, q in self._very_difficult_items]
        vd_quiz = Quiz(
            id=str(selected_quiz_id) if selected_quiz_id else "very_difficult_all",
            title="Very Difficult List — Focused Drill",
            description=f"{len(questions)} very difficult question(s)",
            questions=questions,
            default_time_limit_minutes=max(10, len(questions) * 2),
            passing_score=self.settings.default_passing_score,
        )
        self._launch_exam_for_quiz(vd_quiz)

    def _export_filtered_very_difficult_list(self) -> None:
        if not self._very_difficult_items:
            QMessageBox.information(
                self, "Nothing to Export", "No questions in Very Difficult list to export."
            )
            return
        export_quiz = Quiz(
            id="export_very_difficult",
            title="Very_Difficult_Questions",
            description=f"{len(self._very_difficult_items)} very difficult questions",
            questions=[q for _qz, q in self._very_difficult_items],
        )
        self._export_quiz_object(export_quiz, "Very_Difficult_Questions")

    def _unmark_selected_very_difficult_question(self) -> None:
        row = self.tbl_very_difficult.currentRow()
        if not (0 <= row < len(self._very_difficult_items)):
            QMessageBox.information(self, "Select a Question", "Select a question row first.")
            return
        qz, q = self._very_difficult_items[row]
        self.repo.set_question_very_difficult_mark(qz.id, q.id, False)
        self._refresh_all_views()

    def _clear_all_very_difficult_marks(self) -> None:
        quizzes = self.repo.list_quizzes()
        marked_by_quiz = {
            quiz.id: [question for question in quiz.questions if question.marked_very_difficult]
            for quiz in quizzes
        }
        total_marked = sum(len(items) for items in marked_by_quiz.values())
        if not total_marked:
            return
        reply = QMessageBox.question(
            self,
            "Clear Very Difficult List",
            f"Remove all {total_marked} question(s) from your Very Difficult list?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            for quiz in quizzes:
                changed = False
                for question in marked_by_quiz.get(quiz.id, []):
                    question.marked_very_difficult = False
                    question.correct_streak = 0
                    changed = True
                if changed:
                    self.repo.save_quiz(quiz)
            self._refresh_all_views()

    # ---------------- EXAM RUNNER PAGE ----------------
    def _build_exam_page(self) -> QWidget:
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(12)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        self.lbl_exam_title = QLabel("Exam Title")
        self.lbl_exam_title.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.lbl_exam_title.setTextFormat(Qt.TextFormat.PlainText)

        self.lbl_q_timer = QLabel("Q Time: 00:00")
        self.lbl_q_timer.setObjectName("BadgeLabel")
        self.lbl_q_timer.setToolTip("Time spent on the current question")
        self.lbl_q_timer.setTextFormat(Qt.TextFormat.PlainText)

        self.lbl_timer = QLabel("Time Left: 60:00")
        self.lbl_timer.setObjectName("BadgeLabel")
        self.lbl_timer.setTextFormat(Qt.TextFormat.PlainText)

        self.btn_quit_exam = QPushButton("End / Quit Exam")
        self.btn_quit_exam.setObjectName("DangerButton")
        self.btn_quit_exam.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_quit_exam.setToolTip("Stop and exit the current quiz session")
        self.btn_quit_exam.clicked.connect(self._quit_exam)

        top_bar.addWidget(self.lbl_exam_title, 1)
        top_bar.addWidget(self.lbl_q_timer)
        top_bar.addWidget(self.lbl_timer)
        top_bar.addWidget(self.btn_quit_exam)
        left.addLayout(top_bar)

        self.progress_bar = RoundedProgressBar()
        self.progress_bar.setObjectName("ExamProgressBar")
        left.addWidget(self.progress_bar)

        scroll = QScrollArea()
        scroll.setObjectName("ExamScrollArea")
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        scroll_content.setObjectName("ExamScrollContent")
        self.q_area_layout = QVBoxLayout(scroll_content)
        self.q_area_layout.setContentsMargins(16, 14, 16, 14)
        self.q_area_layout.setSpacing(12)

        meta_bar = QHBoxLayout()
        meta_bar.setSpacing(8)
        self.lbl_q_counter = QLabel("Question 1 of 10")
        self.lbl_q_counter.setStyleSheet("font-weight: 700; font-size: 14px;")
        self.lbl_q_counter.setTextFormat(Qt.TextFormat.PlainText)

        self.lbl_q_meta = QLabel("Category | Medium | Single Choice")
        self.lbl_q_meta.setObjectName("BadgeLabel")
        self.lbl_q_meta.setTextFormat(Qt.TextFormat.PlainText)

        self.btn_edit_q = QPushButton("Edit (E)")
        self.btn_edit_q.setToolTip("Quick-edit this question's prompt, answer key, or explanation (Shortcut: E)")
        self.btn_edit_q.clicked.connect(self._edit_current_exam_question)

        self.btn_study_mark = QPushButton("Mark for Study (S)")
        self.btn_study_mark.setToolTip("Mark this hard question to be studied later in a dedicated Study Exam (Shortcut: S)")
        self.btn_study_mark.clicked.connect(self._toggle_study_mark)

        self.btn_vd_mark = QPushButton("Mark Very Difficult (V)")
        self.btn_vd_mark.setToolTip("Add this question to your Very Difficult revision list (Shortcut: V)")
        self.btn_vd_mark.clicked.connect(self._toggle_very_difficult_mark)

        self.btn_flag = QPushButton("Flag Question (F)")
        self.btn_flag.clicked.connect(self._toggle_flag)

        meta_bar.addWidget(self.lbl_q_counter)
        meta_bar.addWidget(self.lbl_q_meta)
        meta_bar.addStretch()
        meta_bar.addWidget(self.btn_edit_q)
        meta_bar.addWidget(self.btn_study_mark)
        meta_bar.addWidget(self.btn_vd_mark)
        meta_bar.addWidget(self.btn_flag)
        self.q_area_layout.addLayout(meta_bar)

        self.lbl_question = PreformattedTextView(object_name="QuestionPromptBox", min_height=215)
        self.q_area_layout.addWidget(self.lbl_question)

        self.choices_layout = QVBoxLayout()
        self.choices_layout.setContentsMargins(0, 0, 0, 0)
        self.choices_layout.setSpacing(6)
        self.q_area_layout.addLayout(self.choices_layout)

        self.lbl_explanation = QLabel()
        self.lbl_explanation.setObjectName("ExplanationLabel")
        self.lbl_explanation.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_explanation.setWordWrap(True)
        self.lbl_explanation.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_explanation.hide()
        self.q_area_layout.addWidget(self.lbl_explanation)

        self.q_area_layout.addStretch()
        scroll.setWidget(scroll_content)
        left.addWidget(scroll, 1)

        nav_bar = QHBoxLayout()
        self.btn_prev = QPushButton("< Previous")
        self.btn_prev.clicked.connect(self._prev_question)

        self.btn_check = QPushButton("Check Answer")
        self.btn_check.clicked.connect(self._check_current_answer)

        self.btn_next = QPushButton("Next >")
        self.btn_next.setObjectName("PrimaryButton")
        self.btn_next.clicked.connect(self._next_question)

        self.btn_submit = QPushButton("Submit Exam")
        self.btn_submit.setObjectName("SuccessButton")
        self.btn_submit.clicked.connect(self._submit_exam)

        nav_bar.addWidget(self.btn_prev)
        nav_bar.addWidget(self.btn_check)
        nav_bar.addWidget(self.btn_next)
        nav_bar.addStretch()
        nav_bar.addWidget(self.btn_submit)
        left.addLayout(nav_bar)

        outer.addLayout(left, 1)

        self.nav_grid = QuestionNavigatorSidebar()
        self.nav_grid.question_selected.connect(self._jump_to_question)
        outer.addWidget(self.nav_grid)
        return page

    def _update_timer_label(self) -> None:
        if not self.current_session:
            return
        remaining = max(
            0, self.current_session.time_limit_seconds - self.current_session.elapsed_seconds
        )
        mins, secs = divmod(remaining, 60)
        self.lbl_timer.setText(f"Time Left: {mins:02d}:{secs:02d}")

    def _update_question_pace_label(self) -> None:
        if not self.current_session or not self.current_session.presented_questions:
            return
        idx = max(
            0,
            min(
                self.current_session.current_index,
                len(self.current_session.presented_questions) - 1,
            ),
        )
        pq = self.current_session.presented_questions[idx]
        q_secs = int(pq.time_spent_seconds)
        warn_target = max(15, int(self.settings.question_pace_warning_seconds))
        crit_target = int(warn_target * 1.5)

        self.lbl_q_timer.setText(f"Q Time: {self._format_mmss(q_secs)}")
        if q_secs >= crit_target:
            self.lbl_q_timer.setStyleSheet(
                "background-color: rgba(239, 68, 68, 0.20); border: 1px solid #EF4444; "
                "color: #EF4444; border-radius: 10px; padding: 4px 11px; font-weight: 700; font-size: 12px;"
            )
        elif q_secs >= warn_target:
            self.lbl_q_timer.setStyleSheet(
                "background-color: rgba(245, 158, 11, 0.20); border: 1px solid #F59E0B; "
                "color: #F59E0B; border-radius: 10px; padding: 4px 11px; font-weight: 700; font-size: 12px;"
            )
        else:
            self.lbl_q_timer.setStyleSheet("")

    def _load_exam_session_ui(self) -> None:
        if not self.current_session or not self.current_session.presented_questions:
            return
        self.lbl_exam_title.setText(self.current_session.quiz_title)
        self._update_timer_label()
        self.nav_grid.build(
            self.current_session.presented_questions,
            self.current_session.current_index,
        )
        self.btn_check.setVisible(self.current_session.mode == "practice")
        self._render_current_question()
        self.exam_timer.start()

    def _render_current_question(self) -> None:
        if not self.current_session or not self.current_session.presented_questions:
            return
        session = self.current_session
        total = len(session.presented_questions)
        idx = max(0, min(session.current_index, total - 1))
        session.current_index = idx
        pq = session.presented_questions[idx]
        q = pq.question
        font_sz = max(9, min(26, int(getattr(session, "font_size", 12))))
        self._practice_revealed = False

        self._update_question_pace_label()

        answered_count = sum(1 for item in session.presented_questions if item.is_answered())
        self.progress_bar.setMaximum(max(1, total))
        self.progress_bar.setValue(answered_count)
        self.progress_bar.setFormat(f"{answered_count} / {total} Answered (%p%)")

        self.lbl_q_counter.setText(f"Question {idx + 1} of {total}")
        type_str = (
            f"Multiple Choice (Select {len(q.correct_choice_ids)})"
            if q.question_type == "multiple"
            else "Single Choice"
        )
        self.lbl_q_meta.setText(f"{q.category}  |  {q.difficulty}  |  {type_str}")
        self._sync_study_mark_button(q.marked_for_study)
        self._sync_very_difficult_mark_button(q.marked_very_difficult)
        self.btn_flag.setText("Unflag Question (F)" if pq.flagged else "Flag Question (F)")

        question_font_sz = min(28, font_sz + 1)
        choice_font_sz = max(9, font_sz - 1)
        self.lbl_question.set_content(q.text, font_size=question_font_sz)

        clear_layout(self.choices_layout)
        self.choice_widgets.clear()

        letters = "ABCDEFGH"
        is_mult = q.question_type == "multiple"
        for c_idx, ch in enumerate(pq.displayed_choices):
            letter = letters[c_idx] if c_idx < len(letters) else str(c_idx + 1)
            cw = ChoiceOptionWidget(
                choice=ch,
                letter=letter,
                is_multiple=is_mult,
                checked=ch.id in pq.selected_choice_ids,
                font_size=choice_font_sz,
            )
            cw.toggled.connect(self._on_choice_toggled)
            self.choices_layout.addWidget(cw)
            self.choice_widgets.append(cw)

        self.lbl_explanation.setFont(QFont("Segoe UI", max(10, font_sz - 1)))
        self.lbl_explanation.hide()
        self.btn_prev.setEnabled(idx > 0)
        has_next = idx < total - 1
        self.btn_next.setVisible(has_next)
        self.btn_next.setEnabled(has_next)
        self.nav_grid.refresh(session.presented_questions, idx)

    def _edit_current_exam_question(self) -> None:
        if not self._can_trigger_exam_shortcut() or not self.current_session:
            return
        pq = self.current_session.presented_questions[self.current_session.current_index]
        dlg = QuestionEditorDialog(pq.question, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_question is not None:
            updated_q = dlg.result_question
            pq.question = updated_q
            updated_by_id = {c.id: c for c in updated_q.choices}
            new_disp: list[Choice] = []
            seen_ids: set[str] = set()
            for old_c in pq.displayed_choices:
                if old_c.id in updated_by_id:
                    new_disp.append(updated_by_id[old_c.id])
                    seen_ids.add(old_c.id)
            for c in updated_q.choices:
                if c.id not in seen_ids:
                    new_disp.append(c)
            pq.displayed_choices = new_disp
            pq.selected_choice_ids = [
                cid for cid in pq.selected_choice_ids if cid in updated_by_id
            ]
            self.repo.update_question(self.current_session.quiz_id, updated_q)
            self._render_current_question()
            self._schedule_autosave()

    def _on_choice_toggled(self, choice_id: str, selected: bool) -> None:
        if not self.current_session or self._practice_revealed:
            return
        ExamEngine.select_choice(self.current_session, choice_id, selected)
        pq = self.current_session.presented_questions[self.current_session.current_index]
        if pq.question.question_type == "single":
            for cw in self.choice_widgets:
                cw.set_checked_silent(cw.choice.id in pq.selected_choice_ids)

        answered_count = sum(
            1 for item in self.current_session.presented_questions if item.is_answered()
        )
        self.progress_bar.setValue(answered_count)
        self.nav_grid.refresh(
            self.current_session.presented_questions,
            self.current_session.current_index,
        )
        self._schedule_autosave()

    def _check_current_answer(self) -> None:
        if not self.current_session:
            return
        pq = self.current_session.presented_questions[self.current_session.current_index]
        if not pq.is_answered():
            QMessageBox.information(self, "Select an Answer", "Choose an answer first to check it.")
            return

        self._practice_revealed = True
        for cw in self.choice_widgets:
            cw.set_review_highlight(
                is_correct=cw.choice.id in pq.question.correct_choice_ids,
                is_selected=cw.choice.id in pq.selected_choice_ids,
            )

        status_line = "CORRECT!" if pq.is_correct() else "INCORRECT"
        exp = (pq.question.explanation or "No additional explanation provided.").expandtabs(4)
        font_sz = max(9, min(26, int(getattr(self.current_session, "font_size", 12))))
        if has_tabular_or_code_layout(pq.question.explanation):
            exp_font = QFont("Consolas", max(10, font_sz - 1))
            exp_font.setStyleHint(QFont.StyleHint.Monospace)
        else:
            exp_font = QFont("Segoe UI", max(10, font_sz - 1))
        self.lbl_explanation.setFont(exp_font)
        self.lbl_explanation.setText(f"{status_line}\n\n{exp}")
        self.lbl_explanation.show()

    def _sync_study_mark_button(self, marked: bool) -> None:
        if marked:
            self.btn_study_mark.setText("Marked for Study (S)")
            self.btn_study_mark.setObjectName("WarningButton")
        else:
            self.btn_study_mark.setText("Mark for Study (S)")
            self.btn_study_mark.setObjectName("")
        self.btn_study_mark.style().unpolish(self.btn_study_mark)
        self.btn_study_mark.style().polish(self.btn_study_mark)

    def _toggle_study_mark(self) -> None:
        if not self._can_trigger_exam_shortcut() or not self.current_session:
            return
        pq = self.current_session.presented_questions[self.current_session.current_index]
        new_state = not pq.question.marked_for_study
        pq.question.marked_for_study = new_state
        self.repo.set_question_study_mark(
            self.current_session.quiz_id,
            pq.question.id,
            new_state,
        )
        self._sync_study_mark_button(new_state)
        self.nav_grid.refresh(
            self.current_session.presented_questions,
            self.current_session.current_index,
        )
        self._schedule_autosave()

    def _sync_very_difficult_mark_button(self, marked: bool) -> None:
        if marked:
            self.btn_vd_mark.setText("Very Difficult (V)")
            self.btn_vd_mark.setStyleSheet(
                "background-color: #E11D48; border: 1px solid #E11D48; color: #FFFFFF; font-weight: 700;"
            )
        else:
            self.btn_vd_mark.setText("Mark Very Difficult (V)")
            self.btn_vd_mark.setStyleSheet("")
        self.btn_vd_mark.style().unpolish(self.btn_vd_mark)
        self.btn_vd_mark.style().polish(self.btn_vd_mark)

    def _toggle_very_difficult_mark(self) -> None:
        if not self._can_trigger_exam_shortcut() or not self.current_session:
            return
        pq = self.current_session.presented_questions[self.current_session.current_index]
        new_state = not pq.question.marked_very_difficult
        pq.question.marked_very_difficult = new_state
        self.repo.set_question_very_difficult_mark(
            self.current_session.quiz_id,
            pq.question.id,
            new_state,
        )
        self._sync_very_difficult_mark_button(new_state)
        self.nav_grid.refresh(
            self.current_session.presented_questions,
            self.current_session.current_index,
        )
        self._schedule_autosave()

    def _toggle_flag(self) -> None:
        if not self._can_trigger_exam_shortcut() or not self.current_session:
            return
        flagged = ExamEngine.toggle_flag(self.current_session)
        self.btn_flag.setText("Unflag Question (F)" if flagged else "Flag Question (F)")
        self.nav_grid.refresh(
            self.current_session.presented_questions,
            self.current_session.current_index,
        )
        self._schedule_autosave()

    def _prev_question(self) -> None:
        if not self._can_trigger_exam_shortcut() or not self.current_session:
            return
        if self.current_session.current_index > 0:
            self.current_session.current_index -= 1
            self._render_current_question()

    def _next_question(self) -> None:
        if not self._can_trigger_exam_shortcut() or not self.current_session:
            return
        if self.current_session.current_index < len(self.current_session.presented_questions) - 1:
            self.current_session.current_index += 1
            self._render_current_question()

    def _jump_to_question(self, idx: int) -> None:
        if not self.current_session:
            return
        if 0 <= idx < len(self.current_session.presented_questions):
            self.current_session.current_index = idx
            self._render_current_question()

    def _on_timer_tick(self) -> None:
        if not self.current_session:
            self.exam_timer.stop()
            return
        self.current_session.elapsed_seconds += 1
        if self.current_session.presented_questions:
            idx = max(
                0,
                min(
                    self.current_session.current_index,
                    len(self.current_session.presented_questions) - 1,
                ),
            )
            self.current_session.presented_questions[idx].time_spent_seconds += 1.0
        self._update_timer_label()
        self._update_question_pace_label()
        remaining = max(
            0, self.current_session.time_limit_seconds - self.current_session.elapsed_seconds
        )
        if remaining == 0:
            self.exam_timer.stop()
            QMessageBox.information(self, "Time Expired", "Time is up! Submitting your exam now.")
            self._finalize_exam()

    def _submit_exam(self) -> None:
        if not self.current_session:
            return
        unanswered = sum(
            1 for pq in self.current_session.presented_questions if not pq.is_answered()
        )
        msg = "Submit exam and view your score?"
        if unanswered > 0:
            msg = f"You have {unanswered} unanswered question(s). Submit exam anyway?"
        reply = QMessageBox.question(
            self,
            "Submit Exam",
            msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._finalize_exam()

    @staticmethod
    def _is_study_revision_session(session: ExamSession) -> bool:
        return bool(
            session.quiz_id.startswith("study_")
            or "Study List" in (session.quiz_title or "")
            or "Study Quiz" in (session.quiz_title or "")
        )

    def _finalize_exam(self) -> None:
        if not self.current_session:
            return
        self.exam_timer.stop()
        self._autosave_timer.stop()
        session = self.current_session
        is_study_revision = self._is_study_revision_session(session)
        result = ExamEngine.evaluate_session(session, self.settings)

        auto_added_vd = 0
        graduated_vd = 0
        graduated_study = 0

        # Batch every scored response and study-revision auto-mark. The repository
        # loads each quiz bank once and saves each affected bank once.
        outcome_rows: list[tuple[str, bool]] = []
        auto_mark_ids: set[str] = set()
        for pq, rev in zip(session.presented_questions, result.question_reviews):
            status = rev.get("status")
            if status in ("correct", "incorrect"):
                outcome_rows.append((pq.question.id, status == "correct"))
            if (
                is_study_revision
                and self.settings.auto_mark_very_difficult_on_study_wrong
                and status == "incorrect"
                and pq.question.id
            ):
                auto_mark_ids.add(pq.question.id)

        outcomes = self.repo.record_exam_outcomes(
            session.quiz_id,
            outcome_rows,
            auto_graduate_enabled=self.settings.auto_graduate_enabled,
            streak_target=self.settings.auto_graduate_streak_target,
            auto_mark_very_difficult_ids=auto_mark_ids,
        )

        for pq, rev in zip(session.presented_questions, result.question_reviews):
            status = rev.get("status")
            qid = pq.question.id
            if status in ("correct", "incorrect"):
                outcome = outcomes.get(
                    qid,
                    {"new_streak": 0, "graduated_vd": False},
                )
                pq.question.correct_streak = outcome["new_streak"]
                rev["correct_streak"] = outcome["new_streak"]
                if outcome["graduated_vd"]:
                    pq.question.marked_very_difficult = False
                    rev["marked_very_difficult"] = False
                    graduated_vd += 1

            if qid in auto_mark_ids:
                was_already = pq.question.marked_very_difficult
                pq.question.marked_very_difficult = True
                rev["marked_very_difficult"] = True
                if not was_already:
                    auto_added_vd += 1

        self._last_auto_added_very_difficult = auto_added_vd
        self._last_graduated_vd = graduated_vd
        self._last_graduated_study = graduated_study
        self.repo.append_result(result)
        self.repo.clear_active_session()
        self.last_result = result
        self.current_session = None
        self._render_results_page()
        self._switch_page(self.PAGE_RESULTS)

    def _quit_exam(self) -> None:
        if not self.current_session:
            return

        answered = sum(
            1 for pq in self.current_session.presented_questions if pq.is_answered()
        )
        total = len(self.current_session.presented_questions)

        box = QMessageBox(self)
        box.setWindowTitle("End / Quit Exam")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(
            f"End '{self.current_session.quiz_title}' now? ({answered} of {total} answered)"
        )
        box.setInformativeText(
            "Choose 'End & Quit' to discard this attempt without saving a score, "
            "or 'Save & Exit' to resume it later from the Dashboard."
        )

        btn_discard = box.addButton("End && Quit", QMessageBox.ButtonRole.DestructiveRole)
        btn_save_exit = box.addButton("Save && Exit (Resume Later)", QMessageBox.ButtonRole.AcceptRole)
        btn_cancel = box.addButton("Continue Exam", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(btn_cancel)
        box.exec()

        clicked = box.clickedButton()
        if clicked == btn_discard:
            self.exam_timer.stop()
            self._autosave_timer.stop()
            self.repo.clear_active_session()
            self.current_session = None
            self.choice_widgets.clear()
            self._switch_page(self.PAGE_LIBRARY)
        elif clicked == btn_save_exit:
            self.exam_timer.stop()
            self._autosave_timer.stop()
            self._flush_active_session()
            self.current_session = None
            self.choice_widgets.clear()
            self._switch_page(self.PAGE_DASHBOARD)

    # ---------------- RESULTS PAGE ----------------
    def _build_results_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.lbl_res_title = QLabel("Exam Results")
        self.lbl_res_title.setObjectName("TitleLabel")
        self.lbl_res_title.setTextFormat(Qt.TextFormat.PlainText)
        top.addWidget(self.lbl_res_title, 1)

        self.btn_retake_same = QPushButton("Retake Same Questions")
        self.btn_retake_same.setObjectName("SuccessButton")
        self.btn_retake_same.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_retake_same.setToolTip("Start a fresh exam with the same questions in shuffled order and shuffled answer choices")
        self.btn_retake_same.clicked.connect(self._retake_last_result)
        top.addWidget(self.btn_retake_same)
        layout.addLayout(top)

        res_kpi_row = QHBoxLayout()
        res_kpi_row.setSpacing(14)
        self.res_kpi_score = KPICard("Final Score", "0.0%", "Passing score: 70%")
        self.res_kpi_accuracy = KPICard("Questions", "0 / 0", "0 incorrect · 0 unanswered")
        self.res_kpi_duration = KPICard("Time Taken", "0s", "Avg 0s / question")
        self.res_kpi_status = KPICard("Outcome", "—", "Practice Mode")
        for card in (
            self.res_kpi_score,
            self.res_kpi_accuracy,
            self.res_kpi_duration,
            self.res_kpi_status,
        ):
            res_kpi_row.addWidget(card)
        layout.addLayout(res_kpi_row)

        self.lbl_res_vd_banner = QLabel("")
        self.lbl_res_vd_banner.setObjectName("BadgeLabel")
        self.lbl_res_vd_banner.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_res_vd_banner.hide()
        layout.addWidget(self.lbl_res_vd_banner)

        # Interactive one-click filter bar
        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(8)

        lbl_filter = QLabel("Filter:")
        lbl_filter.setObjectName("SubtitleLabel")
        lbl_filter.setStyleSheet("font-weight: 700; font-size: 12px;")
        lbl_filter.setTextFormat(Qt.TextFormat.PlainText)
        filter_bar.addWidget(lbl_filter)

        self._res_filter_buttons = {}
        filter_specs = [
            ("all", "All (0)", "Show all reviewed questions"),
            ("correct", "Correct (0)", "Show only correctly answered questions"),
            ("incorrect", "Incorrect (0)", "Show only incorrectly answered questions"),
            ("unanswered", "Unanswered (0)", "Show only unanswered questions"),
            ("flagged", "Flagged (0)", "Show only flagged questions"),
            ("study", "Study (0)", "Show only questions marked for study"),
            ("very_difficult", "Very Difficult (0)", "Show only questions marked as Very Difficult"),
        ]
        for mode_key, text, tip in filter_specs:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(tip)
            btn.setChecked(mode_key == "all")
            btn.clicked.connect(lambda _c=False, m=mode_key: self._on_results_filter_clicked(m))
            filter_bar.addWidget(btn)
            self._res_filter_buttons[mode_key] = btn

        filter_bar.addStretch(1)

        self.btn_add_wrong_to_vd = QPushButton("Add Wrong to Very Difficult")
        self.btn_add_wrong_to_vd.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add_wrong_to_vd.setToolTip(
            "Add all incorrectly answered questions in this attempt to your Very Difficult list"
        )
        self.btn_add_wrong_to_vd.clicked.connect(self._add_all_wrong_to_very_difficult)
        filter_bar.addWidget(self.btn_add_wrong_to_vd)

        self.lbl_res_filter_count = QLabel("")
        self.lbl_res_filter_count.setObjectName("SubtitleLabel")
        self.lbl_res_filter_count.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.lbl_res_filter_count.setTextFormat(Qt.TextFormat.PlainText)
        filter_bar.addWidget(self.lbl_res_filter_count)

        layout.addLayout(filter_bar)
        self._style_results_filter_buttons()

        scroll = QScrollArea()
        scroll.setObjectName("ReviewScrollArea")
        scroll.setWidgetResizable(True)
        self.review_container = QWidget()
        self.review_container.setObjectName("ReviewScrollContent")
        self.review_layout = QVBoxLayout(self.review_container)
        self.review_layout.setContentsMargins(14, 14, 14, 14)
        self.review_layout.setSpacing(12)
        scroll.setWidget(self.review_container)
        layout.addWidget(scroll, 1)

        return page

    def _style_results_filter_buttons(self) -> None:
        is_light = self.settings.theme == "light"
        corner_radius = 8
        palette_map: dict[str, tuple[str, str]] = {
            "all": ("#2563EB", "#1D4ED8") if is_light else ("#3B82F6", "#2563EB"),
            "correct": ("#059669", "#047857") if is_light else ("#10B981", "#059669"),
            "incorrect": ("#DC2626", "#B91C1C") if is_light else ("#EF4444", "#DC2626"),
            "unanswered": ("#D97706", "#B45309") if is_light else ("#F59E0B", "#D97706"),
            "flagged": ("#7C3AED", "#6D28D9") if is_light else ("#8B5CF6", "#7C3AED"),
            "study": ("#0284C7", "#0369A1") if is_light else ("#0EA5E9", "#0284C7"),
            "very_difficult": ("#E11D48", "#BE123C") if is_light else ("#F43F5E", "#E11D48"),
        }
        inactive_bg = "#F1F5F9" if is_light else "#2F384B"
        inactive_fg = "#0F172A" if is_light else "#F1F5F9"
        inactive_border = "#CBD5E1" if is_light else "#3E4A63"

        for mode_key, btn in self._res_filter_buttons.items():
            is_active = mode_key == self._results_filter_mode
            btn.blockSignals(True)
            btn.setChecked(is_active)
            btn.blockSignals(False)
            accent, accent_hover = palette_map.get(mode_key, ("#3B82F6", "#2563EB"))
            if is_active:
                active_fg = "#0F172A" if (mode_key == "unanswered" and not is_light) else "#FFFFFF"
                btn.setStyleSheet(
                    f"QPushButton {{ background-color: {accent}; border: 1px solid {accent}; "
                    f"color: {active_fg}; border-radius: {corner_radius}px; padding: 5px 12px; font-size: 12px; font-weight: 700; }}"
                    f"QPushButton:hover {{ background-color: {accent_hover}; border-color: {accent_hover}; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background-color: {inactive_bg}; border: 1px solid {inactive_border}; "
                    f"color: {inactive_fg}; border-radius: {corner_radius}px; padding: 5px 12px; font-size: 12px; font-weight: 600; }}"
                    f"QPushButton:hover {{ border-color: {accent}; color: {accent}; }}"
                )

    def _update_results_filter_counts(self, live_quizzes: list[Quiz] | None = None) -> None:
        res = self.last_result
        if not res:
            return
        if live_quizzes is None:
            live_quizzes = self.repo.list_quizzes()
        live_study_ids = {
            q.id for qz in live_quizzes for q in qz.questions if q.marked_for_study
        }
        live_vd_ids = {
            q.id for qz in live_quizzes for q in qz.questions if q.marked_very_difficult
        }
        total_cnt = len(res.question_reviews)
        corr_cnt = sum(1 for r in res.question_reviews if r.get("status") == "correct")
        inc_cnt = sum(1 for r in res.question_reviews if r.get("status") == "incorrect")
        unans_cnt = sum(1 for r in res.question_reviews if r.get("status") == "unanswered")
        flag_cnt = sum(1 for r in res.question_reviews if r.get("flagged"))
        study_cnt = sum(
            1
            for r in res.question_reviews
            if (
                (str(r.get("question_id") or "") in live_study_ids)
                if r.get("question_id")
                else bool(r.get("marked_for_study", False))
            )
        )
        vd_cnt = sum(
            1
            for r in res.question_reviews
            if (
                (str(r.get("question_id") or "") in live_vd_ids)
                if r.get("question_id")
                else bool(r.get("marked_very_difficult", False))
            )
        )
        labels = {
            "all": f"All ({total_cnt})",
            "correct": f"Correct ({corr_cnt})",
            "incorrect": f"Incorrect ({inc_cnt})",
            "unanswered": f"Unanswered ({unans_cnt})",
            "flagged": f"Flagged ({flag_cnt})",
            "study": f"Study ({study_cnt})",
            "very_difficult": f"Very Difficult ({vd_cnt})",
        }
        for key, text in labels.items():
            if key in self._res_filter_buttons:
                self._res_filter_buttons[key].setText(text)

        unmarked_wrong = sum(
            1
            for r in res.question_reviews
            if r.get("status") == "incorrect"
            and r.get("question_id")
            and str(r.get("question_id")) not in live_vd_ids
        )
        self.btn_add_wrong_to_vd.setEnabled(unmarked_wrong > 0)
        if unmarked_wrong > 0:
            self.btn_add_wrong_to_vd.setText(f"Add Wrong to Very Difficult ({unmarked_wrong})")
        else:
            self.btn_add_wrong_to_vd.setText("Add Wrong to Very Difficult")

    def _on_results_filter_clicked(self, mode_key: str) -> None:
        if mode_key != "all" and mode_key == self._results_filter_mode:
            self._results_filter_mode = "all"
        else:
            self._results_filter_mode = mode_key
        self._style_results_filter_buttons()
        self._populate_review_cards(self.repo.list_quizzes())

    def _render_results_page(self) -> None:
        res = self.last_result
        if not res:
            return
        status = "PASSED" if res.passed else "FAILED"
        duration_str = self._format_duration(res.duration_seconds)
        self.lbl_res_title.setText(
            f"Results — {res.quiz_title} ({status} · Completed in {duration_str})"
        )

        self.res_kpi_score.set_data(
            f"{res.score_percent:.1f}% ({res.grade_label})",
            f"Passing score: {res.passing_score:.0f}%",
        )
        self.res_kpi_accuracy.set_data(
            f"{res.correct_count} / {res.total_questions} Correct",
            f"{res.incorrect_count} incorrect · {res.unanswered_count} unanswered",
        )

        avg_per_q = (
            round(res.duration_seconds / res.total_questions)
            if res.total_questions > 0
            else 0
        )
        if res.mode == "exam" and res.time_limit_seconds > 0:
            limit_str = self._format_duration(res.time_limit_seconds)
            dur_sub = f"Avg {avg_per_q}s / question · Limit {limit_str}"
        else:
            dur_sub = f"Avg {avg_per_q}s / question"
        self.res_kpi_duration.set_data(duration_str, dur_sub)

        self.res_kpi_status.set_data(
            status,
            f"{res.mode.capitalize()} Mode",
        )
        status_color = "#10B981" if res.passed else "#EF4444"
        self.res_kpi_status.lbl_value.setStyleSheet(
            f"font-size: 24px; font-weight: 700; color: {status_color};"
        )

        banner_notes: list[str] = []
        if self._last_auto_added_very_difficult > 0:
            banner_notes.append(
                f"Study List Revision: {self._last_auto_added_very_difficult} wrong question(s) "
                "added to Very Difficult."
            )
        if self._last_graduated_vd > 0:
            banner_notes.append(
                f"Mastered: {self._last_graduated_vd} question(s) graduated out of Very Difficult."
            )


        self._last_auto_added_very_difficult = 0
        self._last_graduated_vd = 0
        self._last_graduated_study = 0

        if banner_notes:
            self.lbl_res_vd_banner.setText("  |  ".join(banner_notes))
            self.lbl_res_vd_banner.show()
        else:
            self.lbl_res_vd_banner.hide()

        self._results_filter_mode = "all"
        live_quizzes = self.repo.list_quizzes()
        self._update_results_filter_counts(live_quizzes)
        self._style_results_filter_buttons()
        self._populate_review_cards(live_quizzes)

    def _populate_review_cards(self, live_quizzes: list[Quiz] | None = None) -> None:
        res = self.last_result
        if not res:
            clear_layout(self.review_layout)
            return

        total_reviews = len(res.question_reviews)
        show_loader = total_reviews >= 60
        if show_loader:
            self.loading_overlay.start(
                f"Loading {total_reviews} question reviews...",
                "Building detailed results breakdown...",
            )
            QApplication.processEvents()

        self.review_container.setUpdatesEnabled(False)
        try:
            clear_layout(self.review_layout)
            self._build_review_cards_inner(res, live_quizzes)
        finally:
            self.review_container.setUpdatesEnabled(True)
            if show_loader:
                self.loading_overlay.stop()

    def _build_review_cards_inner(
        self, res: ExamResult, live_quizzes: list[Quiz] | None = None
    ) -> None:
        filt = self._results_filter_mode
        mono = QFont("Consolas", 10)
        mono.setStyleHint(QFont.StyleHint.Monospace)
        if live_quizzes is None:
            live_quizzes = self.repo.list_quizzes()
        live_study_ids = {
            q.id for qz in live_quizzes for q in qz.questions if q.marked_for_study
        }
        live_vd_ids = {
            q.id for qz in live_quizzes for q in qz.questions if q.marked_very_difficult
        }
        total_reviews = len(res.question_reviews)
        shown_count = 0

        for rev in res.question_reviews:
            qid = str(rev.get("question_id") or "")
            is_marked = (qid in live_study_ids) if qid else bool(rev.get("marked_for_study", False))
            is_vd = (qid in live_vd_ids) if qid else bool(rev.get("marked_very_difficult", False))
            rev["marked_for_study"] = is_marked
            rev["marked_very_difficult"] = is_vd

            q_status = rev.get("status", "")
            if filt == "correct" and q_status != "correct":
                continue
            if filt == "incorrect" and q_status != "incorrect":
                continue
            if filt == "unanswered" and q_status != "unanswered":
                continue
            if filt == "flagged" and not rev.get("flagged"):
                continue
            if filt == "study" and not is_marked:
                continue
            if filt == "very_difficult" and not is_vd:
                continue

            shown_count += 1

            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(8)

            hdr_row = QHBoxLayout()
            t_spent = float(rev.get("time_spent_seconds", 0) or 0)
            time_suffix = f" · {int(round(t_spent))}s" if t_spent > 0 else ""
            hdr = QLabel(
                f"Q{rev['number']} [{rev['status'].upper()}] — {rev['category']} ({rev['difficulty']}){time_suffix}"
            )
            hdr.setStyleSheet("font-weight: 700; font-size: 13.5px;")
            hdr.setTextFormat(Qt.TextFormat.PlainText)
            hdr_row.addWidget(hdr, 1)

            if qid:
                btn_card_edit = QPushButton("Edit")
                btn_card_edit.setToolTip("Edit this question's prompt, answer key, or explanation")
                btn_card_edit.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_card_edit.clicked.connect(
                    lambda _checked=False, r_item=rev: self._edit_review_card_question(r_item)
                )
                hdr_row.addWidget(btn_card_edit)

                btn_card_study = QPushButton(
                    "Marked for Study" if is_marked else "Mark for Study"
                )
                if is_marked:
                    btn_card_study.setObjectName("WarningButton")
                btn_card_study.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_card_study.clicked.connect(
                    lambda _checked=False, r_item=rev, b=btn_card_study: self._toggle_review_card_study(r_item, b)
                )
                hdr_row.addWidget(btn_card_study)

                btn_card_vd = QPushButton(
                    "Very Difficult" if is_vd else "Mark Very Difficult"
                )
                if is_vd:
                    btn_card_vd.setStyleSheet(
                        "background-color: #E11D48; border: 1px solid #E11D48; color: #FFFFFF; font-weight: 700;"
                    )
                btn_card_vd.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_card_vd.clicked.connect(
                    lambda _checked=False, r_item=rev, b=btn_card_vd: self._toggle_review_card_very_difficult(r_item, b)
                )
                hdr_row.addWidget(btn_card_vd)

            cl.addLayout(hdr_row)

            q_lbl = PreformattedTextView(object_name="QuestionPromptBox")
            q_lbl.set_content(rev["question_text"], font_size=10)
            cl.addWidget(q_lbl)

            is_light = self.settings.theme == "light"
            green_fg = "#047857" if is_light else "#10B981"
            green_border = "#059669" if is_light else "#10B981"
            green_bg = "rgba(5, 150, 105, 0.12)" if is_light else "rgba(16, 185, 129, 0.14)"

            missed_fg = "#B45309" if is_light else "#F59E0B"
            missed_border = "#D97706" if is_light else "#F59E0B"
            missed_bg = "rgba(217, 119, 6, 0.12)" if is_light else "rgba(245, 158, 11, 0.14)"

            red_fg = "#B91C1C" if is_light else "#EF4444"
            red_border = "#DC2626" if is_light else "#EF4444"
            red_bg = "rgba(220, 38, 38, 0.12)" if is_light else "rgba(239, 68, 68, 0.14)"

            for ch in rev["choices"]:
                marker = "  "
                if ch["is_correct"] and ch["is_selected"]:
                    marker = "[CORRECT - YOUR PICK] "
                elif ch["is_correct"]:
                    marker = "[MISSED - CORRECT]    "
                elif ch["is_selected"]:
                    marker = "[YOUR PICK - WRONG]   "

                c_text_expanded = format_choice_text(ch["text"], tabsize=4)
                c_lbl = QLabel(f"{marker}{ch['letter']}) {c_text_expanded}")
                c_lbl.setTextFormat(Qt.TextFormat.PlainText)
                c_lbl.setWordWrap("\t" not in ch["text"])
                if has_tabular_or_code_layout(ch["text"]):
                    c_lbl.setFont(mono)
                if ch["is_correct"] and ch["is_selected"]:
                    c_lbl.setStyleSheet(
                        f"color: {green_fg}; font-weight: 700; "
                        f"background-color: {green_bg}; "
                        f"border-left: 3px solid {green_border}; "
                        f"border-radius: 6px; padding: 5px 10px;"
                    )
                elif ch["is_correct"]:
                    c_lbl.setStyleSheet(
                        f"color: {missed_fg}; font-weight: 700; "
                        f"background-color: {missed_bg}; "
                        f"border-left: 3px solid {missed_border}; "
                        f"border-radius: 6px; padding: 5px 10px;"
                    )
                elif ch["is_selected"]:
                    c_lbl.setStyleSheet(
                        f"color: {red_fg}; font-weight: 700; "
                        f"background-color: {red_bg}; "
                        f"border-left: 3px solid {red_border}; "
                        f"border-radius: 6px; padding: 5px 10px;"
                    )
                else:
                    c_lbl.setStyleSheet("padding: 3px 13px;")
                cl.addWidget(c_lbl)

            if rev.get("explanation"):
                exp_expanded = rev["explanation"].expandtabs(4)
                exp_lbl = QLabel(f"Explanation:\n{exp_expanded}")
                exp_lbl.setObjectName("ExplanationLabel")
                exp_lbl.setTextFormat(Qt.TextFormat.PlainText)
                exp_lbl.setWordWrap(True)
                exp_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                if has_tabular_or_code_layout(rev["explanation"]):
                    exp_lbl.setFont(mono)
                cl.addWidget(exp_lbl)

            self.review_layout.addWidget(card)

        self.lbl_res_filter_count.setText(f"Showing {shown_count} of {total_reviews} questions")

        if shown_count == 0:
            empty_card = QFrame()
            empty_card.setObjectName("Card")
            el = QVBoxLayout(empty_card)
            el.setContentsMargins(24, 28, 24, 28)
            el.setSpacing(10)
            el.setAlignment(Qt.AlignmentFlag.AlignCenter)

            filter_names = {
                "all": "All",
                "correct": "Correct",
                "incorrect": "Incorrect",
                "unanswered": "Unanswered",
                "flagged": "Flagged",
                "study": "Marked for Study",
                "very_difficult": "Very Difficult",
            }
            lbl_none = QLabel(f"No questions match the '{filter_names.get(filt, filt)}' filter.")
            lbl_none.setObjectName("SubtitleLabel")
            lbl_none.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_none.setTextFormat(Qt.TextFormat.PlainText)
            el.addWidget(lbl_none)

            btn_reset = QPushButton("Show All Questions")
            btn_reset.setObjectName("PrimaryButton")
            btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_reset.clicked.connect(lambda _c=False: self._on_results_filter_clicked("all"))
            el.addWidget(btn_reset, 0, Qt.AlignmentFlag.AlignCenter)

            self.review_layout.addWidget(empty_card)

        self.review_layout.addStretch()

    def _edit_review_card_question(self, rev: dict) -> None:
        if not self.last_result:
            return
        q_lookup: dict[str, Question] = {}
        for qz in self.repo.list_quizzes():
            for q in qz.questions:
                q_lookup[q.id] = q
        q_obj = ExamEngine._resolve_question_from_review(rev, q_lookup)
        if q_obj is None:
            return

        dlg = QuestionEditorDialog(q_obj, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_question is not None:
            updated_q = dlg.result_question
            self.repo.update_question(self.last_result.quiz_id, updated_q)

            selected_ids = {
                str(c.get("id")) for c in (rev.get("choices") or []) if c.get("is_selected")
            }
            correct_set = set(updated_q.correct_choice_ids)
            letters = "ABCDEFGH"
            new_choice_rows = []
            for idx, ch in enumerate(updated_q.choices):
                letter = letters[idx] if idx < len(letters) else str(idx + 1)
                new_choice_rows.append(
                    {
                        "id": ch.id,
                        "letter": letter,
                        "text": ch.text,
                        "is_selected": ch.id in selected_ids,
                        "is_correct": ch.id in correct_set,
                    }
                )
            rev["question_text"] = updated_q.text
            rev["question_type"] = updated_q.question_type
            rev["category"] = updated_q.category
            rev["difficulty"] = updated_q.difficulty
            rev["explanation"] = updated_q.explanation
            rev["choices"] = new_choice_rows
            self._populate_review_cards()

    def _toggle_review_card_study(self, rev: dict, btn: QPushButton) -> None:
        if not self.last_result:
            return
        qid = str(rev.get("question_id") or "")
        if not qid:
            return
        new_state = not bool(rev.get("marked_for_study", False))
        rev["marked_for_study"] = new_state
        self.repo.set_question_study_mark(self.last_result.quiz_id, qid, new_state)
        btn.setText("Marked for Study" if new_state else "Mark for Study")
        btn.setObjectName("WarningButton" if new_state else "")
        btn.style().unpolish(btn)
        btn.style().polish(btn)
        live_quizzes = self.repo.list_quizzes()
        self._update_results_filter_counts(live_quizzes)
        if self._results_filter_mode == "study":
            self._populate_review_cards(live_quizzes)

    def _toggle_review_card_very_difficult(self, rev: dict, btn: QPushButton) -> None:
        if not self.last_result:
            return
        qid = str(rev.get("question_id") or "")
        if not qid:
            return
        new_state = not bool(rev.get("marked_very_difficult", False))
        rev["marked_very_difficult"] = new_state
        self.repo.set_question_very_difficult_mark(self.last_result.quiz_id, qid, new_state)
        btn.setText("Very Difficult" if new_state else "Mark Very Difficult")
        if new_state:
            btn.setStyleSheet(
                "background-color: #E11D48; border: 1px solid #E11D48; color: #FFFFFF; font-weight: 700;"
            )
        else:
            btn.setStyleSheet("")
        btn.style().unpolish(btn)
        btn.style().polish(btn)
        live_quizzes = self.repo.list_quizzes()
        self._update_results_filter_counts(live_quizzes)
        if self._results_filter_mode == "very_difficult":
            self._populate_review_cards(live_quizzes)

    def _add_all_wrong_to_very_difficult(self) -> None:
        if not self.last_result:
            return

        wrong_ids: set[str] = set()
        added = 0
        for rev in self.last_result.question_reviews:
            qid = str(rev.get("question_id") or "")
            if qid and rev.get("status") == "incorrect":
                wrong_ids.add(qid)
                if not rev.get("marked_very_difficult", False):
                    added += 1
                rev["marked_very_difficult"] = True

        if wrong_ids:
            live_quizzes = self.repo.list_quizzes()
            if self.last_result.quiz_id:
                live_quizzes.sort(key=lambda quiz: quiz.id != self.last_result.quiz_id)

            # Match the same source-bank-first lookup behavior as the single-item
            # setter, but save each changed bank only once.
            changed_quizzes: dict[str, Quiz] = {}
            remaining_ids = set(wrong_ids)
            for quiz in live_quizzes:
                matching_questions = [q for q in quiz.questions if q.id in remaining_ids]
                if not matching_questions:
                    continue
                changed = False
                for question in matching_questions:
                    if not question.marked_very_difficult:
                        question.marked_very_difficult = True
                        changed = True
                remaining_ids.difference_update(q.id for q in matching_questions)
                if changed:
                    changed_quizzes[quiz.id] = quiz
                if not remaining_ids:
                    break
            for quiz in changed_quizzes.values():
                self.repo.save_quiz(quiz)
        else:
            live_quizzes = self.repo.list_quizzes()

        self._update_results_filter_counts(live_quizzes)
        self._populate_review_cards(live_quizzes)
        if added > 0:
            QMessageBox.information(
                self,
                "Added to Very Difficult",
                f"Added {added} wrong question(s) to your Very Difficult list.",
            )

    def _retake_result(self, result: ExamResult) -> None:
        self.loading_overlay.start(
            f"Loading {result.total_questions} questions...",
            "Preparing retake session...",
        )
        QApplication.processEvents()
        try:
            self.current_session = ExamEngine.start_retake_session(result, repo=self.repo)
            self.repo.save_active_session(self.current_session)
            self._load_exam_session_ui()
            self._switch_page(self.PAGE_EXAM)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Retake Exam", str(exc))
        finally:
            self.loading_overlay.stop()

    def _retake_last_result(self) -> None:
        if not self.last_result:
            return
        self._retake_result(self.last_result)

    # ---------------- HISTORY PAGE ----------------
    def _build_history_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        top = QHBoxLayout()
        title = QLabel("Exam History")
        title.setObjectName("TitleLabel")
        title.setTextFormat(Qt.TextFormat.PlainText)
        top.addWidget(title)
        top.addStretch()

        btn_view = QPushButton("View Selected Report")
        btn_view.setObjectName("PrimaryButton")
        btn_view.clicked.connect(self._open_selected_history_report)
        top.addWidget(btn_view)

        btn_retake_hist = QPushButton("Retake Same Questions")
        btn_retake_hist.setObjectName("SuccessButton")
        btn_retake_hist.setToolTip("Start a fresh exam with the same questions in shuffled order and shuffled answer choices")
        btn_retake_hist.clicked.connect(self._retake_selected_history)
        top.addWidget(btn_retake_hist)

        btn_clear = QPushButton("Clear History")
        btn_clear.setObjectName("DangerButton")
        btn_clear.clicked.connect(self._clear_history)
        top.addWidget(btn_clear)
        layout.addLayout(top)

        self.tbl_history = QTableWidget(0, 7)
        self._configure_modern_table(self.tbl_history)
        self.tbl_history.setHorizontalHeaderLabels(
            ["Completed At", "Quiz Title", "Mode", "Score", "Time Taken", "Grade", "Result"]
        )
        self.tbl_history.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_history.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_history.doubleClicked.connect(lambda _idx=None: self._open_selected_history_report())
        layout.addWidget(self.tbl_history, 1)

        return page

    def _refresh_history(self, history: list[ExamResult] | None = None) -> None:
        self._history_items = self.repo.load_history() if history is None else history
        self.tbl_history.setUpdatesEnabled(False)
        try:
            self.tbl_history.setRowCount(len(self._history_items))
            for r, item in enumerate(self._history_items):
                self.tbl_history.setItem(r, 0, QTableWidgetItem(item.completed_at.replace("T", " ")))
                self.tbl_history.setItem(r, 1, QTableWidgetItem(item.quiz_title))
                self.tbl_history.setItem(r, 2, QTableWidgetItem(item.mode.capitalize()))
                self.tbl_history.setItem(
                    r,
                    3,
                    QTableWidgetItem(f"{item.score_percent:.1f}% ({item.correct_count}/{item.total_questions})"),
                )
                self.tbl_history.setItem(
                    r, 4, QTableWidgetItem(self._format_duration(item.duration_seconds))
                )
                self.tbl_history.setItem(r, 5, QTableWidgetItem(item.grade_label))
                self.tbl_history.setItem(
                    r, 6, QTableWidgetItem("PASSED" if item.passed else "FAILED")
                )
        finally:
            self.tbl_history.setUpdatesEnabled(True)

    def _open_selected_history_report(self) -> None:
        row = self.tbl_history.currentRow()
        if 0 <= row < len(self._history_items):
            self.last_result = self._history_items[row]
            self._render_results_page()
            self._switch_page(self.PAGE_RESULTS)

    def _retake_selected_history(self) -> None:
        row = self.tbl_history.currentRow()
        if 0 <= row < len(self._history_items):
            self._retake_result(self._history_items[row])
        else:
            QMessageBox.information(self, "Select an Attempt", "Please select an exam attempt first.")

    def _clear_history(self) -> None:
        reply = QMessageBox.question(
            self,
            "Clear History",
            "Delete all recorded exam attempts?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.repo.clear_history()
            self._refresh_all_views()

    # ---------------- GLOBAL ACTIONS ----------------
    def _toggle_theme(self) -> None:
        self.settings.theme = "light" if self.settings.theme == "dark" else "dark"
        self.repo.save_settings(self.settings)
        self._apply_theme()
        self._style_results_filter_buttons()
        if self.last_result is not None:
            self._populate_review_cards()

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.repo.save_settings(self.settings)
            self._apply_theme()
            self._style_results_filter_buttons()
            self._update_question_pace_label()
            self._refresh_all_views()
            if self.last_result is not None:
                self._populate_review_cards()

    def _refresh_all_views(self) -> None:
        # Read shared local data once, then reuse the same snapshot for every page.
        # This avoids repeatedly parsing large quiz-bank JSON files during one refresh.
        quizzes = self.repo.list_quizzes()
        history = self.repo.load_history()
        self._refresh_dashboard(quizzes, history)
        self._refresh_library(quizzes)
        self._refresh_study_page(quizzes)
        self._refresh_very_difficult_page(quizzes)
        self._refresh_history(history)
