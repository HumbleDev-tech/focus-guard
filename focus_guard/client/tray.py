"""
PyQt6 System Tray Applet for Focus-Guard.
State-specific icons, Pomodoro sessions, and bug-free submenus.
"""
import os
import sys
import logging
from typing import Dict, Any, Optional

from PyQt6.QtWidgets import (
    QSystemTrayIcon, QMenu, QMessageBox, QApplication, QDialog
)
from PyQt6.QtGui import QIcon, QAction, QFont, QPalette
from PyQt6.QtCore import QTimer, Qt

from focus_guard.client.ipc_client import FocusIPCClient, IPCStatusPoller
from focus_guard.client.settings_dialog import SettingsDialog, EmergencyPromptDialog, AboutDialog
from focus_guard.client.icons import get_themed_icon
from focus_guard.client.theme import get_theme_stylesheet
from focus_guard.client.i18n import t

logger = logging.getLogger("focus-guard.client.tray")


class FocusTrayApplet(QSystemTrayIcon):
    def __init__(self, ipc_client: FocusIPCClient, resource_dir: str, parent=None):
        super().__init__(parent)
        self.ipc = ipc_client
        self.resource_dir = resource_dir
        self.settings_dialog: Optional[SettingsDialog] = None

        # Load state-specific icons
        self.icon_active = QIcon(os.path.join(resource_dir, "icon-active.svg"))     # Blue Focus Shield (Manual Focus / Pomodoro)
        self.icon_selective = QIcon(os.path.join(resource_dir, "icon-selective.svg")) # Indigo Sliders Shield (Selective Lock)
        self.icon_curfew = QIcon(os.path.join(resource_dir, "icon-curfew.svg"))     # Purple Night Shield (Toque de Queda)
        self.icon_boot = QIcon(os.path.join(resource_dir, "icon-boot.svg"))         # Cyan Lightning Shield (Boot Focus)
        self.icon_bypass = QIcon(os.path.join(resource_dir, "icon-bypass.svg"))     # Amber Pause Shield (Descanso)
        self.icon_idle = QIcon(os.path.join(resource_dir, "icon-idle.svg"))         # Green Open Shield (Modo Libre)
        self.icon_offline = QIcon(os.path.join(resource_dir, "icon-offline.svg"))   # Gray Shield (Offline)

        self.setIcon(self.icon_offline)
        self.setToolTip(t("tray.connecting"))

        self.last_state: Optional[str] = None
        self.last_reason: Optional[str] = None
        self.last_is_blocking: Optional[bool] = None
        self.curfew_warned: bool = False

        self.menu = QMenu()
        self.update_theme()
        self.setContextMenu(self.menu)

        self.activated.connect(self.on_tray_activated)

        # Non-blocking async status poller running in background thread
        self.poller = IPCStatusPoller(self.ipc, interval_ms=2000, parent=None)
        self.poller.status_updated.connect(self.apply_status)
        self.poller.start()

        self.refresh_status()

    def __del__(self):
        if hasattr(self, "poller"):
            try:
                self.poller.stop()
            except Exception:
                pass

    def update_theme(self, is_dark: Optional[bool] = None):
        """Refreshes tray context menu stylesheet and icon tints according to current theme."""
        if is_dark is None:
            try:
                from PyQt6.QtCore import QSettings
                mode = QSettings("FocusGuard", "FocusGuardTray").value("theme_mode", "auto")
                if mode == "dark":
                    is_dark = True
                elif mode == "light":
                    is_dark = False
                else:
                    app = QApplication.instance()
                    is_dark = app.palette().color(QPalette.ColorRole.Window).lightness() < 128 if app else True
            except Exception:
                is_dark = True

        self.menu.setStyleSheet(get_theme_stylesheet(is_dark=is_dark, resource_dir=self.resource_dir))
        self.setup_menu(is_dark=is_dark)

    def setup_menu(self, is_dark: Optional[bool] = None):
        """Constructs the clean, minimalist system tray context menu with vector icons."""
        if is_dark is None:
            try:
                from PyQt6.QtCore import QSettings
                mode = QSettings("FocusGuard", "FocusGuardTray").value("theme_mode", "auto")
                if mode == "dark":
                    is_dark = True
                elif mode == "light":
                    is_dark = False
                else:
                    app = QApplication.instance()
                    is_dark = app.palette().color(QPalette.ColorRole.Window).lightness() < 128 if app else True
            except Exception:
                is_dark = True

        self.menu.clear()

        # 1. Header State Label
        self.status_action = QAction(t("tray.verifying"), self.menu)
        font = self.status_action.font()
        font.setBold(True)
        self.status_action.setFont(font)
        self.status_action.setEnabled(False)
        self.menu.addAction(self.status_action)

        # 2. Time Remaining / Target Label
        self.detail_action = QAction("", self.menu)
        self.detail_action.setEnabled(False)
        self.menu.addAction(self.detail_action)

        self.menu.addSeparator()

        # 3. Settings / Dashboard Action
        self.settings_action = QAction(t("tray.panel"), self.menu)
        self.settings_action.setIcon(get_themed_icon("settings", is_dark=is_dark, size=16))
        self.settings_action.triggered.connect(self.show_settings_dialog)
        self.menu.addAction(self.settings_action)

        self.menu.addSeparator()

        # 4. Focus Sessions (Pomodoro & Indefinite) Submenu
        self.focus_menu = self.menu.addMenu(t("tray.focus_session"))
        self.focus_menu.setIcon(get_themed_icon("timer", is_dark=is_dark, size=16))
        
        self.focus_25_action = QAction(t("tray.focus_25"), self.focus_menu)
        self.focus_25_action.setIcon(get_themed_icon("timer", is_dark=is_dark, size=16))
        self.focus_25_action.triggered.connect(lambda: self.on_start_focus_session(25))
        self.focus_menu.addAction(self.focus_25_action)

        self.focus_50_action = QAction(t("tray.focus_50"), self.focus_menu)
        self.focus_50_action.setIcon(get_themed_icon("zap", is_dark=is_dark, size=16))
        self.focus_50_action.triggered.connect(lambda: self.on_start_focus_session(50))
        self.focus_menu.addAction(self.focus_50_action)

        self.focus_indef_action = QAction(t("tray.focus_indef"), self.focus_menu)
        self.focus_indef_action.setIcon(get_themed_icon("lock", is_dark=is_dark, size=16))
        self.focus_indef_action.triggered.connect(lambda: self.on_start_focus_session(0))
        self.focus_menu.addAction(self.focus_indef_action)

        # 5. Standard Bypass Submenu
        self.bypass_menu = self.menu.addMenu(t("tray.pause_menu"))
        self.bypass_menu.setIcon(get_themed_icon("coffee", is_dark=is_dark, size=16))
        
        self.bypass_15_action = QAction(t("tray.pause_15"), self.bypass_menu)
        self.bypass_15_action.setIcon(get_themed_icon("coffee", is_dark=is_dark, size=16))
        self.bypass_15_action.triggered.connect(lambda: self.on_bypass_clicked(15))
        self.bypass_menu.addAction(self.bypass_15_action)

        self.bypass_30_action = QAction(t("tray.pause_30"), self.bypass_menu)
        self.bypass_30_action.setIcon(get_themed_icon("coffee", is_dark=is_dark, size=16))
        self.bypass_30_action.triggered.connect(lambda: self.on_bypass_clicked(30))
        self.bypass_menu.addAction(self.bypass_30_action)

        self.bypass_45_action = QAction(t("tray.pause_45"), self.bypass_menu)
        self.bypass_45_action.setIcon(get_themed_icon("coffee", is_dark=is_dark, size=16))
        self.bypass_45_action.triggered.connect(lambda: self.on_bypass_clicked(45))
        self.bypass_menu.addAction(self.bypass_45_action)

        self.bypass_menu.addSeparator()
        self.cancel_bypass_action = QAction(t("tray.pause_end"), self.bypass_menu)
        self.cancel_bypass_action.setIcon(get_themed_icon("unlock", is_dark=is_dark, size=16))
        self.cancel_bypass_action.triggered.connect(self.on_cancel_bypass_clicked)
        self.bypass_menu.addAction(self.cancel_bypass_action)

        # 6. Emergency Bypass (for Curfew)
        self.emergency_action = QAction(t("tray.emergency_unlock"), self.menu)
        self.emergency_action.setIcon(get_themed_icon("shield-alert", is_dark=is_dark, role="danger", size=16))
        self.emergency_action.triggered.connect(self.on_emergency_bypass_clicked)
        self.emergency_action.setVisible(False)
        self.menu.addAction(self.emergency_action)

        # 7. Unlock Action
        self.unlock_action = QAction(t("tray.unlock_sites"), self.menu)
        self.unlock_action.setIcon(get_themed_icon("unlock", is_dark=is_dark, size=16))
        self.unlock_action.triggered.connect(self.on_unlock_clicked)
        self.menu.addAction(self.unlock_action)

        self.cancel_selective_action = QAction(t("tray.end_selective"), self.menu)
        self.cancel_selective_action.setIcon(get_themed_icon("unlock", is_dark=is_dark, size=16))
        self.cancel_selective_action.triggered.connect(self.on_cancel_selective_clicked)
        self.cancel_selective_action.setVisible(False)
        self.menu.addAction(self.cancel_selective_action)

        self.cancel_emergency_action = QAction(t("tray.end_emergency"), self.menu)
        self.cancel_emergency_action.setIcon(get_themed_icon("unlock", is_dark=is_dark, size=16))
        self.cancel_emergency_action.triggered.connect(self.on_cancel_bypass_clicked)
        self.cancel_emergency_action.setVisible(False)
        self.menu.addAction(self.cancel_emergency_action)

        self.menu.addSeparator()

        # 8. Information Action
        self.info_action = QAction(t("tray.about"), self.menu)
        self.info_action.setIcon(get_themed_icon("info", is_dark=is_dark, size=16))
        self.info_action.triggered.connect(self.show_info_dialog)
        self.menu.addAction(self.info_action)

        self.menu.addSeparator()

        # 10. Quit Action
        self.quit_action = QAction(t("tray.quit"), self.menu)
        self.quit_action.setIcon(get_themed_icon("power", is_dark=is_dark, size=16))
        self.quit_action.triggered.connect(self.quit_app)
        self.menu.addAction(self.quit_action)

    def quit_app(self):
        """Stops background threads and exits application."""
        if hasattr(self, "poller"):
            self.poller.stop()
        app = QApplication.instance()
        if app:
            app.quit()

    def on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason):
        """Opens settings when tray icon is clicked."""
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_settings_dialog()

    def show_settings_dialog(self):
        """Displays or brings forward the settings window."""
        if not self.settings_dialog or not self.settings_dialog.isVisible():
            self.settings_dialog = SettingsDialog(
                ipc_client=self.ipc,
                resource_dir=self.resource_dir
            )
            self.settings_dialog.config_saved.connect(self.refresh_status)
            self.settings_dialog.theme_changed.connect(lambda _: self.update_theme())
            self.settings_dialog.language_changed.connect(lambda _: (self.setup_menu(), self.refresh_status()))
            self.settings_dialog.show()
        else:
            self.settings_dialog.raise_()
            self.settings_dialog.activateWindow()

    def _format_remaining_time(self, seconds: int) -> str:
        """Formats remaining seconds into a clean string."""
        if seconds <= 0:
            return ""
        hours = seconds // 3600
        mins = (seconds % 3600) // 60
        secs = seconds % 60
        if hours > 0:
            return f"{hours}h {mins}m {secs}s"
        elif mins > 0:
            return f"{mins}m {secs}s"
        else:
            return f"{secs}s"

    def refresh_status(self):
        """Triggers asynchronous poller and performs immediate local update."""
        if hasattr(self, "poller"):
            self.poller.trigger_now()
        try:
            res = self.ipc.get_status()
            self.apply_status(res)
        except Exception as e:
            logger.debug(f"Direct status refresh error: {e}")

    def apply_status(self, res: Dict[str, Any]):
        """Updates UI and notifications based on status dictionary."""
        if res.get("status") != "ok":
            self.setIcon(self.icon_offline)
            self.setToolTip(t("tray.offline_tooltip"))
            self.status_action.setText(t("tray.offline_status"))
            self.detail_action.setText(t("tray.offline_detail"))
            self.detail_action.setVisible(True)
            self.focus_menu.menuAction().setVisible(False)
            self.bypass_menu.menuAction().setVisible(False)
            self.unlock_action.setVisible(False)
            self.cancel_selective_action.setVisible(False)
            self.emergency_action.setVisible(False)
            self.last_state = "OFFLINE"
            self.last_reason = None
            self.last_is_blocking = None
            if hasattr(self, "poller"):
                self.poller.set_interval(3000)
            return

        state = res.get("state", "UNLOCKED")
        reason = res.get("reason", "FREE_TIME")
        remaining = res.get("remaining_seconds", 0)

        # Adaptive polling rate: 5s when idle/free, 1s when active countdown is ticking
        if hasattr(self, "poller"):
            if state == "UNLOCKED" and remaining == 0:
                self.poller.set_interval(5000)
            else:
                self.poller.set_interval(1000 if remaining > 0 else 2000)

        target_time = res.get("target_time_str", "")
        message = res.get("message", "")
        is_blocking = res.get("is_blocking", False)
        is_selective = res.get("is_selective", False)
        selective_domains = res.get("selective_domains", [])
        bypasses_enabled = res.get("bypasses_enabled", True)
        in_curfew = res.get("in_curfew", False)
        curfew_warn = res.get("curfew_warning", False)
        curfew_warn_secs = res.get("curfew_warning_seconds", 0)
        time_str = self._format_remaining_time(remaining)

        # 1. Handle Curfew Warning Notification (10 mins before)
        if curfew_warn and not self.curfew_warned:
            mins_left = max(1, curfew_warn_secs // 60)
            self.showMessage(
                t("tray.notify_curfew_warn_title"),
                t("tray.notify_curfew_warn_msg", mins=mins_left),
                QSystemTrayIcon.MessageIcon.Warning,
                5000
            )
            self.curfew_warned = True
        elif not curfew_warn:
            self.curfew_warned = False

        # 2. Handle State Transition Notifications
        if self.last_reason is not None and self.last_reason != reason:
            if self.last_reason == "BOOT_COOLDOWN" and reason == "FREE_TIME":
                self.showMessage(
                    t("tray.notify_boot_end_title"),
                    t("tray.notify_boot_end_msg"),
                    QSystemTrayIcon.MessageIcon.Information,
                    4000
                )
            elif self.last_reason == "CURFEW" and reason == "FREE_TIME":
                self.showMessage(
                    t("tray.notify_curfew_end_title"),
                    t("tray.notify_curfew_end_msg"),
                    QSystemTrayIcon.MessageIcon.Information,
                    4000
                )
            elif self.last_reason in ("USER_BYPASS", "EMERGENCY_BYPASS") and is_blocking:
                self.showMessage(
                    t("tray.notify_break_end_title"),
                    t("tray.notify_break_end_msg"),
                    QSystemTrayIcon.MessageIcon.Warning,
                    4000
                )
            elif reason == "CURFEW":
                self.showMessage(
                    t("tray.notify_curfew_start_title"),
                    t("tray.notify_curfew_start_msg", time=target_time or "07:00"),
                    QSystemTrayIcon.MessageIcon.Warning,
                    5000
                )
            elif self.last_reason == "MANUAL_LOCK" and reason == "FREE_TIME":
                self.showMessage(
                    t("tray.notify_focus_end_title"),
                    t("tray.notify_focus_end_msg"),
                    QSystemTrayIcon.MessageIcon.Information,
                    5000
                )
            elif self.last_reason == "SELECTIVE_LOCK" and reason == "FREE_TIME":
                self.showMessage(
                    t("tray.notify_selective_end_title"),
                    t("tray.notify_selective_end_msg"),
                    QSystemTrayIcon.MessageIcon.Information,
                    5000
                )

        self.last_state = state
        self.last_reason = reason
        self.last_is_blocking = is_blocking

        # 3. State-Specific Icon & Rich Formatted Tooltip
        domains_num = res.get("domains_count", 0)
        can_bypass_curfew = res.get("can_bypass", False)
        active_txt = t("tray.active_fallback")
        if state == "LOCKED":
            if reason == "CURFEW":
                self.setIcon(self.icon_curfew)
                tooltip_txt = t("tray.tooltip_curfew", time=target_time or "07:00", remaining=time_str or active_txt, count=domains_num)
            elif reason == "BOOT_COOLDOWN":
                self.setIcon(self.icon_boot)
                tooltip_txt = t("tray.tooltip_boot", time=target_time, remaining=time_str or active_txt, count=domains_num)
            elif reason == "SELECTIVE_LOCK":
                self.setIcon(self.icon_selective)
                tooltip_txt = t("tray.tooltip_selective", count=len(selective_domains), time=target_time, remaining=time_str or active_txt)
            else:
                self.setIcon(self.icon_active)
                tooltip_txt = t("tray.tooltip_manual", remaining=time_str or active_txt, count=domains_num)
        elif state == "BYPASS":
            self.setIcon(self.icon_bypass)
            tooltip_txt = t("tray.tooltip_bypass", remaining=time_str or active_txt)
        else:
            self.setIcon(self.icon_idle)
            tooltip_txt = t("tray.tooltip_idle", count=domains_num)

        self.setToolTip(tooltip_txt)

        # 4. Context-Aware Menu Items
        if state == "LOCKED":
            self.focus_menu.menuAction().setVisible(False)
            self.cancel_emergency_action.setVisible(False)
            if reason == "CURFEW":
                self.status_action.setText(t("tray.menu_status_curfew"))
                self.bypass_menu.menuAction().setVisible(False)
                self.emergency_action.setVisible(can_bypass_curfew)
                self.unlock_action.setVisible(False)
                self.cancel_selective_action.setVisible(False)
            elif reason == "BOOT_COOLDOWN":
                self.status_action.setText(t("tray.menu_status_boot"))
                self.bypass_menu.menuAction().setVisible(bypasses_enabled)
                self.bypass_menu.setEnabled(bypasses_enabled)
                self.emergency_action.setVisible(False)
                self.unlock_action.setVisible(False)
                self.cancel_selective_action.setVisible(False)
            elif reason == "SELECTIVE_LOCK":
                self.status_action.setText(t("tray.menu_status_selective", count=len(selective_domains)))
                self.bypass_menu.menuAction().setVisible(bypasses_enabled)
                self.bypass_menu.setEnabled(bypasses_enabled)
                self.emergency_action.setVisible(False)
                self.unlock_action.setVisible(False)
                self.cancel_selective_action.setVisible(True)
            else:
                self.status_action.setText(t("tray.menu_status_manual"))
                self.bypass_menu.menuAction().setVisible(bypasses_enabled)
                self.bypass_menu.setEnabled(bypasses_enabled)
                self.emergency_action.setVisible(False)
                self.unlock_action.setVisible(True)
                self.unlock_action.setEnabled(True)
                self.cancel_selective_action.setVisible(False)

        elif state == "BYPASS":
            self.focus_menu.menuAction().setVisible(False)
            if reason == "EMERGENCY_BYPASS":
                self.status_action.setText(t("tray.menu_status_emergency"))
                self.bypass_menu.menuAction().setVisible(False)
                self.cancel_emergency_action.setVisible(True)
            else:
                self.status_action.setText(t("tray.menu_status_bypass"))
                self.bypass_menu.menuAction().setVisible(True)
                self.bypass_menu.setEnabled(True)
                self.cancel_emergency_action.setVisible(False)
            self.emergency_action.setVisible(False)
            self.unlock_action.setVisible(False)
            self.cancel_selective_action.setVisible(False)

        else:
            self.status_action.setText(t("tray.menu_status_free"))
            self.focus_menu.menuAction().setVisible(True)
            self.bypass_menu.menuAction().setVisible(False)
            self.emergency_action.setVisible(False)
            self.unlock_action.setVisible(False)
            self.cancel_selective_action.setVisible(False)
            self.cancel_emergency_action.setVisible(False)


        # Detail text
        if target_time and time_str:
            self.detail_action.setText(t("tray.menu_until_time", target=target_time, time=time_str))
            self.detail_action.setVisible(True)
        elif time_str:
            self.detail_action.setText(time_str)
            self.detail_action.setVisible(True)
        elif message:
            # Map daemon message if reason is known to prevent raw Spanish leaking into English mode
            if reason == "CURFEW":
                self.detail_action.setText(t("dash.status_curfew"))
            elif reason == "BOOT_COOLDOWN":
                self.detail_action.setText(t("dash.status_boot"))
            elif reason == "MANUAL_LOCK":
                self.detail_action.setText(t("dash.status_focus"))
            elif reason == "SELECTIVE_LOCK":
                self.detail_action.setText(t("dash.status_selective"))
            elif reason == "FREE_TIME":
                self.detail_action.setText(t("dash.status_free"))
            else:
                self.detail_action.setText(message)
            self.detail_action.setVisible(True)
        else:
            self.detail_action.setVisible(False)

        self.cancel_bypass_action.setEnabled(state == "BYPASS")

    def on_start_focus_session(self, minutes: int):
        """Starts a focus session."""
        self.ipc.lock_now(duration_minutes=minutes)
        if minutes > 0:
            self.showMessage(
                t("tray.notify_focus_started_title"),
                t("tray.notify_focus_started_msg", minutes=minutes),
                QSystemTrayIcon.MessageIcon.Information,
                3000
            )
        else:
            self.showMessage(
                t("tray.notify_focus_indef_title"),
                t("tray.notify_focus_indef_msg"),
                QSystemTrayIcon.MessageIcon.Information,
                3000
            )
        self.refresh_status()

    def on_bypass_clicked(self, minutes: int):
        """Handler for requesting standard bypass."""
        res = self.ipc.request_bypass(minutes)
        if res.get("status") == "ok":
            self.showMessage(
                t("tray.notify_break_started_title"),
                t("tray.notify_break_started_msg", minutes=minutes),
                QSystemTrayIcon.MessageIcon.Information,
                3000
            )
        else:
            err_msg = res.get("message") or res.get("error") or t("tray.notify_break_denied_fallback")
            self.showMessage(t("tray.notify_break_denied_title"), err_msg, QSystemTrayIcon.MessageIcon.Warning, 4000)
        self.refresh_status()

    def on_emergency_bypass_clicked(self):
        """Opens anti-impulse confirmation dialog for emergency bypass during curfew."""
        cfg_res = self.ipc.send_command({"action": "get_config"})
        config = cfg_res.get("config", {})
        phrase = config.get("bypasses", {}).get("emergency_phrase", "necesito desbloqueo de emergencia")

        dialog = EmergencyPromptDialog(phrase=phrase)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.confirmed:
            res = self.ipc.request_emergency_bypass(15)
            if res.get("status") == "ok":
                self.showMessage(
                    t("tray.notify_emergency_started_title"),
                    t("tray.notify_emergency_started_msg"),
                    QSystemTrayIcon.MessageIcon.Warning,
                    4000
                )
            else:
                self.showMessage(t("tray.notify_error_title"), res.get("message") or t("tray.notify_emergency_failed_fallback"), QSystemTrayIcon.MessageIcon.Critical, 3000)
        self.refresh_status()

    def on_cancel_bypass_clicked(self):
        """Handler for cancelling bypass."""
        self.ipc.cancel_bypass()
        self.refresh_status()

    def on_unlock_clicked(self):
        """Handler for manual unlock."""
        res = self.ipc.unlock_now()
        if res.get("status") != "ok":
            err_msg = res.get("message") or res.get("error") or t("tray.notify_unlock_denied_fallback")
            self.showMessage(t("tray.notify_unlock_denied_title"), err_msg, QSystemTrayIcon.MessageIcon.Warning, 3000)
        else:
            self.last_reason = "MANUAL_UNLOCKED"
        self.refresh_status()

    def on_cancel_selective_clicked(self):
        """Handler for cancelling selective lock."""
        res = self.ipc.cancel_selective_lock()
        if res.get("status") != "ok":
            err_msg = res.get("message") or res.get("error") or t("tray.notify_selective_cancel_failed")
            self.showMessage(t("tray.notify_error_title"), err_msg, QSystemTrayIcon.MessageIcon.Warning, 3000)
        self.refresh_status()


    def show_info_dialog(self):
        """Displays the sleek custom About dialog."""
        cfg_res = self.ipc.send_command({"action": "get_config"})
        config = cfg_res.get("config", {})
        dialog = AboutDialog(resource_dir=self.resource_dir, config=config)
        dialog.exec()
