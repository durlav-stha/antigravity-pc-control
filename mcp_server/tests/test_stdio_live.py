"""End-to-end live MCP stdio transport smoke test spawning `server.py` as a subprocess."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
from pathlib import Path
import sys

from PIL import Image
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER_DIR = Path(__file__).resolve().parent.parent
SERVER_SCRIPT = SERVER_DIR / "server.py"
VENV_PYTHON = SERVER_DIR / ".venv" / "Scripts" / "python.exe"


async def run_live_stdio_smoke(audit_log_file: Path, stop_flag_file: Path) -> dict[str, object]:
    python_exe = str(VENV_PYTHON if VENV_PYTHON.exists() else Path(sys.executable))
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PC_CONTROL_SAFETY_MODE"] = "standard"
    env["PC_CONTROL_AUDIT_LOG"] = str(audit_log_file)
    env["PC_CONTROL_STOP_FLAG"] = str(stop_flag_file)

    params = StdioServerParameters(
        command=python_exe,
        args=[str(SERVER_SCRIPT)],
        env=env,
    )

    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            init_result = await session.initialize()
            assert init_result.serverInfo.name == "pc-control"

            tools_result = await session.list_tools()
            tool_names = sorted(t.name for t in tools_result.tools)
            assert len(tool_names) == 8

            # 1. window_manage(action="list")
            win_res = await session.call_tool("window_manage", {"action": "list"})
            assert not win_res.isError
            win_data = json.loads(win_res.content[0].text)
            assert win_data["action"] == "list"
            assert isinstance(win_data["windows"], list)

            # 2. system_control(action="status")
            sys_res = await session.call_tool("system_control", {"action": "status"})
            assert not sys_res.isError
            sys_data = json.loads(sys_res.content[0].text)
            assert sys_data["action"] == "get_status"
            assert sys_data["status"]["display"]["dpi_awareness"] == "per_monitor_v2"
            assert sys_data["status"]["memory"]["total_gb"] > 1.0

            # 3. take_screenshot(target="full_screen", max_width=1280, annotate_ui=True)
            shot_res = await session.call_tool(
                "take_screenshot",
                {"target": "full_screen", "max_width": 1280, "annotate_ui": True},
            )
            assert not shot_res.isError
            assert len(shot_res.content) == 2
            shot_meta = json.loads(shot_res.content[0].text)
            img_block = shot_res.content[1]
            assert img_block.type == "image"
            assert img_block.mimeType == "image/png"
            decoded_bytes = base64.b64decode(img_block.data)
            pil_img = Image.open(io.BytesIO(decoded_bytes))
            assert pil_img.size == (
                shot_meta["image_dimensions"]["width"],
                shot_meta["image_dimensions"]["height"],
            )
            assert shot_meta["capture_region"]["width"] >= 800

            # 4. inspect_ui(max_elements=25)
            ui_res = await session.call_tool("inspect_ui", {"max_elements": 25})
            assert not ui_res.isError
            ui_data = json.loads(ui_res.content[0].text)
            assert ui_data["coordinate_space"] == "physical_screen_pixels"
            assert "window" in ui_data
            assert isinstance(ui_data["elements"], list)
            vs = sys_data["status"]["display"]["virtual_screen"]
            for el in ui_data["elements"]:
                cx, cy = el["center"]["x"], el["center"]["y"]
                assert vs["left"] <= cx <= vs["right"]
                assert vs["top"] <= cy <= vs["bottom"]

            # 5. safety_control(action="get_audit_log")
            log_res = await session.call_tool("safety_control", {"action": "get_audit_log", "limit": 10})
            assert not log_res.isError
            log_data = json.loads(log_res.content[0].text)
            assert log_data["count"] >= 4

            return {
                "server_name": init_result.serverInfo.name,
                "tools": tool_names,
                "open_window_count": win_data["count"],
                "dpi_awareness": sys_data["status"]["display"]["dpi_awareness"],
                "capture_region": shot_meta["capture_region"],
                "preview_size": shot_meta["image_dimensions"],
                "ui_elements_found": ui_data["element_count"],
                "audit_entries": log_data["count"],
            }


def test_live_mcp_stdio_server_end_to_end(tmp_path: Path) -> None:
    summary = asyncio.run(
        run_live_stdio_smoke(
            audit_log_file=tmp_path / "smoke_actions.jsonl",
            stop_flag_file=tmp_path / "SMOKE_STOP.flag",
        )
    )
    assert summary["server_name"] == "pc-control"
    assert len(summary["tools"]) == 8  # type: ignore[arg-type]


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        report = asyncio.run(run_live_stdio_smoke(td / "actions.jsonl", td / "STOP.flag"))
        print(json.dumps(report, indent=2))
