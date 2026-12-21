"""Tests for agent platform adapters."""

import json
from pathlib import Path

import pytest

from workbench.adapters import (
    BUILTIN_ADAPTERS,
    AgentAdapter,
    AgentConfig,
    AntigravityAdapter,
    ClaudeAdapter,
    ClaudeYoloAdapter,
    CodexAdapter,
    ConfigAdapter,
    CopilotAdapter,
    GenericAdapter,
    GrokAdapter,
    KimiAdapter,
    OpencodeAdapter,
    OutputFormat,
    PaxAdapter,
    PiAdapter,
    RemovedAgentError,
    default_agents_config,
    get_adapter,
)


class TestClaudeAdapter:
    def setup_method(self):
        self.adapter = ClaudeAdapter()

    def test_name(self):
        assert self.adapter.name == "claude"

    def test_build_command(self, tmp_path):
        cmd = self.adapter.build_command("do something", tmp_path)
        assert cmd == [
            "claude",
            "-p",
            "do something",
            "--output-format",
            "json",
            "--allowedTools",
            ClaudeAdapter.ALLOWED_TOOLS,
        ]

    def test_parse_output_valid_json(self):
        raw = json.dumps({"result": "done", "cost_usd": {"input": 0.01}})
        text, cost = self.adapter.parse_output(raw)
        assert text == "done"
        assert cost == {"input": 0.01}

    def test_parse_output_missing_keys(self):
        raw = json.dumps({"other": "data"})
        text, cost = self.adapter.parse_output(raw)
        assert text == raw  # falls back to raw when result key missing
        assert cost == {}

    def test_parse_output_invalid_json(self):
        raw = "not json at all"
        text, cost = self.adapter.parse_output(raw)
        assert text == raw
        assert cost == {}

    def test_is_agent_adapter(self):
        assert isinstance(self.adapter, AgentAdapter)


class TestClaudeYoloAdapter:
    def setup_method(self):
        self.adapter = ClaudeYoloAdapter()

    def test_name(self):
        assert self.adapter.name == "claude-yolo"

    def test_build_command(self, tmp_path):
        cmd = self.adapter.build_command("do something", tmp_path)
        assert cmd == [
            "claude",
            "-p",
            "do something",
            "--output-format",
            "json",
            "--dangerously-skip-permissions",
        ]

    def test_is_agent_adapter(self):
        assert isinstance(self.adapter, AgentAdapter)


class TestCodexAdapter:
    def setup_method(self):
        self.adapter = CodexAdapter()

    def test_name(self):
        assert self.adapter.name == "codex"

    def test_build_command(self, tmp_path):
        cmd = self.adapter.build_command("fix bug", tmp_path)
        assert cmd == [
            "codex",
            "exec",
            "--dangerously-bypass-approvals-and-sandbox",
            "--json",
            "fix bug",
        ]

    def test_parse_output_jsonl_agent_message(self):
        lines = [
            json.dumps({"type": "thread.started", "thread_id": "thread-1"}),
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {"id": "item-1", "type": "agent_message", "text": "done"},
                }
            ),
            json.dumps({"type": "turn.completed", "usage": {"input_tokens": 10}}),
        ]
        raw = "\n".join(lines)
        text, cost = self.adapter.parse_output(raw)
        assert text == "done"
        assert cost == {}

    def test_parse_output_legacy_ndjson_assistant_message(self):
        lines = [
            json.dumps({"type": "message", "role": "user", "content": "fix bug"}),
            json.dumps({"type": "message", "role": "assistant", "content": "done"}),
        ]
        raw = "\n".join(lines)
        text, cost = self.adapter.parse_output(raw)
        assert text == "done"
        assert cost == {}

    def test_parse_output_no_assistant_message_falls_back(self):
        raw = "plain text output"
        text, cost = self.adapter.parse_output(raw)
        assert text == "plain text output"
        assert cost == {}

    def test_parse_output_multiple_assistant_messages_takes_last(self):
        lines = [
            json.dumps(
                {"type": "item.completed", "item": {"type": "agent_message", "text": "first"}}
            ),
            json.dumps(
                {"type": "item.completed", "item": {"type": "agent_message", "text": "second"}}
            ),
        ]
        raw = "\n".join(lines)
        text, cost = self.adapter.parse_output(raw)
        assert text == "second"
        assert cost == {}

    def test_is_agent_adapter(self):
        assert isinstance(self.adapter, AgentAdapter)


