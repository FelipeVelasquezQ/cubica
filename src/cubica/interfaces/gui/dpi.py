"""Sharp text on Windows screens set above 100 %.

Without this, Windows draws the window at 96 DPI and stretches the bitmap, which blurs it.
"""

from __future__ import annotations

import ctypes
import sys

SYSTEM_DPI_AWARE = 1  # one DPI for the session: Tk 8.6 does not redraw when a monitor's DPI changes
E_ACCESSDENIED = 0x80070005 - (1 << 32)  # signed HRESULT: the awareness was already set


def enable_dpi_awareness() -> str:
    """Declare the process DPI aware; call it before the first ``Tk()``.

    Return a warning to show the user, or ``""``. Does nothing outside Windows.
    """
    if sys.platform != "win32":
        return ""
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(SYSTEM_DPI_AWARE) in (0, E_ACCESSDENIED):
            return ""
        problem = "shcore refused the request"
    except (AttributeError, OSError) as exc:  # shcore exists from Windows 8.1 on
        problem = str(exc)
    try:
        if ctypes.windll.user32.SetProcessDPIAware():
            return ""
        problem += "; user32 refused the request"
    except (AttributeError, OSError) as exc:
        problem += f"; {exc}"
    return f"High-resolution display support is not available ({problem}); text may look blurry."
