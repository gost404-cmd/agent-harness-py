#!/usr/bin/env python3
"""
BMAD Autonomous Coding Agent
=============================

A harness for long-running autonomous coding driven by BMAD sprint stories.
Reads sprint-status.yaml, picks the next ready story, and runs Claude Agent SDK
sessions to implement each story until completion.

Usage:
    python main.py --project-dir ./my_project
    python main.py --project-dir ./my_project --max-stories 3
    python main.py --project-dir ./my_project --model claude-sonnet-4-5-20250929
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_MODEL = "claude-sonnet-4-5-20250929"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="BMAD Autonomous Coding Agent - Story-driven development harness",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
Examples:
  # Run against a BMAD project (implements all ready stories)
  python main.py --project-dir ./my_project

  # Limit to 3 stories per run
  python main.py --project-dir ./my_project --max-stories 3

  # Use a specific model
  python main.py --project-dir ./my_project --model claude-sonnet-4-5-20250929

Prerequisites:
  1. BMAD installed in the project: npx bmad-method install
  2. Sprint planning completed: sprint-status.yaml exists
  3. Stories created with 'ready-for-dev' status

Environment Variables:
  ANTHROPIC_API_KEY    Your Anthropic API key (required)
  DEFAULT_MODEL        Default model to use (optional)
        """,
    )

    parser.add_argument(
        "--project-dir",
        type=Path,
        required=True,
        help="Path to the BMAD-enabled project directory",
    )

    parser.add_argument(
        "--max-stories",
        type=int,
        default=None,
        help="Maximum number of stories to implement (default: unlimited)",
    )

    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help=f"Claude model to use (default: {DEFAULT_MODEL})",
    )

    return parser.parse_args()


def main() -> None:
    load_dotenv()

    args = parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY environment variable not set")
        print("\nGet your API key from: https://console.anthropic.com/")
        print("\nSet it:")
        print("  export ANTHROPIC_API_KEY='your-api-key-here'")
        print("\nOr create a .env file (see .env.example)")
        sys.exit(1)

    model = args.model or os.environ.get("DEFAULT_MODEL", DEFAULT_MODEL)

    project_dir = args.project_dir
    if not project_dir.is_absolute():
        project_dir = Path.cwd() / project_dir

    if not project_dir.exists():
        print(f"Error: Project directory does not exist: {project_dir}")
        sys.exit(1)

    from agent import run_autonomous_agent

    try:
        asyncio.run(
            run_autonomous_agent(
                project_dir=project_dir,
                model=model,
                max_stories=args.max_stories,
            )
        )
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        print("To resume, run the same command again")
    except Exception as e:
        print(f"\nFatal error: {e}")
        raise


if __name__ == "__main__":
    main()
