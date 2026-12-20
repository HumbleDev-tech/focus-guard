"""
Focus-Guard state machine and scheduler.
Manages Curfew, Wall-Clock Boot Cooldown (with sleep/suspend awareness), Manual Locks, and Configurable Bypasses.
"""
import os
import time
from datetime import datetime, time as dt_time, timedelta
import logging
from typing import Dict, Any, Tuple, Optional, List

logger = logging.getLogger("focus-guard.scheduler")


_CACHED_BOOT_EPOCH: Optional[float] = None


def get_real_seconds_since_boot() -> Optional[float]:
    """
    Calculates actual wall-clock seconds since system boot using /proc/stat 'btime'.
    Accurate across laptop suspend/sleep cycles.
    Caches btime in memory to avoid redundant /proc/stat reads every 2 seconds.
    """
    global _CACHED_BOOT_EPOCH
    if _CACHED_BOOT_EPOCH is not None:
        return max(0.0, time.time() - _CACHED_BOOT_EPOCH)

    try:
        if os.path.exists("/proc/stat"):
            with open("/proc/stat", "r") as f:
                for line in f:
                    if line.startswith("btime"):
                        _CACHED_BOOT_EPOCH = float(line.split()[1])
                        return max(0.0, time.time() - _CACHED_BOOT_EPOCH)
        # Fallback to /proc/uptime if /proc/stat is unreadable
        if os.path.exists("/proc/uptime"):
            with open("/proc/uptime", "r") as f:
                return float(f.readline().split()[0])
    except Exception as e:
        logger.debug(f"Could not calculate boot time: {e}")
    return None


