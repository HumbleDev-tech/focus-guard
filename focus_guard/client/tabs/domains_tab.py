"""
Focus-Guard Domains Tab Component
Handles adding, filtering, displaying, and removing blocked domains with friction protection.
"""
import re
from typing import List, Callable, Optional, Dict, Any

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QListWidget, QListWidgetItem, QAbstractItemView, QFrame
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QSize
from PyQt6.QtGui import QPalette

from focus_guard.client.utils import sanitize_domain
from focus_guard.client.dialogs import ConfirmDomainRemovalDialog
from focus_guard.client.icons import get_themed_icon, get_pixmap
from focus_guard.client.theme import get_theme_colors
from focus_guard.client.i18n import t


class DomainsTab(QWidget):
    """Component managing the Blocked Domains tab."""
    domains_changed = pyqtSignal(list)
    auto_save_requested = pyqtSignal(list, str)  # (domains, feedback_text)

    def __init__(self, get_protection_status_fn: Callable[[], Dict[str, Any]],
                 get_config_fn: Callable[[], Dict[str, Any]],
                 parent=None):
        super().__init__(parent)
        self.get_protection_status = get_protection_status_fn
        self.get_config = get_config_fn
        self.blocked_domains: List[str] = []

        self.setup_ui()

    def is_dark_mode(self) -> bool:
        win = self.window()
        if win and win is not self and hasattr(win, "is_dark_mode"):
            return win.is_dark_mode()
        if self.parent() and self.parent() is not self and hasattr(self.parent(), "is_dark_mode"):
            return self.parent().is_dark_mode()
        from PyQt6.QtCore import QSettings
        mode = QSettings("FocusGuard", "FocusGuardTray").value("theme_mode", "auto")
        if mode == "dark":
            return True
        elif mode == "light":
            return False
        bg = self.palette().color(QPalette.ColorRole.Window)
        return bg.lightness() < 128

    def update_icons(self, is_dark: bool | None = None):
        if is_dark is None:
            is_dark = self.is_dark_mode()
        self._item_domain_map = None
        self._last_rendered_theme = None
        if hasattr(self, "add_btn"):
            self.add_btn.setIcon(get_themed_icon("plus", is_dark, role="white", size=14))
        if hasattr(self, "domains_list") and self.blocked_domains:
            self.render_domains_list()

    def retranslate_ui(self):
        """Refreshes all texts when language changes dynamically."""
        self._item_domain_map = None
        self._last_rendered_theme = None
        if hasattr(self, "domain_input"):
            self.domain_input.setPlaceholderText(t("domains.input_placeholder"))
        if hasattr(self, "add_btn"):
            self.add_btn.setText(t("domains.btn_add"))
        if hasattr(self, "search_input"):
            self.search_input.setPlaceholderText(t("domains.search_placeholder"))
        self.render_domains_list()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        # 1. Direct Input Row
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self.domain_input = QLineEdit()
        self.domain_input.setPlaceholderText(t("domains.input_placeholder"))
        self.domain_input.returnPressed.connect(self.on_add_domain_clicked)
        self.domain_input.textChanged.connect(self.on_domain_input_changed)
        top_row.addWidget(self.domain_input)

        self.add_btn = QPushButton(t("domains.btn_add"))
        self.add_btn.setObjectName("primaryBtn")
        self.add_btn.setIcon(get_themed_icon("plus", self.is_dark_mode(), role="white", size=14))
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self.on_add_domain_clicked)
        top_row.addWidget(self.add_btn)
        layout.addLayout(top_row)

        # Live preview chip
        self.domain_preview_lbl = QLabel("")
        self.domain_preview_lbl.setStyleSheet("font-size: 11px; font-weight: 600; padding-left: 2px;")
        layout.addWidget(self.domain_preview_lbl)

        # 2. Header with counter, search filter and inline auto-save feedback
        count_row = QHBoxLayout()
        count_row.setSpacing(10)
        self.domains_count_lbl = QLabel(t("domains.header_title"))
        self.domains_count_lbl.setObjectName("fieldLabel")
        count_row.addWidget(self.domains_count_lbl)

        count_row.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(t("domains.search_placeholder"))
        self.search_input.setFixedWidth(170)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(150)
        self._search_timer.timeout.connect(self.render_domains_list)
        self.search_input.textChanged.connect(self._search_timer.start)
        count_row.addWidget(self.search_input)

        self.domain_auto_feedback_lbl = QLabel("")
        self.domain_auto_feedback_lbl.setStyleSheet("font-size: 11px; font-weight: 600;")
        count_row.addWidget(self.domain_auto_feedback_lbl)
        layout.addLayout(count_row)

        # 3. Clean List with Fluid Rows
        self.domains_list = QListWidget()
        self.domains_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.domains_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.domains_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.domains_list)

    def set_domains(self, domains: List[str]):
        self.blocked_domains = list(domains)
        self.render_domains_list()

    def get_domains(self) -> List[str]:
        return list(self.blocked_domains)

    def focus_domain_input(self):
        self.domain_input.setFocus()
        self.domain_input.selectAll()

    def focus_search_or_domain_input(self):
        if len(self.blocked_domains) > 5:
            self.search_input.setFocus()
            self.search_input.selectAll()
        else:
            self.focus_domain_input()

    def on_domain_input_changed(self, text: str):
        raw = text.strip()
        if not raw:
            self.domain_preview_lbl.setText("")
            return

        tokens = [t_item for t_item in re.split(r"[,;\s]+", raw) if t_item]
        if not tokens:
            self.domain_preview_lbl.setText("")
            return

        is_dark = self.is_dark_mode()
        c = get_theme_colors(is_dark)
        valid_tokens = [sanitize_domain(t_item) for t_item in tokens if sanitize_domain(t_item)]
        if len(valid_tokens) > 1:
            self.domain_preview_lbl.setStyleSheet(f"font-size: 11px; color: {c['accent_blue']}; font-weight: 600;")
            self.domain_preview_lbl.setText(t("domains.preview_batch", count=len(valid_tokens)))
            return

        clean = valid_tokens[0] if valid_tokens else sanitize_domain(tokens[0])
        if clean:
            if clean in self.blocked_domains:
                self.domain_preview_lbl.setStyleSheet(f"font-size: 11px; color: {c['warning']}; font-weight: 600;")
                self.domain_preview_lbl.setText(t("domains.preview_already_exists", domain=clean))
            else:
                self.domain_preview_lbl.setStyleSheet(f"font-size: 11px; color: {c['accent_blue']}; font-weight: 600;")
                self.domain_preview_lbl.setText(t("domains.preview_will_block", domain=clean))
        else:
            self.domain_preview_lbl.setStyleSheet(f"font-size: 11px; color: {c['danger']}; font-weight: 600;")
            self.domain_preview_lbl.setText(t("domains.preview_invalid"))

    def _rebuild_domains_list(self):
        """Builds all list widget items once."""
        self.domains_list.clear()
        self._item_domain_map = {}
        total_cnt = len(self.blocked_domains)
        is_dark = self.is_dark_mode()
        self._last_rendered_theme = is_dark
        c = get_theme_colors(is_dark)
        hover_bg = "#161B22" if is_dark else "#F6F8FA"
        sep_color = c["border_subtle"]
        accent_blue = c["accent_blue"]
        text_color = c["text_primary"]
        muted_color = c["text_secondary"]

        if total_cnt == 0:
            item = QListWidgetItem()
            empty_box = QFrame()
            empty_layout = QVBoxLayout(empty_box)
            empty_layout.setContentsMargins(20, 36, 20, 36)
            empty_layout.setSpacing(6)
            empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

            title = QLabel(t("domains.empty_title"))
            title.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {text_color}; background: transparent; border: none;")
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(title)

            sub = QLabel(t("domains.empty_desc"))
            sub.setStyleSheet(f"font-size: 11.5px; color: {muted_color}; background: transparent; border: none;")
            sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(sub)

            item.setSizeHint(empty_box.sizeHint())
            self.domains_list.addItem(item)
            self.domains_list.setItemWidget(item, empty_box)
            self._no_matches_item = None
            return

        # Pre-create the no-matches item (hidden by default)
        no_match = QListWidgetItem()
        lbl = QLabel(t("domains.search_no_matches"))
        lbl.setStyleSheet(f"font-size: 11.5px; color: {muted_color}; padding: 20px; background: transparent;")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        no_match.setSizeHint(QSize(0, 44))
        no_match.setHidden(True)
        self.domains_list.addItem(no_match)
        self.domains_list.setItemWidget(no_match, lbl)
        self._no_matches_item = no_match

        row_style = f"""
            QFrame {{
                background-color: transparent;
                border-bottom: 1px solid {sep_color};
                border-radius: 6px;
                border-left: 3px solid transparent;
            }}
            QFrame:hover {{
                background-color: {hover_bg};
                border-left: 3px solid {accent_blue};
            }}
        """
        pill_style = f"""
            font-family: ui-monospace, SFMono-Regular, "JetBrains Mono", monospace;
            font-size: 10px;
            font-weight: 600;
            color: {muted_color};
            background-color: {'rgba(110, 118, 129, 0.12)' if is_dark else 'rgba(175, 184, 193, 0.15)'};
            border: 1px solid {c['border_color']};
            border-radius: 4px;
            padding: 2px 8px;
        """

        for domain in sorted(self.blocked_domains):
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, domain)
            row = QFrame()
            row.setStyleSheet(row_style)

            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(12, 5, 12, 5)
            row_layout.setSpacing(10)

            icon_lbl = QLabel()
            icon_lbl.setPixmap(get_pixmap("globe", color=accent_blue, size=14))
            icon_lbl.setStyleSheet("border: none; background: transparent;")
            row_layout.addWidget(icon_lbl)

            name_lbl = QLabel(domain)
            name_lbl.setStyleSheet(f"font-weight: 600; font-size: 13px; border: none; background: transparent; color: {text_color};")
            row_layout.addWidget(name_lbl)

            row_layout.addStretch()

            status_pill = QLabel(t("domains.pill_routing"))
            status_pill.setStyleSheet(pill_style)
            status_pill.setToolTip(t("domains.pill_routing_tooltip"))
            row_layout.addWidget(status_pill)

            del_btn = QPushButton()
            del_btn.setIcon(get_themed_icon("trash-2", is_dark, role="secondary", active_role="white", size=14))
            del_btn.setToolTip(t("domains.btn_remove_tooltip", domain=domain))
            del_btn.setObjectName("removeBtn")
            del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            del_btn.clicked.connect(lambda _, d=domain: self.on_remove_domain(d))
            row_layout.addWidget(del_btn)

            item.setSizeHint(QSize(0, 46))
            self.domains_list.addItem(item)
            self.domains_list.setItemWidget(item, row)
            self._item_domain_map[domain] = item

    def render_domains_list(self):
        total_cnt = len(self.blocked_domains)
        filter_text = self.search_input.text().strip().lower() if hasattr(self, "search_input") else ""

        if hasattr(self, "search_input"):
            self.search_input.setEnabled(total_cnt > 0)
            self.search_input.setPlaceholderText(t("domains.search_empty") if total_cnt == 0 else t("domains.search_placeholder"))

        # Rebuild full widget tree only when domain list content or theme has changed
        is_dark = self.is_dark_mode()
        current_cached = getattr(self, "_item_domain_map", None)
        last_theme = getattr(self, "_last_rendered_theme", None)
        if current_cached is None or set(current_cached.keys()) != set(self.blocked_domains) or last_theme != is_dark:
            self._rebuild_domains_list()

        if total_cnt == 0:
            self.domains_count_lbl.setText(t("domains.header_count", count=0))
            return

        visible_count = 0
        for i in range(self.domains_list.count()):
            item = self.domains_list.item(i)
            domain = item.data(Qt.ItemDataRole.UserRole)
            if domain is not None:
                matches = (not filter_text) or (filter_text in domain.lower())
                item.setHidden(not matches)
                if matches:
                    visible_count += 1

        no_match_item = getattr(self, "_no_matches_item", None)
        if no_match_item is not None:
            no_match_item.setHidden(visible_count > 0 or not filter_text)

        if filter_text:
            self.domains_count_lbl.setText(t("domains.header_filtered", filtered=visible_count, total=total_cnt))
        else:
            self.domains_count_lbl.setText(t("domains.header_count", count=total_cnt))


    def on_add_domain_clicked(self):
        raw = self.domain_input.text()
        tokens = [t_item for t_item in re.split(r"[,;\s]+", raw) if t_item]
        if not tokens:
            return

        cleaned_list: List[str] = []
        for tok in tokens:
            dom = sanitize_domain(tok)
            if dom and dom not in cleaned_list:
                cleaned_list.append(dom)

        c = get_theme_colors(self.is_dark_mode())
        if not cleaned_list:
            self.domain_auto_feedback_lbl.setStyleSheet(f"font-size: 11px; color: {c['danger']}; font-weight: 600;")
            self.domain_auto_feedback_lbl.setText(t("domains.feedback_invalid"))
            QTimer.singleShot(2500, lambda: self.domain_auto_feedback_lbl.setText(""))
            return

        new_domains = [d for d in cleaned_list if d not in self.blocked_domains]
        if not new_domains:
            self.domain_auto_feedback_lbl.setStyleSheet(f"font-size: 11px; color: {c['warning']}; font-weight: 600;")
            self.domain_auto_feedback_lbl.setText(t("domains.feedback_exists"))
            QTimer.singleShot(2500, lambda: self.domain_auto_feedback_lbl.setText(""))
            return

        self.blocked_domains.extend(new_domains)
        self.domain_input.clear()
        self.render_domains_list()

        # Emit auto save request
        if len(new_domains) == 1:
            feedback_msg = t("domains.feedback_added", domain=new_domains[0])
        else:
            feedback_msg = t("domains.feedback_batch_added", count=len(new_domains))

        self.auto_save_requested.emit(self.blocked_domains, feedback_msg)
        self.domains_changed.emit(self.blocked_domains)

    def on_remove_domain(self, domain: str):
        if domain not in self.blocked_domains:
            return

        # Check if active protection is running
        status_res = self.get_protection_status()
        is_blocking = status_res.get("is_blocking", False) if status_res.get("status") == "ok" else False
        reason_type = status_res.get("reason", "")
        if reason_type == "CURFEW":
            reason_msg = t("dash.status_curfew")
        elif reason_type == "BOOT_COOLDOWN":
            reason_msg = t("dash.status_boot")
        elif reason_type == "MANUAL_LOCK":
            reason_msg = t("dash.status_focus")
        elif reason_type == "SELECTIVE_LOCK":
            reason_msg = t("dash.status_selective")
        else:
            reason_msg = t("domains.active_block")

        if is_blocking:
            raw_cfg = self.get_config()
            cfg = raw_cfg.get("config", raw_cfg) if isinstance(raw_cfg, dict) else {}
            phrase = cfg.get("bypasses", {}).get("emergency_phrase", "necesito desbloqueo de emergencia")
            dlg = ConfirmDomainRemovalDialog(domain=domain, reason_str=reason_msg, phrase=phrase, parent=self)
            dlg.exec()
            if not dlg.confirmed:
                return

        self.blocked_domains.remove(domain)
        self.render_domains_list()
        self.auto_save_requested.emit(self.blocked_domains, t("domains.feedback_removed", domain=domain))
        self.domains_changed.emit(self.blocked_domains)

    def set_feedback_message(self, text: str, is_success: bool = True):
        c = get_theme_colors(self.is_dark_mode())
        color = c["success"] if is_success else c["danger"]
        self.domain_auto_feedback_lbl.setStyleSheet(f"font-size: 11px; color: {color}; font-weight: 600;")
        self.domain_auto_feedback_lbl.setText(text)
        QTimer.singleShot(3000, lambda: self.domain_auto_feedback_lbl.setText(""))
