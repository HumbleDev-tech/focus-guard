"""Focus-Guard Settings & Control Window (native Qt/KDE Breeze)."""

import os
from typing import Dict, Any, List, Optional

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTabWidget
)
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
from PyQt6.QtCore import QTimer, pyqtSignal, QSettings

from focus_guard.client.ipc_client import FocusIPCClient, IPCStatusPoller
from focus_guard.client.utils import format_human_time
from focus_guard.client.tabs import DashboardTab, DomainsTab, RulesTab, SelectiveTab
from focus_guard.client.dialogs import EmergencyPromptDialog, UnsavedChangesDialog


class SettingsDialog(QDialog):
    """Main control panel dialog using the native KDE/Breeze desktop theme."""

    config_saved = pyqtSignal()

    def __init__(
        self,
        ipc_client: FocusIPCClient,
        resource_dir: str,
        poller: Optional[IPCStatusPoller] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.ipc = ipc_client
        self.resource_dir = resource_dir
        self.config_data: Dict[str, Any] = {}
        self.blocked_domains: List[str] = []
        self._owns_poller = poller is None
        self._poller_connected = False

        self.setWindowTitle("Focus-Guard")
        self.setMinimumSize(620, 460)
        self._restore_geometry()

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Header
        header = QHBoxLayout()
        self.header_icon_lbl = QLabel()
        self._set_header_icon("icon-offline.svg")
        header.addWidget(self.header_icon_lbl)

        title = QLabel("Focus-Guard")
        tfont = title.font()
        tfont.setPointSize(tfont.pointSize() + 3)
        tfont.setBold(True)
        title.setFont(tfont)
        header.addWidget(title)
        header.addStretch()

        self.status_lbl = QLabel("Checking...")
        sfont = self.status_lbl.font()
        sfont.setBold(True)
        self.status_lbl.setFont(sfont)
        header.addWidget(self.status_lbl)
        layout.addLayout(header)

        # Tabs
        self.tabs = QTabWidget()
        self.domains_tab = DomainsTab(
            get_protection_status_fn=self.ipc.get_status,
            get_config_fn=self.ipc.get_config,
            parent=self,
        )
        self.selective_tab = SelectiveTab(parent=self)
        self.rules_tab = RulesTab(parent=self)
        self.dashboard_tab = DashboardTab(parent=self)

        self.tabs.addTab(self.domains_tab, QIcon.fromTheme("security-high"), "Blocked Sites")
        self.tabs.addTab(self.selective_tab, QIcon.fromTheme("view-list-details"), "Selective Lock")
        self.tabs.addTab(self.rules_tab, QIcon.fromTheme("preferences-system-time"), "Schedules & Rules")
        self.tabs.addTab(self.dashboard_tab, QIcon.fromTheme("utilities-system-monitor"), "Status & Control")
        layout.addWidget(self.tabs)

        # Bottom bar
        bottom = QHBoxLayout()
        self.save_feedback_lbl = QLabel("Synced with daemon")
        bottom.addWidget(self.save_feedback_lbl)
        bottom.addStretch()

        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.close)
        bottom.addWidget(self.close_btn)

        self.discard_btn = QPushButton(QIcon.fromTheme("edit-undo"), "Discard")
        self.discard_btn.setVisible(False)
        self.discard_btn.clicked.connect(self.on_discard_clicked)
        bottom.addWidget(self.discard_btn)

        self.save_btn = QPushButton(QIcon.fromTheme("document-save"), "Saved")
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self.on_save_clicked)
        bottom.addWidget(self.save_btn)
        layout.addLayout(bottom)

        self._connect_signals()
        self._setup_shortcuts()

        self.load_configuration()

        self.poller = poller if poller is not None else IPCStatusPoller(self.ipc, interval_ms=1500, parent=None)
        self._attach_poller()
        if self._owns_poller:
            self.poller.start()
        else:
            self.poller.trigger_now()

    def _set_header_icon(self, filename: str):
        path = os.path.join(self.resource_dir, filename)
        if os.path.exists(path):
            self.header_icon_lbl.setPixmap(QIcon(path).pixmap(28, 28))

    def _restore_geometry(self):
        saved = QSettings("FocusGuard", "FocusGuardTray").value("window_geometry")
        if saved:
            try:
                if self.restoreGeometry(saved):
                    return
            except Exception:
                pass
        self.resize(740, 560)

    def _save_geometry(self):
        try:
            QSettings("FocusGuard", "FocusGuardTray").setValue("window_geometry", self.saveGeometry())
        except Exception:
            pass

    def _connect_signals(self):
        self.domains_tab.domains_changed.connect(self.on_domains_changed)
        self.domains_tab.auto_save_requested.connect(self.on_domains_auto_save)

        self.selective_tab.start_lock_requested.connect(self.on_start_selective_lock)
        self.selective_tab.cancel_lock_requested.connect(self.on_cancel_selective_lock)
        self.selective_tab.domain_added.connect(self.on_selective_domain_added)

        self.rules_tab.rules_changed.connect(self.check_for_unsaved_changes)

        self.dashboard_tab.focus_session_requested.connect(self.start_focus_session)
        self.dashboard_tab.primary_action_clicked.connect(self.on_primary_action_clicked)
        self.dashboard_tab.secondary_action_clicked.connect(self.on_secondary_action_clicked)
        self.dashboard_tab.stop_focus_clicked.connect(self.on_stop_focus_clicked)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+S"), self, self.on_save_clicked)
        QShortcut(QKeySequence("Escape"), self, self.close)
        QShortcut(QKeySequence("Ctrl+1"), self, lambda: self.tabs.setCurrentIndex(0))
        QShortcut(QKeySequence("Ctrl+2"), self, lambda: self.tabs.setCurrentIndex(1))
        QShortcut(QKeySequence("Ctrl+3"), self, lambda: self.tabs.setCurrentIndex(2))
        QShortcut(QKeySequence("Ctrl+4"), self, lambda: self.tabs.setCurrentIndex(3))
        QShortcut(QKeySequence("Ctrl+N"), self, lambda: (self.tabs.setCurrentIndex(0), self.domains_tab.focus_domain_input()))
        QShortcut(QKeySequence("Ctrl+F"), self, lambda: (self.tabs.setCurrentIndex(0), self.domains_tab.focus_search_or_domain_input()))

    # ------------------------------------------------------------------
    # Domains & Selective actions
    # ------------------------------------------------------------------
    def on_domains_changed(self, domains: List[str]):
        self.blocked_domains = list(domains)
        self.selective_tab.set_domains(self.blocked_domains)
        self.refresh_live_status()

    def on_domains_auto_save(self, domains: List[str], feedback_msg: str):
        updated_config = dict(self.config_data)
        updated_config["blocked_domains"] = list(domains)
        res = self.ipc.save_config(updated_config)
        if res.get("status") == "ok":
            self.blocked_domains = list(domains)
            self.config_data = updated_config
            self.config_saved.emit()
            self.domains_tab.set_feedback_message(feedback_msg, is_success=True)
        else:
            self.blocked_domains = list(self.config_data.get("blocked_domains", []))
            self.domains_tab.set_domains(self.blocked_domains)
            self.domains_tab.set_feedback_message("Failed to sync with daemon", is_success=False)
        self.selective_tab.set_domains(self.blocked_domains)

    def on_selective_domain_added(self, domain: str):
        if domain not in self.blocked_domains:
            updated_domains = list(self.blocked_domains) + [domain]
            updated_config = dict(self.config_data)
            updated_config["blocked_domains"] = updated_domains
            res = self.ipc.save_config(updated_config)
            if res.get("status") == "ok":
                self.blocked_domains = updated_domains
                self.config_data = updated_config
                self.domains_tab.set_domains(self.blocked_domains)
                self.config_saved.emit()
            else:
                self.selective_tab.set_domains(self.blocked_domains)
                self.selective_tab.set_feedback("Failed to sync with daemon", is_success=False)

    def on_start_selective_lock(self, domains: List[str], duration_minutes: int):
        res = self.ipc.request_selective_lock(domains, duration_minutes)
        if res.get("status") == "ok":
            self.selective_tab.set_feedback(f"Selective lock started for {len(domains)} site(s).", is_success=True)
            self.refresh_live_status()
            self.config_saved.emit()
        else:
            err = res.get("message") or res.get("error") or "Failed to start selective lock."
            self.selective_tab.set_feedback(err, is_success=False)

    def on_cancel_selective_lock(self):
        res = self.ipc.cancel_selective_lock()
        if res.get("status") == "ok":
            self.selective_tab.set_feedback("Selective lock stopped.", is_success=True)
            self.refresh_live_status()
            self.config_saved.emit()
        else:
            err = res.get("message") or res.get("error") or "Failed to stop selective lock."
            self.selective_tab.set_feedback(err, is_success=False)

    # ------------------------------------------------------------------
    # Dashboard actions
    # ------------------------------------------------------------------
    def start_focus_session(self, minutes: int):
        res = self.ipc.lock_now(duration_minutes=minutes)
        if res.get("status") != "ok":
            self.dashboard_tab.show_feedback(res.get("message") or res.get("error") or "Failed to start focus.", is_error=True)
        elif minutes > 0:
            self.dashboard_tab.show_feedback(f"Focus session started for {minutes} min.")
        else:
            self.dashboard_tab.show_feedback("Indefinite focus lock enabled.")
        self.refresh_live_status()

    def on_primary_action_clicked(self):
        res = self.ipc.get_status()
        if res.get("status") != "ok":
            self.dashboard_tab.show_feedback(res.get("error") or "Daemon offline.", is_error=True)
            self.refresh_live_status()
            return

        state = res.get("state", "UNLOCKED")
        reason = res.get("reason", "FREE_TIME")
        action_res = None
        ok_msg = ""

        if state == "UNLOCKED":
            action_res = self.ipc.lock_now()
            ok_msg = "Focus lock enabled."
        elif state == "BYPASS":
            action_res = self.ipc.cancel_bypass()
            ok_msg = "Break ended. Protection resumed."
        elif reason == "MANUAL_LOCK":
            action_res = self.ipc.unlock_now()
            ok_msg = "Sites unlocked."

        if action_res is not None:
            if action_res.get("status") == "ok":
                self.dashboard_tab.show_feedback(ok_msg)
            else:
                self.dashboard_tab.show_feedback(action_res.get("message") or action_res.get("error") or "Action failed.", is_error=True)
        self.refresh_live_status()

    def on_secondary_action_clicked(self):
        res = self.ipc.get_status()
        if res.get("status") != "ok":
            self.dashboard_tab.show_feedback(res.get("error") or "Daemon offline.", is_error=True)
            self.refresh_live_status()
            return

        if res.get("in_curfew", False):
            cfg_res = self.ipc.get_config()
            saved_cfg = cfg_res.get("config", self.config_data) if cfg_res.get("status") == "ok" else self.config_data
            phrase = saved_cfg.get("bypasses", {}).get("emergency_phrase", "i need an emergency unlock")
            dlg = EmergencyPromptDialog(phrase=phrase, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted and dlg.confirmed:
                emerg_res = self.ipc.request_emergency_bypass(15, phrase=phrase)
                if emerg_res.get("status") == "ok":
                    self.dashboard_tab.show_feedback("Emergency 15-minute unlock granted.")
                else:
                    self.dashboard_tab.show_feedback(emerg_res.get("message") or emerg_res.get("error") or "Emergency unlock denied.", is_error=True)
        else:
            byp_res = self.ipc.request_bypass(15)
            if byp_res.get("status") == "ok":
                self.dashboard_tab.show_feedback("15-minute break started.")
            else:
                self.dashboard_tab.show_feedback(byp_res.get("message") or byp_res.get("error") or "Break denied.", is_error=True)
        self.refresh_live_status()

    def on_stop_focus_clicked(self):
        res_status = self.ipc.get_status()
        if res_status.get("status") != "ok":
            self.dashboard_tab.show_feedback(res_status.get("error") or "Daemon offline.", is_error=True)
            self.refresh_live_status()
            return
        res = self.ipc.cancel_selective_lock() if res_status.get("is_selective") else self.ipc.unlock_now()
        if res.get("status") == "ok":
            self.dashboard_tab.show_feedback("Session stopped.")
        else:
            self.dashboard_tab.show_feedback(res.get("message") or res.get("error") or "Could not stop session.", is_error=True)
        self.refresh_live_status()

    # ------------------------------------------------------------------
    # Config load / save
    # ------------------------------------------------------------------
    def load_configuration(self):
        res = self.ipc.get_config()
        if res.get("status") == "ok":
            self.config_data = res.get("config", {})
            self.blocked_domains = list(self.config_data.get("blocked_domains", []))
            self.domains_tab.set_domains(self.blocked_domains)
            self.selective_tab.set_domains(self.blocked_domains)
            self.rules_tab.load_rules(self.config_data)
            self.check_for_unsaved_changes()

    def on_save_clicked(self):
        rules = self.rules_tab.get_rules_dict()
        updated = dict(self.config_data)
        updated["blocked_domains"] = self.blocked_domains
        updated["curfew"] = rules["curfew"]
        updated["boot_cooldown"] = rules["boot_cooldown"]
        updated["bypasses"] = rules["bypasses"]

        res = self.ipc.save_config(updated)
        if res.get("status") == "ok":
            self.config_data = updated
            self.rules_tab.load_rules(self.config_data)
            self.config_saved.emit()
            self.check_for_unsaved_changes()
            self.save_feedback_lbl.setText("Rules saved and synced")
            QTimer.singleShot(3000, self.check_for_unsaved_changes)
        else:
            self.save_feedback_lbl.setText(f"Error: {res.get('error') or 'Failed to save rules'}")

    def on_discard_clicked(self):
        if not self.config_data:
            return
        self.rules_tab.load_rules(self.config_data)
        self.check_for_unsaved_changes()

    def has_unsaved_changes(self) -> bool:
        return self.rules_tab.has_unsaved_changes()

    def check_for_unsaved_changes(self):
        dirty = self.has_unsaved_changes()
        self.discard_btn.setVisible(dirty)
        self.save_btn.setEnabled(dirty)
        self.save_btn.setText("Save Rules" if dirty else "Saved")
        self.save_feedback_lbl.setText("Unsaved changes" if dirty else "Synced with daemon")

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def _confirm_close_if_dirty(self) -> bool:
        if not self.has_unsaved_changes():
            return True
        dlg = UnsavedChangesDialog(parent=self)
        dlg.exec()
        if dlg.action == "save":
            self.on_save_clicked()
            return True
        return dlg.action == "discard"

    def _attach_poller(self):
        if hasattr(self, "poller") and not self._poller_connected:
            self.poller.status_updated.connect(self.apply_live_status)
            self._poller_connected = True

    def _detach_poller(self):
        if hasattr(self, "poller") and self._poller_connected:
            try:
                self.poller.status_updated.disconnect(self.apply_live_status)
            except Exception:
                pass
            self._poller_connected = False

    def closeEvent(self, event):
        if not self._confirm_close_if_dirty():
            event.ignore()
            return
        self._save_geometry()
        self._detach_poller()
        if self._owns_poller:
            self.poller.stop()
        event.accept()

    def reject(self):
        if not self._confirm_close_if_dirty():
            return
        self._save_geometry()
        self._detach_poller()
        if self._owns_poller:
            self.poller.stop()
        super().reject()

    def showEvent(self, event):
        super().showEvent(event)
        self._attach_poller()
        if self._owns_poller and not self.poller.isRunning():
            self.poller.start()
        self.poller.trigger_now()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._detach_poller()
        if self._owns_poller:
            self.poller.stop()

    def __del__(self):
        self._detach_poller()
        if getattr(self, "_owns_poller", False) and hasattr(self, "poller"):
            try:
                self.poller.stop()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Live status
    # ------------------------------------------------------------------
    def refresh_live_status(self):
        if hasattr(self, "poller"):
            self.poller.trigger_now()

    def apply_live_status(self, res: Dict[str, Any]):
        if res.get("status") != "ok":
            self.status_lbl.setText("Offline")
            self._set_header_icon("icon-offline.svg")
            self.dashboard_tab.update_status(res, self.config_data, len(self.blocked_domains), False)
            return

        state = res.get("state", "UNLOCKED")
        reason = res.get("reason", "FREE_TIME")
        rem = res.get("remaining_seconds", 0)
        target = res.get("target_time_str", "")

        label_map = {
            "CURFEW": ("Night Curfew", "icon-curfew.svg"),
            "BOOT_COOLDOWN": ("Boot Cooldown", "icon-boot.svg"),
            "SELECTIVE_LOCK": ("Selective Lock", "icon-selective.svg"),
            "MANUAL_LOCK": ("Focus Active", "icon-active.svg"),
        }
        if state == "UNLOCKED":
            lbl, icon = "Free Time", "icon-idle.svg"
        elif state == "BYPASS":
            lbl, icon = "Break", "icon-bypass.svg"
        else:
            lbl, icon = label_map.get(reason, ("Focus Active", "icon-active.svg"))

        self.status_lbl.setText(lbl)
        self._set_header_icon(icon)

        curfew_emerg = self.config_data.get("bypasses", {}).get("allow_during_curfew", False)
        self.dashboard_tab.update_status(res, self.config_data, len(self.blocked_domains), curfew_emerg)
        self.selective_tab.update_active_status(
            is_selective=res.get("is_selective", False),
            remaining_sec=rem,
            selective_domains=res.get("selective_domains", []),
            target_time=target,
            human_time=format_human_time(rem),
            is_indefinite=res.get("is_indefinite", False),
            has_pending_selective=res.get("has_pending_selective", False),
        )
