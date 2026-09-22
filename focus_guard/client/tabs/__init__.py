"""Focus-Guard Modular Tabs Package."""

from focus_guard.client.tabs.domains_tab import DomainsTab
from focus_guard.client.tabs.selective_tab import SelectiveTab
from focus_guard.client.tabs.rules_tab import RulesTab
from focus_guard.client.tabs.dashboard_tab import DashboardTab

__all__ = [
    "DomainsTab",
    "SelectiveTab",
    "RulesTab",
    "DashboardTab",
]
