"""Agent platform adapters for different AI coding CLIs."""

from __future__ import annotations

import json
from abc import ABC
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class OutputFormat(StrEnum):
    TEXT = "text"
    JSON = "json"


@dataclass
class AgentConfig:
    """YAML-serializable configuration for an agent adapter."""

    command: str
    args: list[str] = field(default_factory=lambda: ["{prompt}"])
    output_format: OutputFormat = OutputFormat.TEXT
    json_result_key: str = "result"
    json_cost_key: str = "cost_usd"
    inject_env: bool = True
    model: str | None = None
    model_flag: str | None = None

    def __post_init__(self) -> None:
        # Coerce string to enum (raises ValueError for invalid values)
        if isinstance(self.output_format, str):
            self.output_format = OutputFormat(self.output_format)
        if not self.command:
            raise ValueError("command must not be empty")
        if not self.args:
            raise ValueError("args must not be empty")
        if "{prompt}" not in self.args:
            raise ValueError("args must contain '{prompt}' placeholder")

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a YAML-compatible dict."""
        entry: dict[str, Any] = {
            "command": self.command,
            "args": self.args,
            "output_format": self.output_format.value,
        }
        if self.output_format == OutputFormat.JSON:
            entry["json_result_key"] = self.json_result_key
            entry["json_cost_key"] = self.json_cost_key
        entry["inject_env"] = self.inject_env
        if self.model is not None:
            entry["model"] = self.model
        if self.model_flag is not None:
            entry["model_flag"] = self.model_flag
        return entry

    @classmethod
    def from_dict(
        cls,
        entry: dict[str, Any],
        default_command: str = "",
        *,
        default_inject_env: bool = False,
    ) -> AgentConfig:
        """Deserialize from a YAML dict with defaults for missing fields.

        ``default_inject_env`` stays False for agents workbench knows nothing
        about — handing the whole environment to an arbitrary CLI is opt-in.
        Entries that override a built-in pass the built-in's own default.
        """
        return cls(
            command=entry.get("command", default_command),
            args=entry.get("args", ["{prompt}"]),
            output_format=entry.get("output_format", "text"),
            json_result_key=entry.get("json_result_key", "result"),
            json_cost_key=entry.get("json_cost_key", "cost_usd"),
            inject_env=entry.get("inject_env", default_inject_env),
            model=entry.get("model"),
            model_flag=entry.get("model_flag"),
        )


class AgentAdapter(ABC):
    """Abstraction for different agent CLI platforms.

    Each adapter holds an ``AgentConfig`` that describes its CLI invocation.
    Built-in adapters set their config directly in ``__init__``.
    Custom adapters are created from YAML via ``from_config()``.
    """

    name: str
    config: AgentConfig

    def parse_output(self, raw: str) -> tuple[str, dict]:
        """Parse agent stdout. Returns (output_text, cost_dict).

        Default implementation handles both text and JSON based on config.
        Override for agents with non-standard output (e.g. NDJSON streams).
        """
        if self.config.output_format == OutputFormat.JSON:
            try:
                data = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                return (raw, {})
            if not isinstance(data, dict):
                return (raw, {})
            result = data.get(self.config.json_result_key, raw)
            if not isinstance(result, str):
                # Structured agent output (e.g. a Pydantic AI output type) still
                # has to reach the pipeline as text.
                result = json.dumps(result)
            cost = data.get(self.config.json_cost_key, {})
            return (result, cost)
        return (raw.strip(), {})

    def build_command(self, prompt: str, cwd: Path, model: str | None = None) -> list[str]:
        """Build the CLI command from config, substituting the prompt.

        ``model`` overrides ``self.config.model`` when provided. If a model is
        resolved and ``self.config.model_flag`` is set, ``[flag, model]`` is
        appended to the args.
        """
        resolved = model or self.config.model
        resolved_args = [a.replace("{prompt}", prompt) for a in self.config.args]
        if resolved and self.config.model_flag:
            resolved_args += [self.config.model_flag, resolved]
        return [self.config.command, *resolved_args]

    def to_config(self) -> dict[str, Any]:
        """Serialize this adapter's config to a YAML-compatible dict."""
        return self.config.to_dict()

    @classmethod
    def from_config(cls, name: str, entry: dict[str, Any]) -> ConfigAdapter:
        """Create a ConfigAdapter from a YAML config dict.

        A YAML entry replaces its built-in wholesale, so an entry that omits
        ``inject_env`` inherits the built-in's value rather than silently
        dropping to opt-out — otherwise run metadata (``WB_*``) never reaches
        the agent and nothing downstream can tag the session with it.
        """
        builtin = BUILTIN_ADAPTERS.get(name)
        if builtin:
            default_inject_env = builtin().config.inject_env
        elif name in REMOVED_BUILTINS:
            default_inject_env = REMOVED_BUILTINS[name].inject_env
        else:
            default_inject_env = False
        config = AgentConfig.from_dict(
            entry,
            default_command=name,
            default_inject_env=default_inject_env,
        )
        return ConfigAdapter(name=name, config=config)


