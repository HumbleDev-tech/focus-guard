"""
Unit tests covering the logic fixes identified in the user-facing audit:
- Session preservation across temporary bypasses
- Strict curfew emergency bypass enforcement
- Selective lock precedence over prior manual locks
- Indefinite selective lock visibility during boot cooldown
- Indefinite selective lock preservation across Pomodoro sessions
"""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from focus_guard.daemon.focus_daemon import FocusDaemon
from focus_guard.daemon.scheduler import StateScheduler


class TestAuditFixes(unittest.TestCase):
    def setUp(self):
        self.config = {
            "version": "1.0.0",
            "curfew": {
                "enabled": False,
                "start_time": "23:00",
                "end_time": "07:00"
            },
            "boot_cooldown": {
                "enabled": False,
                "duration_minutes": 30
            },
            "bypasses": {
                "enabled": True,
                "allow_during_curfew": False,
                "emergency_phrase": "frase secreta"
            },
            "blocked_domains": ["youtube.com", "instagram.com"]
        }
        self.scheduler = StateScheduler(self.config, dev_mode=True)
        self.scheduler.daemon_start_time = datetime.now() - timedelta(hours=1)

    def test_bypass_preserves_indefinite_selective_lock(self):
        """Taking a temporary break should NOT delete an indefinite selective lock."""
        now = datetime.now()

        # 1. Start indefinite selective lock
        ok, msg = self.scheduler.request_selective_lock(["reddit.com"], 0)
        self.assertTrue(ok)

        st = self.scheduler.evaluate_state(now)
        self.assertEqual(st["state"], "LOCKED")
        self.assertEqual(st["reason"], "SELECTIVE_LOCK")
        self.assertTrue(st["is_indefinite"])
        self.assertEqual(st["domains_to_block"], ["reddit.com"])

        # 2. Request a 15-minute bypass
        ok, msg = self.scheduler.request_bypass(15)
        self.assertTrue(ok)

        st = self.scheduler.evaluate_state(now + timedelta(minutes=5))
        self.assertEqual(st["state"], "BYPASS")
        self.assertFalse(st["is_blocking"])
        self.assertEqual(st["domains_to_block"], [])
        # The underlying configuration must remain intact
        self.assertTrue(self.scheduler.selective_is_indefinite)
        self.assertEqual(self.scheduler.selective_domains, ["reddit.com"])

        # 3. Simulate bypass expiration (after 16 minutes)
        st = self.scheduler.evaluate_state(now + timedelta(minutes=16))
        self.assertEqual(st["state"], "LOCKED")
        self.assertEqual(st["reason"], "SELECTIVE_LOCK")
        self.assertTrue(st["is_indefinite"])
        self.assertEqual(st["domains_to_block"], ["reddit.com"])

        # 4. State export must still retain the lock
        state_export = self.scheduler.export_persistent_state()
        self.assertTrue(state_export["selective_is_indefinite"])
        self.assertEqual(state_export["selective_domains"], ["reddit.com"])

    def test_bypass_preserves_and_resumes_pomodoro_session(self):
        """Taking a break during a Pomodoro should pause and resume with remaining time."""
        now = datetime.now()

        # Start 25 minute Pomodoro
        self.scheduler.request_lock(25)
        st = self.scheduler.evaluate_state(now)
        self.assertEqual(st["state"], "LOCKED")
        self.assertEqual(st["reason"], "MANUAL_LOCK")

        # Request 15 min bypass
        ok, msg = self.scheduler.request_bypass(15)
        self.assertTrue(ok)

        st = self.scheduler.evaluate_state(now + timedelta(minutes=5))
        self.assertEqual(st["state"], "BYPASS")
        self.assertFalse(st["is_blocking"])

        # Cancel bypass early (simulating user clicking 'Finalizar Pausa')
        self.scheduler.cancel_bypass()

        # Session should resume as MANUAL_LOCK with remaining time
        st = self.scheduler.evaluate_state(now + timedelta(minutes=6))
        self.assertEqual(st["state"], "LOCKED")
        self.assertEqual(st["reason"], "MANUAL_LOCK")
        self.assertGreater(st["remaining_seconds"], 0)

    def test_curfew_strict_allow_during_curfew(self):
        """When allow_during_curfew is False, no bypasses (even with force=True) may pass."""
        # Set curfew to cover all day so datetime.now() is guaranteed to be in curfew
        self.config["curfew"] = {
            "enabled": True,
            "start_time": "00:00",
            "end_time": "23:59"
        }
        self.config["bypasses"]["allow_during_curfew"] = False
        self.scheduler.update_config(self.config)

        # Verify in curfew
        st = self.scheduler.evaluate_state()
        self.assertEqual(st["reason"], "CURFEW")
        self.assertFalse(st["can_bypass"])

        # 1. Normal bypass rejected
        ok, msg = self.scheduler.request_bypass(15, force=False)
        self.assertFalse(ok)
        self.assertIn("disabled", msg.lower())

        # 2. Emergency bypass also strictly rejected
        ok, msg = self.scheduler.request_bypass(15, force=True)
        self.assertFalse(ok)
        self.assertIn("disabled", msg.lower())

        # Now enable allow_during_curfew
        self.config["bypasses"]["allow_during_curfew"] = True
        self.scheduler.update_config(self.config)

        st = self.scheduler.evaluate_state()
        self.assertTrue(st["can_bypass"])

        # Standard bypass without force should be rejected directing to emergency phrase
        ok, msg = self.scheduler.request_bypass(15, force=False)
        self.assertFalse(ok)
        self.assertIn("emergency", msg.lower())

        # Emergency bypass with force should be allowed
        ok, msg = self.scheduler.request_bypass(15, force=True)
        self.assertTrue(ok)

        st = self.scheduler.evaluate_state()
        self.assertEqual(st["state"], "BYPASS")
        self.assertEqual(st["reason"], "EMERGENCY_BYPASS")
        self.assertFalse(st["is_blocking"])

    def test_selective_lock_clears_manual_lock_conflict(self):
        """Requesting a selective lock while manual lock is active should cleanly switch to selective."""
        now = datetime.now()

        # 1. Manual lock active
        self.scheduler.request_lock(0)
        st = self.scheduler.evaluate_state(now)
        self.assertEqual(st["reason"], "MANUAL_LOCK")
        self.assertFalse(st["is_selective"])

        # 2. User starts selective lock for a specific domain
        ok, msg = self.scheduler.request_selective_lock(["x.com"], 20)
        self.assertTrue(ok)

        # 3. State must now be SELECTIVE_LOCK and domains_to_block only ["x.com"]
        st = self.scheduler.evaluate_state(now)
        self.assertEqual(st["state"], "LOCKED")
        self.assertEqual(st["reason"], "SELECTIVE_LOCK")
        self.assertTrue(st["is_selective"])
        self.assertEqual(st["domains_to_block"], ["x.com"])

    def test_boot_cooldown_reports_pending_selective_indefinite(self):
        """During boot cooldown, pending indefinite selective lock must be reported so UI knows it exists."""
        # Enable boot cooldown
        self.config["boot_cooldown"] = {
            "enabled": True,
            "duration_minutes": 30
        }
        self.scheduler.update_config(self.config)
        self.scheduler.daemon_start_time = datetime.now()

        # Restore indefinite selective lock
        self.scheduler.restore_persistent_state({
            "selective_is_indefinite": True,
            "selective_domains": ["reddit.com"]
        })

        st = self.scheduler.evaluate_state(datetime.now())
        self.assertEqual(st["reason"], "BOOT_COOLDOWN")
        self.assertTrue(st["has_pending_selective"])
        self.assertTrue(st["selective_is_indefinite"])
        self.assertEqual(st["selective_domains"], ["reddit.com"])

    def test_manual_lock_preserves_indefinite_selective_lock(self):
        """A Pomodoro session should not erase an indefinite selective lock."""
        now = datetime.now()

        # Indefinite lock on reddit.com
        self.scheduler.request_selective_lock(["reddit.com"], 0)
        self.assertTrue(self.scheduler.selective_is_indefinite)

        # Start a 25m Pomodoro
        self.scheduler.request_lock(25)
        st = self.scheduler.evaluate_state(now)
        self.assertEqual(st["reason"], "MANUAL_LOCK")

        # The selective lock configuration must not be erased
        self.assertTrue(self.scheduler.selective_is_indefinite)
        self.assertEqual(self.scheduler.selective_domains, ["reddit.com"])

        # Simulate Pomodoro completion (after 26 minutes)
        st = self.scheduler.evaluate_state(now + timedelta(minutes=26))
        # It must seamlessly return to the indefinite selective lock!
        self.assertEqual(st["state"], "LOCKED")
        self.assertEqual(st["reason"], "SELECTIVE_LOCK")
        self.assertTrue(st["is_indefinite"])
        self.assertEqual(st["domains_to_block"], ["reddit.com"])

    def test_bypass_preserves_indefinite_manual_lock(self):
        """Bypass should pause indefinite manual lock and restore it upon cancellation."""
        now = datetime.now()
        self.scheduler.request_lock(0)
        self.assertTrue(self.scheduler.manual_lock)
        self.assertIsNone(self.scheduler.manual_lock_end_time)

        # Bypass requested
        ok, msg = self.scheduler.request_bypass(15)
        self.assertTrue(ok)
        self.assertFalse(self.scheduler.manual_lock)
        self.assertTrue(self.scheduler.paused_manual_is_indefinite)

        # Cancel bypass
        self.scheduler.cancel_bypass()
        self.assertTrue(self.scheduler.manual_lock)
        self.assertIsNone(self.scheduler.manual_lock_end_time)
        self.assertFalse(self.scheduler.paused_manual_is_indefinite)

    def test_curfew_clears_daytime_paused_pomodoro_timers(self):
        """Curfew interrupting a daytime bypass must clear daytime timers so they don't resurrect."""
        now = datetime.now()
        self.scheduler.request_lock(25)
        self.scheduler.request_bypass(15)
        self.assertIsNotNone(self.scheduler.paused_manual_remaining_seconds)

        # Enable curfew to simulate nighttime arrival
        self.config["curfew"] = {
            "enabled": True,
            "start_time": "00:00",
            "end_time": "23:59"
        }
        self.config["bypasses"]["allow_during_curfew"] = False
        self.scheduler.update_config(self.config)

        st = self.scheduler.evaluate_state(now)
        self.assertEqual(st["reason"], "CURFEW")
        self.assertIsNone(self.scheduler.paused_manual_remaining_seconds)
        self.assertFalse(self.scheduler.paused_manual_is_indefinite)

    def test_manual_lock_reports_pending_selective_and_bypass_total_seconds(self):
        """MANUAL_LOCK exposes pending indefinite selective locks and BYPASS exposes total duration."""
        now = datetime.now()
        self.scheduler.request_selective_lock(["reddit.com"], 0)
        self.scheduler.request_lock(25)

        st = self.scheduler.evaluate_state(now)
        self.assertEqual(st["reason"], "MANUAL_LOCK")
        self.assertTrue(st["has_pending_selective"])
        self.assertTrue(st["selective_is_indefinite"])
        self.assertEqual(st["selective_domains"], ["reddit.com"])

        ok, _ = self.scheduler.request_bypass(30)
        self.assertTrue(ok)
        st_byp = self.scheduler.evaluate_state(now)
        self.assertEqual(st_byp["state"], "BYPASS")
        self.assertEqual(st_byp["bypass_total_seconds"], 1800)

        self.scheduler.cancel_bypass()
        self.assertEqual(self.scheduler.bypass_duration_seconds, 0)

    def test_unlock_preserves_indefinite_selective_lock(self):
        """unlock releases manual focus without wiping an indefinite selective lock."""
        now = datetime.now()
        self.scheduler.request_selective_lock(["reddit.com"], 0)
        self.scheduler.request_lock(25)
        ok, _ = self.scheduler.request_unlock(now)
        self.assertTrue(ok)
        st = self.scheduler.evaluate_state(now)
        self.assertEqual(st["reason"], "SELECTIVE_LOCK")
        self.assertEqual(st["selective_domains"], ["reddit.com"])

    def test_timed_lock_and_bypass_persist_across_restore(self):
        """Active timed Pomodoro and bypass survive export/restore; expired entries are dropped."""
        now = datetime.now()
        self.scheduler.request_lock(25, now=now)
        exported = self.scheduler.export_persistent_state()

        fresh = StateScheduler(self.config, dev_mode=True)
        fresh.daemon_start_time = now - timedelta(hours=1)
        fresh.restore_persistent_state(exported, now=now + timedelta(minutes=5))
        st = fresh.evaluate_state(now + timedelta(minutes=5))
        self.assertEqual(st["reason"], "MANUAL_LOCK")
        self.assertGreater(st["remaining_seconds"], 0)

        expired = StateScheduler(self.config, dev_mode=True)
        expired.daemon_start_time = now - timedelta(hours=1)
        expired.restore_persistent_state(exported, now=now + timedelta(minutes=30))
        self.assertEqual(expired.evaluate_state(now + timedelta(minutes=30))["reason"], "FREE_TIME")