class StateScheduler:
    def __init__(self, config: Dict[str, Any], dev_mode: bool = False):
        self.config = config
        self.dev_mode = dev_mode
        self.daemon_start_time = datetime.now()
        self.bypass_end_time: Optional[datetime] = None
        self.bypass_duration_seconds: int = 0
        self.manual_lock: bool = False
        self.manual_lock_end_time: Optional[datetime] = None
        self.emergency_bypass_active: bool = False
        self.selective_domains: List[str] = []
        self.selective_end_time: Optional[datetime] = None
        self.selective_is_indefinite: bool = False
        # State preservation during temporary bypasses
        self.paused_manual_remaining_seconds: Optional[int] = None
        self.paused_manual_is_indefinite: bool = False
        self.paused_selective_remaining_seconds: Optional[int] = None

    def update_config(self, config: Dict[str, Any]):
        """Updates internal configuration."""
        self.config = config

    def export_persistent_state(self) -> Dict[str, Any]:
        """Exports active locks and timers so they survive daemon restarts."""
        def _iso(dt: Optional[datetime]) -> Optional[str]:
            return dt.isoformat() if dt is not None else None

        return {
            "selective_is_indefinite": self.selective_is_indefinite,
            "selective_domains": list(self.selective_domains) if (
                self.selective_is_indefinite
                or self.selective_end_time is not None
                or self.paused_selective_remaining_seconds is not None
            ) else [],
            "selective_end_time": _iso(self.selective_end_time),
            "manual_lock": self.manual_lock,
            "manual_lock_end_time": _iso(self.manual_lock_end_time),
            "bypass_end_time": _iso(self.bypass_end_time),
            "bypass_duration_seconds": self.bypass_duration_seconds,
            "emergency_bypass_active": self.emergency_bypass_active,
            "paused_manual_remaining_seconds": self.paused_manual_remaining_seconds,
            "paused_manual_is_indefinite": self.paused_manual_is_indefinite,
            "paused_selective_remaining_seconds": self.paused_selective_remaining_seconds,
        }

    def restore_persistent_state(self, state: Dict[str, Any], now: Optional[datetime] = None):
        """Restores persistent locks and non-expired timers from disk."""
        if not state or not isinstance(state, dict):
            return
        now = now or datetime.now()

        def _parse_future(raw: Any) -> Optional[datetime]:
            if not isinstance(raw, str):
                return None
            try:
                dt = datetime.fromisoformat(raw)
                return dt if dt > now else None
            except ValueError:
                return None

        sel_domains = sorted(set(state.get("selective_domains") or []))
        if state.get("selective_is_indefinite") and sel_domains:
            self.selective_is_indefinite = True
            self.selective_domains = sel_domains
            self.selective_end_time = None
            logger.info(f"Restored persistent indefinite selective lock for {len(self.selective_domains)} domains")
        else:
            sel_end = _parse_future(state.get("selective_end_time"))
            if sel_end and sel_domains:
                self.selective_domains = sel_domains
                self.selective_end_time = sel_end
                self.selective_is_indefinite = False

        if state.get("manual_lock"):
            raw_end = state.get("manual_lock_end_time")
            if raw_end is None:
                self.manual_lock = True
                self.manual_lock_end_time = None
            else:
                man_end = _parse_future(raw_end)
                if man_end:
                    self.manual_lock = True
                    self.manual_lock_end_time = man_end

        byp_end = _parse_future(state.get("bypass_end_time"))
        if byp_end:
            self.bypass_end_time = byp_end
            self.bypass_duration_seconds = int(state.get("bypass_duration_seconds") or 0)
            self.emergency_bypass_active = bool(state.get("emergency_bypass_active", False))
            self.paused_manual_remaining_seconds = state.get("paused_manual_remaining_seconds")
            self.paused_manual_is_indefinite = bool(state.get("paused_manual_is_indefinite", False))
            self.paused_selective_remaining_seconds = state.get("paused_selective_remaining_seconds")

    def _parse_time_str(self, time_str: str) -> dt_time:
        """Parses HH:MM into a datetime.time object."""
        parts = time_str.strip().split(":")
        return dt_time(hour=int(parts[0]), minute=int(parts[1]))

    def is_in_curfew(self, now: Optional[datetime] = None) -> Tuple[bool, int, Optional[datetime]]:
        """
        Checks if current time falls into the curfew window (e.g., 23:15 to 07:00).
        Returns (is_curfew, remaining_seconds, target_end_datetime).
        """
        curfew_cfg = self.config.get("curfew", {})
        if not curfew_cfg.get("enabled", True):
            return False, 0, None

        now = now or datetime.now()
        start_t = self._parse_time_str(curfew_cfg.get("start_time", "23:15"))
        end_t = self._parse_time_str(curfew_cfg.get("end_time", "07:00"))

        now_t = now.time()

        if start_t > end_t:
            # Curfew crosses midnight (e.g. 23:15 to 07:00)
            in_curfew = now_t >= start_t or now_t < end_t
            if in_curfew:
                if now_t >= start_t:
                    tomorrow = now.date() + timedelta(days=1)
                    target = datetime.combine(tomorrow, end_t)
                else:
                    target = datetime.combine(now.date(), end_t)
                remaining = max(0, int((target - now).total_seconds()))
                return True, remaining, target
        else:
            in_curfew = start_t <= now_t < end_t
            if in_curfew:
                target = datetime.combine(now.date(), end_t)
                remaining = max(0, int((target - now).total_seconds()))
                return True, remaining, target

        return False, 0, None

    def is_curfew_approaching(self, now: Optional[datetime] = None, warning_minutes: int = 10) -> Tuple[bool, int]:
        """Checks if curfew will start within the next `warning_minutes`."""
        curfew_cfg = self.config.get("curfew", {})
        if not curfew_cfg.get("enabled", True):
            return False, 0

        now = now or datetime.now()
        start_t = self._parse_time_str(curfew_cfg.get("start_time", "23:15"))

        start_dt = datetime.combine(now.date(), start_t)
        if now > start_dt and (now - start_dt).total_seconds() > 3600 * 12:
            start_dt += timedelta(days=1)

        diff = (start_dt - now).total_seconds()
        if 0 < diff <= (warning_minutes * 60):
            return True, int(diff)
        return False, 0

    def is_in_boot_cooldown(self, now: Optional[datetime] = None) -> Tuple[bool, int, Optional[datetime]]:
        """
        Checks if system boot cooldown is active.
        Uses wall-clock time from boot epoch to handle suspension correctly.
        """
        boot_cfg = self.config.get("boot_cooldown", {})
        if not boot_cfg.get("enabled", True):
            return False, 0, None

        now = now or datetime.now()
        duration_minutes = boot_cfg.get("duration_minutes", 30)
        cooldown_total_seconds = duration_minutes * 60

        elapsed_since_boot = get_real_seconds_since_boot() if not self.dev_mode else None

        if elapsed_since_boot is not None:
            if elapsed_since_boot < cooldown_total_seconds:
                remaining = max(0, int(cooldown_total_seconds - elapsed_since_boot))
                target = now + timedelta(seconds=remaining)
                return True, remaining, target
            return False, 0, None
        else:
            cooldown_end = self.daemon_start_time + timedelta(minutes=duration_minutes)
            if now < cooldown_end:
                remaining = max(0, int((cooldown_end - now).total_seconds()))
                return True, remaining, cooldown_end
            return False, 0, None

    def _resume_paused_sessions(self, now: Optional[datetime] = None):
        """Restores any focus session or timed selective lock that was paused by a bypass."""
        now = now or datetime.now()
        if self.paused_manual_remaining_seconds is not None:
            self.manual_lock = True
            self.manual_lock_end_time = now + timedelta(seconds=self.paused_manual_remaining_seconds)
            self.paused_manual_remaining_seconds = None
            self.paused_manual_is_indefinite = False
        elif self.paused_manual_is_indefinite:
            self.manual_lock = True
            self.manual_lock_end_time = None
            self.paused_manual_is_indefinite = False

        if self.paused_selective_remaining_seconds is not None:
            self.selective_end_time = now + timedelta(seconds=self.paused_selective_remaining_seconds)
            self.paused_selective_remaining_seconds = None

    def is_in_bypass(self, now: Optional[datetime] = None) -> Tuple[bool, int, Optional[datetime]]:
        """Checks if an authorized temporary bypass is active."""
        if not self.bypass_end_time:
            return False, 0, None

        now = now or datetime.now()
        if now < self.bypass_end_time:
            remaining = max(0, int((self.bypass_end_time - now).total_seconds()))
            return True, remaining, self.bypass_end_time
        else:
            self.bypass_end_time = None
            self.bypass_duration_seconds = 0
            self.emergency_bypass_active = False
            self._resume_paused_sessions(now)
            return False, 0, None

    def is_in_selective_lock(self, now: Optional[datetime] = None) -> Tuple[bool, int, Optional[datetime], List[str]]:
        """Checks if a selective domain lock is active."""
        if not self.selective_domains:
            return False, 0, None, []

        if self.selective_is_indefinite:
            return True, 0, None, list(self.selective_domains)

        if not self.selective_end_time:
            return False, 0, None, []

        now = now or datetime.now()
        if now < self.selective_end_time:
            remaining = max(0, int((self.selective_end_time - now).total_seconds()))
            return True, remaining, self.selective_end_time, list(self.selective_domains)
        else:
            self.selective_domains = []
            self.selective_end_time = None
            self.selective_is_indefinite = False
            self.paused_selective_remaining_seconds = None
            return False, 0, None, []

    def evaluate_state(self, now: Optional[datetime] = None) -> Dict[str, Any]:
        """Evaluates rules in strict priority."""
        now = now or datetime.now()
        bypasses_cfg = self.config.get("bypasses", {})
        bypasses_enabled = bypasses_cfg.get("enabled", True)
        allow_during_curfew = bypasses_cfg.get("allow_during_curfew", False)
        all_domains = self.config.get("blocked_domains", [])
        # When an indefinite selective lock is active, ensure those domains are protected during global locks
        active_sel_domains = self.selective_domains if (self.selective_is_indefinite and self.selective_domains) else []
        combined_domains = sorted(list(set(all_domains) | set(active_sel_domains)))
        has_pending_sel = bool(self.selective_domains and self.selective_is_indefinite)

        # 1. Curfew check
        in_curfew, curfew_remaining, curfew_target = self.is_in_curfew(now)
        if in_curfew:
            in_bypass, bypass_rem, bypass_target = self.is_in_bypass(now)
            if in_bypass and self.emergency_bypass_active and allow_during_curfew:
                return {
                    "state": "BYPASS",
                    "reason": "EMERGENCY_BYPASS",
                    "remaining_seconds": bypass_rem,
                    "bypass_total_seconds": self.bypass_duration_seconds,
                    "target_time_str": bypass_target.strftime("%H:%M:%S") if bypass_target else "",
                    "message": f"Emergency unlock ({bypass_rem // 60}m remaining)",
                    "can_bypass": True,
                    "bypasses_enabled": bypasses_enabled,
                    "is_blocking": False,
                    "is_selective": False,
                    "is_indefinite": False,
                    "selective_domains": [],
                    "domains_to_block": [],
                    "in_curfew": True
                }

            self.bypass_end_time = None
            self.bypass_duration_seconds = 0
            self.emergency_bypass_active = False
            self.paused_manual_remaining_seconds = None
            self.paused_manual_is_indefinite = False
            self.paused_selective_remaining_seconds = None
            end_t_str = self.config.get("curfew", {}).get("end_time", "07:00")
            return {
                "state": "LOCKED",
                "reason": "CURFEW",
                "remaining_seconds": curfew_remaining,
                "target_time_str": end_t_str,
                "message": f"Night curfew until {end_t_str}",
                "can_bypass": allow_during_curfew,
                "bypasses_enabled": bypasses_enabled,
                "is_blocking": True,
                "is_selective": False,
                "is_indefinite": False,
                "selective_domains": list(self.selective_domains),
                "has_pending_selective": has_pending_sel,
                "selective_is_indefinite": self.selective_is_indefinite,
                "domains_to_block": combined_domains,
                "in_curfew": True
            }

        curfew_warn, warn_secs = self.is_curfew_approaching(now)

        # 2. Check Standard Bypass
        in_bypass, bypass_rem, bypass_target = self.is_in_bypass(now)
        if in_bypass and bypasses_enabled:
            return {
                "state": "BYPASS",
                "reason": "USER_BYPASS",
                "remaining_seconds": bypass_rem,
                "bypass_total_seconds": self.bypass_duration_seconds,
                "target_time_str": bypass_target.strftime("%H:%M:%S") if bypass_target else "",
                "message": f"Temporary break active ({bypass_rem // 60}m remaining)",
                "can_bypass": True,
                "bypasses_enabled": bypasses_enabled,
                "is_blocking": False,
                "is_selective": False,
                "is_indefinite": False,
                "selective_domains": list(self.selective_domains),
                "has_pending_selective": has_pending_sel,
                "selective_is_indefinite": self.selective_is_indefinite,
                "domains_to_block": [],
                "in_curfew": False,
                "curfew_warning": curfew_warn,
                "curfew_warning_seconds": warn_secs
            }

        # 3. Check Boot Cooldown
        in_boot, boot_remaining, boot_target = self.is_in_boot_cooldown(now)
        if in_boot:
            target_str = boot_target.strftime("%H:%M:%S") if boot_target else ""
            return {
                "state": "LOCKED",
                "reason": "BOOT_COOLDOWN",
                "remaining_seconds": boot_remaining,
                "target_time_str": target_str,
                "message": f"Boot cooldown ({boot_remaining // 60}m remaining)",
                "can_bypass": bypasses_enabled,
                "bypasses_enabled": bypasses_enabled,
                "is_blocking": True,
                "is_selective": False,
                "is_indefinite": False,
                "selective_domains": list(self.selective_domains),
                "has_pending_selective": has_pending_sel,
                "selective_is_indefinite": self.selective_is_indefinite,
                "domains_to_block": combined_domains,
                "in_curfew": False,
                "curfew_warning": curfew_warn,
                "curfew_warning_seconds": warn_secs
            }

        # 4. Check Manual Lock / Pomodoro Session
        if self.manual_lock:
            remaining = 0
            target_str = ""
            if self.manual_lock_end_time:
                if now < self.manual_lock_end_time:
                    remaining = max(0, int((self.manual_lock_end_time - now).total_seconds()))
                    target_str = self.manual_lock_end_time.strftime("%H:%M:%S")
                else:
                    # Pomodoro session completed
                    self.manual_lock = False
                    self.manual_lock_end_time = None

            if self.manual_lock:
                msg = f"Focus session ({remaining // 60}m remaining)" if self.manual_lock_end_time else "Manual focus mode active"
                return {
                    "state": "LOCKED",
                    "reason": "MANUAL_LOCK",
                    "remaining_seconds": remaining,
                    "target_time_str": target_str,
                    "message": msg,
                    "can_bypass": bypasses_enabled,
                    "bypasses_enabled": bypasses_enabled,
                    "is_blocking": True,
                    "is_selective": False,
                    "is_indefinite": False,
                    "selective_domains": list(self.selective_domains),
                    "has_pending_selective": has_pending_sel,
                    "selective_is_indefinite": self.selective_is_indefinite,
                    "domains_to_block": combined_domains,
                    "in_curfew": False,
                    "curfew_warning": curfew_warn,
                    "curfew_warning_seconds": warn_secs
                }

        # 5. Check Selective Lock
        in_sel, sel_rem, sel_target, sel_domains = self.is_in_selective_lock(now)
        if in_sel:
            if self.selective_is_indefinite:
                target_str = "Indefinite"
                msg = f"Indefinite selective lock ({len(sel_domains)} sites)"
            else:
                target_str = sel_target.strftime("%H:%M:%S") if sel_target else ""
                mins_left = max(1, sel_rem // 60) if sel_rem >= 60 else "<1"
                msg = f"Selective lock ({len(sel_domains)} sites, {mins_left}m remaining)"
            return {
                "state": "LOCKED",
                "reason": "SELECTIVE_LOCK",
                "remaining_seconds": sel_rem,
                "target_time_str": target_str,
                "message": msg,
                "can_bypass": bypasses_enabled,
                "bypasses_enabled": bypasses_enabled,
                "is_blocking": True,
                "is_selective": True,
                "is_indefinite": self.selective_is_indefinite,
                "selective_domains": sel_domains,
                "domains_to_block": sel_domains,
                "in_curfew": False,
                "curfew_warning": curfew_warn,
                "curfew_warning_seconds": warn_secs
            }

        # 6. Free Time
        return {
            "state": "UNLOCKED",
            "reason": "FREE_TIME",
            "remaining_seconds": 0,
            "target_time_str": "",
            "message": "Free time (sites unlocked)",
            "can_bypass": False,
            "bypasses_enabled": bypasses_enabled,
            "is_blocking": False,
            "is_selective": False,
            "is_indefinite": False,
            "selective_domains": [],
            "domains_to_block": [],
            "in_curfew": False,
            "curfew_warning": curfew_warn,
            "curfew_warning_seconds": warn_secs
        }

    def request_selective_lock(self, domains: List[str], duration_minutes: int, now: Optional[datetime] = None) -> Tuple[bool, str]:
        """Locks a specific subset of domains for a set duration, or indefinitely if duration_minutes is 0."""
        if not domains:
            return False, "Select at least one domain."

        if duration_minutes < 0 or duration_minutes > 1440:
            return False, "Duration must be between 0 (indefinite) and 1440 minutes."

        now = now or datetime.now()
        in_curfew, _, _ = self.is_in_curfew(now)
        if in_curfew:
            return False, "Night curfew already blocks all sites."

        # Clear any prior manual lock so selective lock takes effect immediately without conflict
        self.manual_lock = False
        self.manual_lock_end_time = None
        self.paused_manual_remaining_seconds = None
        self.paused_manual_is_indefinite = False

        self.selective_domains = sorted(list(set(domains)))
        self.bypass_end_time = None
        self.bypass_duration_seconds = 0
        self.emergency_bypass_active = False
        self.paused_selective_remaining_seconds = None

        if duration_minutes == 0:
            self.selective_end_time = None
            self.selective_is_indefinite = True
            logger.info(f"Selective lock started for {len(self.selective_domains)} domains indefinitely")
            return True, f"Indefinite selective lock enabled for {len(self.selective_domains)} sites."
        else:
            self.selective_end_time = now + timedelta(minutes=duration_minutes)
            self.selective_is_indefinite = False
            logger.info(f"Selective lock started for {len(self.selective_domains)} domains for {duration_minutes} minutes")
            return True, f"Selective lock enabled for {len(self.selective_domains)} sites for {duration_minutes} minutes."

    def cancel_selective_lock(self) -> Tuple[bool, str]:
        """Cancels any active selective lock."""
        if self.selective_domains or self.selective_end_time is not None or self.selective_is_indefinite or self.paused_selective_remaining_seconds is not None:
            count = len(self.selective_domains)
            self.selective_domains = []
            self.selective_end_time = None
            self.selective_is_indefinite = False
            self.paused_selective_remaining_seconds = None
            logger.info("Selective lock cancelled by user.")
            return True, f"Selective lock for {count} sites cancelled."
        return True, "No selective lock is active."

    def request_bypass(self, duration_minutes: int, force: bool = False, now: Optional[datetime] = None) -> Tuple[bool, str]:
        """Requests a temporary bypass while preserving underlying focus sessions."""
        bypasses_cfg = self.config.get("bypasses", {})
        if not bypasses_cfg.get("enabled", True) and not force:
            return False, "Temporary breaks are disabled in settings."

        now = now or datetime.now()
        in_curfew, _, _ = self.is_in_curfew(now)

        if in_curfew:
            if not bypasses_cfg.get("allow_during_curfew", False):
                return False, "Bypass denied: night curfew is active and emergency breaks are disabled in settings."
            if not force:
                return False, "Bypass denied: during night curfew, only emergency unlock with the confirmation phrase is allowed."

        if duration_minutes <= 0 or duration_minutes > 180:
            return False, "Invalid duration (must be between 1 and 180 minutes)."

        self.bypass_end_time = now + timedelta(minutes=duration_minutes)
        self.bypass_duration_seconds = duration_minutes * 60
        self.emergency_bypass_active = force and in_curfew

        # Pause active manual/Pomodoro timer so time remaining is restored after bypass
        if self.manual_lock:
            if self.manual_lock_end_time:
                if now < self.manual_lock_end_time:
                    self.paused_manual_remaining_seconds = max(1, int((self.manual_lock_end_time - now).total_seconds()))
                self.paused_manual_is_indefinite = False
            else:
                self.paused_manual_is_indefinite = True
                self.paused_manual_remaining_seconds = None
            self.manual_lock = False
            self.manual_lock_end_time = None

        # Pause active timed selective lock so time remaining is restored after bypass
        if self.selective_domains and not self.selective_is_indefinite and self.selective_end_time:
            if now < self.selective_end_time:
                self.paused_selective_remaining_seconds = max(1, int((self.selective_end_time - now).total_seconds()))
            self.selective_end_time = None

        logger.info(f"Bypass granted for {duration_minutes} minutes")
        return True, f"Break started for {duration_minutes} minutes."

    def cancel_bypass(self) -> Tuple[bool, str]:
        """Cancels any active bypass immediately and resumes paused sessions."""
        if self.bypass_end_time is not None:
            self.bypass_end_time = None
            self.bypass_duration_seconds = 0
            self.emergency_bypass_active = False
            self._resume_paused_sessions(datetime.now())
            logger.info("Bypass cancelled by user.")
            return True, "Break ended. Focus protection resumed."
        return True, "No break is active."

    def request_lock(self, duration_minutes: int = 0, now: Optional[datetime] = None) -> Tuple[bool, str]:
        """Forces a manual lock or timed Pomodoro session immediately."""
        now = now or datetime.now()
        self.bypass_end_time = None
        self.bypass_duration_seconds = 0
        self.emergency_bypass_active = False
        # Only clear timed selective lock; preserve indefinite selective lock configuration
        if not self.selective_is_indefinite:
            self.selective_domains = []
            self.selective_end_time = None
            self.paused_selective_remaining_seconds = None
        self.manual_lock = True
        self.paused_manual_remaining_seconds = None
        self.paused_manual_is_indefinite = False
        if duration_minutes > 0:
            self.manual_lock_end_time = now + timedelta(minutes=duration_minutes)
            msg = f"Focus session started for {duration_minutes} minutes."
        else:
            self.manual_lock_end_time = None
            msg = "Manual focus lock enabled indefinitely."
        logger.info(msg)
        return True, msg

    def request_unlock(self, now: Optional[datetime] = None) -> Tuple[bool, str]:
        """Unlocks manual mode if not restricted by curfew or boot cooldown."""
        now = now or datetime.now()
        in_curfew, _, _ = self.is_in_curfew(now)
        if in_curfew:
            return False, "Cannot unlock during night curfew."

        in_boot, remaining, _ = self.is_in_boot_cooldown(now)
        if in_boot:
            return False, f"Cannot unlock during boot cooldown ({remaining // 60}m remaining)."

        self.manual_lock = False
        self.manual_lock_end_time = None
        self.paused_manual_remaining_seconds = None
        self.paused_manual_is_indefinite = False
        self.bypass_end_time = None
        self.bypass_duration_seconds = 0
        self.emergency_bypass_active = False
        logger.info("Manual lock cleared.")
        return True, "Manual lock released."