@dataclass
class ConfigAdapter(AgentAdapter):
    """Adapter driven by a YAML config entry from .workbench/agents.yaml."""

    name: str
    config: AgentConfig


class ClaudeAdapter(AgentAdapter):
    """Adapter for the Claude Code CLI."""

    name = "claude"
    ALLOWED_TOOLS = (
        "Edit,Write,Read,Glob,Grep," "Bash(git *),Bash(uv run *),Bash(cd *),Bash(ls *),Bash(npx *)"
    )

    def __init__(self) -> None:
        self.config = AgentConfig(
            command="claude",
            args=[
                "-p",
                "{prompt}",
                "--output-format",
                "json",
                "--allowedTools",
                self.ALLOWED_TOOLS,
            ],
            output_format=OutputFormat.JSON,
            json_result_key="result",
            json_cost_key="cost_usd",
            model_flag="--model",
        )


class ClaudeYoloAdapter(AgentAdapter):
    """Claude Code adapter that bypasses all permission checks."""

    name = "claude-yolo"

    def __init__(self) -> None:
        self.config = AgentConfig(
            command="claude",
            args=[
                "-p",
                "{prompt}",
                "--output-format",
                "json",
                "--dangerously-skip-permissions",
            ],
            output_format=OutputFormat.JSON,
            json_result_key="result",
            json_cost_key="cost_usd",
            model_flag="--model",
        )


class CodexAdapter(AgentAdapter):
    """Adapter for the Codex CLI (OpenAI).

    Uses ``codex exec`` for non-interactive execution with JSON output.
    Parses newline-delimited JSON events, extracting the last agent message.
    """

    name = "codex"

    def __init__(self) -> None:
        self.config = AgentConfig(
            command="codex",
            args=["exec", "--dangerously-bypass-approvals-and-sandbox", "--json", "{prompt}"],
            output_format=OutputFormat.JSON,
            json_result_key="result",
            json_cost_key="cost_usd",
            model_flag="--model",
        )

    def build_command(self, prompt: str, cwd: Path, model: str | None = None) -> list[str]:
        """Insert the model flag *before* the positional prompt arg.

        codex's prompt is positional, so a trailing flag would be swallowed
        into the prompt.
        """
        resolved = model or self.config.model
        args: list[str] = []
        for a in self.config.args:
            if a == "{prompt}":
                if resolved and self.config.model_flag:
                    args += [self.config.model_flag, resolved]
                args.append(prompt)
            else:
                args.append(a.replace("{prompt}", prompt))
        return [self.config.command, *args]

    def parse_output(self, raw: str) -> tuple[str, dict]:
        # codex exec --json outputs newline-delimited JSON events
        # The last completed agent_message item contains the final response.
        # Retain support for the legacy message/assistant event shape so output
        # from older Codex CLI versions remains readable.
        lines = raw.strip().split("\n")
        last_message = ""
        for line in reversed(lines):
            try:
                data = json.loads(line)
                item = data.get("item", {})
                if data.get("type") == "item.completed" and item.get("type") == "agent_message":
                    last_message = item.get("text", "")
                    break
                if data.get("type") == "message" and data.get("role") == "assistant":
                    last_message = data.get("content", "")
                    break
            except (json.JSONDecodeError, TypeError):
                continue
        return (last_message or raw.strip(), {})


