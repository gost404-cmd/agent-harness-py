#!/usr/bin/env python3
"""
Autonomous Coding Agent
=======================

A harness for long-running autonomous coding with Claude.
Implements the two-agent pattern (initializer + coding agent)
using the Claude Agent SDK.

Usage:
    python main.py --project-dir ./my_project
    python main.py --project-dir ./my_project --max-iterations 5
    python main.py --project-dir ./my_project --model claude-sonnet-4-5-20250929
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


# Default model
DEFAULT_MODEL = "claude-sonnet-4-5-20250929"


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Autonomous Coding Agent - Long-running agent harness",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Start fresh project
  python main.py --project-dir ./my_project

  # Use a specific model
  python main.py --project-dir ./my_project --model claude-sonnet-4-5-20250929

  # Limit iterations for testing
  python main.py --project-dir ./my_project --max-iterations 5

  # Continue existing project
  python main.py --project-dir ./my_project

Environment Variables:
  ANTHROPIC_API_KEY    Your Anthropic API key (required)
  DEFAULT_MODEL        Default model to use (optional)
        """,
    )

    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path("./generations/demo_project"),
        help="Directory for the project (default: ./generations/demo_project)",
    )

    parser.add_argument(
        "--max-iterations",
        type=int,
        default=None,
        help="Maximum number of agent iterations (default: unlimited)",
    )

    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help=f"Claude model to use (default: {DEFAULT_MODEL})",
    )

    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    # Load .env file
    load_dotenv()

    args = parse_args()

    # Check for API key
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY environment variable not set")
        print("\nGet your API key from: https://console.anthropic.com/")
        print("\nThen set it:")
        print("  export ANTHROPIC_API_KEY='your-api-key-here'")
        print("\nOr create a .env file (see .env.example)")
        sys.exit(1)

    # Determine model
    model = args.model or os.environ.get("DEFAULT_MODEL", DEFAULT_MODEL)

    # Resolve project directory
    project_dir = args.project_dir
    if not project_dir.is_absolute():
        project_dir = Path.cwd() / project_dir

    # Import here to avoid import errors if SDK not installed
    from agent import run_autonomous_agent

    # Run the agent
    try:
        asyncio.run(
            run_autonomous_agent(
                project_dir=project_dir,
                model=model,
                max_iterations=args.max_iterations,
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
