"""
Agent Session Logic
===================

Core agent interaction functions for running autonomous coding sessions.
Uses the Claude Agent SDK (claude-agent-sdk) query() function.
"""

import asyncio
from pathlib import Path
from typing import Optional

from claude_agent_sdk import (
    query,
    ClaudeAgentOptions,
    AssistantMessage,
    ResultMessage,
    HookMatcher,
)

from progress import print_session_header, print_progress_summary
from prompts import get_initializer_prompt, get_coding_prompt, copy_spec_to_project
from security import bash_security_hook


# Configuration
AUTO_CONTINUE_DELAY_SECONDS = 3


def create_agent_options(project_dir: Path, model: str) -> ClaudeAgentOptions:
    """
    Create ClaudeAgentOptions with security configuration.

    Security layers (defense in depth):
    1. permission_mode - Auto-approve edits within project directory
    2. Security hooks - Bash commands validated against an allowlist
    3. allowed_tools - Only development-related tools enabled
    """
    return ClaudeAgentOptions(
        model=model,
        system_prompt="You are an expert full-stack developer building a production-quality application.",
        allowed_tools=[
            # Built-in tools
            "Read", "Write", "Edit", "Glob", "Grep", "Bash",
            # Puppeteer MCP tools for browser automation
            "mcp__puppeteer__puppeteer_navigate",
            "mcp__puppeteer__puppeteer_screenshot",
            "mcp__puppeteer__puppeteer_click",
            "mcp__puppeteer__puppeteer_fill",
            "mcp__puppeteer__puppeteer_select",
            "mcp__puppeteer__puppeteer_hover",
            "mcp__puppeteer__puppeteer_evaluate",
        ],
        permission_mode="acceptEdits",
        cwd=str(project_dir.resolve()),
        max_turns=200,
        mcp_servers={
            "puppeteer": {"command": "npx", "args": ["puppeteer-mcp-server"]},
        },
        hooks={
            "PreToolUse": [
                HookMatcher(matcher="Bash", hooks=[bash_security_hook]),
            ],
        },
    )


async def run_agent_session(
    project_dir: Path,
    model: str,
    prompt: str,
) -> tuple[str, str]:
    """
    Run a single agent session using Claude Agent SDK's query() function.

    Returns:
        (status, response_text) where status is "continue" or "error"
    """
    print("Sending prompt to Claude Agent SDK...\n")

    options = create_agent_options(project_dir, model)
    response_text = ""

    try:
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if hasattr(block, "text"):
                        response_text += block.text
                        print(block.text, end="", flush=True)
                    elif hasattr(block, "name"):
                        tool_name = block.name
                        print(f"\n[Tool: {tool_name}]", flush=True)
                        if hasattr(block, "input"):
                            input_str = str(block.input)
                            if len(input_str) > 200:
                                print(f"   Input: {input_str[:200]}...", flush=True)
                            else:
                                print(f"   Input: {input_str}", flush=True)

            elif isinstance(message, ResultMessage):
                status = getattr(message, "subtype", "unknown")
                print(f"\n[Result: {status}]", flush=True)
                if status == "error":
                    error_msg = getattr(message, "error", "")
                    if error_msg:
                        print(f"   Error: {error_msg}", flush=True)

        print("\n" + "-" * 70 + "\n")
        return "continue", response_text

    except Exception as e:
        print(f"Error during agent session: {e}")
        return "error", str(e)


async def run_autonomous_agent(
    project_dir: Path,
    model: str,
    max_iterations: Optional[int] = None,
) -> None:
    """
    Run the autonomous agent loop.

    This implements the two-agent pattern:
    - Session 1: Initializer agent (creates feature_list.json, init.sh, project structure)
    - Session 2+: Coding agent (implements features one at a time)
    """
    print("\n" + "=" * 70)
    print("  AUTONOMOUS CODING AGENT")
    print("=" * 70)
    print(f"\nProject directory: {project_dir}")
    print(f"Model: {model}")
    if max_iterations:
        print(f"Max iterations: {max_iterations}")
    else:
        print("Max iterations: Unlimited (will run until completion)")
    print()

    # Create project directory
    project_dir.mkdir(parents=True, exist_ok=True)

    # Check if this is a fresh start or continuation
    tests_file = project_dir / "feature_list.json"
    is_first_run = not tests_file.exists()

    if is_first_run:
        print("Fresh start - will use initializer agent")
        print()
        print("=" * 70)
        print("  NOTE: First session may be lengthy!")
        print("  The agent is generating 200+ detailed test cases.")
        print("  Watch for [Tool: ...] output to track progress.")
        print("=" * 70)
        print()
        # Copy the app spec into the project directory
        copy_spec_to_project(project_dir)
    else:
        print("Continuing existing project")
        print_progress_summary(project_dir)

    # Main loop
    iteration = 0

    while True:
        iteration += 1

        # Check max iterations
        if max_iterations and iteration > max_iterations:
            print(f"\nReached max iterations ({max_iterations})")
            print("To continue, run the script again without --max-iterations")
            break

        # Check if all features are complete
        if not is_first_run:
            from progress import count_passing_tests
            passing, total = count_passing_tests(project_dir)
            if total > 0 and passing == total:
                print(f"\nAll {total} features completed!")
                break

        # Print session header
        print_session_header(iteration, is_first_run and iteration == 1)

        # Choose prompt based on session type
        if is_first_run and iteration == 1:
            prompt = get_initializer_prompt()
        else:
            prompt = get_coding_prompt()

        # Run session
        status, response = await run_agent_session(project_dir, model, prompt)

        # Handle status
        if status == "continue":
            print(f"\nAgent will auto-continue in {AUTO_CONTINUE_DELAY_SECONDS}s...")
            print_progress_summary(project_dir)
            await asyncio.sleep(AUTO_CONTINUE_DELAY_SECONDS)
        elif status == "error":
            print("\nSession encountered an error")
            print("Will retry with a fresh session...")
            await asyncio.sleep(AUTO_CONTINUE_DELAY_SECONDS)

        # Small delay between sessions
        if max_iterations is None or iteration < max_iterations:
            print("\nPreparing next session...\n")
            await asyncio.sleep(1)

    # Final summary
    print("\n" + "=" * 70)
    print("  SESSION COMPLETE")
    print("=" * 70)
    print(f"\nProject directory: {project_dir}")
    print_progress_summary(project_dir)

    print("\n" + "-" * 70)
    print("  TO RUN THE GENERATED APPLICATION:")
    print("-" * 70)
    print(f"\n  cd {project_dir.resolve()}")
    print("  ./init.sh           # Run the setup script")
    print("\n  Then check init.sh for the URL")
    print("-" * 70)
    print("\nDone!")