class GrokAdapter(AgentAdapter):
    """Adapter for the Grok Build CLI (xAI).

    Uses ``grok -p`` for a single-turn headless run with ``--always-approve``
    so tool calls never wait on a prompt.
    """

    name = "grok"

    def __init__(self) -> None:
        self.config = AgentConfig(
            command="grok",
            args=["-p", "{prompt}", "--always-approve", "--output-format", "plain"],
            output_format=OutputFormat.TEXT,
            inject_env=True,
            model_flag="--model",
        )


class PiAdapter(AgentAdapter):
    """Adapter for the Pi coding agent CLI.

    Uses ``pi -p`` (print mode): process the prompt, write the answer to
    stdout and exit. Print mode does not prompt for approvals.
    """

    name = "pi"

    def __init__(self) -> None:
        self.config = AgentConfig(
            command="pi",
            args=["-p", "{prompt}"],
            output_format=OutputFormat.TEXT,
            inject_env=True,
            model_flag="--model",
        )


class PaxAdapter(AgentAdapter):
    """Adapter for Pax, the Pydantic AI terminal agent.

    Uses ``pax -p`` with ``--output-format json``; the answer is under the
    ``output`` key. Pax has no per-launch approval flag: it follows its
    ``permissions`` setting, which defaults to ``auto``. To run your own
    Pydantic AI agent, define a custom agents.yaml entry whose args add
    ``-a module:attr``.
    """

    name = "pax"

    def __init__(self) -> None:
        self.config = AgentConfig(
            command="pax",
            args=["-p", "{prompt}", "--output-format", "json"],
            output_format=OutputFormat.JSON,
            json_result_key="output",
            json_cost_key="cost_usd",
            inject_env=True,
            model_flag="--model",
        )


class CopilotAdapter(AgentAdapter):
    """Adapter for the GitHub Copilot CLI.

    Uses ``copilot -p`` for programmatic execution with JSONL output.
    Parses newline-delimited JSON events, extracting the last assistant message.
    See https://docs.github.com/en/copilot/reference/copilot-cli-reference
    """

    name = "copilot"

    def __init__(self) -> None:
        self.config = AgentConfig(
            command="copilot",
            args=[
                "-p",
                "{prompt}",
                "--output-format",
                "json",
                "--no-ask-user",
            ],
            output_format=OutputFormat.JSON,
            json_result_key="result",
            json_cost_key="cost_usd",
            model_flag="--model",
        )

    def parse_output(self, raw: str) -> tuple[str, dict]:
        # copilot -p --output-format json outputs JSONL (one JSON object per line)
        lines = raw.strip().split("\n")
        last_message = ""
        for line in reversed(lines):
            try:
                data = json.loads(line)
                # Try common message shapes
                if data.get("type") == "message" and data.get("role") == "assistant":
                    last_message = data.get("content", "")
                    break
                if "result" in data:
                    last_message = data["result"]
                    break
                if "message" in data:
                    last_message = data["message"]
                    break
            except (json.JSONDecodeError, TypeError):
                continue
        return (last_message or raw.strip(), {})


class AntigravityAdapter(AgentAdapter):
    """Adapter for the Google Antigravity CLI (agy)."""

    name = "antigravity"

    def __init__(self) -> None:
        self.config = AgentConfig(
            command="agy",
            args=["-p", "{prompt}", "--dangerously-skip-permissions"],
            output_format=OutputFormat.TEXT,
            inject_env=True,
            model_flag="--model",
        )


class OpencodeAdapter(AgentAdapter):
    """Adapter for the OpenCode CLI."""

    name = "opencode"

    def __init__(self) -> None:
        self.config = AgentConfig(
            command="opencode",
            args=["run", "--auto", "{prompt}"],
            output_format=OutputFormat.TEXT,
            inject_env=True,
            model_flag="--model",
        )


class KimiAdapter(AgentAdapter):
    """Adapter for Kimi Code CLI.

    Uses ``kimi -p`` for non-interactive execution. Kimi's prompt mode uses
    automatic permissions and writes Assistant output to stdout as plain text.
    See https://www.kimi.com/code/docs/en/kimi-code-cli/reference/kimi-command.html
    """

    name = "kimi"

    def __init__(self) -> None:
        self.config = AgentConfig(
            command="kimi",
            args=["-p", "{prompt}"],
            output_format=OutputFormat.TEXT,
            inject_env=True,
            model_flag="--model",
        )


