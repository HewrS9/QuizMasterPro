from __future__ import annotations

from pathlib import Path


_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_CHECK_ICON_PATH = (_ASSETS_DIR / "check_white.png").as_posix()
_RADIO_DOT_PATH = (_ASSETS_DIR / "radio_dot_white.png").as_posix()


DARK_PALETTE = {
    "bg": "#1E2430",
    "scroll_bg": "#191E29",
    "surface": "#262D3D",
    "surface_alt": "#2F384B",
    "surface_hover": "#384359",
    "table_header": "#2B3345",
    "table_header_hover": "#343E54",
    "table_alt": "#222837",
    "row_hover": "rgba(46, 144, 250, 0.16)",
    "row_divider": "#333D52",
    "border": "#3E4A63",
    "text": "#F1F5F9",
    "text_muted": "#A8B4C7",
    "primary": "#2E90FA",
    "primary_hover": "#197CE6",
    "success": "#10B981",
    "success_hover": "#059669",
    "warning": "#F59E0B",
    "warning_hover": "#D97706",
    "danger": "#F04438",
    "danger_hover": "#D92D20",
    "nav_hover": "rgba(46, 144, 250, 0.16)",
    "code_bg": "#1A202C",
}

LIGHT_PALETTE = {
    "bg": "#F5F5F7",
    "scroll_bg": "#EBEBEF",
    "surface": "#FFFFFF",
    "surface_alt": "#EEF0F4",
    "surface_hover": "#E3E6ED",
    "table_header": "#F2F3F7",
    "table_header_hover": "#E6E8EF",
    "table_alt": "#FAFAFC",
    "row_hover": "rgba(0, 122, 255, 0.08)",
    "row_divider": "#E5E7EB",
    "border": "#D2D5DD",
    "text": "#1D1D1F",
    "text_muted": "#6E6E73",
    "primary": "#007AFF",
    "primary_hover": "#0062CC",
    "success": "#10B981",
    "success_hover": "#059669",
    "warning": "#C97A00",
    "warning_hover": "#B06A00",
    "danger": "#D70015",
    "danger_hover": "#B80012",
    "nav_hover": "rgba(0, 122, 255, 0.10)",
    "code_bg": "#F9F9FB",
}


def get_palette(theme: str) -> dict[str, str]:
    return LIGHT_PALETTE if theme == "light" else DARK_PALETTE


