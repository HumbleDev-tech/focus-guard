"""PyQt6 System Tray Applet for Focus-Guard (native Qt/KDE Breeze)."""

import os
import logging
from typing import Dict, Any, Optional

from PyQt6.QtWidgets import QSystemTrayIcon, QMenu, QApplication, QDialog
from PyQt6.QtGui import QIcon, QAction

from focus_guard.client.ipc_client import FocusIPCClient, IPCStatusPoller
from focus_guard.client.settings_dialog import SettingsDialog
from focus_guard.client.dialogs import EmergencyPromptDialog, AboutDialog
from focus_guard.client.utils import format_human_time

logger = logging.getLogger("focus-guard.client.tray")


class FocusTrayApplet(QSystemTrayIcon):
    def __init__(self, ipc_client: FocusIPCClient, resource_dir: str, parent=None):
        super().__init__(parent)
        self.ipc = ipc_client
        self.resource_dir = resource_dir
        self.settings_dialog: Optional[SettingsDialog] = None

        self.icon_active = QIcon(os.path.join(resource_dir, "icon-active.svg"))
        self.icon_selective = QIcon(os.path.join(resource_dir, "icon-selective.svg"))
        self.icon_curfew = QIcon(os.path.join(resource_dir, "icon-curfew.svg"))
        self.icon_boot = QIcon(os.path.join(resource_dir, "icon-boot.svg"))
        self.icon_bypass = QIcon(os.path.join(resource_dir, "icon-bypass.svg"))
        self.icon_idle = QIcon(os.path.join(resource_dir, "icon-idle.svg"))
        self.icon_offline = QIcon(os.path.join(resource_dir, "icon-offline.svg"))

        self.setIcon(self.icon_offline)
        self.setToolTip("Focus-Guard — Connecting...")

        self.last_reason: Optional[str] = None
        self.curfew_warned: bool = False

        self.menu = QMenu()
        self._build_menu()
        self.setContextMenu(self.menu)
        self.activated.connect(self.on_tray_activated)

        self.poller = IPCStatusPoller(self.ipc, interval_ms=2000, parent=None)
        self.poller.status_updated.connect(self.apply_status)
        self.poller.start()

    def __del__(self):
        if hasattr(self, "poller"):
            try:
                self.poller.stop()
            except Exception:
                pass

    def _build_menu(self):
        self.status_action = QAction("Checking status...", self.menu)
        font = self.status_action.font()
        font.setBold(True)
        self.status_action.setFont(font)
        self.status_action.setEnabled(False)
        self.menu.addAction(self.status_action)

        self.detail_action = QAction("", self.menu)
        self.detail_action.setEnabled(False)
        self.menu.addAction(self.detail_action)
        self.menu.addSeparator()

        self.settings_action = QAction(QIcon.fromTheme("configure"), "Open Control Panel", self.menu)
        self.settings_action.triggered.connect(self.show_settings_dialog)
        self.menu.addAction(self.settings_action)
        self.menu.addSeparator()

        # Focus sessions submenu
        self.focus_menu = self.menu.addMenu(QIcon.fromTheme("chronometer"), "Start Focus Session")
        for label, mins in [("25 min (Pomodoro)", 25), ("50 min (Deep Work)", 50), ("Indefinite Lock", 0)]:
            act = QAction(label, self.focus_menu)
            act.triggered.connect(lambda _, m=mins: self.on_start_focus_session(m))
            self.focus_menu.addAction(act)

        # Breaks submenu
        self.bypass_menu = self.menu.addMenu(QIcon.fromTheme("media-playback-pause"), "Take a Break")
        for mins in (15, 30, 45):
            act = QAction(f"{mins} min", self.bypass_menu)
            act.triggered.connect(lambda _, m=mins: self.on_bypass_clicked(m))
            self.bypass_menu.addAction(act)
        self.bypass_menu.addSeparator()
        self.cancel_bypass_action = QAction(QIcon.fromTheme("object-locked"), "End Break Now", self.bypass_menu)
        self.cancel_bypass_action.triggered.connect(self.on_cancel_bypass_clicked)
        self.bypass_menu.addAction(self.cancel_bypass_action)

        self.emergency_action = QAction(QIcon.fromTheme("security-low"), "Emergency Unlock (15 min)...", self.menu)
        self.emergency_action.triggered.connect(self.on_emergency_bypass_clicked)
        self.emergency_action.setVisible(False)
        self.menu.addAction(self.emergency_action)

        self.unlock_action = QAction(QIcon.fromTheme("object-unlocked"), "Unlock Sites", self.menu)
        self.unlock_action.triggered.connect(self.on_unlock_clicked)
        self.menu.addAction(self.unlock_action)

        self.cancel_selective_action = QAction(QIcon.fromTheme("process-stop"), "Stop Selective Lock", self.menu)
        self.cancel_selective_action.triggered.connect(self.on_cancel_selective_clicked)
        self.cancel_selective_action.setVisible(False)
        self.menu.addAction(self.cancel_selective_action)

        self.cancel_emergency_action = QAction(QIcon.fromTheme("object-locked"), "End Emergency Unlock", self.menu)
        self.cancel_emergency_action.triggered.connect(self.on_cancel_bypass_clicked)
        self.cancel_emergency_action.setVisible(False)
        self.menu.addAction(self.cancel_emergency_action)

        self.menu.addSeparator()
        info_action = QAction(QIcon.fromTheme("help-about"), "About Focus-Guard", self.menu)
        info_action.triggered.connect(self.show_info_dialog)
        self.menu.addAction(info_action)

        self.menu.addSeparator()
        quit_action = QAction(QIcon.fromTheme("application-exit"), "Quit Tray", self.menu)
        quit_action.triggered.connect(self.quit_app)
        self.menu.addAction(quit_action)

    def quit_app(self):
        if hasattr(self, "poller"):
            self.poller.stop()
        app = QApplication.instance()
        if app:
            app.quit()

    def on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_settings_dialog()

    def show_settings_dialog(self):
        if not self.settings_dialog or not self.settings_dialog.isVisible():
            self.settings_dialog = SettingsDialog(
                ipc_client=self.ipc,
                resource_dir=self.resource_dir,
                poller=self.poller,
            )
            self.settings_dialog.config_saved.connect(self.refresh_status)
            self.settings_dialog.show()
        else:
            self.settings_dialog.raise_()
            self.settings_dialog.activateWindow()

    def refresh_status(self):
        if hasattr(self, "poller"):
            self.poller.trigger_now()

    def apply_status(self, res: Dict[str, Any]):
        if res.get("status") != "ok":
            self.setIcon(self.icon_offline)
            self.setToolTip("Focus-Guard — Daemon offline")
            self.status_action.setText("Daemon Offline")
            self.detail_action.setText("Start focus-guard.service")
            self.detail_action.setVisible(True)
            self.focus_menu.menuAction().setVisible(False)
            self.bypass_menu.menuAction().setVisible(False)
            self.unlock_action.setVisible(False)
            self.cancel_selective_action.setVisible(False)
            self.cancel_emergency_action.setVisible(False)
            self.emergency_action.setVisible(False)
            self.last_reason = None
            if hasattr(self, "poller"):
                self.poller.set_interval(3000)
            return

        state = res.get("state", "UNLOCKED")
        reason = res.get("reason", "FREE_TIME")
        remaining = res.get("remaining_seconds", 0)
        target = res.get("target_time_str", "")
        is_blocking = res.get("is_blocking", False)
        sel_domains = res.get("selective_domains", [])
        bypasses_enabled = res.get("bypasses_enabled", True)
        curfew_warn = res.get("curfew_warning", False)
        curfew_warn_secs = res.get("curfew_warning_seconds", 0)
        domains_count = res.get("domains_count", 0)
        time_str = format_human_time(remaining) if remaining > 0 else ""

        if hasattr(self, "poller"):
            if state == "UNLOCKED" and remaining == 0:
                self.poller.set_interval(5000)
            else:
                self.poller.set_interval(1000 if remaining > 0 else 2000)

        # Curfew warning notification
        if curfew_warn and not self.curfew_warned:
            mins = max(1, curfew_warn_secs // 60)
            self.showMessage("Night Curfew Soon", f"Blocking starts in {mins} min.", QSystemTrayIcon.MessageIcon.Warning, 5000)
            self.curfew_warned = True
        elif not curfew_warn:
            self.curfew_warned = False

        # Transition notifications
        if self.last_reason is not None and self.last_reason != reason:
            if reason == "CURFEW":
                self.showMessage("Night Curfew Active", f"Sites blocked until {target or '07:00'}.", QSystemTrayIcon.MessageIcon.Warning, 5000)
            elif self.last_reason in ("USER_BYPASS", "EMERGENCY_BYPASS") and is_blocking:
                self.showMessage("Break Ended", "Focus protection has resumed.", QSystemTrayIcon.MessageIcon.Warning, 4000)
            elif self.last_reason == "BOOT_COOLDOWN" and reason == "FREE_TIME":
                self.showMessage("Boot Cooldown Ended", "Sites are now unlocked.", QSystemTrayIcon.MessageIcon.Information, 4000)
            elif self.last_reason == "CURFEW" and reason == "FREE_TIME":
                self.showMessage("Night Curfew Ended", "Sites are now unlocked.", QSystemTrayIcon.MessageIcon.Information, 4000)
            elif self.last_reason == "MANUAL_LOCK" and reason == "FREE_TIME":
                self.showMessage("Focus Session Complete", "Sites are now unlocked.", QSystemTrayIcon.MessageIcon.Information, 5000)
            elif self.last_reason == "SELECTIVE_LOCK" and reason == "FREE_TIME":
                self.showMessage("Selective Lock Ended", "Selected sites are now unlocked.", QSystemTrayIcon.MessageIcon.Information, 5000)

        self.last_reason = reason

        # Icon, tooltip, and menu visibility
        self.focus_menu.menuAction().setVisible(False)
        self.bypass_menu.menuAction().setVisible(False)
        self.emergency_action.setVisible(False)
        self.unlock_action.setVisible(False)
        self.cancel_selective_action.setVisible(False)
        self.cancel_emergency_action.setVisible(False)

        if state == "LOCKED":
            if reason == "CURFEW":
                self.setIcon(self.icon_curfew)
                self.status_action.setText("Night Curfew")
                self.setToolTip(f"Focus-Guard — Night curfew until {target or '07:00'} ({time_str or 'active'})")
                self.emergency_action.setVisible(res.get("can_bypass", False))
            elif reason == "BOOT_COOLDOWN":
                self.setIcon(self.icon_boot)
                self.status_action.setText("Boot Cooldown")
                self.setToolTip(f"Focus-Guard — Boot cooldown ({time_str or 'active'}, {domains_count} sites)")
                self.bypass_menu.menuAction().setVisible(bypasses_enabled)
            elif reason == "SELECTIVE_LOCK":
                self.setIcon(self.icon_selective)
                self.status_action.setText(f"Selective Lock ({len(sel_domains)} sites)")
                self.setToolTip(f"Focus-Guard — Selective lock ({len(sel_domains)} sites, {time_str or 'indefinite'})")
                self.bypass_menu.menuAction().setVisible(bypasses_enabled)
                self.cancel_selective_action.setVisible(True)
            else:
                self.setIcon(self.icon_active)
                self.status_action.setText("Focus Active")
                self.setToolTip(f"Focus-Guard — Focus active ({time_str or 'indefinite'}, {domains_count} sites)")
                self.bypass_menu.menuAction().setVisible(bypasses_enabled)
                self.unlock_action.setVisible(True)
        elif state == "BYPASS":
            self.setIcon(self.icon_bypass)
            if reason == "EMERGENCY_BYPASS":
                self.status_action.setText("Emergency Unlock")
                self.cancel_emergency_action.setVisible(True)
            else:
                self.status_action.setText("Break Active")
                self.bypass_menu.menuAction().setVisible(True)
            self.setToolTip(f"Focus-Guard — Break active ({time_str or 'active'})")
        else:
            self.setIcon(self.icon_idle)
            self.status_action.setText("Free Time")
            self.setToolTip(f"Focus-Guard — Free time ({domains_count} sites configured)")
            self.focus_menu.menuAction().setVisible(True)

        if target and time_str:
            self.detail_action.setText(f"Until {target} ({time_str} left)")
            self.detail_action.setVisible(True)
        elif time_str:
            self.detail_action.setText(f"{time_str} left")
            self.detail_action.setVisible(True)
        elif res.get("message"):
            self.detail_action.setText(res["message"])
            self.detail_action.setVisible(True)
        else:
            self.detail_action.setVisible(False)

        self.cancel_bypass_action.setEnabled(state == "BYPASS")

    def on_start_focus_session(self, minutes: int):
        res = self.ipc.lock_now(duration_minutes=minutes)
        if res.get("status") != "ok":
            self.showMessage("Error", res.get("message") or res.get("error") or "Failed to start focus.", QSystemTrayIcon.MessageIcon.Critical, 3000)
        elif minutes > 0:
            self.showMessage("Focus Started", f"Blocking sites for {minutes} min.", QSystemTrayIcon.MessageIcon.Information, 3000)
        else:
            self.showMessage("Focus Started", "Indefinite focus lock enabled.", QSystemTrayIcon.MessageIcon.Information, 3000)
        self.refresh_status()

    def on_bypass_clicked(self, minutes: int):
        res = self.ipc.request_bypass(minutes)
        if res.get("status") == "ok":
            self.showMessage("Break Started", f"Sites unlocked for {minutes} min.", QSystemTrayIcon.MessageIcon.Information, 3000)
        else:
            self.showMessage("Break Denied", res.get("message") or res.get("error") or "Break not allowed.", QSystemTrayIcon.MessageIcon.Warning, 4000)
        self.refresh_status()

    def on_emergency_bypass_clicked(self):
        cfg_res = self.ipc.get_config()
        phrase = cfg_res.get("config", {}).get("bypasses", {}).get("emergency_phrase", "i need an emergency unlock")
        dlg = EmergencyPromptDialog(phrase=phrase)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.confirmed:
            res = self.ipc.request_emergency_bypass(15, phrase=phrase)
            if res.get("status") == "ok":
                self.showMessage("Emergency Unlock", "15-minute unlock granted.", QSystemTrayIcon.MessageIcon.Warning, 4000)
            else:
                self.showMessage("Error", res.get("message") or res.get("error") or "Unlock denied.", QSystemTrayIcon.MessageIcon.Critical, 3000)
        self.refresh_status()

    def on_cancel_bypass_clicked(self):
        res = self.ipc.cancel_bypass()
        if res.get("status") != "ok":
            self.showMessage("Error", res.get("message") or res.get("error") or "Failed to end break.", QSystemTrayIcon.MessageIcon.Warning, 3000)
        self.refresh_status()

    def on_unlock_clicked(self):
        res = self.ipc.unlock_now()
        if res.get("status") != "ok":
            self.showMessage("Unlock Denied", res.get("message") or res.get("error") or "Cannot unlock right now.", QSystemTrayIcon.MessageIcon.Warning, 3000)
        else:
            self.last_reason = "MANUAL_UNLOCKED"
        self.refresh_status()

    def on_cancel_selective_clicked(self):
        res = self.ipc.cancel_selective_lock()
        if res.get("status") != "ok":
            self.showMessage("Error", res.get("message") or res.get("error") or "Failed to stop selective lock.", QSystemTrayIcon.MessageIcon.Warning, 3000)
        self.refresh_status()

    def show_info_dialog(self):
        cfg_res = self.ipc.get_config()
        dlg = AboutDialog(resource_dir=self.resource_dir, config=cfg_res.get("config", {}))
        dlg.exec()
