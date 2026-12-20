"""Focus-Guard Schedules and Rules Tab (native Qt/KDE Breeze)."""

from typing import Dict, Any

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QCheckBox, QTimeEdit, QSpinBox, QGroupBox, QFormLayout
)
from PyQt6.QtCore import QTime, pyqtSignal

from focus_guard.client.autostart import is_autostart_enabled, set_autostart_enabled

DEFAULT_PHRASE = "i need an emergency unlock"


class RulesTab(QWidget):
    """Configures boot cooldown, night curfew, breaks, emergency phrase, and autostart."""

    rules_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.initial_config: Dict[str, Any] = {}
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # 1. Boot Cooldown
        boot_box = QGroupBox("Boot Focus Cooldown")
        boot_layout = QVBoxLayout(boot_box)
        self.boot_enabled_cb = QCheckBox("Block distractions after system startup")
        boot_layout.addWidget(self.boot_enabled_cb)

        boot_form = QFormLayout()
        self.boot_duration_spin = QSpinBox()
        self.boot_duration_spin.setRange(5, 180)
        self.boot_duration_spin.setSingleStep(5)
        self.boot_duration_spin.setSuffix(" min")
        boot_form.addRow("Duration:", self.boot_duration_spin)
        boot_layout.addLayout(boot_form)
        layout.addWidget(boot_box)

        # 2. Night Curfew
        curfew_box = QGroupBox("Night Curfew")
        curfew_layout = QVBoxLayout(curfew_box)
        self.curfew_enabled_cb = QCheckBox("Automatically block all sites during curfew hours")
        curfew_layout.addWidget(self.curfew_enabled_cb)

        times_row = QHBoxLayout()
        times_row.addWidget(QLabel("Start:"))
        self.curfew_start_time = QTimeEdit()
        self.curfew_start_time.setDisplayFormat("HH:mm")
        times_row.addWidget(self.curfew_start_time)
        times_row.addSpacing(12)
        times_row.addWidget(QLabel("End:"))
        self.curfew_end_time = QTimeEdit()
        self.curfew_end_time.setDisplayFormat("HH:mm")
        times_row.addWidget(self.curfew_end_time)
        times_row.addStretch()
        curfew_layout.addLayout(times_row)

        self.curfew_summary_lbl = QLabel("")
        curfew_layout.addWidget(self.curfew_summary_lbl)
        layout.addWidget(curfew_box)

        # 3. Breaks & Emergency Unlock
        bypass_box = QGroupBox("Breaks & Emergency Unlock")
        bypass_layout = QVBoxLayout(bypass_box)
        self.bypasses_enabled_cb = QCheckBox("Allow temporary daytime breaks")
        bypass_layout.addWidget(self.bypasses_enabled_cb)

        self.curfew_emerg_cb = QCheckBox("Allow emergency 15-minute unlock during curfew")
        bypass_layout.addWidget(self.curfew_emerg_cb)

        phrase_form = QFormLayout()
        self.emergency_phrase_input = QLineEdit()
        self.emergency_phrase_input.setPlaceholderText(DEFAULT_PHRASE)
        phrase_form.addRow("Confirmation phrase:", self.emergency_phrase_input)
        bypass_layout.addLayout(phrase_form)
        layout.addWidget(bypass_box)

        # 4. Autostart
        sys_box = QGroupBox("Desktop Autostart")
        sys_layout = QVBoxLayout(sys_box)
        self.autostart_cb = QCheckBox("Start Focus-Guard tray applet on login")
        self.autostart_cb.setChecked(is_autostart_enabled())
        self.autostart_cb.toggled.connect(set_autostart_enabled)
        sys_layout.addWidget(self.autostart_cb)
        layout.addWidget(sys_box)

        layout.addStretch()

        # Signal wiring
        self.boot_enabled_cb.toggled.connect(self._update_enabled_states)
        self.curfew_enabled_cb.toggled.connect(self._update_enabled_states)
        self.curfew_emerg_cb.toggled.connect(self._update_enabled_states)
        self.curfew_start_time.timeChanged.connect(self._update_curfew_summary)
        self.curfew_end_time.timeChanged.connect(self._update_curfew_summary)

        for sig in (
            self.boot_enabled_cb.toggled,
            self.boot_duration_spin.valueChanged,
            self.curfew_enabled_cb.toggled,
            self.curfew_start_time.timeChanged,
            self.curfew_end_time.timeChanged,
            self.bypasses_enabled_cb.toggled,
            self.curfew_emerg_cb.toggled,
            self.emergency_phrase_input.textChanged,
        ):
            sig.connect(lambda *_: self.rules_changed.emit())

        self._update_enabled_states()
        self._update_curfew_summary()

    def _update_enabled_states(self):
        self.boot_duration_spin.setEnabled(self.boot_enabled_cb.isChecked())
        curfew_on = self.curfew_enabled_cb.isChecked()
        self.curfew_start_time.setEnabled(curfew_on)
        self.curfew_end_time.setEnabled(curfew_on)
        self.curfew_summary_lbl.setEnabled(curfew_on)
        self.curfew_emerg_cb.setEnabled(curfew_on)
        self.emergency_phrase_input.setEnabled(curfew_on and self.curfew_emerg_cb.isChecked())

    def _update_curfew_summary(self):
        s = self.curfew_start_time.time()
        e = self.curfew_end_time.time()
        s_mins = s.hour() * 60 + s.minute()
        e_mins = e.hour() * 60 + e.minute()
        total = (e_mins - s_mins) if e_mins >= s_mins else (1440 - s_mins + e_mins)
        h, m = divmod(total, 60)
        dur = f"{h}h {m}m" if m else f"{h}h"
        self.curfew_summary_lbl.setText(f"Active from {s.toString('HH:mm')} to {e.toString('HH:mm')} ({dur})")

    def load_rules(self, config: Dict[str, Any]):
        self.initial_config = dict(config)
        widgets = (
            self.boot_enabled_cb,
            self.boot_duration_spin,
            self.curfew_enabled_cb,
            self.curfew_start_time,
            self.curfew_end_time,
            self.bypasses_enabled_cb,
            self.curfew_emerg_cb,
            self.emergency_phrase_input,
        )
        for w in widgets:
            w.blockSignals(True)

        boot = config.get("boot_cooldown", {})
        self.boot_enabled_cb.setChecked(boot.get("enabled", True))
        self.boot_duration_spin.setValue(boot.get("duration_minutes", 30))

        curfew = config.get("curfew", {})
        self.curfew_enabled_cb.setChecked(curfew.get("enabled", True))
        sh, sm = (int(x) for x in curfew.get("start_time", "23:15").split(":"))
        eh, em = (int(x) for x in curfew.get("end_time", "07:00").split(":"))
        self.curfew_start_time.setTime(QTime(sh, sm))
        self.curfew_end_time.setTime(QTime(eh, em))

        bypasses = config.get("bypasses", {})
        self.bypasses_enabled_cb.setChecked(bypasses.get("enabled", True))
        self.curfew_emerg_cb.setChecked(bypasses.get("allow_during_curfew", False))
        self.emergency_phrase_input.setText(bypasses.get("emergency_phrase", DEFAULT_PHRASE))

        for w in widgets:
            w.blockSignals(False)

        self._update_enabled_states()
        self._update_curfew_summary()

    def get_rules_dict(self) -> Dict[str, Any]:
        return {
            "boot_cooldown": {
                "enabled": self.boot_enabled_cb.isChecked(),
                "duration_minutes": self.boot_duration_spin.value(),
            },
            "curfew": {
                "enabled": self.curfew_enabled_cb.isChecked(),
                "start_time": self.curfew_start_time.time().toString("HH:mm"),
                "end_time": self.curfew_end_time.time().toString("HH:mm"),
            },
            "bypasses": {
                "enabled": self.bypasses_enabled_cb.isChecked(),
                "allow_during_curfew": self.curfew_emerg_cb.isChecked(),
                "emergency_phrase": self.emergency_phrase_input.text().strip() or DEFAULT_PHRASE,
            },
        }

    def has_unsaved_changes(self) -> bool:
        if not self.initial_config:
            return False
        cur = self.get_rules_dict()
        init_boot = self.initial_config.get("boot_cooldown", {})
        init_curfew = self.initial_config.get("curfew", {})
        init_byp = self.initial_config.get("bypasses", {})
        return (
            cur["boot_cooldown"]["enabled"] != init_boot.get("enabled", True)
            or cur["boot_cooldown"]["duration_minutes"] != init_boot.get("duration_minutes", 30)
            or cur["curfew"]["enabled"] != init_curfew.get("enabled", True)
            or cur["curfew"]["start_time"] != init_curfew.get("start_time", "23:15")
            or cur["curfew"]["end_time"] != init_curfew.get("end_time", "07:00")
            or cur["bypasses"]["enabled"] != init_byp.get("enabled", True)
            or cur["bypasses"]["allow_during_curfew"] != init_byp.get("allow_during_curfew", False)
            or cur["bypasses"]["emergency_phrase"] != init_byp.get("emergency_phrase", DEFAULT_PHRASE)
        )