class TestAntigravityAdapter:
    def setup_method(self):
        self.adapter = AntigravityAdapter()

    def test_name(self):
        assert self.adapter.name == "antigravity"

    def test_build_command_no_model(self, tmp_path):
        cmd = self.adapter.build_command("refactor module", tmp_path)
        assert cmd == ["agy", "-p", "refactor module", "--dangerously-skip-permissions"]

    def test_build_command_with_model(self, tmp_path):
        cmd = self.adapter.build_command(
            "refactor module", tmp_path, model="Gemini 3.5 Flash (High)"
        )
        assert cmd == [
            "agy",
            "-p",
            "refactor module",
            "--dangerously-skip-permissions",
            "--model",
            "Gemini 3.5 Flash (High)",
        ]

    def test_build_command_prompt_with_special_chars(self, tmp_path):
        prompt = 'fix the "bug" in foo\'s module & run tests'
        cmd = self.adapter.build_command(prompt, tmp_path)
        assert cmd[0] == "agy"
        assert cmd[1] == "-p"
        assert cmd[2] == prompt  # prompt passed as-is, shell escaping is caller's job

    def test_parse_output_plain_text(self):
        text, cost = self.adapter.parse_output("  done successfully  \n")
        assert text == "done successfully"
        assert cost == {}

    def test_parse_output_empty(self):
        text, cost = self.adapter.parse_output("")
        assert text == ""
        assert cost == {}

    def test_parse_output_multiline(self):
        raw = "line one\nline two\nline three"
        text, cost = self.adapter.parse_output(raw)
        assert text == raw
        assert cost == {}

    def test_output_format_is_text(self):
        assert self.adapter.config.output_format == OutputFormat.TEXT

    def test_inject_env_true(self):
        assert self.adapter.config.inject_env is True

    def test_model_flag(self):
        assert self.adapter.config.model_flag == "--model"

    def test_is_agent_adapter(self):
        assert isinstance(self.adapter, AgentAdapter)


class TestOpencodeAdapter:
    def setup_method(self):
        self.adapter = OpencodeAdapter()

    def test_name(self):
        assert self.adapter.name == "opencode"

    def test_build_command_no_model(self, tmp_path):
        cmd = self.adapter.build_command("refactor module", tmp_path)
        assert cmd == ["opencode", "run", "--auto", "refactor module"]

    def test_build_command_with_model(self, tmp_path):
        cmd = self.adapter.build_command(
            "refactor module", tmp_path, model="anthropic/claude-sonnet-4"
        )
        assert cmd == [
            "opencode",
            "run",
            "--auto",
            "refactor module",
            "--model",
            "anthropic/claude-sonnet-4",
        ]

    def test_build_command_prompt_with_special_chars(self, tmp_path):
        prompt = 'fix the "bug" in foo\'s module & run tests'
        cmd = self.adapter.build_command(prompt, tmp_path)
        assert cmd[0] == "opencode"
        assert cmd[1] == "run"
        assert cmd[2] == "--auto"
        assert cmd[3] == prompt

    def test_parse_output_plain_text(self):
        text, cost = self.adapter.parse_output("  done successfully  \n")
        assert text == "done successfully"
        assert cost == {}

    def test_parse_output_empty(self):
        text, cost = self.adapter.parse_output("")
        assert text == ""
        assert cost == {}

    def test_parse_output_multiline(self):
        raw = "line one\nline two\nline three"
        text, cost = self.adapter.parse_output(raw)
        assert text == raw
        assert cost == {}

    def test_output_format_is_text(self):
        assert self.adapter.config.output_format == OutputFormat.TEXT

    def test_inject_env_true(self):
        assert self.adapter.config.inject_env is True

    def test_model_flag(self):
        assert self.adapter.config.model_flag == "--model"

    def test_is_agent_adapter(self):
        assert isinstance(self.adapter, AgentAdapter)


class TestKimiAdapter:
    def setup_method(self):
        self.adapter = KimiAdapter()

    def test_name(self):
        assert self.adapter.name == "kimi"

    def test_build_command_no_model(self, tmp_path):
        cmd = self.adapter.build_command("refactor module", tmp_path)
        assert cmd == ["kimi", "-p", "refactor module"]

    def test_build_command_with_model(self, tmp_path):
        cmd = self.adapter.build_command(
            "refactor module", tmp_path, model="kimi-code/kimi-for-coding"
        )
        assert cmd == [
            "kimi",
            "-p",
            "refactor module",
            "--model",
            "kimi-code/kimi-for-coding",
        ]

    def test_parse_output_plain_text(self):
        text, cost = self.adapter.parse_output("  done successfully  \n")
        assert text == "done successfully"
        assert cost == {}

    def test_inject_env_true(self):
        assert self.adapter.config.inject_env is True

    def test_is_agent_adapter(self):
        assert isinstance(self.adapter, AgentAdapter)


