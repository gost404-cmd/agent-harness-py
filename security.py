"""
Security Hooks for Autonomous Coding Agent
==========================================

Pre-tool-use hooks that validate bash commands for security.
Uses an allowlist approach - only explicitly permitted commands can run.
"""

import os
import re
import shlex
from typing import Any


# Allowed commands for development tasks
ALLOWED_COMMANDS = {
    # File inspection
    "ls", "cat", "head", "tail", "wc", "grep", "find", "sort", "uniq",
    # File operations
    "cp", "mv", "mkdir", "touch", "rm",
    "chmod",  # Validated separately
    # Directory
    "pwd", "cd",
    # Node.js development
    "npm", "npx", "node",
    # Python development
    "python", "python3", "pip", "pip3", "uv",
    # Version control
    "git",
    # Process management
    "ps", "lsof", "sleep",
    "pkill",  # Validated separately
    # Network (read-only)
    "curl", "wget",
    # Utilities
    "echo", "printf", "date", "which", "env", "export",
    "tr", "cut", "awk", "sed", "xargs", "tee",
    # Script execution
    "bash", "sh",
    "init.sh",  # Validated separately
}

# Commands that need additional validation
COMMANDS_NEEDING_EXTRA_VALIDATION = {"pkill", "chmod", "rm", "init.sh"}


def extract_commands(command_string: str) -> list[str]:
    """
    Extract command names from a shell command string.

    Handles pipes, command chaining (&&, ||, ;), and subshells.
    Returns the base command names (without paths).
    """
    commands = []

    # Split on semicolons that aren't inside quotes
    segments = re.split(r'''(?<!["'])\s*;\s*(?!["'])''', command_string)

    for segment in segments:
        segment = segment.strip()
        if not segment:
            continue

        try:
            tokens = shlex.split(segment)
        except ValueError:
            return []

        if not tokens:
            continue

        expect_command = True

        for token in tokens:
            if token in ("|", "||", "&&", "&"):
                expect_command = True
                continue

            if token in (
                "if", "then", "else", "elif", "fi",
                "for", "while", "until", "do", "done",
                "case", "esac", "in", "!", "{", "}",
            ):
                continue

            if token.startswith("-"):
                continue

            if "=" in token and not token.startswith("="):
                continue

            if expect_command:
                cmd = os.path.basename(token)
                commands.append(cmd)
                expect_command = False

    return commands


def split_command_segments(command_string: str) -> list[str]:
    """Split a compound command into individual command segments."""
    segments = re.split(r"\s*(?:&&|\|\|)\s*", command_string)
    result = []
    for segment in segments:
        sub_segments = re.split(r'''(?<!["'])\s*;\s*(?!["'])''', segment)
        for sub in sub_segments:
            sub = sub.strip()
            if sub:
                result.append(sub)
    return result


def validate_pkill_command(command_string: str) -> tuple[bool, str]:
    """Validate pkill commands - only allow killing dev-related processes."""
    allowed_process_names = {"node", "npm", "npx", "vite", "next", "python", "python3", "uvicorn"}

    try:
        tokens = shlex.split(command_string)
    except ValueError:
        return False, "Could not parse pkill command"

    args = [t for t in tokens[1:] if not t.startswith("-")]
    if not args:
        return False, "pkill requires a process name"

    target = args[-1]
    if " " in target:
        target = target.split()[0]

    if target in allowed_process_names:
        return True, ""
    return False, f"pkill only allowed for dev processes: {allowed_process_names}"


def validate_rm_command(command_string: str) -> tuple[bool, str]:
    """Validate rm commands - block dangerous recursive deletions."""
    try:
        tokens = shlex.split(command_string)
    except ValueError:
        return False, "Could not parse rm command"

    dangerous_paths = {"/", "~", "$HOME", "/etc", "/usr", "/var", "/bin", "/sbin", "/root", "C:\\"}
    flags = [t for t in tokens[1:] if t.startswith("-")]
    paths = [t for t in tokens[1:] if not t.startswith("-")]

    has_recursive = any("r" in f for f in flags)
    has_force = any("f" in f for f in flags)

    for path in paths:
        if path in dangerous_paths:
            return False, f"rm on dangerous path '{path}' is not allowed"
        if has_recursive and has_force and path in (".", ".."):
            return False, "rm -rf on . or .. is not allowed"

    return True, ""


def validate_chmod_command(command_string: str) -> tuple[bool, str]:
    """Validate chmod commands - only allow safe modes."""
    try:
        tokens = shlex.split(command_string)
    except ValueError:
        return False, "Could not parse chmod command"

    if not tokens or tokens[0] != "chmod":
        return False, "Not a chmod command"

    mode = None
    for token in tokens[1:]:
        if token.startswith("-"):
            return False, "chmod flags are not allowed"
        elif mode is None:
            mode = token
        # else: file paths - ok

    if mode is None:
        return False, "chmod requires a mode"

    # Allow +x variants and numeric modes like 755, 644
    if re.match(r"^[ugoa]*\+x$", mode):
        return True, ""
    if re.match(r"^[0-7]{3,4}$", mode):
        return True, ""

    return False, f"chmod mode '{mode}' is not allowed"


def validate_init_script(command_string: str) -> tuple[bool, str]:
    """Validate init.sh script execution."""
    try:
        tokens = shlex.split(command_string)
    except ValueError:
        return False, "Could not parse init script command"

    if not tokens:
        return False, "Empty command"

    script = tokens[0]
    if script == "./init.sh" or script.endswith("/init.sh"):
        return True, ""

    return False, f"Only ./init.sh is allowed, got: {script}"


def get_command_for_validation(cmd: str, segments: list[str]) -> str:
    """Find the specific command segment that contains the given command."""
    for segment in segments:
        segment_commands = extract_commands(segment)
        if cmd in segment_commands:
            return segment
    return ""


async def bash_security_hook(
    input_data: dict[str, Any],
    tool_use_id: str | None,
    context: Any,
) -> dict[str, Any]:
    """
    Pre-tool-use hook that validates bash commands using an allowlist.

    Returns empty dict to allow, or hookSpecificOutput with deny to block.
    """
    if input_data.get("tool_name") != "Bash":
        return {}

    command = input_data.get("tool_input", {}).get("command", "")
    if not command:
        return {}

    commands = extract_commands(command)

    if not commands:
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": f"Could not parse command: {command}",
            }
        }

    segments = split_command_segments(command)

    validators = {
        "pkill": validate_pkill_command,
        "rm": validate_rm_command,
        "chmod": validate_chmod_command,
        "init.sh": validate_init_script,
    }

    for cmd in commands:
        if cmd not in ALLOWED_COMMANDS:
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": f"Command '{cmd}' is not in the allowed commands list",
                }
            }

        if cmd in COMMANDS_NEEDING_EXTRA_VALIDATION:
            cmd_segment = get_command_for_validation(cmd, segments) or command
            validator = validators.get(cmd)
            if validator:
                allowed, reason = validator(cmd_segment)
                if not allowed:
                    return {
                        "hookSpecificOutput": {
                            "hookEventName": "PreToolUse",
                            "permissionDecision": "deny",
                            "permissionDecisionReason": reason,
                        }
                    }

    return {}
