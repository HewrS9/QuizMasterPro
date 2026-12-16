from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QIntValidator,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPalette,
    QPen,
    QResizeEvent,
)
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.models.entities import Choice, PresentedQuestion


class RoundedProgressBar(QProgressBar):
    """Progress bar that keeps a true pill shape, including at very low progress."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._track_color = QColor("#2F384B")
        self._chunk_color = QColor("#2E90FA")
        self._text_color = QColor("#F1F5F9")
        self.setTextVisible(True)
        self.setMinimumHeight(18)

    def set_progress_colors(self, track: str, chunk: str, text: str) -> None:
        self._track_color = QColor(track)
        self._chunk_color = QColor(chunk)
        self._text_color = QColor(text)
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if rect.width() <= 0 or rect.height() <= 0:
            return

        radius = rect.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._track_color)
        painter.drawRoundedRect(rect, radius, radius)

        span = self.maximum() - self.minimum()
        if span > 0 and self.value() > self.minimum():
            fraction = (self.value() - self.minimum()) / span
            # A non-zero value always has enough width to render both rounded ends.
            fill_width = min(rect.width(), max(rect.height(), rect.width() * fraction))
            fill_rect = QRectF(rect.left(), rect.top(), fill_width, rect.height())
            painter.setBrush(self._chunk_color)
            painter.drawRoundedRect(fill_rect, radius, radius)

        if self.isTextVisible():
            painter.setPen(self._text_color)
            painter.setFont(self.font())
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
        painter.end()


def has_tabular_or_code_layout(text: str) -> bool:
    """Return True when text contains tabs, multi-line code, ASCII tables, or multi-space columns."""
    if not text:
        return False
    if "\t" in text or "\n" in text or "---" in text:
        return True
    return "  " in text.strip()


def format_preformatted_text(text: str, tabsize: int = 4, wrap_prose_cols: int = 105) -> str:
    """
    Expand tab characters to exact 4-space tab stops while keeping tabular/indented
    rows intact on single lines, and word-wrapping only extra-long pure-prose lines.
    """
    if not text:
        return ""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    out_lines: list[str] = []
    for raw_line in normalized.split("\n"):
        is_tabular_or_code = (
            "\t" in raw_line
            or raw_line.startswith(" ")
            or "---" in raw_line
            or "  " in raw_line.strip()
        )
        expanded = raw_line.expandtabs(tabsize)
        if is_tabular_or_code or wrap_prose_cols <= 0 or len(expanded) <= wrap_prose_cols:
            out_lines.append(expanded)
        else:
            words = expanded.split(" ")
            cur = ""
            for w in words:
                if not cur:
                    cur = w
                elif len(cur) + 1 + len(w) <= wrap_prose_cols:
                    cur += " " + w
                else:
                    out_lines.append(cur)
                    cur = w
            if cur:
                out_lines.append(cur)
    return "\n".join(out_lines)


def format_choice_text(text: str, tabsize: int = 4) -> str:
    """Expand tabs in answer choice text so tabular options align cleanly."""
    if not text:
        return ""
    return text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(tabsize)


class PreformattedTextView(QPlainTextEdit):
    """
    Read-only auto-sizing text display that preserves exact tab stops, monospace
    column alignment, and ASCII table formatting without breaking table rows.
    """

    def __init__(
        self,
        object_name: str = "QuestionPromptBox",
        min_height: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.document().setDocumentMargin(0)
        self._min_height = max(0, int(min_height))
        self._raw_text = ""

    def set_content(self, text: str, font_size: int = 12) -> None:
        self._raw_text = text or ""
        is_pre = has_tabular_or_code_layout(self._raw_text)

        if is_pre:
            font = QFont("Consolas", font_size)
            font.setStyleHint(QFont.StyleHint.Monospace)
            self.setFont(font)
            self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            self.setPlainText(format_preformatted_text(self._raw_text, tabsize=4, wrap_prose_cols=105))
        else:
            font = QFont("Segoe UI", font_size)
            self.setFont(font)
            self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
            self.setPlainText(self._raw_text)

        self._sync_height()

    def _sync_height(self) -> None:
        fm = QFontMetrics(self.font())
        line_h = fm.lineSpacing()
        if self.lineWrapMode() == QPlainTextEdit.LineWrapMode.NoWrap:
            visual_lines = max(1, self.blockCount())
        else:
            self.document().adjustSize()
            visual_lines = max(1, int(self.document().size().height()))

        # Account for CSS vertical padding (16px top + 16px bottom) + border + optional horizontal scrollbar
        extra_h = 42
        hbar = self.horizontalScrollBar()
        if hbar is not None and hbar.maximum() > 0:
            extra_h += hbar.sizeHint().height() + 4

        target_h = max(self._min_height, visual_lines * line_h + extra_h)
        self.setFixedHeight(target_h)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._sync_height()


def clear_layout(layout: QLayout) -> None:
    """Safely detach, hide, and schedule deletion for all child widgets in a layout."""
    while layout.count():
        item = layout.takeAt(0)
        if item is None:
            continue
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


class KPICard(QFrame):
    """Dashboard metric card."""

    def __init__(self, title: str, value: str = "0", subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(4)

        self.lbl_title = QLabel(title)
        self.lbl_title.setObjectName("SubtitleLabel")
        self.lbl_title.setTextFormat(Qt.TextFormat.PlainText)

        self.lbl_value = QLabel(value)
        self.lbl_value.setStyleSheet("font-size: 24px; font-weight: 700;")
        self.lbl_value.setTextFormat(Qt.TextFormat.PlainText)

        self.lbl_sub = QLabel(subtitle)
        self.lbl_sub.setObjectName("SubtitleLabel")
        self.lbl_sub.setTextFormat(Qt.TextFormat.PlainText)

        layout.addWidget(self.lbl_title)
        layout.addWidget(self.lbl_value)
        layout.addWidget(self.lbl_sub)

    def set_data(self, value: str, subtitle: str = "") -> None:
        self.lbl_value.setText(value)
        self.lbl_sub.setText(subtitle)


class ChoiceOptionWidget(QFrame):
    """
    Unified clickable choice button wrapping the checkbox/radio indicator,
    choice letter, and full answer text so clicking anywhere on the card
    selects or toggles the answer. Painted via a single continuous QPainter
    rounded rectangle so semi-transparent borders never produce corner-join dots.
    """

    toggled = pyqtSignal(str, bool)

    def __init__(
        self,
        choice: Choice,
        letter: str,
        is_multiple: bool,
        checked: bool = False,
        font_size: int = 12,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.choice = choice
        self.is_multiple = is_multiple
        self._pressed = False
        self._hovered = False
        self._selected = bool(checked)
        self._review_state: str | None = None
        self._review_locked = False
        self.setObjectName("ChoiceButton")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(10)

        if is_multiple:
            self.selector = QCheckBox()
        else:
            self.selector = QRadioButton()
            self.selector.setAutoExclusive(False)
        self.selector.setChecked(checked)
        self.selector.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.selector.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.selector.setStyleSheet(
            "QRadioButton, QCheckBox { background: transparent; border: none; padding: 0px; margin: 0px; outline: none; }"
        )

        letter_font = QFont("Segoe UI", font_size)
        letter_font.setBold(True)
        self.lbl_letter = QLabel(f"{letter})")
        self.lbl_letter.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_letter.setFont(letter_font)
        self.lbl_letter.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.lbl_letter.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        expanded_choice = format_choice_text(choice.text, tabsize=4)
        self.lbl_text = QLabel(expanded_choice)
        self.lbl_text.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_text.setWordWrap("\t" not in choice.text)
        self.lbl_text.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.lbl_text.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.lbl_text.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if has_tabular_or_code_layout(choice.text):
            text_font = QFont("Consolas", font_size)
            text_font.setStyleHint(QFont.StyleHint.Monospace)
        else:
            text_font = QFont("Segoe UI", font_size)
        self.lbl_text.setFont(text_font)

        row.addWidget(self.selector, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.lbl_letter, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.lbl_text, 1)

        self._apply_state_style(checked, None)

    def _activate_choice(self) -> None:
        if self._review_locked or not self.isEnabled():
            return
        if self.is_multiple:
            new_state = not self.selector.isChecked()
        else:
            new_state = True
        self.selector.blockSignals(True)
        self.selector.setChecked(new_state)
        self.selector.blockSignals(False)
        self._apply_state_style(new_state, None)
        self.toggled.emit(self.choice.id, new_state)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._review_locked and self.isEnabled():
            self._pressed = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            if self.rect().contains(event.position().toPoint()):
                self._activate_choice()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._activate_choice()
            event.accept()
            return
        super().keyPressEvent(event)

    def set_checked_silent(self, checked: bool) -> None:
        self.selector.blockSignals(True)
        self.selector.setChecked(checked)
        self.selector.blockSignals(False)
        self._apply_state_style(checked, None)

    def set_review_highlight(self, is_correct: bool, is_selected: bool) -> None:
        self._review_locked = True
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.selector.setEnabled(False)
        if is_correct and is_selected:
            self._apply_state_style(True, "correct")
        elif is_correct:
            self._apply_state_style(False, "missed")
        elif is_selected:
            self._apply_state_style(True, "wrong")
        else:
            self._apply_state_style(False, None)

    def _apply_state_style(self, selected: bool, review_state: str | None) -> None:
        self._selected = bool(selected)
        self._review_state = review_state
        self.update()

    def _is_dark_theme(self) -> bool:
        app = QApplication.instance()
        pal = app.palette() if app is not None else self.palette()
        return pal.color(QPalette.ColorRole.Window).lightness() < 128

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        if rect.width() <= 0 or rect.height() <= 0:
            painter.end()
            return

        is_dark = self._is_dark_theme()
        radius = 13.0
        pen_width = 1.8

        if self._review_state == "correct":
            brush = QBrush(QColor(16, 185, 129, 38))
            border_color = QColor("#10B981")
        elif self._review_state == "missed":
            brush = QBrush(QColor(245, 158, 11, 38))
            border_color = QColor("#F59E0B")
        elif self._review_state == "wrong":
            brush = QBrush(QColor(239, 68, 68, 38))
            border_color = QColor("#EF4444")
        elif self._selected:
            if is_dark:
                fill_alpha = 56 if self._hovered else 42
                brush = QBrush(QColor(46, 144, 250, fill_alpha))
                border_color = QColor("#60A5FA" if self._hovered else "#2E90FA")
            else:
                fill_alpha = 36 if self._hovered else 26
                brush = QBrush(QColor(0, 122, 255, fill_alpha))
                border_color = QColor("#0062CC" if self._hovered else "#007AFF")
        else:
            grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            if is_dark:
                if self._hovered and self.isEnabled():
                    grad.setColorAt(0.0, QColor(255, 255, 255, 30))
                    grad.setColorAt(1.0, QColor(255, 255, 255, 18))
                    border_color = QColor(46, 144, 250, 205)
                else:
                    grad.setColorAt(0.0, QColor(255, 255, 255, 22))
                    grad.setColorAt(1.0, QColor(255, 255, 255, 11))
                    border_color = QColor(255, 255, 255, 44)
            else:
                if self._hovered and self.isEnabled():
                    grad.setColorAt(0.0, QColor(255, 255, 255, 245))
                    grad.setColorAt(1.0, QColor(255, 255, 255, 215))
                    border_color = QColor(0, 122, 255, 145)
                else:
                    grad.setColorAt(0.0, QColor(255, 255, 255, 220))
                    grad.setColorAt(1.0, QColor(255, 255, 255, 165))
                    border_color = QColor(45, 55, 72, 42)
            brush = QBrush(grad)

        painter.setBrush(brush)
        pen = QPen(border_color, pen_width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, radius, radius)
        painter.end()


class QuestionNavGrid(QWidget):
    """
    Top-aligned, exact-pixel-budgeted numbered tile grid.
    Every tile receives a strict integer fixed size computed from the inner viewport
    width minus left/right gutters so tiles never stretch vertically, clip digits,
    or touch/bleed past the left or right borders of the navigator panel.
    """

    question_selected = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(6)
        self.grid.setVerticalSpacing(6)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.buttons: list[QPushButton] = []
        self._questions: list[PresentedQuestion] = []
        self._filter_mode: str = "all"  # "all" | "unanswered" | "flagged" | "study"
        self._usable_width: int = 230
        self._current_cols: int = 5
        # Avoid repeated Qt style repolishing and tooltip work on every question change.
        self._button_style_cache: list[str] = []
        self._button_tooltip_cache: list[str] = []
        self._question_snippet_cache: list[tuple[str, str]] = []
        self._visible_signature: tuple[bool, ...] = ()

        self.lbl_empty = QLabel("No questions match this filter.", self)
        self.lbl_empty.setObjectName("SubtitleLabel")
        self.lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_empty.setWordWrap(True)
        self.lbl_empty.hide()

    def _compute_metrics(self, total_count: int, usable_width: int) -> tuple[int, int, int]:
        """
        Return (columns, exact_tile_width, font_pt) such that:
            columns * exact_tile_width + (columns - 1) * spacing <= usable_width
        is strictly guaranteed for 1-2 digits (1-99), 3 digits (100-999), and 4+ digits.
        """
        digits = len(str(max(1, total_count)))
        if digits <= 2:
            min_tile_w = 38
            max_cols = 5
            font_pt = 11
        elif digits == 3:
            min_tile_w = 48
            max_cols = 4
            font_pt = 11
        else:
            min_tile_w = 64
            max_cols = 3
            font_pt = 10

        spacing = self.grid.horizontalSpacing()
        safe_w = max(140, usable_width)
        cols = max(3, (safe_w + spacing) // (min_tile_w + spacing))
        cols = min(cols, max_cols)

        exact_tile_w = max(min_tile_w, (safe_w - (cols - 1) * spacing) // cols)
        # Guard against rounding ever exceeding safe_w
        while cols > 3 and (cols * exact_tile_w + (cols - 1) * spacing) > safe_w:
            cols -= 1
            exact_tile_w = (safe_w - (cols - 1) * spacing) // cols

        return cols, exact_tile_w, font_pt

    def set_usable_width(self, width: int) -> None:
        if width <= 40 or abs(width - self._usable_width) < 2:
            return
        self._usable_width = width
        if self._questions:
            self._relayout_tiles()

    def set_filter_mode(self, mode: str) -> None:
        if mode == self._filter_mode:
            return
        self._filter_mode = mode
        if self._questions:
            self._relayout_tiles()

    def _matches_filter(self, pq: PresentedQuestion) -> bool:
        if self._filter_mode == "unanswered":
            return not pq.is_answered()
        if self._filter_mode == "flagged":
            return bool(pq.flagged)
        if self._filter_mode == "study":
            return bool(pq.question.marked_for_study)
        if self._filter_mode == "very_difficult":
            return bool(pq.question.marked_very_difficult)
        return True

    def build(
        self,
        questions: list[PresentedQuestion],
        current_index: int,
        usable_width: int | None = None,
    ) -> None:
        if usable_width and usable_width > 40:
            self._usable_width = usable_width

        self.setUpdatesEnabled(False)
        try:
            self.grid.removeWidget(self.lbl_empty)
            self.lbl_empty.hide()
            clear_layout(self.grid)
            self.buttons.clear()
            self._questions = list(questions)

            total = len(questions)
            _cols, tile_w, font_pt = self._compute_metrics(total, self._usable_width)
            tile_font = QFont("Segoe UI", font_pt)
            tile_font.setBold(True)

            for idx, _pq in enumerate(questions):
                btn = QPushButton(str(idx + 1), self)
                btn.setObjectName("NavGridBtn")
                btn.setFont(tile_font)
                btn.setFixedSize(tile_w, 34)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(lambda _checked=False, i=idx: self.question_selected.emit(i))
                self.buttons.append(btn)

            self._button_style_cache = [""] * total
            self._button_tooltip_cache = [""] * total
            self._question_snippet_cache = [("", "")] * total
            self._visible_signature = ()
            self._relayout_tiles()
            self.refresh(questions, current_index)
        finally:
            self.setUpdatesEnabled(True)

    def _relayout_tiles(self) -> None:
        self.setUpdatesEnabled(False)
        try:
            while self.grid.count():
                item = self.grid.takeAt(0)
                if item is not None and item.widget() is not None:
                    item.widget().hide()

            total = len(self._questions)
            self._visible_signature = tuple(
                self._matches_filter(question) for question in self._questions
            )
            cols, tile_w, font_pt = self._compute_metrics(total, self._usable_width)
            self._current_cols = cols
            tile_font = QFont("Segoe UI", font_pt)
            tile_font.setBold(True)

            visible_items: list[tuple[int, QPushButton]] = []
            for idx, (btn, pq) in enumerate(zip(self.buttons, self._questions)):
                btn.setFont(tile_font)
                btn.setFixedSize(tile_w, 34)
                if self._matches_filter(pq):
                    visible_items.append((idx, btn))

            if not visible_items:
                self.lbl_empty.setFixedWidth(max(120, self._usable_width - 8))
                self.grid.addWidget(self.lbl_empty, 0, 0, 1, cols)
                self.lbl_empty.show()
                return

            for vis_pos, (_orig_idx, btn) in enumerate(visible_items):
                r = vis_pos // cols
                c = vis_pos % cols
                self.grid.addWidget(btn, r, c)
                btn.show()
        finally:
            self.setUpdatesEnabled(True)

    def get_button(self, index: int) -> QPushButton | None:
        if 0 <= index < len(self.buttons):
            return self.buttons[index]
        return None

    def refresh(self, questions: list[PresentedQuestion], current_index: int) -> None:
        self._questions = list(questions)
        total = len(questions)
        if len(self._button_style_cache) != total:
            self._button_style_cache = [""] * total
            self._button_tooltip_cache = [""] * total
            self._question_snippet_cache = [("", "")] * total
        if self._filter_mode != "all":
            visible_signature = tuple(self._matches_filter(pq) for pq in questions)
            if visible_signature != self._visible_signature:
                self._relayout_tiles()

        for idx, (btn, pq) in enumerate(zip(self.buttons, questions)):
            is_current = idx == current_index
            is_flagged = bool(pq.flagged)
            is_answered = pq.is_answered()
            is_study = bool(pq.question.marked_for_study)
            is_very_diff = bool(pq.question.marked_very_difficult)

            tags = [f"Question {idx + 1}"]
            if is_current:
                tags.append("Current")
            tags.append("Answered" if is_answered else "Unanswered")
            if is_flagged:
                tags.append("Flagged")
            if is_study:
                tags.append("Marked for Study")
            if is_very_diff:
                tags.append("Very Difficult")

            question_text = pq.question.text
            cached_text, snippet = self._question_snippet_cache[idx]
            if cached_text != question_text:
                snippet = " ".join(question_text.split())
                if len(snippet) > 72:
                    snippet = snippet[:69] + "..."
                self._question_snippet_cache[idx] = (question_text, snippet)
            tooltip = f"{' • '.join(tags)}\n{snippet}"
            if tooltip != self._button_tooltip_cache[idx]:
                btn.setToolTip(tooltip)
                self._button_tooltip_cache[idx] = tooltip

            mark_ring = (
                "border: 2px solid #F43F5E;"
                if is_very_diff
                else ("border: 2px solid #A855F7;" if is_study else "")
            )

            if is_current:
                style = (
                    "QPushButton#NavGridBtn {"
                    "  background-color: #3B82F6; color: #FFFFFF;"
                    "  border: 2px solid #93C5FD; font-weight: 700;"
                    "}"
                )
            elif is_flagged:
                border_css = mark_ring or "border: 1px solid #D97706;"
                style = (
                    "QPushButton#NavGridBtn {"
                    f"  background-color: #F59E0B; color: #0F172A; {border_css} font-weight: 700;"
                    "}"
                )
            elif is_answered:
                border_css = mark_ring or "border: 1px solid #059669;"
                style = (
                    "QPushButton#NavGridBtn {"
                    f"  background-color: #10B981; color: #FFFFFF; {border_css} font-weight: 600;"
                    "}"
                )
            elif is_very_diff:
                style = (
                    "QPushButton#NavGridBtn {"
                    "  border: 2px solid #F43F5E; font-weight: 700;"
                    "}"
                )
            elif is_study:
                style = (
                    "QPushButton#NavGridBtn {"
                    "  border: 2px solid #A855F7; font-weight: 700;"
                    "}"
                )
            else:
                style = ""

            # setStyleSheet triggers Qt style recalculation; only do it when the state changed.
            if style != self._button_style_cache[idx]:
                btn.setStyleSheet(style)
                self._button_style_cache[idx] = style


class QuestionNavigatorSidebar(QFrame):
    """
    Moderate, self-contained exam navigator sidebar featuring:
    - Live answered counter badge
    - Instant status filters (All, Left, Flag, Study)
    - Top-aligned, zero-bleed responsive tile grid inside a padded recessed container
    - Compact 2x2 color legend + Quick Jump (#) input
    """

    question_selected = pyqtSignal(int)
    SIDEBAR_WIDTH = 286
    GUTTER_H = 8  # Left and right inner padding inside the scroll viewport

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setFixedWidth(self.SIDEBAR_WIDTH)
        self._total_questions = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # Header row: Title + live count pill
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(6)
        nav_title = QLabel("Question Navigator")
        nav_title.setStyleSheet("font-weight: 700; font-size: 13.5px;")
        nav_title.setTextFormat(Qt.TextFormat.PlainText)

        self.lbl_progress_pill = QLabel("0 / 0")
        self.lbl_progress_pill.setObjectName("BadgeLabel")
        self.lbl_progress_pill.setStyleSheet("padding: 2px 8px; font-size: 11px; font-weight: 700;")
        self.lbl_progress_pill.setTextFormat(Qt.TextFormat.PlainText)

        hdr_row.addWidget(nav_title, 1)
        hdr_row.addWidget(self.lbl_progress_pill)
        layout.addLayout(hdr_row)

        # Filter bar: All | Left | Flag | Study
        filter_row = QHBoxLayout()
        filter_row.setSpacing(4)
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)

        self._filter_buttons: dict[str, QPushButton] = {}
        filter_defs = [
            ("all", "All", "Show all questions"),
            ("unanswered", "Left", "Show unanswered questions only"),
            ("flagged", "Flag", "Show flagged questions only"),
            ("study", "Study", "Show questions marked for future study"),
            ("very_difficult", "Hard+", "Show questions marked as Very Difficult"),
        ]
        for mode_key, label, tip in filter_defs:
            btn = QPushButton(label)
            btn.setObjectName("NavFilterBtn")
            btn.setCheckable(True)
            btn.setToolTip(tip)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if mode_key == "all":
                btn.setChecked(True)
            btn.clicked.connect(lambda _c=False, m=mode_key: self._on_filter_clicked(m))
            self.filter_group.addButton(btn)
            filter_row.addWidget(btn, 1)
            self._filter_buttons[mode_key] = btn
        layout.addLayout(filter_row)

        # Scrollable tile grid wrapped in a top-aligned host so rows never stretch vertically
        self.nav_scroll = QScrollArea()
        self.nav_scroll.setObjectName("NavScrollArea")
        self.nav_scroll.setWidgetResizable(True)
        self.nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        scroll_host = QWidget()
        host_layout = QVBoxLayout(scroll_host)
        host_layout.setContentsMargins(self.GUTTER_H, 8, self.GUTTER_H, 8)
        host_layout.setSpacing(0)

        self.nav_grid = QuestionNavGrid()
        self.nav_grid.question_selected.connect(self.question_selected.emit)
        host_layout.addWidget(self.nav_grid, 0, Qt.AlignmentFlag.AlignTop)
        host_layout.addStretch(1)

        self.nav_scroll.setWidget(scroll_host)
        self.nav_scroll.viewport().installEventFilter(self)
        layout.addWidget(self.nav_scroll, 1)

        # Compact 2x2 color legend
        legend_grid = QGridLayout()
        legend_grid.setContentsMargins(2, 2, 2, 2)
        legend_grid.setHorizontalSpacing(8)
        legend_grid.setVerticalSpacing(3)
        legend_specs = [
            (0, 0, "#3B82F6", "Current"),
            (0, 1, "#10B981", "Answered"),
            (1, 0, "#F59E0B", "Flagged"),
            (1, 1, "#A855F7", "Study Mark"),
            (2, 0, "#F43F5E", "Very Difficult"),
        ]
        for r, c, color_hex, text in legend_specs:
            item_row = QHBoxLayout()
            item_row.setSpacing(5)
            dot = QLabel()
            dot.setFixedSize(9, 9)
            dot.setStyleSheet(f"background-color: {color_hex}; border-radius: 4px;")
            lbl = QLabel(text)
            lbl.setObjectName("SubtitleLabel")
            lbl.setStyleSheet("font-size: 11px;")
            lbl.setTextFormat(Qt.TextFormat.PlainText)
            item_row.addWidget(dot)
            item_row.addWidget(lbl)
            item_row.addStretch()
            legend_grid.addLayout(item_row, r, c)
        layout.addLayout(legend_grid)

        # Quick Jump footer
        jump_row = QHBoxLayout()
        jump_row.setSpacing(6)
        self.txt_jump = QLineEdit()
        self.txt_jump.setPlaceholderText("Go to #...")
        self.txt_jump.setFixedHeight(28)
        self.txt_jump.setStyleSheet("padding: 2px 8px; font-size: 12px;")
        self._jump_validator = QIntValidator(1, 9999, self)
        self.txt_jump.setValidator(self._jump_validator)
        self.txt_jump.returnPressed.connect(self._trigger_jump)

        btn_go = QPushButton("Go")
        btn_go.setFixedHeight(28)
        btn_go.setStyleSheet("padding: 2px 10px; font-size: 12px;")
        btn_go.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_go.clicked.connect(self._trigger_jump)

        jump_row.addWidget(self.txt_jump, 1)
        jump_row.addWidget(btn_go)
        layout.addLayout(jump_row)

    def _compute_usable_grid_width(self) -> int:
        vp_w = self.nav_scroll.viewport().width()
        if vp_w <= 40:
            # 286 card - 24 outer margins - 2 border - 10 scrollbar reserve = 250
            vp_w = self.SIDEBAR_WIDTH - 36
        # Subtract left & right gutters (8px each) plus 4px safety margin
        return max(140, vp_w - (self.GUTTER_H * 2) - 4)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.nav_scroll.viewport() and event.type() == QEvent.Type.Resize:
            self.nav_grid.set_usable_width(self._compute_usable_grid_width())
        return super().eventFilter(watched, event)

    def _on_filter_clicked(self, mode_key: str) -> None:
        self.nav_grid.set_filter_mode(mode_key)

    def _trigger_jump(self) -> None:
        raw = self.txt_jump.text().strip()
        if not raw:
            return
        try:
            q_num = int(raw)
        except ValueError:
            return
        if 1 <= q_num <= self._total_questions:
            self.txt_jump.clear()
            self.question_selected.emit(q_num - 1)

    def build(self, questions: list[PresentedQuestion], current_index: int) -> None:
        self._total_questions = len(questions)
        self._jump_validator.setRange(1, max(1, self._total_questions))
        self.txt_jump.setPlaceholderText(f"Go to # (1-{max(1, self._total_questions)})")

        self._filter_buttons["all"].setChecked(True)
        self.nav_grid._filter_mode = "all"

        self.nav_grid.build(
            questions,
            current_index,
            usable_width=self._compute_usable_grid_width(),
        )
        self.refresh(questions, current_index)

    def refresh(self, questions: list[PresentedQuestion], current_index: int) -> None:
        self._total_questions = len(questions)
        answered = sum(1 for pq in questions if pq.is_answered())
        unanswered = max(0, self._total_questions - answered)
        flagged = sum(1 for pq in questions if pq.flagged)
        study = sum(1 for pq in questions if pq.question.marked_for_study)

        self.lbl_progress_pill.setText(f"{answered} / {self._total_questions}")
        self._filter_buttons["all"].setToolTip(f"Show all questions ({self._total_questions})")
        self._filter_buttons["unanswered"].setToolTip(f"Show unanswered questions ({unanswered})")
        self._filter_buttons["flagged"].setToolTip(f"Show flagged questions ({flagged})")
        very_diff = sum(1 for pq in questions if pq.question.marked_very_difficult)
        self._filter_buttons["study"].setToolTip(f"Show marked for study ({study})")
        if "very_difficult" in self._filter_buttons:
            self._filter_buttons["very_difficult"].setToolTip(
                f"Show marked as Very Difficult ({very_diff})"
            )

        self.nav_grid.refresh(questions, current_index)

        active_btn = self.nav_grid.get_button(current_index)
        if active_btn is not None and active_btn.isVisible():
            self.nav_scroll.ensureWidgetVisible(active_btn, 0, 24)


class LoadingOverlay(QWidget):
    """Translucent in-window overlay with an animated spinner for large question loads."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self._angle = 0
        self._message = "Loading questions..."

        self._spin_timer = QTimer(self)
        self._spin_timer.setInterval(25)
        self._spin_timer.timeout.connect(self._advance_spinner)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame(self)
        card.setObjectName("Card")
        card.setFixedWidth(310)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 74, 24, 20)
        card_layout.setSpacing(6)

        self.lbl_status = QLabel(self._message, card)
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_status.setStyleSheet("font-size: 14px; font-weight: 700;")
        self.lbl_status.setTextFormat(Qt.TextFormat.PlainText)

        self.lbl_sub = QLabel("Please wait...", card)
        self.lbl_sub.setObjectName("SubtitleLabel")
        self.lbl_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_sub.setTextFormat(Qt.TextFormat.PlainText)

        card_layout.addWidget(self.lbl_status)
        card_layout.addWidget(self.lbl_sub)
        layout.addWidget(card)
        self._card = card
        self.hide()

    def _advance_spinner(self) -> None:
        self._angle = (self._angle + 12) % 360
        self.update()

    def start(self, message: str = "Loading questions...", sub_message: str = "Please wait...") -> None:
        self.lbl_status.setText(message)
        self.lbl_sub.setText(sub_message)
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self._spin_timer.start()

    def stop(self) -> None:
        self._spin_timer.stop()
        self.hide()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(24, 30, 42, 135))

        card_geo = self._card.geometry()
        cx = card_geo.center().x()
        cy = card_geo.top() + 38
        radius = 16
        arc_rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)

        track_pen = QPen(QColor(148, 163, 184, 70), 3.5)
        painter.setPen(track_pen)
        painter.drawEllipse(arc_rect)

        arc_pen = QPen(QColor("#3B82F6"), 3.5)
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc_pen)
        painter.drawArc(arc_rect, -self._angle * 16, 110 * 16)


