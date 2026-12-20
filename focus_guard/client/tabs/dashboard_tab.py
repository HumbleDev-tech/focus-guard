"""Focus-Guard Dashboard / Status Tab (native Qt/KDE Breeze)."""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QProgressBar, QGroupBox, QFormLayout
)
from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtGui import QIcon

from focus_guard.client.utils import format_human_time


class DashboardTab(QWidget):
    """Displays live protection status, quick focus controls, and rule summary."""

    focus_session_requested = pyqtSignal(int)
    primary_action_clicked = pyqtSignal()
    secondary_action_clicked = pyqtSignal()
    stop_focus_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Status box
        status_box = QGroupBox("Current Status")
        status_layout = QVBoxLayout(status_box)

        self.state_lbl = QLabel("Checking...")
        font = self.state_lbl.font()
        font.setPointSize(font.pointSize() + 3)
        font.setBold(True)
        self.state_lbl.setFont(font)
        status_layout.addWidget(self.state_lbl)

        self.countdown_lbl = QLabel("")
        cfont = self.countdown_lbl.font()
        cfont.setPointSize(cfont.pointSize() + 4)
        cfont.setBold(True)
        self.countdown_lbl.setFont(cfont)
        status_layout.addWidget(self.countdown_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setTextVisible(False)
        status_layout.addWidget(self.progress_bar)

        self.desc_lbl = QLabel("")
        self.desc_lbl.setWordWrap(True)
        status_layout.addWidget(self.desc_lbl)
        layout.addWidget(status_box)

        # Controls box
        ctrl_box = QGroupBox("Quick Actions")
        grid = QGridLayout(ctrl_box)

        self.btn_pomodoro_25 = QPushButton(QIcon.fromTheme("chronometer"), "Focus 25 min")
        self.btn_pomodoro_25.clicked.connect(lambda: self.focus_session_requested.emit(25))
        grid.addWidget(self.btn_pomodoro_25, 0, 0)

        self.btn_pomodoro_50 = QPushButton(QIcon.fromTheme("chronometer"), "Focus 50 min")
        self.btn_pomodoro_50.clicked.connect(lambda: self.focus_session_requested.emit(50))
        grid.addWidget(self.btn_pomodoro_50, 0, 1)

        self.btn_primary = QPushButton(QIcon.fromTheme("object-locked"), "Lock Now")
        self.btn_primary.clicked.connect(self.primary_action_clicked.emit)
        grid.addWidget(self.btn_primary, 1, 0)

        self.btn_secondary = QPushButton(QIcon.fromTheme("media-playback-pause"), "Break (15 min)")
        self.btn_secondary.clicked.connect(self.secondary_action_clicked.emit)
        grid.addWidget(self.btn_secondary, 1, 1)

        self.btn_stop = QPushButton(QIcon.fromTheme("object-unlocked"), "Stop Focus")
        self.btn_stop.setVisible(False)
        self.btn_stop.clicked.connect(self.stop_focus_clicked.emit)
        grid.addWidget(self.btn_stop, 2, 0, 1, 2)
        layout.addWidget(ctrl_box)

        # Summary box
        summary_box = QGroupBox("Active Rules")
        form = QFormLayout(summary_box)
        self.kpi_domains_lbl = QLabel("0")
        self.kpi_curfew_lbl = QLabel("Disabled")
        self.kpi_boot_lbl = QLabel("Disabled")
        form.addRow("Blocked sites:", self.kpi_domains_lbl)
        form.addRow("Night curfew:", self.kpi_curfew_lbl)
        form.addRow("Boot cooldown:", self.kpi_boot_lbl)
        layout.addWidget(summary_box)

        self.feedback_lbl = QLabel("")
        self.feedback_lbl.setWordWrap(True)
        layout.addWidget(self.feedback_lbl)
        layout.addStretch()

    def show_feedback(self, message: str, timeout_ms: int = 3000, is_error: bool = False):
        self.feedback_lbl.setText(f"Error: {message}" if is_error and not message.startswith("Error:") else message)
        QTimer.singleShot(timeout_ms, lambda: self.feedback_lbl.setText(""))

    def update_status(
        self,
        res: dict,
        config_data: dict,
        blocked_domains_count: int = 0,
        curfew_emerg_enabled: bool = False,
    ):
        if res.get("status") != "ok":
            self.state_lbl.setText("Daemon Offline")
            self.countdown_lbl.setText("")
            self.desc_lbl.setText("Start focus-guard.service to enable blocking.")
            self.progress_bar.setValue(0)
            self.progress_bar.setVisible(False)
            for btn in (self.btn_pomodoro_25, self.btn_pomodoro_50, self.btn_primary, self.btn_secondary):
                btn.setEnabled(False)
            self.btn_stop.setVisible(False)
            return

        state = res.get("state", "UNLOCKED")
        reason = res.get("reason", "FREE_TIME")
        rem = res.get("remaining_seconds", 0)
        target = res.get("target_time_str", "")
        bypasses_enabled = res.get("bypasses_enabled", True)
        sel_domains = res.get("selective_domains", [])
        is_indef = res.get("is_indefinite", False)

        # Summary labels
        self.kpi_domains_lbl.setText(str(res.get("domains_count", blocked_domains_count)))
        curfew = config_data.get("curfew", {})
        self.kpi_curfew_lbl.setText(
            f"{curfew.get('start_time', '23:15')} - {curfew.get('end_time', '07:00')}"
            if curfew.get("enabled")
            else "Disabled"
        )
        boot = config_data.get("boot_cooldown", {})
        self.kpi_boot_lbl.setText(
            f"{boot.get('duration_minutes', 30)} min" if boot.get("enabled") else "Disabled"
        )

        # Default button state
        self.btn_pomodoro_25.setEnabled(False)
        self.btn_pomodoro_50.setEnabled(False)
        self.btn_primary.setEnabled(False)
        self.btn_secondary.setEnabled(False)
        self.btn_stop.setVisible(False)
        self.progress_bar.setVisible(rem > 0)
        self.countdown_lbl.setText(format_human_time(rem) if rem > 0 else "")

        if state == "UNLOCKED":
            self.state_lbl.setText("Free Time")
            self.desc_lbl.setText("All sites are currently accessible.")
            self.btn_pomodoro_25.setEnabled(True)
            self.btn_pomodoro_50.setEnabled(True)
            self.btn_primary.setText("Lock Now")
            self.btn_primary.setEnabled(True)
            self.btn_secondary.setText("Break (15 min)")
        elif state == "BYPASS":
            self.state_lbl.setText("Temporary Break")
            self.desc_lbl.setText("Sites are temporarily unlocked.")
            self.btn_primary.setText("End Break")
            self.btn_primary.setEnabled(True)
            self.btn_secondary.setText("Break Active")
            total_bypass = max(1, res.get("bypass_total_seconds", 0) or max(900, rem))
            self.progress_bar.setValue(max(0, min(100, int((rem / total_bypass) * 100))))
        elif reason == "CURFEW":
            self.state_lbl.setText("Night Curfew")
            self.desc_lbl.setText(f"Sites are blocked until {target}.")
            self.progress_bar.setValue(100)
            self.btn_primary.setText("Curfew Active")
            if curfew_emerg_enabled:
                self.btn_secondary.setText("Emergency Unlock")
                self.btn_secondary.setEnabled(True)
            else:
                self.btn_secondary.setText("Breaks Disabled")
        elif reason == "BOOT_COOLDOWN":
            self.state_lbl.setText("Boot Cooldown")
            self.desc_lbl.setText(f"Startup protection active until {target}.")
            total_boot = max(1, boot.get("duration_minutes", 30) * 60)
            self.progress_bar.setValue(max(0, min(100, int((rem / total_boot) * 100))))
            self.btn_primary.setText("Cooldown Active")
            self.btn_secondary.setText("Break (15 min)" if bypasses_enabled else "Breaks Disabled")
            self.btn_secondary.setEnabled(bypasses_enabled)
        elif reason == "SELECTIVE_LOCK":
            self.state_lbl.setText(
                f"Selective Lock ({len(sel_domains)} sites)"
                + (" — Indefinite" if is_indef else "")
            )
            self.desc_lbl.setText("Only selected domains are currently blocked.")
            self.progress_bar.setValue(100)
            self.btn_primary.setText("Selective Active")
            self.btn_secondary.setText("Break (15 min)" if bypasses_enabled else "Breaks Disabled")
            self.btn_secondary.setEnabled(bypasses_enabled)
            self.btn_stop.setText("Stop Selective Lock")
            self.btn_stop.setVisible(True)
        else:
            self.state_lbl.setText("Focus Mode Active")
            self.desc_lbl.setText("Blocked domains are sinkholed in /etc/hosts.")
            self.progress_bar.setValue(100)
            self.btn_primary.setText("Focus Active")
            self.btn_secondary.setText("Break (15 min)" if bypasses_enabled else "Breaks Disabled")
            self.btn_secondary.setEnabled(bypasses_enabled)
            self.btn_stop.setText("Stop Focus")
            self.btn_stop.setVisible(True)
