# Outlook action board skills

Four Claude Code skills for a daily Outlook board: triage, the board page, local Ignore, and the main run.

## Install

    npx outlook-action-board-skills

This copies the skills into `~/.claude/skills/`. Set `CLAUDE_SKILLS_DIR` to install somewhere else.

## Before the first run

Turn on the Microsoft 365 connector in Claude Desktop (Settings, Connectors, Microsoft 365, Connect). The installer prints the steps.

## Update

Run `npx outlook-action-board-skills` again. It overwrites the four skill folders and keeps anything else in `~/.claude/skills/`.

## Maintainers

`skills/` is a copy of `claude-skills/` in the main project. Refresh it with:

    ./sync.sh "<path to evince-email-triage/claude-skills>"