class TestCopilotAdapter:
    def setup_method(self):
        self.adapter = CopilotAdapter()

    def test_name(self):
        assert self.adapter.name == "copilot"

    def test_build_command(self, tmp_path):
        cmd = self.adapter.build_command("fix bug", tmp_path)
        assert cmd == [
            "copilot",
            "-p",
            "fix bug",
            "--output-format",
            "json",
            "--no-ask-user",
        ]

    def test_parse_output_jsonl_assistant_message(self):
        lines = [
            json.dumps({"type": "message", "role": "user", "content": "fix bug"}),
            json.dumps({"type": "message", "role": "assistant", "content": "done"}),
        ]
        raw = "\n".join(lines)
        text, cost = self.adapter.parse_output(raw)
        assert text == "done"
        assert cost == {}

    def test_parse_output_jsonl_result_key(self):
        raw = json.dumps({"result": "all fixed"})
        text, cost = self.adapter.parse_output(raw)
        assert text == "all fixed"
        assert cost == {}

    def test_parse_output_jsonl_message_key(self):
        raw = json.dumps({"message": "completed task"})
        text, cost = self.adapter.parse_output(raw)
        assert text == "completed task"
        assert cost == {}

    def test_parse_output_no_recognized_format_falls_back(self):
        raw = "plain text output"
        text, cost = self.adapter.parse_output(raw)
        assert text == "plain text output"
        assert cost == {}

    def test_parse_output_multiple_assistant_messages_takes_last(self):
        lines = [
            json.dumps({"type": "message", "role": "assistant", "content": "first"}),
            json.dumps({"type": "message", "role": "assistant", "content": "second"}),
        ]
        raw = "\n".join(lines)
        text, cost = self.adapter.parse_output(raw)
        assert text == "second"
        assert cost == {}

    def test_is_agent_adapter(self):
        assert isinstance(self.adapter, AgentAdapter)


class TestGrokAdapter:
    def test_build_command(self, tmp_path):
        assert GrokAdapter().build_command("do it", tmp_path) == [
            "grok",
            "-p",
            "do it",
            "--always-approve",
            "--output-format",
            "plain",
        ]

    def test_build_command_with_model(self, tmp_path):
        cmd = GrokAdapter().build_command("do it", tmp_path, model="grok-5")
        assert cmd[-2:] == ["--model", "grok-5"]

    def test_parse_output_is_text(self):
        assert GrokAdapter().parse_output("  done\n") == ("done", {})


class TestPiAdapter:
    def test_build_command(self, tmp_path):
        assert PiAdapter().build_command("do it", tmp_path) == ["pi", "-p", "do it"]

    def test_build_command_with_model(self, tmp_path):
        cmd = PiAdapter().build_command("do it", tmp_path, model="anthropic/claude-sonnet-5-5")
        assert cmd == ["pi", "-p", "do it", "--model", "anthropic/claude-sonnet-5-5"]

    def test_parse_output_is_text(self):
        assert PiAdapter().parse_output("done\n") == ("done", {})


class TestPaxAdapter:
    def test_build_command(self, tmp_path):
        assert PaxAdapter().build_command("do it", tmp_path) == [
            "pax",
            "-p",
            "do it",
            "--output-format",
            "json",
        ]

    def test_build_command_with_model(self, tmp_path):
        cmd = PaxAdapter().build_command("do it", tmp_path, model="anthropic:claude-sonnet-5-5")
        assert cmd[-2:] == ["--model", "anthropic:claude-sonnet-5-5"]

    def test_parse_output_reads_output_key(self):
        assert PaxAdapter().parse_output('{"output": "done"}') == ("done", {})

    def test_parse_output_serializes_structured_output(self):
        text, cost = PaxAdapter().parse_output('{"output": {"status": "PASS", "n": 2}}')
        assert json.loads(text) == {"status": "PASS", "n": 2}
        assert cost == {}

    def test_parse_output_falls_back_on_non_json(self):
        assert PaxAdapter().parse_output("Traceback: boom") == ("Traceback: boom", {})

    def test_all_new_adapters_inject_env(self):
        for cls in (GrokAdapter, PiAdapter, PaxAdapter):
            assert cls().config.inject_env is True


