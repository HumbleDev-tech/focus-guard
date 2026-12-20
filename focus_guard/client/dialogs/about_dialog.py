"""Focus-Guard About Dialog (native Qt/KDE Breeze)."""

import os
from typing import Dict, Any

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGroupBox, QFormLayout
)
from PyQt6.QtGui import QIcon

from focus_guard import __version__


class AboutDialog(QDialog):
    """Simple About dialog using the native desktop theme."""

    def __init__(self, resource_dir: str, config: Dict[str, Any] | None = None, parent=None):
        super().__init__(parent)
        self.config = config or {}
        self.setWindowTitle("About Focus-Guard")
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header = QHBoxLayout()
        icon_path = os.path.join(resource_dir, "icon-active.svg")
        if os.path.exists(icon_path):
            icon_lbl = QLabel()
            icon_lbl.setPixmap(QIcon(icon_path).pixmap(48, 48))
            header.addWidget(icon_lbl)

        title_box = QVBoxLayout()
        title = QLabel("Focus-Guard")
        font = title.font()
        font.setPointSize(font.pointSize() + 4)
        font.setBold(True)
        title.setFont(font)
        title_box.addWidget(title)
        title_box.addWidget(QLabel(f"Version {__version__} — System-level website blocker"))
        header.addLayout(title_box)
        header.addStretch()
        layout.addLayout(header)

        desc = QLabel(
            "Blocks distracting websites via /etc/hosts using a privileged systemd daemon "
            "and an unprivileged desktop tray applet. 100% offline with zero telemetry."
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        curfew = self.config.get("curfew", {})
        boot = self.config.get("boot_cooldown", {})
        domains = self.config.get("blocked_domains", [])

        curfew_txt = (
            f"{curfew.get('start_time', '23:15')} - {curfew.get('end_time', '07:00')}"
            if curfew.get("enabled")
            else "Disabled"
        )
        boot_txt = f"{boot.get('duration_minutes', 30)} min" if boot.get("enabled") else "Disabled"

        info_box = QGroupBox("Current Configuration")
        form = QFormLayout(info_box)
        form.addRow("Night curfew:", QLabel(curfew_txt))
        form.addRow("Boot cooldown:", QLabel(boot_txt))
        form.addRow("Blocked sites:", QLabel(str(len(domains))))
        form.addRow("Redirect target:", QLabel(f"{self.config.get('redirect_ipv4', '0.0.0.0')}"))
        layout.addWidget(info_box)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        ok_btn = QPushButton(QIcon.fromTheme("dialog-ok"), "OK")
        ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)
