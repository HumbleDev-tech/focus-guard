"""Focus-Guard Domains Tab (native Qt/KDE Breeze)."""

import re
from typing import List, Callable, Dict, Any

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QListWidget, QListWidgetItem, QAbstractItemView
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon

from focus_guard.client.utils import sanitize_domain
from focus_guard.client.dialogs import ConfirmDomainRemovalDialog


class DomainsTab(QWidget):
    """Manages adding, filtering, and removing blocked domains."""

    domains_changed = pyqtSignal(list)
    auto_save_requested = pyqtSignal(list, str)

    def __init__(
        self,
        get_protection_status_fn: Callable[[], Dict[str, Any]],
        get_config_fn: Callable[[], Dict[str, Any]],
        parent=None,
    ):
        super().__init__(parent)
        self.get_protection_status = get_protection_status_fn
        self.get_config = get_config_fn
        self.blocked_domains: List[str] = []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        add_row = QHBoxLayout()
        self.domain_input = QLineEdit()
        self.domain_input.setPlaceholderText("Add domain(s), e.g. youtube.com, reddit.com")
        self.domain_input.returnPressed.connect(self.on_add_domain_clicked)
        self.domain_input.textChanged.connect(self._update_preview)
        add_row.addWidget(self.domain_input)

        self.add_btn = QPushButton(QIcon.fromTheme("list-add"), "Add")
        self.add_btn.clicked.connect(self.on_add_domain_clicked)
        add_row.addWidget(self.add_btn)
        layout.addLayout(add_row)

        self.preview_lbl = QLabel("")
        layout.addWidget(self.preview_lbl)

        filter_row = QHBoxLayout()
        self.count_lbl = QLabel("Blocked Sites (0)")
        filter_row.addWidget(self.count_lbl)
        filter_row.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter sites...")
        self.search_input.setMaximumWidth(220)
        self.search_input.textChanged.connect(self.render_domains_list)
        filter_row.addWidget(self.search_input)
        layout.addLayout(filter_row)

        self.domains_list = QListWidget()
        self.domains_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        layout.addWidget(self.domains_list)

        bottom_row = QHBoxLayout()
        self.feedback_lbl = QLabel("")
        bottom_row.addWidget(self.feedback_lbl)
        bottom_row.addStretch()

        self.remove_btn = QPushButton(QIcon.fromTheme("edit-delete"), "Remove Selected")
        self.remove_btn.setEnabled(False)
        self.remove_btn.clicked.connect(self._on_remove_selected)
        bottom_row.addWidget(self.remove_btn)
        layout.addLayout(bottom_row)

        self.domains_list.currentItemChanged.connect(
            lambda cur, _: self.remove_btn.setEnabled(cur is not None)
        )
        self.domains_list.itemDoubleClicked.connect(
            lambda item: self.on_remove_domain(item.data(Qt.ItemDataRole.UserRole))
        )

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

    def _update_preview(self, text: str):
        tokens = [tok for tok in re.split(r"[,;\s]+", text.strip()) if tok]
        if not tokens:
            self.preview_lbl.setText("")
            return
        valid = [d for tok in tokens if (d := sanitize_domain(tok))]
        if len(valid) > 1:
            self.preview_lbl.setText(f"{len(valid)} valid domains ready to add")
        elif len(valid) == 1:
            if valid[0] in self.blocked_domains:
                self.preview_lbl.setText(f"Already blocked: {valid[0]}")
            else:
                self.preview_lbl.setText(f"Will block: {valid[0]}")
        else:
            self.preview_lbl.setText("Invalid domain format")

    def render_domains_list(self):
        query = self.search_input.text().strip().lower()
        self.domains_list.clear()
        self.search_input.setEnabled(bool(self.blocked_domains))

        visible = 0
        for domain in sorted(self.blocked_domains):
            if query and query not in domain.lower():
                continue
            item = QListWidgetItem(QIcon.fromTheme("network-workgroup"), domain)
            item.setData(Qt.ItemDataRole.UserRole, domain)
            self.domains_list.addItem(item)
            visible += 1

        total = len(self.blocked_domains)
        if query:
            self.count_lbl.setText(f"Blocked Sites ({visible} of {total})")
        else:
            self.count_lbl.setText(f"Blocked Sites ({total})")
        self.remove_btn.setEnabled(False)

    def on_add_domain_clicked(self):
        tokens = [tok for tok in re.split(r"[,;\s]+", self.domain_input.text()) if tok]
        if not tokens:
            return

        cleaned: List[str] = []
        for tok in tokens:
            dom = sanitize_domain(tok)
            if dom and dom not in cleaned:
                cleaned.append(dom)

        if not cleaned:
            self.set_feedback_message("Invalid domain format")
            return

        new_domains = [d for d in cleaned if d not in self.blocked_domains]
        if not new_domains:
            self.set_feedback_message("Domain(s) already in the list")
            return

        self.blocked_domains.extend(new_domains)
        self.domain_input.clear()
        self.render_domains_list()

        msg = (
            f"Added '{new_domains[0]}'"
            if len(new_domains) == 1
            else f"Added {len(new_domains)} domains"
        )
        self.auto_save_requested.emit(self.blocked_domains, msg)
        self.domains_changed.emit(self.blocked_domains)

    def _on_remove_selected(self):
        item = self.domains_list.currentItem()
        if item is not None:
            self.on_remove_domain(item.data(Qt.ItemDataRole.UserRole))

    def on_remove_domain(self, domain: str):
        if domain not in self.blocked_domains:
            return

        status_res = self.get_protection_status()
        is_blocking = status_res.get("is_blocking", False) if status_res.get("status") == "ok" else False
        if is_blocking:
            reason_map = {
                "CURFEW": "Night curfew",
                "BOOT_COOLDOWN": "Boot cooldown",
                "MANUAL_LOCK": "Manual focus session",
                "SELECTIVE_LOCK": "Selective lock",
            }
            reason_msg = reason_map.get(status_res.get("reason", ""), "Active block")
            raw_cfg = self.get_config()
            cfg = raw_cfg.get("config", raw_cfg) if isinstance(raw_cfg, dict) else {}
            phrase = cfg.get("bypasses", {}).get("emergency_phrase", "i need an emergency unlock")
            dlg = ConfirmDomainRemovalDialog(domain=domain, reason_str=reason_msg, phrase=phrase, parent=self)
            dlg.exec()
            if not dlg.confirmed:
                return

        self.blocked_domains.remove(domain)
        self.render_domains_list()
        self.auto_save_requested.emit(self.blocked_domains, f"Removed '{domain}'")
        self.domains_changed.emit(self.blocked_domains)

    def set_feedback_message(self, text: str, is_success: bool = True):
        prefix = "" if is_success else "Error: "
        self.feedback_lbl.setText(f"{prefix}{text}" if text and not text.startswith("Error:") else text)
        QTimer.singleShot(3000, lambda: self.feedback_lbl.setText(""))