class TestRemovedBuiltins:
    def test_cursor_without_yaml_raises_with_migration_hint(self):
        with pytest.raises(RemovedAgentError) as exc:
            get_adapter("cursor")
        msg = str(exc.value)
        assert "no longer built in" in msg
        assert "agents.yaml" in msg
        assert "command: agent" in msg

    def test_migration_hint_is_an_entry_to_add_under_agents(self):
        with pytest.raises(RemovedAgentError) as exc:
            get_adapter("cursor")
        msg = str(exc.value)
        assert "under `agents:`" in msg
        assert "\nagents:\n" not in msg
        assert "\n  cursor:\n" in msg
        assert "profile" in msg

    def test_cursor_yaml_entry_still_resolves(self, tmp_path):
        cfg = tmp_path / "agents.yaml"
        cfg.write_text('agents:\n  cursor:\n    command: agent\n    args: ["-p", "{prompt}"]\n')
        adapter = get_adapter("cursor", cfg)
        assert adapter.config.command == "agent"
        assert adapter.config.inject_env is True

    def test_unknown_agent_still_generic(self):
        assert get_adapter("some-cli").config.command == "some-cli"

    def test_config_adapter_serializes_non_string_json_result(self):
        adapter = AgentAdapter.from_config(
            "my-coder",
            {
                "command": "pax",
                "args": ["-p", "{prompt}"],
                "output_format": "json",
                "json_result_key": "output",
            },
        )
        text, _ = adapter.parse_output('{"output": ["a", "b"]}')
        assert json.loads(text) == ["a", "b"]


class TestGenericAdapter:
    def test_name_matches_cmd(self):
        adapter = GenericAdapter("my-tool")
        assert adapter.name == "my-tool"

    def test_build_command(self, tmp_path):
        adapter = GenericAdapter("my-tool")
        cmd = adapter.build_command("hello", tmp_path)
        assert cmd == ["my-tool", "hello"]

    def test_parse_output(self):
        adapter = GenericAdapter("my-tool")
        text, cost = adapter.parse_output("  output  \n")
        assert text == "output"
        assert cost == {}

    def test_is_agent_adapter(self):
        assert isinstance(GenericAdapter("x"), AgentAdapter)


class TestConfigAdapter:
    def test_build_command_substitutes_prompt(self, tmp_path):
        config = AgentConfig(command="my-cli", args=["--headless", "{prompt}", "--verbose"])
        adapter = ConfigAdapter(name="custom", config=config)
        cmd = adapter.build_command("do work", tmp_path)
        assert cmd == ["my-cli", "--headless", "do work", "--verbose"]

    def test_parse_output_text_format(self):
        config = AgentConfig(command="my-cli", args=["{prompt}"], output_format="text")
        adapter = ConfigAdapter(name="custom", config=config)
        text, cost = adapter.parse_output("  some output  \n")
        assert text == "some output"
        assert cost == {}

    def test_parse_output_json_format(self):
        config = AgentConfig(
            command="my-cli",
            args=["{prompt}"],
            output_format="json",
            json_result_key="answer",
            json_cost_key="price",
        )
        adapter = ConfigAdapter(name="custom", config=config)
        raw = json.dumps({"answer": "42", "price": {"total": 0.05}})
        text, cost = adapter.parse_output(raw)
        assert text == "42"
        assert cost == {"total": 0.05}

    def test_parse_output_json_format_invalid(self):
        config = AgentConfig(command="my-cli", args=["{prompt}"], output_format="json")
        adapter = ConfigAdapter(name="custom", config=config)
        text, cost = adapter.parse_output("not json")
        assert text == "not json"
        assert cost == {}

    def test_parse_output_json_missing_keys(self):
        config = AgentConfig(
            command="my-cli",
            args=["{prompt}"],
            output_format="json",
            json_result_key="answer",
            json_cost_key="price",
        )
        adapter = ConfigAdapter(name="custom", config=config)
        raw = json.dumps({"unrelated": "data"})
        text, cost = adapter.parse_output(raw)
        assert text == raw  # falls back to raw
        assert cost == {}

    def test_is_agent_adapter(self):
        config = AgentConfig(command="x", args=["{prompt}"])
        adapter = ConfigAdapter(name="x", config=config)
        assert isinstance(adapter, AgentAdapter)


