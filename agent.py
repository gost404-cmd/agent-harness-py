"""
Agent Session Logic
===================

Core agent interaction functions for running autonomous coding sessions.
Uses the Claude Agent SDK (claude-agent-sdk) query() function.
Integrates with BMAD sprint status for story-driven development.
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

from bmad_config import BmadConfig
from sprint_tracker import SprintTracker, STATUS_IN_PROGRESS, STATUS_REVIEW, STATUS_DONE
from security import bash_security_hook


# Configuration
AUTO_CONTINUE_DELAY_SECONDS = 3

# System prompt for the coding agent
SYSTEM_PROMPT = """\
You are an expert full-stack developer implementing user stories from a BMAD project.

## Core Rules
- Follow the Tasks/Subtasks in the story file in exact order - no skipping
- Use red-green-refactor cycle: write failing test → implement → refactor
- Mark each task/subtask checkbox [x] in the story file ONLY after tests pass
- Update the story file's Dev Agent Record, File List, and Change Log sections
- Do NOT stop for "milestones" or "session boundaries" - continue until the story is COMPLETE
- NEVER implement anything not mapped to a task/subtask in the story file

## On Completion
When ALL tasks are done:
1. Run the full test suite to confirm no regressions
2. Update the story Status section to "review"
3. Update sprint-status.yaml: change this story's status to "review"
4. Provide a completion summary
"""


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
        system_prompt=SYSTEM_PROMPT,
        allowed_tools=[
            "Read", "Write", "Edit", "Glob", "Grep", "Bash",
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


def build_story_prompt(story_key: str, story_content: str, sprint_status_path: str) -> str:
    """Build the implementation prompt for a story."""
    return f"""\
## Task: Implement Story `{story_key}`

Below is the full story specification. Implement ALL tasks/subtasks in order.

### Sprint Status File
Path: `{sprint_status_path}`
- Update this story's status to "in-progress" now (if not already)
- Update to "review" when all tasks are complete

### Story File Content
```markdown
{story_content}
```

Begin implementation now. Start with the first unchecked task/subtask.
"""


def build_resume_prompt(story_key: str, story_content: str, sprint_status_path: str) -> str:
    """Build a prompt to resume an in-progress story."""
    return f"""\
## Task: Resume Story `{story_key}`

This story was previously started. Continue from where it left off.
Find the first unchecked [ ] task/subtask and continue implementation.

### Sprint Status File
Path: `{sprint_status_path}`
- This story should already be "in-progress"
- Update to "review" when all tasks are complete

### Story File Content
```markdown
{story_content}
```

Find the first incomplete task and continue implementation.
"""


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
    max_stories: Optional[int] = None,
) -> None:
    """
    Run the autonomous agent loop driven by BMAD sprint status.

    Flow:
    1. Load BMAD config and sprint status
    2. Find next ready-for-dev or in-progress story
    3. Load story file content
    4. Run Claude Agent SDK session to implement the story
    5. Check sprint status after session
    6. Loop until all stories done or max_stories reached
    """
    print("\n" + "=" * 70)
    print("  BMAD AUTONOMOUS CODING AGENT")
    print("=" * 70)

    # Load BMAD config
    try:
        config = BmadConfig(project_dir)
    except FileNotFoundError as e:
        print(f"\nError: {e}")
        return

    print(f"\nProject: {config.project_name}")
    print(f"Project dir: {config.project_root}")
    print(f"Model: {model}")
    if max_stories:
        print(f"Max stories: {max_stories}")
    print()

    # Validate config
    issues = config.validate()
    for issue in issues:
        print(f"Warning: {issue}")

    if not config.sprint_status_file.exists():
        print("\nError: sprint-status.yaml not found.")
        print("Run the 'sprint-planning' workflow first to generate it.")
        print(f"Expected at: {config.sprint_status_file}")
        return

    # Load sprint tracker
    tracker = SprintTracker(config.sprint_status_file)
    if not tracker.load():
        print("\nError: Failed to load sprint-status.yaml")
        return

    print(tracker.get_summary())
    print()

    # Main loop
    stories_completed = 0

    while True:
        # Check max stories limit
        if max_stories and stories_completed >= max_stories:
            print(f"\nReached max stories limit ({max_stories})")
            break

        # Check if all done
        tracker.load()  # Reload to pick up changes from agent session
        if tracker.is_all_done():
            print("\nAll stories completed!")
            break

        # Find next story: prefer in-progress (resume) over ready-for-dev
        story_key = tracker.get_in_progress_story()
        is_resume = story_key is not None

        if not story_key:
            story_key = tracker.get_next_story()
            is_resume = False

        if not story_key:
            print("\nNo ready-for-dev or in-progress stories found.")
            print("Run 'create-story' workflow to create story files,")
            print("or 'sprint-planning' to update sprint status.")
            break

        # Find story file
        story_file = config.find_story_file(story_key)
        if not story_file:
            print(f"\nError: Story file not found for '{story_key}'")
            print(f"Expected in: {config.implementation_artifacts}")
            print("Skipping this story...")
            # Mark as backlog to avoid infinite loop
            tracker.update_story_status(story_key, "backlog")
            continue

        # Read story content
        story_content = story_file.read_text(encoding="utf-8")
        sprint_status_rel = str(config.sprint_status_file.relative_to(config.project_root))

        # Print session header
        action = "RESUMING" if is_resume else "STARTING"
        print("\n" + "=" * 70)
        print(f"  {action} STORY: {story_key}")
        print("=" * 70)
        print(f"  Story file: {story_file}")
        print()

        # Build prompt
        if is_resume:
            prompt = build_resume_prompt(story_key, story_content, sprint_status_rel)
        else:
            prompt = build_story_prompt(story_key, story_content, sprint_status_rel)

        # Run agent session
        status, response = await run_agent_session(project_dir, model, prompt)

        # Reload tracker to check if agent updated statuses
        tracker.load()
        current_status = tracker._statuses.get(story_key, "unknown")

        if current_status in (STATUS_REVIEW, STATUS_DONE):
            stories_completed += 1
            print(f"\nStory {story_key} → {current_status}")
        elif status == "error":
            print(f"\nSession error on story {story_key}")
            print("Will retry with a fresh session...")
        else:
            # Agent session ended but story not yet in review/done
            # This could mean the session hit max_turns or the agent needs more work
            print(f"\nStory {story_key} still {current_status} after session")
            print("Will continue in next session...")

        # Progress summary
        print()
        print(tracker.get_summary())

        # Delay between sessions
        print(f"\nNext session in {AUTO_CONTINUE_DELAY_SECONDS}s...")
        await asyncio.sleep(AUTO_CONTINUE_DELAY_SECONDS)

    # Final summary
    print("\n" + "=" * 70)
    print("  SESSION COMPLETE")
    print("=" * 70)
    print(f"\nStories completed this run: {stories_completed}")
    print()
    tracker.load()
    print(tracker.get_summary())
    print()
