"""Focus-Guard Confirm Domain Removal Dialog."""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit
)
from PyQt6.QtGui import QIcon


class ConfirmDomainRemovalDialog(QDialog):
    """Friction modal requiring the user to type the confirmation phrase while blocking."""

    def __init__(self, domain: str, reason_str: str, phrase: str, parent=None):
        super().__init__(parent)
        self.domain = domain
        self.phrase = phrase.strip()
        self.confirmed = False

        self.setWindowTitle("Confirm Site Removal")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        desc = QLabel(f"Protection is active ({reason_str}). Remove '{self.domain}' from the blocklist?")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        if self.phrase:
            prompt = QLabel("Type the confirmation phrase below to continue:")
            prompt.setWordWrap(True)
            layout.addWidget(prompt)

            phrase_lbl = QLabel(self.phrase)
            font = phrase_lbl.font()
            font.setBold(True)
            phrase_lbl.setFont(font)
            phrase_lbl.setWordWrap(True)
            layout.addWidget(phrase_lbl)

            self.input_field = QLineEdit()
            self.input_field.setPlaceholderText("Type the phrase exactly...")
            self.input_field.returnPressed.connect(self.on_confirm)
            self.input_field.textChanged.connect(lambda: self.error_lbl.setText(""))
            layout.addWidget(self.input_field)

            self.error_lbl = QLabel("")
            layout.addWidget(self.error_lbl)
        else:
            self.input_field = None
            self.error_lbl = None

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        del_btn = QPushButton(QIcon.fromTheme("edit-delete"), f"Remove {self.domain}")
        del_btn.clicked.connect(self.on_confirm)
        btn_row.addWidget(del_btn)

        layout.addLayout(btn_row)

    def on_confirm(self):
        if self.input_field is None:
            self.confirmed = True
            self.accept()
            return

        if self.input_field.text().strip().lower() == self.phrase.lower():
            self.confirmed = True
            self.accept()
        else:
            if self.error_lbl is not None:
                self.error_lbl.setText("Phrase does not match.")
            self.input_field.selectAll()
            self.input_field.setFocus()