class TestDaemonHardeningAndFixes(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cfg_path = os.path.join(self.tmpdir.name, "config.json")
        self.hosts_path = os.path.join(self.tmpdir.name, "hosts")
        self.state_path = os.path.join(self.tmpdir.name, "state.json")
        self.sock_path = os.path.join(self.tmpdir.name, "test.sock")

        cfg = {
            "version": "1.0.0",
            "socket_path": self.sock_path,
            "hosts_path": self.hosts_path,
            "boot_cooldown": {"enabled": False, "duration_minutes": 30},
            "curfew": {"enabled": True, "start_time": "00:00", "end_time": "23:59"},
            "bypasses": {
                "enabled": True,
                "allow_during_curfew": True,
                "emergency_phrase": "frase secreta"
            },
            "blocked_domains": ["youtube.com"]
        }
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        with open(self.hosts_path, "w", encoding="utf-8") as f:
            f.write("127.0.0.1 localhost\n")

        self.daemon = FocusDaemon(
            config_path=self.cfg_path,
            hosts_path=self.hosts_path,
            socket_path=self.sock_path,
            state_path=self.state_path,
            dev_mode=True
        )

    def tearDown(self):
        self.daemon.stop(clean_hosts=False)
        self.tmpdir.cleanup()

    def test_bypass_ignores_force_and_emergency_validates_phrase(self):
        res_forced = self.daemon.handle_client_request(
            json.dumps({"action": "bypass", "duration_minutes": 15, "force": True})
        )
        self.assertEqual(res_forced["status"], "denied")

        res_wrong = self.daemon.handle_client_request(
            json.dumps({"action": "emergency_bypass", "duration_minutes": 15, "phrase": "mal"})
        )
        self.assertEqual(res_wrong["status"], "denied")

        res_ok = self.daemon.handle_client_request(
            json.dumps({"action": "emergency_bypass", "duration_minutes": 15, "phrase": "Frase Secreta"})
        )
        self.assertEqual(res_ok["status"], "ok")

    def test_invalid_duration_types_return_error(self):
        for payload in [
            {"action": "bypass", "duration_minutes": "abc"},
            {"action": "emergency_bypass", "duration_minutes": True, "phrase": "frase secreta"},
            {"action": "lock", "duration_minutes": -5},
            {"action": "lock", "duration_minutes": 2000},
            {"action": "selective_lock", "domains": ["youtube.com"], "duration_minutes": "nope"},
        ]:
            res = self.daemon.handle_client_request(json.dumps(payload))
            self.assertEqual(res["status"], "error", f"Expected error for {payload}, got {res}")

    def test_system_uid_denied_for_bypass_actions(self):
        for action in ("bypass", "cancel_bypass", "cancel_selective_lock"):
            res = self.daemon.handle_client_request(
                json.dumps({"action": action}),
                peer_cred=(1234, 500, 500)
            )
            self.assertEqual(res["status"], "error")
            self.assertIn("Access denied", res["error"])

    def test_sleep_interval_checks_reason_for_indefinite_locks(self):
        self.daemon.config["curfew"]["enabled"] = False
        self.daemon.scheduler.update_config(self.daemon.config)
        self.assertEqual(self.daemon._calculate_sleep_interval(), 15.0)

        self.daemon.scheduler.request_lock(0)
        self.assertEqual(self.daemon._calculate_sleep_interval(), 5.0)

        self.daemon.scheduler.request_selective_lock(["youtube.com"], 0)
        self.assertEqual(self.daemon._calculate_sleep_interval(), 5.0)

    def test_stop_is_idempotent(self):
        self.daemon.stop(clean_hosts=False)
        self.daemon.stop(clean_hosts=False)
        self.assertTrue(self.daemon._stopped)

    def test_unchanged_config_skips_hosts_rewrite(self):
        from unittest.mock import patch
        self.daemon._apply_current_state()
        with patch.object(self.daemon.hosts_mgr, "apply_block", wraps=self.daemon.hosts_mgr.apply_block) as mock_apply:
            res = self.daemon.handle_client_request(
                json.dumps({"action": "save_config", "config": {"bypasses": {"emergency_phrase": "new phrase"}}})
            )
            self.assertEqual(res["status"], "ok")
            mock_apply.assert_not_called()

    def test_default_ipv6_redirect_is_unspecified_addr(self):
        self.assertEqual(self.daemon.hosts_mgr.redirect_ipv6, "::")
        self.assertEqual(self.daemon.config.get("redirect_ipv6", "::"), "::")

    def test_scripts_reference_focus_guard_package(self):
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        run_dev = os.path.join(repo_root, "scripts/run_dev.sh")
        with open(run_dev, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("focus_guard", content)
        self.assertNotIn('"$DIR/daemon/', content)
        self.assertNotIn('"$DIR/client/', content)
        self.assertTrue(os.path.exists(os.path.join(repo_root, "nfpm.yaml")))
        self.assertTrue(os.path.exists(os.path.join(repo_root, ".github/workflows/release.yml")))


if __name__ == "__main__":
    unittest.main()

