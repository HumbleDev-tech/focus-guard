"""
Focus-Guard Dialogs Package
Provides modular modal dialogs for confirmation, about, and prompt screens.
"""

from focus_guard.client.dialogs.emergency_dialog import EmergencyPromptDialog
from focus_guard.client.dialogs.confirm_dialog import ConfirmDomainRemovalDialog
from focus_guard.client.dialogs.about_dialog import AboutDialog
from focus_guard.client.dialogs.unsaved_dialog import UnsavedChangesDialog

__all__ = [
    "EmergencyPromptDialog",
    "ConfirmDomainRemovalDialog",
    "AboutDialog",
    "UnsavedChangesDialog",
]
