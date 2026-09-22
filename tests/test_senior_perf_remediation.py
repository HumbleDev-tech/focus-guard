"""
Unit tests covering the Senior Performance & Architecture remediations:
- Non-blocking IPC status polling in background thread (IPCStatusPoller)
- O(1) UniversalToolTipFilter widget hit testing without recursive tree search
- Non-destructive fast setHidden filtering in DomainsTab and SelectiveTab
- Daemon lock decoupling: status queries never block on hosts disk writes
- Fast linear hosts delimiter stripping without regex backtracking
"""
import os
import sys
import time
import json
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from PyQt6.QtWidgets import QApplication, QWidget, QPushButton, QVBoxLayout
from PyQt6.QtCore import Qt, QPoint, QEvent
from PyQt6.QtGui import QHelpEvent

from focus_guard.client.ipc_client import FocusIPCClient, IPCStatusPoller
from focus_guard.client.settings_dialog import UniversalToolTipFilter
from focus_guard.client.tabs.domains_tab import DomainsTab
from focus_guard.client.tabs.selective_tab import SelectiveTab
from focus_guard.daemon.focus_daemon import FocusDaemon
from focus_guard.daemon.hosts_manager import HostsManager, BLOCK_START_DELIMITER, BLOCK_END_DELIMITER