class TestAgentConfig:
    def test_valid_text_config(self):
        config = AgentConfig(command="my-cli", args=["{prompt}"])
        assert config.output_format == OutputFormat.TEXT

    def test_valid_json_config(self):
        config = AgentConfig(command="my-cli", args=["{prompt}"], output_format="json")
        assert config.output_format == OutputFormat.JSON

    def test_invalid_output_format(self):
        with pytest.raises(ValueError, match="is not a valid OutputFormat"):
            AgentConfig(command="my-cli", args=["{prompt}"], output_format="xml")

    def test_empty_command(self):
        with pytest.raises(ValueError, match="command must not be empty"):
            AgentConfig(command="", args=["{prompt}"])

    def test_empty_args(self):
        with pytest.raises(ValueError, match="args must not be empty"):
            AgentConfig(command="my-cli", args=[])

    def test_missing_prompt_placeholder(self):
        with pytest.raises(ValueError, match="must contain"):
            AgentConfig(command="my-cli", args=["--flag"])

    def test_to_dict_text(self):
        config = AgentConfig(command="my-cli", args=["{prompt}"])
        d = config.to_dict()
        assert d == {
            "command": "my-cli",
            "args": ["{prompt}"],
            "output_format": "text",
            "inject_env": True,
        }
        assert "json_result_key" not in d

    def test_to_dict_json(self):
        config = AgentConfig(
            command="my-cli",
            args=["{prompt}"],
            output_format="json",
            json_result_key="answer",
            json_cost_key="price",
        )
        d = config.to_dict()
        assert d["json_result_key"] == "answer"
        assert d["json_cost_key"] == "price"

    def test_from_dict_minimal(self):
        config = AgentConfig.from_dict({"command": "my-cli"})
        assert config.command == "my-cli"
        assert config.args == ["{prompt}"]
        assert config.output_format == OutputFormat.TEXT

    def test_from_dict_full(self):
        config = AgentConfig.from_dict(
            {
                "command": "my-cli",
                "args": ["--flag", "{prompt}"],
                "output_format": "json",
                "json_result_key": "answer",
                "json_cost_key": "price",
            }
        )
        assert config.output_format == OutputFormat.JSON
        assert config.json_result_key == "answer"

    def test_builtin_adapters_inject_env_default_true(self):
        assert ClaudeAdapter().config.inject_env is True
        assert CodexAdapter().config.inject_env is True
        assert AntigravityAdapter().config.inject_env is True

    def test_from_dict_inject_env_defaults_false(self):
        config = AgentConfig.from_dict({"command": "x", "args": ["{prompt}"]})
        assert config.inject_env is False

    def test_yaml_override_of_builtin_keeps_env_injection(self, tmp_path):
        """A YAML entry for a built-in name inherits the built-in's inject_env.

        The entry replaces the built-in wholesale, so without this an
        agents.yaml that just omits inject_env silently turns off WB_*
        injection for claude/codex — the run metadata never reaches the agent.
        """
        path = tmp_path / "agents.yaml"
        path.write_text(
            "agents:\n"
            "  claude:\n"
            "    command: claude\n"
            "    args: ['-p', '{prompt}']\n"
            "  codex:\n"
            "    command: codex\n"
            "    args: ['exec', '{prompt}']\n"
        )

        assert get_adapter("claude", [path]).config.inject_env is True
        assert get_adapter("codex", [path]).config.inject_env is True

    def test_yaml_override_can_still_opt_out(self, tmp_path):
        path = tmp_path / "agents.yaml"
        path.write_text(
            "agents:\n"
            "  claude:\n"
            "    command: claude\n"
            "    args: ['-p', '{prompt}']\n"
            "    inject_env: false\n"
        )

        assert get_adapter("claude", [path]).config.inject_env is False

    def test_unknown_yaml_agent_stays_opt_in(self, tmp_path):
        path = tmp_path / "agents.yaml"
        path.write_text("agents:\n  mycli:\n    command: mycli\n    args: ['{prompt}']\n")

        assert get_adapter("mycli", [path]).config.inject_env is False

    def test_from_dict_inject_env_opt_in(self):
        config = AgentConfig.from_dict({"command": "x", "args": ["{prompt}"], "inject_env": True})
        assert config.inject_env is True

    def test_round_trip_inject_env_true(self):
        original = AgentConfig(command="my-cli", args=["{prompt}"], inject_env=True)
        restored = AgentConfig.from_dict(original.to_dict())
        assert restored.inject_env == original.inject_env

    def test_round_trip_inject_env_false(self):
        original = AgentConfig(command="my-cli", args=["{prompt}"], inject_env=False)
        restored = AgentConfig.from_dict(original.to_dict())
        assert restored.inject_env == original.inject_env

    def test_round_trip(self):
        original = AgentConfig(
            command="my-cli",
            args=["--headless", "{prompt}"],
            output_format="json",
            json_result_key="out",
            json_cost_key="cost",
        )
        restored = AgentConfig.from_dict(original.to_dict())
        assert restored.command == original.command
        assert restored.args == original.args
        assert restored.output_format == original.output_format
        assert restored.json_result_key == original.json_result_key
        assert restored.json_cost_key == original.json_cost_key