def build_stylesheet(theme: str = "dark") -> str:
    p = get_palette(theme)
    ink_suffix = "dark" if theme == "light" else "light"
    icon_left = (_ASSETS_DIR / f"chevron_left_{ink_suffix}.png").as_posix()
    icon_right = (_ASSETS_DIR / f"chevron_right_{ink_suffix}.png").as_posix()
    icon_up = (_ASSETS_DIR / f"chevron_up_{ink_suffix}.png").as_posix()
    icon_down = (_ASSETS_DIR / f"chevron_down_{ink_suffix}.png").as_posix()
    stylesheet = f"""
    QMainWindow, QDialog, QMessageBox {{
        background-color: {p['bg']};
        color: {p['text']};
        font-family: "SF Pro Display", "SF Pro Text", "Segoe UI Variable", "Segoe UI", "Inter", Arial, sans-serif;
        font-size: 13px;
    }}
    QWidget {{
        color: {p['text']};
    }}
    QWidget#CentralWidget, QStackedWidget#PageStack, QStackedWidget#PageStack > QWidget {{
        background-color: {p['bg']};
    }}
    QToolTip {{
        background-color: {p['surface_alt']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        padding: 5px 9px;
        font-size: 12px;
    }}
    QFrame#Sidebar {{
        background-color: {p['surface']};
        border-right: 1px solid {p['border']};
    }}
    QFrame#SidebarDivider {{
        background-color: {p['border']};
        max-height: 1px;
        min-height: 1px;
        border: none;
    }}
    QLabel#VersionPill {{
        background-color: {p['surface_alt']};
        color: {p['primary']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 700;
    }}
    QFrame#Card {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 16px;
    }}
    QFrame#ChoiceButton {{
        background-color: transparent;
        border: none;
        border-radius: 13px;
    }}
    QLabel#TitleLabel {{
        font-size: 21px;
        font-weight: 700;
        letter-spacing: -0.2px;
        color: {p['text']};
    }}
    QLabel#SubtitleLabel {{
        font-size: 13px;
        color: {p['text_muted']};
    }}
    QLabel#BadgeLabel {{
        background-color: {p['surface_alt']};
        border: 1px solid {p['border']};
        border-radius: 10px;
        padding: 4px 11px;
        font-weight: 600;
        font-size: 12px;
    }}
    QLabel#QuestionPromptLabel, QPlainTextEdit#QuestionPromptBox {{
        background-color: {p['code_bg']};
        border: 1px solid {p['border']};
        border-radius: 15px;
        padding: 16px 18px;
        color: {p['text']};
    }}
    QLabel#ExplanationLabel {{
        background-color: {p['surface_alt']};
        border-left: 4px solid {p['primary']};
        border-radius: 11px;
        padding: 12px 14px;
        color: {p['text']};
    }}
    QCheckBox, QRadioButton {{
        background: transparent;
        border: none;
        padding: 0px;
        margin: 0px;
        outline: none;
    }}
    QCheckBox:focus, QRadioButton:focus {{
        outline: none;
        border: none;
    }}
    QCheckBox::indicator {{
        width: 17px;
        height: 17px;
        border-radius: 5px;
        background-color: {p['code_bg']};
        border: 1.5px solid {('#64748B' if theme == 'dark' else '#AEB4C0')};
    }}
    QCheckBox::indicator:hover {{
        width: 17px;
        height: 17px;
        border: 1.5px solid {p['primary']};
    }}
    QCheckBox::indicator:checked {{
        width: 17px;
        height: 17px;
        background-color: {p['primary']};
        border: 1.5px solid {p['primary']};
        image: url("{_CHECK_ICON_PATH}");
    }}
    QCheckBox::indicator:checked:hover {{
        width: 17px;
        height: 17px;
        background-color: {p['primary_hover']};
        border: 1.5px solid {p['primary_hover']};
        image: url("{_CHECK_ICON_PATH}");
    }}
    QCheckBox::indicator:disabled {{
        opacity: 0.55;
    }}
    QRadioButton::indicator {{
        width: 17px;
        height: 17px;
        border-radius: 10px;
        background-color: {p['code_bg']};
        border: 1.5px solid {('#64748B' if theme == 'dark' else '#AEB4C0')};
    }}
    QRadioButton::indicator:hover {{
        width: 17px;
        height: 17px;
        border-radius: 10px;
        border: 1.5px solid {p['primary']};
    }}
    QRadioButton::indicator:checked {{
        width: 17px;
        height: 17px;
        border-radius: 10px;
        background-color: {p['primary']};
        border: 1.5px solid {p['primary']};
        image: url("{_RADIO_DOT_PATH}");
    }}
    QRadioButton::indicator:checked:hover {{
        width: 17px;
        height: 17px;
        border-radius: 10px;
        background-color: {p['primary_hover']};
        border: 1.5px solid {p['primary_hover']};
        image: url("{_RADIO_DOT_PATH}");
    }}
    QRadioButton::indicator:disabled {{
        opacity: 0.55;
    }}
    QPushButton {{
        background-color: {p['surface_alt']};
        border: 1px solid {p['border']};
        border-radius: 10px;
        padding: 7px 14px;
        font-weight: 600;
        color: {p['text']};
    }}
    QPushButton:hover {{
        background-color: {p['surface_hover']};
        border-color: {p['primary']};
    }}
    QPushButton:disabled {{
        opacity: 0.45;
    }}
    QPushButton#PrimaryButton {{
        background-color: {p['primary']};
        border: 1px solid {p['primary']};
        color: #FFFFFF;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: {p['primary_hover']};
        border-color: {p['primary_hover']};
    }}
    QPushButton#SuccessButton {{
        background-color: {p['success']};
        border: 1px solid {p['success']};
        color: #FFFFFF;
    }}
    QPushButton#SuccessButton:hover {{
        background-color: {p['success_hover']};
        border-color: {p['success_hover']};
    }}
    QPushButton#DangerButton {{
        background-color: {p['danger']};
        border: 1px solid {p['danger']};
        color: #FFFFFF;
    }}
    QPushButton#DangerButton:hover {{
        background-color: {p['danger_hover']};
        border-color: {p['danger_hover']};
    }}
    QPushButton#WarningButton {{
        background-color: {p['warning']};
        border: 1px solid {p['warning']};
        color: #0F172A;
        font-weight: 700;
    }}
    QPushButton#WarningButton:hover {{
        background-color: {p['warning_hover']};
        border-color: {p['warning_hover']};
    }}
    QScrollArea#NavScrollArea {{
        background-color: {p['code_bg']};
        border: 1px solid {p['border']};
        border-radius: 13px;
    }}
    QScrollArea#NavScrollArea > QWidget > QWidget {{
        background-color: transparent;
    }}
    QScrollArea#NavScrollArea QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 6px 2px 6px 0px;
    }}
    QScrollArea#NavScrollArea QScrollBar::handle:vertical {{
        background: {p['border']};
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollArea#NavScrollArea QScrollBar::handle:vertical:hover {{
        background: {p['primary']};
    }}
    QScrollArea#NavScrollArea QScrollBar::add-line:vertical,
    QScrollArea#NavScrollArea QScrollBar::sub-line:vertical,
    QScrollArea#NavScrollArea QScrollBar::add-page:vertical,
    QScrollArea#NavScrollArea QScrollBar::sub-page:vertical {{
        height: 0px;
        background: none;
    }}
    QPushButton#NavGridBtn {{
        background-color: {p['surface_alt']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        padding: 0px;
        margin: 0px;
        font-weight: 600;
        color: {p['text']};
    }}
    QPushButton#NavGridBtn:hover {{
        border: 1px solid {p['primary']};
        background-color: {p['surface_hover']};
    }}
    QPushButton#NavFilterBtn {{
        background-color: {p['surface_alt']};
        border: 1px solid {p['border']};
        border-radius: 9px;
        padding: 4px 5px;
        font-size: 11px;
        font-weight: 600;
        color: {p['text_muted']};
    }}
    QPushButton#NavFilterBtn:hover {{
        border-color: {p['primary']};
        background-color: {p['surface_hover']};
        color: {p['text']};
    }}
    QPushButton#NavFilterBtn:checked {{
        background-color: {p['primary']};
        border: 1px solid {p['primary']};
        color: #FFFFFF;
    }}
    QPushButton#NavButton {{
        text-align: left;
        padding: 10px 14px;
        border: 1px solid transparent;
        border-radius: 11px;
        background-color: transparent;
        font-size: 13.5px;
        font-weight: 600;
    }}
    QPushButton#NavButton:hover {{
        background-color: {p['nav_hover']};
        border-color: rgba(10, 132, 255, 0.25);
    }}
    QPushButton#NavButton[active="true"] {{
        background-color: {p['primary']};
        border-color: {p['primary']};
        color: #FFFFFF;
        font-weight: 700;
    }}
    QPushButton#NavButton[active="true"]:hover {{
        background-color: {p['primary_hover']};
        border-color: {p['primary_hover']};
    }}
    QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {p['surface_alt']};
        border: 1px solid {p['border']};
        border-radius: 10px;
        padding: 6px 12px;
        color: {p['text']};
    }}
    QSpinBox, QDoubleSpinBox {{
        min-height: 32px;
        max-height: 32px;
        padding: 0px 32px 0px 12px;
    }}
    QSpinBox#RangeSpinBox {{
        min-width: 98px;
        min-height: 32px;
        max-height: 32px;
        padding: 0px 48px 0px 10px;
    }}
    QLineEdit:hover, QPlainTextEdit:hover, QTextEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
        border-color: {p['primary']};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1.5px solid {p['primary']};
    }}
    QComboBox {{
        min-height: 20px;
        padding-right: 30px;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        border: none;
        border-top-right-radius: 9px;
        border-bottom-right-radius: 9px;
        width: 28px;
        background-color: transparent;
    }}
    QComboBox::down-arrow {{
        image: url("{icon_down}");
        width: 10px;
        height: 10px;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        top: 3px;
        right: 3px;
        width: 22px;
        height: 13px;
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-bottom: none;
        border-top-right-radius: 7px;
        border-top-left-radius: 4px;
        border-bottom-left-radius: 0px;
        border-bottom-right-radius: 0px;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        bottom: 3px;
        right: 3px;
        width: 22px;
        height: 13px;
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-bottom-right-radius: 7px;
        border-bottom-left-radius: 4px;
        border-top-left-radius: 0px;
        border-top-right-radius: 0px;
    }}
    QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
    QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
        background-color: {p['surface_hover']};
        border-color: {p['primary']};
    }}
    QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed,
    QSpinBox::down-button:pressed, QDoubleSpinBox::down-button:pressed {{
        background-color: {p['primary']};
        border-color: {p['primary']};
    }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
        image: url("{icon_up}");
        width: 8px;
        height: 8px;
    }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        image: url("{icon_down}");
        width: 8px;
        height: 8px;
    }}
    QSpinBox#RangeSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        top: 3px;
        right: 23px;
        width: 20px;
        height: 26px;
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-top-left-radius: 7px;
        border-bottom-left-radius: 7px;
        border-top-right-radius: 0px;
        border-bottom-right-radius: 0px;
    }}
    QSpinBox#RangeSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        top: 3px;
        right: 3px;
        width: 20px;
        height: 26px;
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-left: none;
        border-top-right-radius: 7px;
        border-bottom-right-radius: 7px;
        border-top-left-radius: 0px;
        border-bottom-left-radius: 0px;
    }}
    QSpinBox#RangeSpinBox::down-button:hover,
    QSpinBox#RangeSpinBox::up-button:hover {{
        background-color: {p['surface_hover']};
        border-color: {p['primary']};
    }}
    QSpinBox#RangeSpinBox::down-button:pressed,
    QSpinBox#RangeSpinBox::up-button:pressed {{
        background-color: {p['primary']};
        border-color: {p['primary']};
    }}
    QSpinBox#RangeSpinBox::down-arrow {{
        image: url("{icon_left}");
        width: 8px;
        height: 8px;
    }}
    QSpinBox#RangeSpinBox::up-arrow {{
        image: url("{icon_right}");
        width: 8px;
        height: 8px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 10px;
        padding: 4px;
        selection-background-color: {p['primary']};
        selection-color: #FFFFFF;
        outline: none;
    }}
    QMenu {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 11px;
        padding: 6px;
        color: {p['text']};
    }}
    QMenu::item {{
        padding: 7px 14px;
        border-radius: 7px;
    }}
    QMenu::item:selected {{
        background-color: {p['primary']};
        color: #FFFFFF;
    }}
    QMenu::separator {{
        height: 1px;
        background-color: {p['border']};
        margin: 4px 8px;
    }}
    QListWidget {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 15px;
        padding: 6px;
        outline: none;
    }}
    QListWidget::item {{
        padding: 8px 12px;
        border-radius: 9px;
        color: {p['text']};
    }}
    QListWidget::item:hover {{
        background-color: {p['row_hover']};
    }}
    QListWidget::item:selected {{
        background-color: {p['primary']};
        color: #FFFFFF;
    }}
    QTableWidget {{
        background-color: {p['surface']};
        alternate-background-color: {p['table_alt']};
        border: 1px solid {p['border']};
        border-radius: 15px;
        gridline-color: transparent;
        selection-background-color: {p['primary']};
        selection-color: #FFFFFF;
        outline: none;
    }}
    QTableWidget::viewport {{
        background-color: {p['surface']};
        border-bottom-left-radius: 14px;
        border-bottom-right-radius: 14px;
    }}
    QTableWidget::item {{
        padding: 8px 14px;
        border: none;
        border-bottom: 1px solid {p['row_divider']};
        color: {p['text']};
    }}
    QTableWidget::item:hover {{
        background-color: {p['row_hover']};
    }}
    QTableWidget::item:selected {{
        background-color: {p['primary']};
        color: #FFFFFF;
    }}
    QTableWidget::item:selected:hover {{
        background-color: {p['primary_hover']};
        color: #FFFFFF;
    }}
    QHeaderView {{
        background-color: transparent;
        border: none;
        border-top-left-radius: 14px;
        border-top-right-radius: 14px;
    }}
    QHeaderView::section {{
        background-color: {p['table_header']};
        color: {p['text_muted']};
        padding: 10px 14px;
        border: none;
        border-bottom: 1px solid {p['border']};
        font-weight: 700;
        font-size: 12px;
    }}
    QHeaderView::section:hover {{
        background-color: {p['table_header_hover']};
        color: {p['text']};
    }}
    QHeaderView::section:horizontal:first {{
        border-top-left-radius: 14px;
    }}
    QHeaderView::section:horizontal:last {{
        border-top-right-radius: 14px;
    }}
    QHeaderView::section:horizontal:only-one {{
        border-top-left-radius: 14px;
        border-top-right-radius: 14px;
    }}
    QTableCornerButton::section {{
        background-color: {p['table_header']};
        border: none;
        border-bottom: 1px solid {p['border']};
        border-top-left-radius: 14px;
    }}
    QTableWidget QScrollBar:vertical,
    QTableWidget QScrollBar:horizontal,
    QListWidget QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        height: 8px;
        margin: 6px 2px 6px 2px;
    }}
    QTableWidget QScrollBar::handle:vertical,
    QTableWidget QScrollBar::handle:horizontal,
    QListWidget QScrollBar::handle:vertical {{
        background: {p['border']};
        border-radius: 4px;
        min-height: 28px;
        min-width: 28px;
    }}
    QTableWidget QScrollBar::handle:vertical:hover,
    QTableWidget QScrollBar::handle:horizontal:hover,
    QListWidget QScrollBar::handle:vertical:hover {{
        background: {p['primary']};
    }}
    QTableWidget QScrollBar::add-line:vertical,
    QTableWidget QScrollBar::sub-line:vertical,
    QTableWidget QScrollBar::add-page:vertical,
    QTableWidget QScrollBar::sub-page:vertical,
    QTableWidget QScrollBar::add-line:horizontal,
    QTableWidget QScrollBar::sub-line:horizontal,
    QTableWidget QScrollBar::add-page:horizontal,
    QTableWidget QScrollBar::sub-page:horizontal,
    QListWidget QScrollBar::add-line:vertical,
    QListWidget QScrollBar::sub-line:vertical,
    QListWidget QScrollBar::add-page:vertical,
    QListWidget QScrollBar::sub-page:vertical {{
        height: 0px;
        width: 0px;
        background: none;
    }}
    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    QScrollArea#ExamScrollArea, QScrollArea#ReviewScrollArea {{
        background-color: {p['scroll_bg']};
        border: 1px solid {p['border']};
        border-radius: 15px;
    }}
    QScrollArea#ExamScrollArea > QWidget > QWidget,
    QScrollArea#ReviewScrollArea > QWidget > QWidget,
    QWidget#ExamScrollContent,
    QWidget#ReviewScrollContent {{
        background-color: {p['scroll_bg']};
        border-radius: 14px;
    }}
    QScrollArea#ExamScrollArea QScrollBar:vertical,
    QScrollArea#ReviewScrollArea QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 8px 3px 8px 0px;
    }}
    QScrollArea#ExamScrollArea QScrollBar::handle:vertical,
    QScrollArea#ReviewScrollArea QScrollBar::handle:vertical {{
        background: {p['border']};
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollArea#ExamScrollArea QScrollBar::handle:vertical:hover,
    QScrollArea#ReviewScrollArea QScrollBar::handle:vertical:hover {{
        background: {p['primary']};
    }}
    QScrollArea#ExamScrollArea QScrollBar::add-line:vertical,
    QScrollArea#ExamScrollArea QScrollBar::sub-line:vertical,
    QScrollArea#ExamScrollArea QScrollBar::add-page:vertical,
    QScrollArea#ExamScrollArea QScrollBar::sub-page:vertical,
    QScrollArea#ReviewScrollArea QScrollBar::add-line:vertical,
    QScrollArea#ReviewScrollArea QScrollBar::sub-line:vertical,
    QScrollArea#ReviewScrollArea QScrollBar::add-page:vertical,
    QScrollArea#ReviewScrollArea QScrollBar::sub-page:vertical {{
        height: 0px;
        background: none;
    }}
    QProgressBar {{
        border: 1px solid {p['border']};
        border-radius: 8px;
        background-color: {p['surface_alt']};
        text-align: center;
        height: 16px;
    }}
    QProgressBar::chunk {{
        background-color: {p['primary']};
        border-radius: 8px;
        min-width: 18px;
    }}
    QTabWidget::pane {{
        border: 1px solid {p['border']};
        border-radius: 12px;
        top: -1px;
        background: transparent;
    }}
    QTabBar::tab {{
        background: {p['surface_alt']};
        color: {p['text_muted']};
        border: 1px solid {p['border']};
        border-bottom: none;
        border-top-left-radius: 9px;
        border-top-right-radius: 9px;
        padding: 7px 16px;
        margin-right: 4px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        color: {p['text']};
        background: {p['surface']};
        border-color: {p['primary']};
    }}
    """

    # Liquid-glass-inspired translucency: soft layered fills, fine bright rims, and
    # restrained highlights. This is a Qt stylesheet treatment; native blur is optional.
    if theme == "dark":
        glass = """
        QMainWindow, QDialog, QMessageBox, QWidget#CentralWidget, QStackedWidget#PageStack {
            background-color: #1E2430;
        }
        QFrame#Sidebar { background-color: rgba(38, 45, 61, 235); border-right: 1px solid rgba(255,255,255,42); }
        QFrame#Card {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,24), stop:1 rgba(255,255,255,12));
            border: 1px solid rgba(255,255,255,48);
        }
        QFrame#ChoiceButton {
            background-color: transparent;
            border: none;
            border-radius: 13px;
        }
        QLabel#BadgeLabel { background-color: rgba(255,255,255,20); border: 1px solid rgba(255,255,255,38); }
        QPushButton { background-color: rgba(255,255,255,20); border-color: rgba(255,255,255,40); }
        QPushButton:hover { background-color: rgba(255,255,255,30); border-color: rgba(46,144,250,185); }
        QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
            background-color: rgba(255,255,255,14); border: 1px solid rgba(255,255,255,38);
        }
        QScrollArea#ExamScrollArea, QScrollArea#ReviewScrollArea { background-color: rgba(25,30,41,185); border-color: rgba(255,255,255,36); }
        QProgressBar { background-color: rgba(255,255,255,18); border-color: rgba(255,255,255,40); }
        """
    else:
        glass = """
        QMainWindow, QDialog, QMessageBox, QWidget#CentralWidget, QStackedWidget#PageStack {
            background-color: #F5F5F7;
        }
        QFrame#Sidebar { background-color: rgba(255,255,255,220); border-right: 1px solid rgba(45,55,72,32); }
        QFrame#Card {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,220), stop:1 rgba(255,255,255,170));
            border: 1px solid rgba(255,255,255,230);
        }
        QFrame#ChoiceButton {
            background-color: transparent;
            border: none;
            border-radius: 13px;
        }
        QLabel#BadgeLabel { background-color: rgba(255,255,255,180); border: 1px solid rgba(45,55,72,32); }
        QPushButton { background-color: rgba(255,255,255,170); border-color: rgba(45,55,72,40); }
        QPushButton:hover { background-color: rgba(255,255,255,235); border-color: rgba(0,122,255,135); }
        QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
            background-color: rgba(255,255,255,190); border: 1px solid rgba(45,55,72,40);
        }
        QScrollArea#ExamScrollArea, QScrollArea#ReviewScrollArea { background-color: rgba(235,235,239,185); border-color: rgba(45,55,72,35); }
        QProgressBar { background-color: rgba(255,255,255,160); border-color: rgba(45,55,72,35); }
        """

    return stylesheet + glass
