# Adapter model-selection reference

This table describes how each built-in adapter selects and passes the model to its CLI.

| Adapter | Binary | Headless flag | Model flag | Notes |
|---|---|---|---|---|
| `claude` | `claude` | `-p` | `--model` | Appended at end |
| `codex` | `codex` | `exec --dangerously-bypass-approvals-and-sandbox --json` | `--model` | Inserted before positional prompt |
| `antigravity` | `agy` | `-p` | `--model` | Appended at end; safe to add after `--dangerously-skip-permissions` |
| `opencode` | `opencode` | `run --auto` | `--model` | Appended at end |
| `kimi` | `kimi` | `-p` | `--model` | Appended at end; prompt mode uses automatic permissions |
| `cursor` | `agent` | `-p` | `--model` | Appended at end |
| `grok` | `grok` | `-p` (with `--always-approve`) | `--model` | Appended at end |
| `pi` | `pi` | `-p` | `--model` | Appended at end; accepted after the prompt |
| `pax` | `pax` | `-p` (with `--output-format json`) | `--model` | Appended at end; with `-a`, overrides the agent's own model only when set |
| `copilot` | `copilot` | `-p` | `--model` | Appended at end |
