---
name: pc-control
description: >-
  Use when the user asks to control their Windows laptop/PC: open or switch apps, click, type, press hotkeys,
  read what is on screen, manage windows, adjust volume, or operate any desktop GUI via the `pc-control` MCP
  server. Teaches the Observe -> Inspect UI -> Act -> Verify loop and safety rules.
---

# PC Control (Windows desktop via `pc-control` MCP)

Tools: `take_screenshot`, `inspect_ui`, `mouse_action`, `keyboard_action`, `window_manage`, `launch_app`,
`system_control`, `safety_control`. All coordinates are **physical pixels** (DPI-aware), 1:1 with `inspect_ui` centers.

## Workflow: Observe -> Inspect UI -> Act -> Verify

1. **Observe**: `window_manage(action="list")` and/or `system_control(action="get_status")` to learn what is open and which window is active. Check `safety_control` status if any tool reports a stop.
2. **Inspect UI**: `inspect_ui` on the target window FIRST. Use returned `center` x/y for clicks. Only use `take_screenshot` (with `annotate_ui=true`) when layout is visual/canvas-based or inspect_ui returns too little.
3. **Act**: one small step at a time. Prefer `launch_app` / `window_manage(focus)` / keyboard shortcuts over blind clicking. Focus the target window before typing.
4. **Verify**: after every action, re-run `inspect_ui` or `take_screenshot` and confirm the expected change before continuing. If not as expected, re-observe; do not repeat blindly more than twice.

## Safety rules

- **Emergency stop**: if any tool reports an emergency stop (`EMERGENCY_STOP.flag`, set by the Companion bar's Halt button / Esc / Ctrl+Shift+F12), **stop immediately**, do not retry or clear it yourself. Tell the user and wait for them to resume.
- Safety mode defaults to `standard`: destructive actions (`window_manage close`, `lock_screen`, `alt+f4`, `ctrl+w`, `win+r`, `shift+delete`) need `confirm=true`. **Only pass `confirm=true` after the user explicitly approved that specific action.**
- Never use `safety_control` to escalate safety mode above the user's configured ceiling or clear a user-triggered emergency stop.
- Never type passwords, payment details, or 2FA codes; ask the user to do it. Don't read or exfiltrate sensitive on-screen content (banking, password managers, private messages) beyond what the task needs.
- Don't delete files, send messages/emails, purchase, or change system settings without explicit user confirmation.
- Keep actions minimal and reversible; summarize what you did at the end.
- Audit trail: `safety_control(action="get_audit_log")` (file `logs/actions.jsonl`).
