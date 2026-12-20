"""Focus-Guard Unsaved Changes Dialog."""

from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PyQt6.QtGui import QIcon


class UnsavedChangesDialog(QDialog):
    """Prompts the user to save or discard rule changes before closing."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.action = "cancel"  # 'save', 'discard', 'cancel'
        self.setWindowTitle("Unsaved Changes")
        self.setFixedWidth(400)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        desc = QLabel("You have unsaved rule changes. Save them before closing?")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        btn_row = QHBoxLayout()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.on_cancel)
        btn_row.addWidget(cancel_btn)

        btn_row.addStretch()

        discard_btn = QPushButton(QIcon.fromTheme("edit-delete"), "Discard")
        discard_btn.clicked.connect(self.on_discard)
        btn_row.addWidget(discard_btn)

        save_btn = QPushButton(QIcon.fromTheme("document-save"), "Save")
        save_btn.setDefault(True)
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