class ButtonHoverAnimator(QObject):
    """
    Application-wide event filter that adds a subtle, smooth color-matched hover
    glow/border pulse animation to every QPushButton and ChoiceOptionWidget
    without interfering with QSS stylesheets or layout geometry.
    """

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._active_anims: dict[int, tuple[QWidget, float, float, QColor]] = {}
        self._painting: set[int] = set()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    @staticmethod
    def _resolve_button_accent(widget: QWidget) -> QColor:
        obj = widget.objectName() or ""
        ss = widget.styleSheet() or ""

        # Check explicit inline background colors first (e.g., tile colors, rose VD buttons)
        for hex_col in (
            "#E11D48", "#F43F5E", "#10B981", "#30D158", "#F59E0B", "#FF9F0A",
            "#A855F7", "#EF4444", "#FF453A", "#3B82F6", "#0A84FF", "#007AFF",
        ):
            if hex_col.lower() in ss.lower():
                return QColor(hex_col)

        if obj == "SuccessButton":
            return QColor("#10B981")
        if obj == "DangerButton":
            return QColor("#FF453A")
        if obj == "WarningButton":
            return QColor("#FF9F0A")
        if obj in ("PrimaryButton", "NavButton", "NavFilterBtn", "NavGridBtn", "ChoiceButton"):
            return QColor("#0A84FF")
        return QColor("#3B82F6")

    def _start_hover(self, widget: QWidget, entering: bool) -> None:
        if not widget.isEnabled():
            return
        wid = id(widget)
        accent = self._resolve_button_accent(widget)
        cur = self._active_anims[wid][1] if wid in self._active_anims else (0.0 if entering else 1.0)
        target = 1.0 if entering else 0.0
        self._active_anims[wid] = (widget, cur, target, accent)
        if not self._timer.isActive():
            self._timer.start()

    def _tick(self) -> None:
        finished: list[int] = []
        for wid, (widget, cur, target, accent) in list(self._active_anims.items()):
            try:
                if not widget.isVisible():
                    finished.append(wid)
                    continue
                step = 0.16
                if abs(target - cur) <= step:
                    cur = target
                    if target == 0.0:
                        finished.append(wid)
                else:
                    cur += step if target > cur else -step
                self._active_anims[wid] = (widget, cur, target, accent)
                widget.update()
            except RuntimeError:
                finished.append(wid)

        for wid in finished:
            self._active_anims.pop(wid, None)
            self._painting.discard(wid)
        if not self._active_anims:
            self._timer.stop()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        et = event.type()
        if isinstance(watched, (QPushButton, ChoiceOptionWidget)):
            if et in (QEvent.Type.Enter, QEvent.Type.HoverEnter):
                self._start_hover(watched, True)
            elif et in (QEvent.Type.Leave, QEvent.Type.HoverLeave):
                self._start_hover(watched, False)
            elif et == QEvent.Type.Paint:
                wid = id(watched)
                if wid in self._painting:
                    return False
                if wid in self._active_anims:
                    self._painting.add(wid)
                    try:
                        QApplication.sendEvent(watched, event)
                    finally:
                        self._painting.discard(wid)

                    anim = self._active_anims.get(wid)
                    if anim is not None:
                        _w, progress, _target, accent = anim
                        if progress > 0.01 and watched.isEnabled():
                            painter = QPainter(watched)
                            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                            r = QRectF(watched.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
                            radius = (
                                13.0
                                if isinstance(watched, ChoiceOptionWidget)
                                else (8.0 if watched.objectName() == "NavGridBtn" else 10.0)
                            )

                            # Soft luminous wash matched to button color
                            fill_col = QColor(accent)
                            fill_col.setAlpha(int(26 * progress))
                            painter.setBrush(fill_col)

                            ring_col = QColor(accent)
                            ring_col.setAlpha(int(175 * progress))
                            painter.setPen(QPen(ring_col, 1.5))
                            painter.drawRoundedRect(r, radius, radius)
                            painter.end()
                    return True
        return super().eventFilter(watched, event)
