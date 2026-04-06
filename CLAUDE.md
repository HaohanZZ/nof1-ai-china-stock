# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Structure

This is a multi-project monorepo:

```
d:\nof1-ai/
├── nof1ai-alpha-arena/   # Main trading bot project (see CLAUDE.md inside)
├── docs/                  # Design documentation (Chinese, Obsidian-style)
├── openspec/              # OpenSpec change management workflow
└── .claude/skills/        # Custom OpenSpec skills
```

## Main Project

**nof1ai-alpha-arena** is an AI-driven autonomous crypto trading bot. All development work should reference the detailed guidance in [nof1ai-alpha-arena/CLAUDE.md](nof1ai-alpha-arena/CLAUDE.md), which covers:

- Build/run commands: `pip install -r requirements.txt`, `python main.py`
- Testing: `pytest`, `pytest -k test_name`
- Architecture: 6-layer design (GUI → Service → Engine → Agent → API → Data)
- Key files: `bot_engine.py` (main loop), `decision_maker.py` (LLM prompts), `hyperliquid_api.py` (trading)

## OpenSpec Workflow

This repository uses **OpenSpec** for structured change management. OpenSpec provides a step-by-step workflow for planning and implementing features.

### Available Skills

| Skill | Purpose |
|-------|---------|
| `/openspec-new-change` | Start a new change with step-by-step artifacts |
| `/openspec-propose` | Generate all artifacts at once for quick proposals |
| `/openspec-explore` | Think through ideas before making changes |
| `/openspec-continue-change` | Continue working on an existing change |
| `/openspec-apply-change` | Implement tasks from a change |
| `/openspec-verify-change` | Validate implementation matches specs |
| `/openspec-sync-specs` | Sync delta specs to main specs |
| `/openspec-archive-change` | Archive completed changes |

### OpenSpec Directory Structure

```
openspec/
├── config.yaml           # Workflow configuration
└── changes/
    └── {change-id}/      # Each change has its own directory
        ├── proposal.md   # Why/What/Capabilities/Impact
        ├── design.md     # Architecture diagrams, data flow
        ├── specs/        # Delta specifications
        ├── tasks.md      # Implementation task list
        └── review-report.md  # Verification results
```

### Typical Workflow

1. `/openspec-new-change` or `/openspec-propose` - Create change proposal
2. `/openspec-explore` - Refine ideas if needed
3. `/openspec-apply-change` - Implement tasks
4. `/openspec-verify-change` - Validate implementation
5. `/openspec-archive-change` - Finalize and archive

## Documentation (docs/)

Design documentation is in Chinese using Obsidian-style markdown with wikilinks:

- `docs/README.md` - Documentation index
- `docs/architecture/` - System architecture, data flow
- `docs/modules/` - Backend, GUI, database module details
- `docs/api/` - Hyperliquid, TAAPI, LLM integration
- `docs/guides/` - Development and testing guides

## Current Active Change

**astock-llm-monitor**: Extending the system for A-share (Chinese stock market) monitoring. Key changes:

- Add A-share data source (Akshare/Tushare)
- Local technical indicator calculation (replacing TAAPI)
- News/announcement analysis module
- Risk alert and report generation
- Enterprise WeChat push notifications
- GUI adaptations for A-share display

See [openspec/changes/astock-llm-monitor/proposal.md](openspec/changes/astock-llm-monitor/proposal.md) for details.

## Working Directory Convention

When working on the main trading bot, operate from `nof1ai-alpha-arena/`. When implementing OpenSpec changes, the implementation code goes into `nof1ai-alpha-arena/src/`.