class TestAgentConfigModel:
    def test_defaults_none(self):
        config = AgentConfig(command="my-cli", args=["{prompt}"])
        assert config.model is None
        assert config.model_flag is None

    def test_to_dict_omits_when_none(self):
        config = AgentConfig(command="my-cli", args=["{prompt}"])
        d = config.to_dict()
        assert "model" not in d
        assert "model_flag" not in d

    def test_to_dict_includes_when_set(self):
        config = AgentConfig(
            command="my-cli",
            args=["{prompt}"],
            model="my-model-1",
            model_flag="--model",
        )
        d = config.to_dict()
        assert d["model"] == "my-model-1"
        assert d["model_flag"] == "--model"

    def test_to_dict_includes_model_flag_alone(self):
        config = AgentConfig(command="my-cli", args=["{prompt}"], model_flag="--model")
        d = config.to_dict()
        assert "model" not in d
        assert d["model_flag"] == "--model"

    def test_from_dict_reads_model_fields(self):
        config = AgentConfig.from_dict(
            {
                "command": "my-cli",
                "model": "foo-1",
                "model_flag": "-m",
            }
        )
        assert config.model == "foo-1"
        assert config.model_flag == "-m"

    def test_from_dict_missing_model_fields_none(self):
        config = AgentConfig.from_dict({"command": "my-cli"})
        assert config.model is None
        assert config.model_flag is None

    def test_round_trip_model_fields(self):
        original = AgentConfig(
            command="my-cli",
            args=["{prompt}"],
            model="some-model",
            model_flag="--model",
        )
        restored = AgentConfig.from_dict(original.to_dict())
        assert restored.model == original.model
        assert restored.model_flag == original.model_flag


class TestBuildCommandModel:
    def test_claude_appends_model_flag(self, tmp_path):
        cmd = ClaudeAdapter().build_command("p", tmp_path, model="claude-opus-4-8")
        assert cmd[-2:] == ["--model", "claude-opus-4-8"]

    def test_claude_uses_config_default_model(self, tmp_path):
        adapter = ClaudeAdapter()
        adapter.config.model = "claude-default"
        cmd = adapter.build_command("p", tmp_path)
        assert cmd[-2:] == ["--model", "claude-default"]

    def test_claude_caller_model_overrides_config(self, tmp_path):
        adapter = ClaudeAdapter()
        adapter.config.model = "claude-default"
        cmd = adapter.build_command("p", tmp_path, model="claude-override")
        assert cmd[-2:] == ["--model", "claude-override"]

    def test_claude_no_model_appends_nothing(self, tmp_path):
        cmd = ClaudeAdapter().build_command("p", tmp_path)
        assert "--model" not in cmd

    def test_codex_inserts_model_before_prompt(self, tmp_path):
        cmd = CodexAdapter().build_command("p", tmp_path, model="gpt-5-codex")
        assert "--model" in cmd
        assert cmd.index("--model") < cmd.index("p")
        assert cmd[cmd.index("--model") + 1] == "gpt-5-codex"

    def test_codex_no_model_unchanged(self, tmp_path):
        cmd = CodexAdapter().build_command("p", tmp_path)
        assert cmd == [
            "codex",
            "exec",
            "--dangerously-bypass-approvals-and-sandbox",
            "--json",
            "p",
        ]

    def test_codex_uses_config_default_model(self, tmp_path):
        adapter = CodexAdapter()
        adapter.config.model = "codex-default"
        cmd = adapter.build_command("p", tmp_path)
        assert "--model" in cmd
        assert cmd.index("--model") < cmd.index("p")

    def test_generic_with_model_arg_but_no_flag_injects_nothing(self, tmp_path):
        adapter = GenericAdapter("my-tool")
        cmd = adapter.build_command("hello", tmp_path, model="some-model")
        assert cmd == ["my-tool", "hello"]
        assert "--model" not in cmd

    def test_config_adapter_with_model_flag(self, tmp_path):
        config = AgentConfig(
            command="my-cli",
            args=["--headless", "{prompt}"],
            model_flag="-m",
        )
        adapter = ConfigAdapter(name="custom", config=config)
        cmd = adapter.build_command("work", tmp_path, model="model-x")
        assert cmd == ["my-cli", "--headless", "work", "-m", "model-x"]


