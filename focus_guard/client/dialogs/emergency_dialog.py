"""Focus-Guard Emergency Unlock Prompt Dialog."""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit
)
from PyQt6.QtGui import QIcon


class EmergencyPromptDialog(QDialog):
    """Friction modal requiring the user to type the emergency phrase during curfew."""

    def __init__(self, phrase: str, parent=None):
        super().__init__(parent)
        self.phrase = phrase.strip()
        self.confirmed = False

        self.setWindowTitle("Emergency Unlock")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        desc = QLabel(
            "Night curfew is active. To start a 15-minute emergency break, "
            "type your confirmation phrase below:"
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        phrase_lbl = QLabel(self.phrase)
        font = phrase_lbl.font()
        font.setBold(True)
        phrase_lbl.setFont(font)
        phrase_lbl.setWordWrap(True)
        layout.addWidget(phrase_lbl)

        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Type the emergency phrase...")
        self.input_field.returnPressed.connect(self.on_confirm)
        self.input_field.textChanged.connect(lambda: self.error_lbl.setText(""))
        layout.addWidget(self.input_field)

        self.error_lbl = QLabel("")
        layout.addWidget(self.error_lbl)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        confirm_btn = QPushButton(QIcon.fromTheme("object-unlocked"), "Unlock 15 min")
        confirm_btn.clicked.connect(self.on_confirm)
        btn_row.addWidget(confirm_btn)

        layout.addLayout(btn_row)

    def on_confirm(self):
        if not self.phrase or self.input_field.text().strip().lower() == self.phrase.lower():
            self.confirmed = True
            self.accept()
        else:
            self.error_lbl.setText("Phrase does not match.")
            self.input_field.selectAll()
            self.input_field.setFocus()
