"""Antigravity Windows Desktop Control MCP Server (stdio transport).

Entrypoint:
    mcp_server/.venv/Scripts/python.exe mcp_server/server.py
"""

from __future__ import annotations

from pathlib import Path
import sys

_SERVER_DIR = Path(__file__).resolve().parent
if str(_SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(_SERVER_DIR))

from pc_control import mcp_app as _mcp_app  # noqa: E402

if __name__ == "__main__":
    _mcp_app.main()
else:
    # Alias `import server` directly to `pc_control.mcp_app` so monkeypatching `server.safety_guard` works identically.
    sys.modules[__name__] = _mcp_app