class TestDefaultAgentsConfigModelFlag:
    def test_builtin_adapters_have_model_flag(self):
        for name in (
            "claude",
            "claude-yolo",
            "codex",
            "antigravity",
            "opencode",
            "kimi",
            "grok",
            "pi",
            "pax",
            "copilot",
        ):
            adapter = BUILTIN_ADAPTERS[name]()
            assert adapter.config.model_flag == "--model", name

    def test_default_agents_config_surfaces_model_flag(self):
        cfg = default_agents_config()
        for name in (
            "claude",
            "claude-yolo",
            "codex",
            "antigravity",
            "opencode",
            "kimi",
            "grok",
            "pi",
            "pax",
            "copilot",
        ):
            assert cfg[name].get("model_flag") == "--model", name

    def test_default_agents_config_has_distinct_claude_permission_modes(self):
        cfg = default_agents_config()
        assert "--allowedTools" in cfg["claude"]["args"]
        assert "--dangerously-skip-permissions" not in cfg["claude"]["args"]
        assert "--dangerously-skip-permissions" in cfg["claude-yolo"]["args"]
        assert "--allowedTools" not in cfg["claude-yolo"]["args"]

    def test_default_agents_config_omits_model_when_unset(self):
        cfg = default_agents_config()
        for name in (
            "claude",
            "claude-yolo",
            "codex",
            "antigravity",
            "opencode",
            "kimi",
            "grok",
            "pi",
            "pax",
            "copilot",
        ):
            assert "model" not in cfg[name], name

    def test_default_agents_config_includes_opencode(self):
        cfg = default_agents_config()
        assert cfg["opencode"] == {
            "command": "opencode",
            "args": ["run", "--auto", "{prompt}"],
            "output_format": "text",
            "inject_env": True,
            "model_flag": "--model",
        }

    def test_default_agents_config_includes_kimi(self):
        cfg = default_agents_config()
        assert cfg["kimi"] == {
            "command": "kimi",
            "args": ["-p", "{prompt}"],
            "output_format": "text",
            "inject_env": True,
            "model_flag": "--model",
        }


class TestGetAdapter:
    def test_returns_claude_adapter(self):
        adapter = get_adapter("claude")
        assert isinstance(adapter, ClaudeAdapter)

    def test_returns_claude_yolo_adapter(self):
        adapter = get_adapter("claude-yolo")
        assert isinstance(adapter, ClaudeYoloAdapter)

    def test_returns_codex_adapter(self):
        adapter = get_adapter("codex")
        assert isinstance(adapter, CodexAdapter)

    def test_returns_antigravity_adapter(self):
        adapter = get_adapter("antigravity")
        assert isinstance(adapter, AntigravityAdapter)

    def test_returns_opencode_adapter(self):
        adapter = get_adapter("opencode")
        assert isinstance(adapter, OpencodeAdapter)

    def test_returns_kimi_adapter(self):
        adapter = get_adapter("kimi")
        assert isinstance(adapter, KimiAdapter)

    def test_returns_copilot_adapter(self):
        adapter = get_adapter("copilot")
        assert isinstance(adapter, CopilotAdapter)

    def test_returns_generic_for_unknown(self):
        adapter = get_adapter("some-random-tool")
        assert isinstance(adapter, GenericAdapter)
        assert adapter.name == "some-random-tool"

    def test_config_path_not_exists_falls_through(self, tmp_path):
        adapter = get_adapter("claude", config_paths=tmp_path / "nonexistent.yaml")
        assert isinstance(adapter, ClaudeAdapter)

    def test_config_adapter_from_yaml(self, tmp_path):
        config_file = tmp_path / "agents.yaml"
        config_file.write_text(
            "agents:\n"
            "  my-agent:\n"
            "    command: my-agent-cli\n"
            "    args:\n"
            "      - '--headless'\n"
            "      - '{prompt}'\n"
            "    output_format: json\n"
            "    json_result_key: result\n"
            "    json_cost_key: cost_usd\n"
        )
        adapter = get_adapter("my-agent", config_paths=config_file)
        assert isinstance(adapter, ConfigAdapter)
        assert adapter.name == "my-agent"
        assert adapter.config.command == "my-agent-cli"
        assert adapter.config.output_format == OutputFormat.JSON

        cmd = adapter.build_command("test prompt", tmp_path)
        assert cmd == ["my-agent-cli", "--headless", "test prompt"]

    def test_config_agent_not_in_yaml_falls_through(self, tmp_path):
        config_file = tmp_path / "agents.yaml"
        config_file.write_text("agents:\n  other-agent:\n    command: other\n")
        adapter = get_adapter("claude", config_paths=config_file)
        assert isinstance(adapter, ClaudeAdapter)

    def test_config_overrides_builtin(self, tmp_path):
        """Config entry for 'claude' should override the built-in ClaudeAdapter."""
        config_file = tmp_path / "agents.yaml"
        config_file.write_text(
            "agents:\n" "  claude:\n" "    command: custom-claude\n" "    args: ['{prompt}']\n"
        )
        adapter = get_adapter("claude", config_paths=config_file)
        assert isinstance(adapter, ConfigAdapter)
        assert adapter.config.command == "custom-claude"

    def test_config_defaults(self, tmp_path):
        """Minimal config entry should get sensible defaults."""
        config_file = tmp_path / "agents.yaml"
        config_file.write_text("agents:\n  minimal:\n    command: min-cli\n")
        adapter = get_adapter("minimal", config_paths=config_file)
        assert isinstance(adapter, ConfigAdapter)
        assert adapter.config.args == ["{prompt}"]
        assert adapter.config.output_format == OutputFormat.TEXT
        assert adapter.config.json_result_key == "result"
        assert adapter.config.json_cost_key == "cost_usd"


