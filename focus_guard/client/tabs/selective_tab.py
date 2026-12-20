"""Focus-Guard Selective Blocking Tab (native Qt/KDE Breeze)."""

import re
from datetime import datetime, timedelta
from typing import List, Set

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QListWidget, QListWidgetItem, QGroupBox, QSpinBox
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon

from focus_guard.client.utils import sanitize_domain


class SelectiveTab(QWidget):
    """Lets the user lock a chosen subset of domains temporarily or indefinitely."""

    start_lock_requested = pyqtSignal(list, int)  # (domains, minutes; 0 = indefinite)
    cancel_lock_requested = pyqtSignal()
    domain_added = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.blocked_domains: List[str] = []
        self.selected_domains: Set[str] = set()
        self.session_running = False
        self.is_active_selective = False
        self.is_indefinite_selective = False
        self.has_pending_selective = False
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Active / pending selective lock banner
        self.active_box = QGroupBox("Active Selective Lock")
        active_layout = QHBoxLayout(self.active_box)
        self.active_lbl = QLabel("")
        self.active_lbl.setWordWrap(True)
        active_layout.addWidget(self.active_lbl, stretch=1)

        self.cancel_btn = QPushButton(QIcon.fromTheme("process-stop"), "Stop Lock")
        self.cancel_btn.clicked.connect(self.cancel_lock_requested.emit)
        active_layout.addWidget(self.cancel_btn)
        self.active_box.setVisible(False)
        layout.addWidget(self.active_box)

        # Main split: sites checklist on the left, controls on the right
        split = QHBoxLayout()
        split.setSpacing(10)

        sites_box = QGroupBox("1. Choose Sites")
        sites_layout = QVBoxLayout(sites_box)

        add_row = QHBoxLayout()
        self.add_input = QLineEdit()
        self.add_input.setPlaceholderText("Quick add site(s)...")
        self.add_input.returnPressed.connect(self._on_add_clicked)
        add_row.addWidget(self.add_input)

        self.add_btn = QPushButton(QIcon.fromTheme("list-add"), "Add")
        self.add_btn.clicked.connect(self._on_add_clicked)
        add_row.addWidget(self.add_btn)
        sites_layout.addLayout(add_row)

        toolbar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter...")
        self.search_input.textChanged.connect(self.render_list)
        toolbar.addWidget(self.search_input, stretch=1)

        self.all_btn = QPushButton("All")
        self.all_btn.clicked.connect(self._select_all)
        toolbar.addWidget(self.all_btn)

        self.none_btn = QPushButton("None")
        self.none_btn.clicked.connect(self._select_none)
        toolbar.addWidget(self.none_btn)
        sites_layout.addLayout(toolbar)

        self.domains_list = QListWidget()
        self.domains_list.itemChanged.connect(self._on_item_changed)
        sites_layout.addWidget(self.domains_list, stretch=1)

        split.addWidget(sites_box, stretch=3)

        ctrl_box = QGroupBox("2. Lock Duration")
        ctrl_layout = QVBoxLayout(ctrl_box)
        ctrl_layout.setSpacing(10)

        self.count_lbl = QLabel("0 sites selected")
        ctrl_layout.addWidget(self.count_lbl)

        dur_row = QHBoxLayout()
        dur_row.addWidget(QLabel("Minutes:"))
        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(1, 1440)
        self.duration_spin.setSingleStep(5)
        self.duration_spin.setValue(25)
        self.duration_spin.valueChanged.connect(self._update_summary)
        dur_row.addWidget(self.duration_spin)
        dur_row.addStretch()
        ctrl_layout.addLayout(dur_row)

        self.start_timed_btn = QPushButton(QIcon.fromTheme("object-locked"), "Lock for 25 min")
        self.start_timed_btn.clicked.connect(self._on_start_timed)
        ctrl_layout.addWidget(self.start_timed_btn)

        indef_note = QLabel("Indefinite lock persists across restarts until you stop it.")
        indef_note.setWordWrap(True)
        ctrl_layout.addWidget(indef_note)

        self.start_indef_btn = QPushButton(QIcon.fromTheme("security-high"), "Lock Indefinitely")
        self.start_indef_btn.clicked.connect(self._on_start_indefinite)
        ctrl_layout.addWidget(self.start_indef_btn)

        self.summary_lbl = QLabel("")
        self.summary_lbl.setWordWrap(True)
        ctrl_layout.addWidget(self.summary_lbl)

        self.feedback_lbl = QLabel("")
        self.feedback_lbl.setWordWrap(True)
        ctrl_layout.addWidget(self.feedback_lbl)
        ctrl_layout.addStretch()

        split.addWidget(ctrl_box, stretch=2)
        layout.addLayout(split, stretch=1)
        self._update_summary()

    def set_domains(self, domains: List[str]):
        self.blocked_domains = list(domains)
        self.selected_domains.intersection_update(self.blocked_domains)
        self.render_list()

    def render_list(self):
        query = self.search_input.text().strip().lower()
        self.domains_list.blockSignals(True)
        self.domains_list.clear()
        for domain in sorted(self.blocked_domains):
            if query and query not in domain.lower():
                continue
            item = QListWidgetItem(domain)
            item.setData(Qt.ItemDataRole.UserRole, domain)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if domain in self.selected_domains else Qt.CheckState.Unchecked
            )
            self.domains_list.addItem(item)
        self.domains_list.blockSignals(False)
        self._update_summary()

    def _on_item_changed(self, item: QListWidgetItem):
        if self.session_running:
            return
        domain = item.data(Qt.ItemDataRole.UserRole)
        if item.checkState() == Qt.CheckState.Checked:
            self.selected_domains.add(domain)
        else:
            self.selected_domains.discard(domain)
        self._update_summary()

    def _select_all(self):
        query = self.search_input.text().strip().lower()
        for d in self.blocked_domains:
            if not query or query in d.lower():
                self.selected_domains.add(d)
        self.render_list()

    def _select_none(self):
        query = self.search_input.text().strip().lower()
        if query:
            for d in list(self.selected_domains):
                if query in d.lower():
                    self.selected_domains.discard(d)
        else:
            self.selected_domains.clear()
        self.render_list()

    def _on_add_clicked(self):
        tokens = [tok for tok in re.split(r"[,;\s]+", self.add_input.text()) if tok]
        cleaned = []
        for tok in tokens:
            dom = sanitize_domain(tok)
            if dom and dom not in cleaned:
                cleaned.append(dom)
        if not cleaned:
            self.set_feedback("Invalid domain format.", is_success=False)
            return

        self.add_input.clear()
        for dom in cleaned:
            self.selected_domains.add(dom)
            if dom not in self.blocked_domains:
                self.blocked_domains.append(dom)
                self.domain_added.emit(dom)
        self.render_list()
        self.set_feedback(f"Selected {len(cleaned)} site(s).", is_success=True)

    def _on_start_timed(self):
        if not self.selected_domains:
            self.set_feedback("Select at least one site.", is_success=False)
            return
        self.start_lock_requested.emit(sorted(self.selected_domains), self.duration_spin.value())

    def _on_start_indefinite(self):
        if not self.selected_domains:
            self.set_feedback("Select at least one site.", is_success=False)
            return
        self.start_lock_requested.emit(sorted(self.selected_domains), 0)

    def _update_summary(self):
        count = len(self.selected_domains)
        dur = self.duration_spin.value()
        plural = "site" if count == 1 else "sites"
        self.count_lbl.setText(f"{count} of {len(self.blocked_domains)} {plural} selected")
        self.start_timed_btn.setText(f"Lock for {dur} min")

        can_start = count > 0 and not self.session_running
        self.start_timed_btn.setEnabled(can_start)
        self.start_indef_btn.setEnabled(can_start)

        if self.session_running:
            self.summary_lbl.setText("Stop the active selective lock to edit the selection.")
        elif count == 0:
            self.summary_lbl.setText("Check one or more sites to start a selective lock.")
        else:
            until = (datetime.now() + timedelta(minutes=dur)).strftime("%H:%M")
            self.summary_lbl.setText(f"Timed lock would block {count} {plural} until {until}.")

    def update_active_status(
        self,
        is_selective: bool,
        remaining_sec: int,
        selective_domains: List[str] | None = None,
        target_time: str = "",
        human_time: str = "",
        is_indefinite: bool = False,
        has_pending_selective: bool = False,
    ):
        domains = selective_domains or []
        self.is_active_selective = is_selective
        self.is_indefinite_selective = (is_selective and is_indefinite) or has_pending_selective
        self.has_pending_selective = has_pending_selective
        self.session_running = bool(domains) and (is_selective or has_pending_selective)

        for widget in (
            self.domains_list,
            self.add_input,
            self.add_btn,
            self.search_input,
            self.all_btn,
            self.none_btn,
            self.duration_spin,
        ):
            widget.setEnabled(not self.session_running)

        if self.session_running:
            if set(domains) != self.selected_domains:
                self.selected_domains = set(domains)
                self.render_list()
            preview = ", ".join(domains[:5])
            if len(domains) > 5:
                preview += f" (+{len(domains) - 5} more)"
            if is_selective and is_indefinite:
                text = f"Indefinitely blocking {len(domains)} site(s): {preview}"
            elif is_selective:
                t_left = human_time or f"{remaining_sec}s"
                end = f" (until {target_time})" if target_time else ""
                text = f"Blocking {len(domains)} site(s) — {t_left} remaining{end}: {preview}"
            else:
                text = f"Indefinite lock pending for {len(domains)} site(s): {preview}"
            self.active_lbl.setText(text)
            self.active_box.setVisible(True)
        else:
            self.active_box.setVisible(False)

        self._update_summary()

    def set_feedback(self, text: str, is_success: bool = True):
        self.feedback_lbl.setText(text if is_success else f"Error: {text}")
        QTimer.singleShot(3500, lambda: self.feedback_lbl.setText(""))