class GenericAdapter(AgentAdapter):
    """Fallback adapter for unknown agent commands."""

    def __init__(self, agent_cmd: str) -> None:
        self.name = agent_cmd
        self.config = AgentConfig(command=agent_cmd, args=["{prompt}"])


BUILTIN_ADAPTERS: dict[str, type[AgentAdapter]] = {
    "claude": ClaudeAdapter,
    "claude-yolo": ClaudeYoloAdapter,
    "antigravity": AntigravityAdapter,
    "opencode": OpencodeAdapter,
    "kimi": KimiAdapter,
    "codex": CodexAdapter,
    "grok": GrokAdapter,
    "pi": PiAdapter,
    "pax": PaxAdapter,
    "copilot": CopilotAdapter,
}


class RemovedAgentError(ValueError):
    """Raised when an agent name that used to be built in is requested without a YAML entry."""


# Agents that used to be built in. A YAML entry with one of these names keeps
# the old defaults (notably inject_env); without one, get_adapter raises
# RemovedAgentError with the entry that restores it, instead of falling
# through to GenericAdapter and running an unrelated binary of the same name.
REMOVED_BUILTINS: dict[str, AgentConfig] = {
    "cursor": AgentConfig(
        command="agent",
        args=["-p", "{prompt}", "--output-format", "text"],
        output_format=OutputFormat.TEXT,
        model_flag="--model",
    ),
}


def _removed_agent_message(name: str) -> str:
    import textwrap

    import yaml

    entry = yaml.safe_dump(
        {name: REMOVED_BUILTINS[name].to_dict()},
        sort_keys=False,
        default_flow_style=None,
    )
    return (
        f"'{name}' is no longer built in. It may be named by --agent or by a role's "
        f"`agent:` in profile.yaml. To keep using it, add this entry under `agents:` "
        f"in .workbench/agents.yaml:\n\n{textwrap.indent(entry, '  ')}"
    )


def default_agents_config() -> dict[str, dict[str, Any]]:
    """Generate the default agents.yaml config from all built-in adapters."""
    return {name: cls().to_config() for name, cls in BUILTIN_ADAPTERS.items()}


def _load_yaml_config(config_path: Path) -> dict[str, Any]:
    """Load agents config from a YAML file."""
    try:
        import yaml
    except ImportError:
        raise ImportError(
            "PyYAML is required for custom agent configs. Install it with: pip install pyyaml"
        )
    with open(config_path) as f:
        return yaml.safe_load(f) or {}


def _coerce_config_paths(arg: Path | list[Path] | None) -> list[Path] | None:
    """Accept legacy single-path arg or new list-of-paths."""
    if arg is None:
        return None
    if isinstance(arg, Path):
        return [arg]
    return list(arg)


def get_adapter(
    agent_cmd: str,
    config_paths: Path | list[Path] | None = None,
) -> AgentAdapter:
    """Return the adapter for agent_cmd.

    Resolution order for the agent definition:
    1. Iterate config_paths (highest precedence first). For each path that
       exists and parses, check if it defines agent_cmd. Return that
       ConfigAdapter if so.
    2. Removed built-ins (see ``REMOVED_BUILTINS``) raise RemovedAgentError.
    3. Built-in adapters (claude, claude-yolo, antigravity, opencode, kimi,
       codex, grok, pi, pax, copilot).
    4. GenericAdapter fallback.

    Per-agent precedence: the highest-precedence file containing agent_cmd wins
    entirely (no inter-file merging of a single agent's fields).

    Accepts a single ``Path`` for backward compatibility; coerced to a one-item
    list internally.
    """
    paths = _coerce_config_paths(config_paths)
    if paths:
        for config_path in paths:
            if not config_path.exists():
                continue
            config = _load_yaml_config(config_path)
            agents = config.get("agents", {})
            if agent_cmd in agents:
                return AgentAdapter.from_config(agent_cmd, agents[agent_cmd])

    if agent_cmd in REMOVED_BUILTINS:
        raise RemovedAgentError(_removed_agent_message(agent_cmd))
    if agent_cmd in BUILTIN_ADAPTERS:
        return BUILTIN_ADAPTERS[agent_cmd]()
    return GenericAdapter(agent_cmd)