class TestGetAdapterLayered:
    def test_get_adapter_with_list_uses_first_match(self, tmp_path):
        """Two config files both define 'custom_agent' → first one wins."""
        first = tmp_path / "first.yaml"
        first.write_text(
            "agents:\n" "  custom_agent:\n" "    command: first-cli\n" "    args: ['{prompt}']\n"
        )
        second = tmp_path / "second.yaml"
        second.write_text(
            "agents:\n" "  custom_agent:\n" "    command: second-cli\n" "    args: ['{prompt}']\n"
        )
        adapter = get_adapter("custom_agent", config_paths=[first, second])
        assert isinstance(adapter, ConfigAdapter)
        assert adapter.config.command == "first-cli"

    def test_get_adapter_with_list_falls_through_to_lower_priority(self, tmp_path):
        """Per-plan defines 'agent_a', project defines 'agent_b' →
        get_adapter('agent_b') resolves from project."""
        per_plan = tmp_path / "plan.yaml"
        per_plan.write_text("agents:\n  agent_a:\n    command: a-cli\n    args: ['{prompt}']\n")
        project = tmp_path / "project.yaml"
        project.write_text("agents:\n  agent_b:\n    command: b-cli\n    args: ['{prompt}']\n")
        adapter = get_adapter("agent_b", config_paths=[per_plan, project])
        assert isinstance(adapter, ConfigAdapter)
        assert adapter.config.command == "b-cli"

    def test_get_adapter_with_list_skips_missing_files(self, tmp_path):
        """List includes a non-existent path → skipped without error."""
        missing = tmp_path / "does-not-exist.yaml"
        present = tmp_path / "present.yaml"
        present.write_text("agents:\n  my_agent:\n    command: my-cli\n    args: ['{prompt}']\n")
        adapter = get_adapter("my_agent", config_paths=[missing, present])
        assert isinstance(adapter, ConfigAdapter)
        assert adapter.config.command == "my-cli"

    def test_get_adapter_with_empty_list_uses_builtins(self):
        """Empty list and known builtin name → returns builtin adapter."""
        adapter = get_adapter("claude", config_paths=[])
        assert isinstance(adapter, ClaudeAdapter)

    def test_get_adapter_back_compat_with_single_path(self, tmp_path):
        """Single Path positional arg still works."""
        config_file = tmp_path / "agents.yaml"
        config_file.write_text(
            "agents:\n  my_agent:\n    command: my-cli\n    args: ['{prompt}']\n"
        )
        adapter = get_adapter("my_agent", config_file)
        assert isinstance(adapter, ConfigAdapter)
        assert adapter.config.command == "my-cli"

    def test_get_adapter_back_compat_with_none(self):
        """No config arg returns builtin without errors."""
        adapter = get_adapter("claude")
        assert isinstance(adapter, ClaudeAdapter)
