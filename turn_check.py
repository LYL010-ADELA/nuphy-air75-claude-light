"""
Did the Claude Code turn that just stopped end by waiting for the user?

Claude Code fires a plain `Stop` both when an agent is finished and when it
ends its turn with a question, so this reads the end of the session
transcript (the JSONL file at the hook's `transcript_path`):

  * if the turn called the desktop app's wrap-up tool, the turn waits for the
    user exactly when that call carried a question (`ask`);
  * otherwise, the turn waits if its last text ends with a question mark.

Standard library only: server_install.sh embeds a copy of this function in the
forwarder it installs on remote machines. Keep the two in sync.
"""
import json
import os

TAIL_BYTES = 4 << 20   # a turn's entries are at the end; don't read huge files whole


def turn_waits_for_user(transcript_path: str) -> bool:
    with open(transcript_path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - TAIL_BYTES))
        lines = f.read().decode("utf-8", "replace").splitlines()
    last_text = None
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("isSidechain") or e.get("type") not in ("user", "assistant"):
            continue
        content = (e.get("message") or {}).get("content")
        if e["type"] == "user":
            if e.get("isMeta"):
                continue
            if isinstance(content, list) and any(b.get("type") == "tool_result" for b in content):
                continue
            break                                   # the user's prompt: start of this turn
        for block in reversed(content if isinstance(content, list) else []):
            if block.get("type") == "tool_use" and block.get("name", "").endswith("__wrap_up"):
                return bool((block.get("input") or {}).get("ask"))
            if block.get("type") == "text" and last_text is None and block.get("text", "").strip():
                last_text = block["text"]
    if not last_text:
        return False
    return last_text.rstrip().rstrip("*_`>)）」』\"' \n").endswith(("?", "？"))
