"""
Automated unit and integration test suite for Focus-Guard.
"""
import os
import sys
import time
import json
import tempfile
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from focus_guard.daemon.hosts_manager import HostsManager, is_valid_domain, HEADER_MARKER, FOOTER_MARKER
from focus_guard.daemon.scheduler import StateScheduler
from focus_guard.daemon.focus_daemon import FocusDaemon
from focus_guard.client.ipc_client import FocusIPCClient
from focus_guard.client.utils import sanitize_domain
from focus_guard.client.autostart import is_autostart_enabled, set_autostart_enabled, USER_AUTOSTART_PATH, SYSTEM_AUTOSTART_PATH
try:
    from focus_guard.client.main import get_instance_key
except ImportError:
    get_instance_key = None


class TestDomainSanitizerAndValidator(unittest.TestCase):
    def test_sanitize_domain(self):
        self.assertEqual(sanitize_domain("twitter.com"), "twitter.com")
        self.assertEqual(sanitize_domain("https://www.youtube.com/watch?v=123"), "youtube.com")
        self.assertEqual(sanitize_domain("http://reddit.com/r/all"), "reddit.com")
        self.assertEqual(sanitize_domain("  INSTAGRAM.COM  "), "instagram.com")
        self.assertEqual(sanitize_domain("sub.domain.com:8080/path"), "sub.domain.com")
        self.assertIsNone(sanitize_domain("invalid_domain_name"))
        self.assertIsNone(sanitize_domain(""))

    def test_is_valid_domain(self):
        self.assertTrue(is_valid_domain("x.com"))
        self.assertTrue(is_valid_domain("sub.domain.co.uk"))
        self.assertTrue(is_valid_domain("reddit.com"))
        self.assertTrue(is_valid_domain("use-application-dns.net"))

        # Rejections: CRLF, whitespace, tabs, comments, path characters
        self.assertFalse(is_valid_domain("evil.com\n127.0.0.1 hack.com"))
        self.assertFalse(is_valid_domain("evil.com\r\n"))
        self.assertFalse(is_valid_domain("space in domain.com"))
        self.assertFalse(is_valid_domain("evil.com#comment"))
        self.assertFalse(is_valid_domain("evil.com/path"))
        self.assertFalse(is_valid_domain("evil.com:80"))
        self.assertFalse(is_valid_domain("a" * 255 + ".com"))
        self.assertFalse(is_valid_domain(""))
        self.assertFalse(is_valid_domain(None))


class TestHostsManager(unittest.TestCase):
    def setUp(self):
        self.tmp_hosts = tempfile.NamedTemporaryFile(delete=False, mode="w", encoding="utf-8")
        self.tmp_hosts.write("127.0.0.1 localhost myhost\n::1 localhost\n192.168.1.50 custom.local\n")
        self.tmp_hosts.close()
        self.mgr = HostsManager(self.tmp_hosts.name, redirect_ipv4="0.0.0.0", redirect_ipv6="::1")

    def tearDown(self):
        if os.path.exists(self.tmp_hosts.name):
            os.unlink(self.tmp_hosts.name)

    def test_apply_and_remove_block(self):
        self.assertFalse(self.mgr.is_blocked())

        success = self.mgr.apply_block(["twitter.com", "reddit.com"])
        self.assertTrue(success)
        self.assertTrue(self.mgr.is_blocked())

        with open(self.tmp_hosts.name, "r") as f:
            content = f.read()

        self.assertIn("192.168.1.50 custom.local", content)
        self.assertIn(HEADER_MARKER, content)
        self.assertIn(FOOTER_MARKER, content)
        self.assertIn("0.0.0.0 twitter.com", content)
        self.assertIn("0.0.0.0 www.twitter.com", content)
        self.assertIn("0.0.0.0 reddit.com", content)

        success_remove = self.mgr.remove_block()
        self.assertTrue(success_remove)
        self.assertFalse(self.mgr.is_blocked())

        with open(self.tmp_hosts.name, "r") as f:
            clean_content = f.read()

        self.assertIn("192.168.1.50 custom.local", clean_content)
        self.assertNotIn(HEADER_MARKER, clean_content)
        self.assertNotIn("twitter.com", clean_content)

    def test_malicious_domain_injection_filtered(self):
        malicious_input = [
            "valid-site.com",
            "evil.com\n127.0.0.1 hijacked.org",
            "bad site.com",
            "test.com#comment"
        ]
        self.mgr.apply_block(malicious_input)

        with open(self.tmp_hosts.name, "r") as f:
            content = f.read()

        self.assertIn("0.0.0.0 valid-site.com", content)
        self.assertNotIn("hijacked.org", content)
        self.assertNotIn("bad site.com", content)
        self.assertNotIn("#comment", content)