class TestAsyncIPCStatusPoller(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def test_poller_runs_in_background_and_emits(self):
        mock_ipc = MagicMock(spec=FocusIPCClient)
        mock_ipc.get_status.return_value = {"status": "ok", "state": "UNLOCKED"}

        poller = IPCStatusPoller(mock_ipc, interval_ms=100)
        received = []
        poller.status_updated.connect(lambda d: received.append(d))

        poller.start()
        for _ in range(20):
            self.app.processEvents()
            if received:
                break
            time.sleep(0.02)

        poller.stop()
        self.assertGreater(len(received), 0)
        self.assertEqual(received[0]["status"], "ok")

    def test_poller_trigger_now(self):
        mock_ipc = MagicMock(spec=FocusIPCClient)
        mock_ipc.get_status.return_value = {"status": "ok", "state": "BYPASS"}

        poller = IPCStatusPoller(mock_ipc, interval_ms=10000)  # Long sleep
        received = []
        poller.status_updated.connect(lambda d: received.append(d))

        poller.start()
        time.sleep(0.05)
        self.app.processEvents()

        # Trigger immediate poll
        poller.trigger_now()
        for _ in range(20):
            self.app.processEvents()
            if len(received) >= 2:
                break
            time.sleep(0.02)

        poller.stop()
        self.assertGreaterEqual(len(received), 1)

    def test_poller_restartability(self):
        mock_ipc = MagicMock(spec=FocusIPCClient)
        mock_ipc.get_status.return_value = {"status": "ok", "state": "UNLOCKED"}

        poller = IPCStatusPoller(mock_ipc, interval_ms=100)
        received = []
        poller.status_updated.connect(lambda d: received.append(d))

        poller.start()
        time.sleep(0.05)
        self.app.processEvents()
        poller.stop()

        count_first = len(received)
        self.assertGreater(count_first, 0)

        # Restart poller - must run and emit new status
        poller.start()
        for _ in range(20):
            self.app.processEvents()
            if len(received) > count_first:
                break
            time.sleep(0.02)

        poller.stop()
        self.assertGreater(len(received), count_first)


class TestUniversalToolTipFilterO1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def test_disabled_widget_tooltip_resolution_o1(self):
        window = QWidget()
        layout = QVBoxLayout(window)
        btn = QPushButton("Action", window)
        btn.setEnabled(False)
        btn.setToolTip("Action tooltip text")
        layout.addWidget(btn)
        window.show()

        filter_obj = UniversalToolTipFilter(window)

        # Coordinate inside disabled button
        btn_pos = btn.mapTo(window, QPoint(5, 5))
        gpos = window.mapToGlobal(btn_pos)
        event = QHelpEvent(QEvent.Type.ToolTip, btn_pos, gpos)

        # Filter should successfully resolve the tooltip without recursive findChildren
        handled = filter_obj.eventFilter(window, event)
        self.assertTrue(handled)


class TestTabsFastFiltering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def test_domains_tab_fast_filtering(self):
        tab = DomainsTab(lambda: {}, lambda: {})
        domains = [f"site{i}.com" for i in range(20)]
        tab.set_domains(domains)

        self.assertEqual(tab.domains_list.count(), 21)  # 20 domains + 1 no-matches placeholder
        orig_map = tab._item_domain_map

        # Filter for 'site1' (should match site1.com, site10.com..site19.com)
        tab.search_input.setText("site1")
        tab.render_domains_list()

        # Cache must NOT be recreated (same dict instance, avoiding widget recreation)
        self.assertIs(tab._item_domain_map, orig_map)

        # Verify visible items
        visible = [
            tab.domains_list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(tab.domains_list.count())
            if not tab.domains_list.item(i).isHidden() and tab.domains_list.item(i).data(Qt.ItemDataRole.UserRole)
        ]
        self.assertIn("site1.com", visible)
        self.assertNotIn("site2.com", visible)

        # Clear filter
        tab.search_input.setText("")
        tab.render_domains_list()
        visible_all = [
            tab.domains_list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(tab.domains_list.count())
            if not tab.domains_list.item(i).isHidden() and tab.domains_list.item(i).data(Qt.ItemDataRole.UserRole)
        ]
        self.assertEqual(len(visible_all), 20)

    def test_selective_tab_fast_filtering(self):
        tab = SelectiveTab()
        domains = ["reddit.com", "x.com", "instagram.com"]
        tab.set_domains(domains)

        orig_map = tab._sel_item_domain_map

        tab.sel_search_input.setText("insta")
        tab.render_selective_domains_list()

        # Rebuild should not happen
        self.assertIs(tab._sel_item_domain_map, orig_map)

        visible = [
            tab.sel_domains_list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(tab.sel_domains_list.count())
            if not tab.sel_domains_list.item(i).isHidden() and tab.sel_domains_list.item(i).data(Qt.ItemDataRole.UserRole)
        ]
        self.assertEqual(visible, ["instagram.com"])

    def test_domains_tab_theme_and_retranslate_invalidation(self):
        tab = DomainsTab(lambda: {}, lambda: {})
        tab.set_domains(["github.com", "gitlab.com"])
        orig_map = tab._item_domain_map

        # Retranslate should invalidate cached map
        tab.retranslate_ui()
        self.assertIsNot(tab._item_domain_map, orig_map)

        # Updating theme should also rebuild
        new_map = tab._item_domain_map
        tab.update_icons(is_dark=not tab.is_dark_mode())
        self.assertIsNot(tab._item_domain_map, new_map)

    def test_selective_tab_select_deselect_all_visuals(self):
        tab = SelectiveTab()
        domains = ["alpha.com", "beta.com", "gamma.com"]
        tab.set_domains(domains)

        # Select all
        tab.on_select_all_selective()
        self.assertEqual(tab.selected_selective_domains, set(domains))
        for d in domains:
            frame, cb = tab.domain_tile_widgets[d]
            self.assertTrue(cb.isChecked())

        # Deselect all
        tab.on_deselect_all_selective()
        self.assertEqual(len(tab.selected_selective_domains), 0)
        for d in domains:
            frame, cb = tab.domain_tile_widgets[d]
            self.assertFalse(cb.isChecked())


class TestDaemonLockDecoupling(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.cfg_file = os.path.join(self.temp_dir, "config.json")
        with open(self.cfg_file, "w") as f:
            f.write('{"blocked_domains": ["example.com"]}')
        self.daemon = FocusDaemon(config_path=self.cfg_file, dev_mode=True)

    def tearDown(self):
        self.daemon.stop(clean_hosts=False)

    def test_status_does_not_block_on_hosts_lock(self):
        # Simulate long disk write by holding _hosts_lock
        self.daemon._hosts_lock.acquire()
        try:
            # Status request must return immediately with 0 delay because it only uses _state_lock
            t0 = time.time()
            res = self.daemon.handle_client_request(json.dumps({"action": "status"}))
            elapsed = time.time() - t0

            self.assertEqual(res.get("status"), "ok")
            self.assertLess(elapsed, 0.1, "Status query was blocked by hosts lock!")
        finally:
            self.daemon._hosts_lock.release()


class TestHostsManagerLinearStripping(unittest.TestCase):
    def test_strip_block_content_linear(self):
        raw = f"127.0.0.1 localhost\n{BLOCK_START_DELIMITER}\n0.0.0.0 badsite.com\n{BLOCK_END_DELIMITER}\n192.168.1.1 gateway"
        cleaned = HostsManager._strip_block_content(raw)
        self.assertNotIn(BLOCK_START_DELIMITER, cleaned)
        self.assertNotIn("badsite.com", cleaned)
        self.assertIn("127.0.0.1 localhost", cleaned)
        self.assertIn("192.168.1.1 gateway", cleaned)

    def test_strip_content_without_block(self):
        raw = "127.0.0.1 localhost\n::1 localhost\n"
        cleaned = HostsManager._strip_block_content(raw)
        self.assertEqual(cleaned, raw.rstrip())


if __name__ == "__main__":
    unittest.main()
