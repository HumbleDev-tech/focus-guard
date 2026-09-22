"""
Focus-Guard Unsaved Changes Dialog
Modern modal asking to save unsaved rule changes before closing.
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
)
from PyQt6.QtCore import Qt

from focus_guard.client.theme import apply_dialog_theme
from focus_guard.client.icons import get_themed_icon
from focus_guard.client.i18n import t


class UnsavedChangesDialog(QDialog):
    """Modern modal asking to save unsaved rule changes before closing."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.action = "cancel"  # 'save', 'discard', 'cancel'
        self.setWindowTitle(t("dialog.unsaved_title"))
        self.setFixedWidth(420)
        apply_dialog_theme(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel(t("dialog.unsaved_header"))
        title.setObjectName("sectionHeader")
        layout.addWidget(title)

        desc = QLabel(t("dialog.unsaved_desc"))
        desc.setObjectName("cardDesc")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        cancel_btn = QPushButton(t("dialog.unsaved_btn_cancel"))
        cancel_btn.setObjectName("secondaryBtn")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.on_cancel)
        btn_row.addWidget(cancel_btn)

        btn_row.addStretch()

        discard_btn = QPushButton(t("dialog.unsaved_btn_discard"))
        discard_btn.setObjectName("dangerBtn")
        discard_btn.setIcon(get_themed_icon("trash-2", role="white", size=14))
        discard_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        discard_btn.clicked.connect(self.on_discard)
        btn_row.addWidget(discard_btn)

        save_btn = QPushButton(t("dialog.unsaved_btn_save"))
        save_btn.setObjectName("primaryBtn")
        save_btn.setIcon(get_themed_icon("check", role="white", size=14))
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self.on_save)
        btn_row.addWidget(save_btn)

        layout.addLayout(btn_row)

    def on_save(self):
        self.action = "save"
        self.accept()

    def on_discard(self):
        self.action = "discard"
        self.accept()

    def on_cancel(self):
        self.action = "cancel"
        self.reject()