class TestScheduler(unittest.TestCase):
    def setUp(self):
        self.config = {
            "version": "1.0.0",
            "boot_cooldown": {"enabled": True, "duration_minutes": 30},
            "curfew": {"enabled": True, "start_time": "23:15", "end_time": "07:00", "allow_bypass": False},
            "blocked_domains": ["twitter.com"]
        }
        self.scheduler = StateScheduler(self.config, dev_mode=True)

    def test_boot_cooldown_dev(self):
        now = self.scheduler.daemon_start_time + timedelta(minutes=5)
        in_boot, remaining, target = self.scheduler.is_in_boot_cooldown(now)
        self.assertTrue(in_boot)
        self.assertGreater(remaining, 1400)
        self.assertIsNotNone(target)

        after_cooldown = self.scheduler.daemon_start_time + timedelta(minutes=35)
        in_boot2, remaining2, target2 = self.scheduler.is_in_boot_cooldown(after_cooldown)
        self.assertFalse(in_boot2)
        self.assertEqual(remaining2, 0)
        self.assertIsNone(target2)

    def test_curfew_midnight_crossing(self):
        night_time = datetime(2026, 8, 19, 23, 30, 0)
        in_curfew, rem, target = self.scheduler.is_in_curfew(night_time)
        self.assertTrue(in_curfew)
        self.assertEqual(rem, 7 * 3600 + 30 * 60)
        self.assertEqual(target.hour, 7)

        early_time = datetime(2026, 8, 20, 3, 0, 0)
        in_curfew2, rem2, target2 = self.scheduler.is_in_curfew(early_time)
        self.assertTrue(in_curfew2)
        self.assertEqual(rem2, 4 * 3600)
        self.assertEqual(target2.hour, 7)

        day_time = datetime(2026, 8, 19, 14, 0, 0)
        in_curfew3, _, target3 = self.scheduler.is_in_curfew(day_time)
        self.assertFalse(in_curfew3)
        self.assertIsNone(target3)

    def test_curfew_warning(self):
        pre_curfew_time = datetime(2026, 8, 19, 23, 10, 0)
        warn, secs = self.scheduler.is_curfew_approaching(pre_curfew_time, warning_minutes=10)
        self.assertTrue(warn)
        self.assertEqual(secs, 300)

        early_time = datetime(2026, 8, 19, 22, 0, 0)
        warn2, _ = self.scheduler.is_curfew_approaching(early_time, warning_minutes=10)
        self.assertFalse(warn2)

    def test_emergency_bypass_during_curfew(self):
        night_time = datetime(2026, 8, 19, 23, 30, 0)
        # 1. Denied when emergency bypass during curfew is disabled in config
        ok, msg = self.scheduler.request_bypass(15, force=True, now=night_time)
        self.assertFalse(ok)

        # 2. When emergency bypass during curfew is enabled
        cfg_curfew = dict(self.config)
        cfg_curfew["bypasses"] = {"enabled": True, "allow_during_curfew": True}
        sched = StateScheduler(cfg_curfew, dev_mode=True)

        # Normal bypass without force must be denied during curfew
        ok_standard, _ = sched.request_bypass(15, force=False, now=night_time)
        self.assertFalse(ok_standard)

        # Forced bypass must be granted
        ok_emerg, _ = sched.request_bypass(15, force=True, now=night_time)
        self.assertTrue(ok_emerg)
        eval_state = sched.evaluate_state(now=night_time + timedelta(minutes=1))
        self.assertEqual(eval_state["state"], "BYPASS")
        self.assertEqual(eval_state["reason"], "EMERGENCY_BYPASS")
        self.assertFalse(eval_state["is_blocking"])

    def test_bypass_outside_curfew(self):
        cfg_no_curfew = dict(self.config)
        cfg_no_curfew["curfew"] = {"enabled": False}
        sched = StateScheduler(cfg_no_curfew, dev_mode=True)

        ok, msg = sched.request_bypass(15)
        self.assertTrue(ok)
        self.assertTrue(sched.is_in_bypass()[0])

        ok_c, _ = sched.cancel_bypass()
        self.assertTrue(ok_c)
        self.assertFalse(sched.is_in_bypass()[0])

    def test_selective_lock(self):
        cfg = dict(self.config)
        cfg["curfew"] = {"enabled": False}
        cfg["boot_cooldown"] = {"enabled": False}
        sched = StateScheduler(cfg, dev_mode=True)

        # Initially free time
        st = sched.evaluate_state()
        self.assertEqual(st["state"], "UNLOCKED")

        # Selective lock
        ok, msg = sched.request_selective_lock(["reddit.com", "instagram.com"], 30)
        self.assertTrue(ok)
        self.assertTrue(sched.is_in_selective_lock()[0])

        st = sched.evaluate_state()
        self.assertEqual(st["state"], "LOCKED")
        self.assertEqual(st["reason"], "SELECTIVE_LOCK")
        self.assertTrue(st["is_selective"])
        self.assertEqual(st["domains_to_block"], ["instagram.com", "reddit.com"])

        # Cancel selective lock
        ok_c, _ = sched.cancel_selective_lock()
        self.assertTrue(ok_c)
        self.assertFalse(sched.is_in_selective_lock()[0])
        st = sched.evaluate_state()
        self.assertEqual(st["state"], "UNLOCKED")

    def test_selective_lock_indefinite(self):
        cfg = dict(self.config)
        cfg["curfew"] = {"enabled": False}
        cfg["boot_cooldown"] = {"enabled": False}
        sched = StateScheduler(cfg, dev_mode=True)

        # 1. Request indefinite selective lock (duration_minutes = 0)
        ok, msg = sched.request_selective_lock(["reddit.com", "instagram.com"], 0)
        self.assertTrue(ok)
        self.assertTrue(sched.is_in_selective_lock()[0])

        # 2. Verify state immediately
        st = sched.evaluate_state()
        self.assertEqual(st["state"], "LOCKED")
        self.assertEqual(st["reason"], "SELECTIVE_LOCK")
        self.assertTrue(st["is_selective"])
        self.assertTrue(st["is_indefinite"])
        self.assertEqual(st["target_time_str"], "Indefinite")
        self.assertEqual(st["domains_to_block"], ["instagram.com", "reddit.com"])

        # 3. Simulate passage of 10 hours — verify it does NOT auto-expire!
        far_future = datetime.now() + timedelta(hours=10)
        in_sel, rem, target, domains = sched.is_in_selective_lock(far_future)
        self.assertTrue(in_sel)
        self.assertEqual(rem, 0)
        self.assertIsNone(target)
        self.assertEqual(domains, ["instagram.com", "reddit.com"])

        st_future = sched.evaluate_state(far_future)
        self.assertEqual(st_future["state"], "LOCKED")
        self.assertTrue(st_future["is_indefinite"])

        # 4. Cancel selective lock
        ok_c, _ = sched.cancel_selective_lock()
        self.assertTrue(ok_c)
        self.assertFalse(sched.is_in_selective_lock()[0])
        st_clean = sched.evaluate_state()
        self.assertEqual(st_clean["state"], "UNLOCKED")

    def test_persistent_state_export_and_restore(self):
        cfg = dict(self.config)
        cfg["boot_cooldown"] = {"enabled": False}
        cfg["curfew"] = {"enabled": False}
        sched1 = StateScheduler(cfg, dev_mode=True)
        sched1.request_selective_lock(["reddit.com", "twitch.tv"], 0)

        # Export state
        exported = sched1.export_persistent_state()
        self.assertTrue(exported.get("selective_is_indefinite"))
        self.assertEqual(sorted(exported.get("selective_domains", [])), ["reddit.com", "twitch.tv"])

        # Restore into a new scheduler instance (simulating reboot)
        sched2 = StateScheduler(cfg, dev_mode=True)
        self.assertFalse(sched2.is_in_selective_lock()[0])
        sched2.restore_persistent_state(exported)

        self.assertTrue(sched2.is_in_selective_lock()[0])
        st = sched2.evaluate_state()
        self.assertEqual(st["state"], "LOCKED")
        self.assertEqual(st["reason"], "SELECTIVE_LOCK")
        self.assertTrue(st["is_indefinite"])
        self.assertEqual(st["domains_to_block"], ["reddit.com", "twitch.tv"])

    def test_boot_cooldown_unites_with_indefinite_selective_domains(self):
        cfg = dict(self.config)
        cfg["boot_cooldown"] = {"enabled": True, "duration_minutes": 30}
        cfg["curfew"] = {"enabled": False}
        cfg["blocked_domains"] = ["twitter.com"]

        sched = StateScheduler(cfg, dev_mode=True)
        # Add indefinite selective domain that is NOT in base config
        sched.request_selective_lock(["customdistraction.com"], 0)

        # 1. During Boot Cooldown (5 min after boot)
        now_cooldown = sched.daemon_start_time + timedelta(minutes=5)
        st_boot = sched.evaluate_state(now_cooldown)
        self.assertEqual(st_boot["state"], "LOCKED")
        self.assertEqual(st_boot["reason"], "BOOT_COOLDOWN")
        # BOTH base domains AND indefinite selective domains MUST be blocked!
        self.assertEqual(sorted(st_boot["domains_to_block"]), ["customdistraction.com", "twitter.com"])

        # 2. After Boot Cooldown ends (35 min after boot)
        now_after_cooldown = sched.daemon_start_time + timedelta(minutes=35)
        st_after = sched.evaluate_state(now_after_cooldown)
        # Seamless transition: stays LOCKED under SELECTIVE_LOCK!
        self.assertEqual(st_after["state"], "LOCKED")
        self.assertEqual(st_after["reason"], "SELECTIVE_LOCK")
        self.assertTrue(st_after["is_indefinite"])
        self.assertEqual(st_after["domains_to_block"], ["customdistraction.com"])


class TestIPCAndSecurityValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sock_path = f"/tmp/focus_guard_test_{int(time.time())}.sock"
        cls.hosts_file = f"/tmp/focus_guard_test_hosts_{int(time.time())}"
        cls.config_file = f"/tmp/focus_guard_test_cfg_{int(time.time())}.json"
        
        with open(cls.hosts_file, "w") as f:
            f.write("127.0.0.1 localhost\n")

        with open(cls.config_file, "w") as f:
            f.write('{"version": "1.0.0", "socket_path": "/run/focus-guard/focus-guard.sock", "hosts_path": "/etc/hosts", "blocked_domains": ["x.com"], "curfew": {"enabled": false}, "boot_cooldown": {"enabled": false}}')

        cls.daemon = FocusDaemon(
            config_path=cls.config_file,
            hosts_path=cls.hosts_file,
            socket_path=cls.sock_path,
            dev_mode=True
        )
        import threading
        cls.daemon_thread = threading.Thread(target=cls.daemon.run, daemon=True)
        cls.daemon_thread.start()
        time.sleep(0.5)

    @classmethod
    def tearDownClass(cls):
        cls.daemon.stop(clean_hosts=True)
        if os.path.exists(cls.sock_path):
            os.unlink(cls.sock_path)
        if os.path.exists(cls.hosts_file):
            os.unlink(cls.hosts_file)
        if os.path.exists(cls.config_file):
            os.unlink(cls.config_file)

    def test_ipc_communication_and_schema_validation(self):
        client = FocusIPCClient(socket_path=self.sock_path)

        # 1. Get status
        status = client.get_status()
        self.assertEqual(status.get("status"), "ok")

        # 2. Save Valid Config
        cfg = client.get_config()
        self.assertEqual(cfg.get("status"), "ok")
        
        updated_cfg = dict(cfg["config"])
        updated_cfg["blocked_domains"] = ["tiktok.com", "instagram.com"]
        save_res = client.save_config(updated_cfg)
        self.assertEqual(save_res.get("status"), "ok")

        cfg_after = client.get_config()
        self.assertIn("tiktok.com", cfg_after["config"]["blocked_domains"])

        # 3. Security check: Protected paths cannot be hijacked via IPC save_config
        tamper_cfg = {
            "hosts_path": "/etc/shadow",
            "socket_path": "/tmp/pwned.sock",
            "blocked_domains": ["twitch.tv"]
        }
        res_tamper = client.save_config(tamper_cfg)
        self.assertEqual(res_tamper.get("status"), "ok")
        # hosts_path in daemon must NOT have been changed
        self.assertEqual(self.daemon.hosts_path, self.hosts_file)

        # 4. Validation check: Invalid curfew time rejected
        bad_curfew_cfg = {
            "curfew": {"start_time": "99:99"}
        }
        res_bad_curfew = client.save_config(bad_curfew_cfg)
        self.assertEqual(res_bad_curfew.get("status"), "error")

        # 5. Lock & Cancel Bypass
        res_lock = client.lock_now()
        self.assertEqual(res_lock.get("status"), "ok")
        res_cancel = client.cancel_bypass()
        self.assertEqual(res_cancel.get("status"), "ok")

    def test_ipc_selective_lock_and_hosts_update(self):
        client = FocusIPCClient(socket_path=self.sock_path)
        # 1. Unlock first to start from clear state
        client.unlock_now()

        # 2. Start selective lock with only reddit.com
        res = client.request_selective_lock(["reddit.com"], 15)
        self.assertEqual(res.get("status"), "ok")

        # 3. Check status
        st = client.get_status()
        self.assertEqual(st.get("status"), "ok")
        self.assertEqual(st.get("state"), "LOCKED")
        self.assertEqual(st.get("reason"), "SELECTIVE_LOCK")
        self.assertTrue(st.get("is_selective"))
        self.assertIn("reddit.com", st.get("selective_domains", []))

        # 4. Check hosts file: reddit.com MUST be present, but x.com MUST NOT be present
        with open(self.hosts_file, "r") as f:
            hosts_content = f.read()
        self.assertIn("reddit.com", hosts_content)
        self.assertNotIn("0.0.0.0 x.com", hosts_content)

        # 5. Cancel selective lock
        res_cancel = client.cancel_selective_lock()
        self.assertEqual(res_cancel.get("status"), "ok")

        st_after = client.get_status()
        self.assertEqual(st_after.get("state"), "UNLOCKED")
        with open(self.hosts_file, "r") as f:
            hosts_after = f.read()
        self.assertNotIn("reddit.com", hosts_after)

    def test_ipc_selective_lock_indefinite(self):
        client = FocusIPCClient(socket_path=self.sock_path)
        client.unlock_now()

        # Start indefinite selective lock (duration_minutes = 0)
        res = client.request_selective_lock(["reddit.com"], 0)
        self.assertEqual(res.get("status"), "ok")

        st = client.get_status()
        self.assertEqual(st.get("state"), "LOCKED")
        self.assertEqual(st.get("reason"), "SELECTIVE_LOCK")
        self.assertTrue(st.get("is_selective"))
        self.assertTrue(st.get("is_indefinite"))

        with open(self.hosts_file, "r") as f:
            hosts_content = f.read()
        self.assertIn("reddit.com", hosts_content)

        # Cancel
        res_c = client.cancel_selective_lock()
        self.assertEqual(res_c.get("status"), "ok")
        st_after = client.get_status()
        self.assertEqual(st_after.get("state"), "UNLOCKED")
        with open(self.hosts_file, "r") as f:
            hosts_after = f.read()
        self.assertNotIn("reddit.com", hosts_after)

    def test_ipc_indefinite_lock_reboot_persistence(self):
        import threading
        # Create dedicated files for persistence test
        ts = int(time.time() * 1000)
        sock_p = f"/tmp/fg_persist_sock_{ts}.sock"
        hosts_p = f"/tmp/fg_persist_hosts_{ts}"
        cfg_p = f"/tmp/fg_persist_cfg_{ts}.json"
        state_p = f"/tmp/fg_persist_state_{ts}.json"

        with open(hosts_p, "w") as f:
            f.write("127.0.0.1 localhost\n")
        with open(cfg_p, "w") as f:
            f.write('{"version": "1.0.0", "blocked_domains": ["base.com"], "curfew": {"enabled": false}, "boot_cooldown": {"enabled": false}}')

        # 1. Start initial daemon instance
        d1 = FocusDaemon(config_path=cfg_p, hosts_path=hosts_p, socket_path=sock_p, state_path=state_p, dev_mode=True)
        t1 = threading.Thread(target=d1.run, daemon=True)
        t1.start()
        time.sleep(0.4)

        client1 = FocusIPCClient(socket_path=sock_p)
        # Lock twitch.tv indefinitely
        res_lock = client1.request_selective_lock(["twitch.tv"], 0)
        self.assertEqual(res_lock.get("status"), "ok")

        # Verify state file exists and has twitch.tv
        self.assertTrue(os.path.exists(state_p))
        with open(state_p, "r") as f:
            saved_state = json.load(f)
        self.assertTrue(saved_state.get("selective_is_indefinite"))
        self.assertEqual(saved_state.get("selective_domains"), ["twitch.tv"])

        # 2. Stop daemon (simulating PC shutdown / service restart)
        d1.stop(clean_hosts=False)
        time.sleep(0.4)

        # 3. Start second daemon instance with same state_path (simulating boot)
        d2 = FocusDaemon(config_path=cfg_p, hosts_path=hosts_p, socket_path=sock_p, state_path=state_p, dev_mode=True)
        t2 = threading.Thread(target=d2.run, daemon=True)
        t2.start()
        time.sleep(0.4)

        client2 = FocusIPCClient(socket_path=sock_p)
        st2 = client2.get_status()
        self.assertEqual(st2.get("state"), "LOCKED")
        self.assertEqual(st2.get("reason"), "SELECTIVE_LOCK")
        self.assertTrue(st2.get("is_selective"))
        self.assertTrue(st2.get("is_indefinite"))
        self.assertEqual(st2.get("selective_domains"), ["twitch.tv"])

        # Clean up
        d2.stop(clean_hosts=True)
        for p in [sock_p, hosts_p, cfg_p, state_p]:
            if os.path.exists(p):
                os.unlink(p)



class TestSystemIntegrationHelpers(unittest.TestCase):
    @unittest.skipIf(get_instance_key is None, "PyQt6 not installed")
    def test_instance_key_generation(self):
        key = get_instance_key(dev_mode=False)
        self.assertTrue(key.startswith("focus-guard-tray-instance_"))
        key_dev = get_instance_key(dev_mode=True)
        self.assertTrue(key_dev.endswith("_dev"))


if __name__ == "__main__":
    unittest.main()
