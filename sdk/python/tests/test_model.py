"""Unit tests for Model base class — default handlers + dispatch."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from apilize_protocol import Model
from apilize_protocol.validation import assert_valid


class _StubModel(Model):
    """A model subclass with only the required overrides."""

    def __init__(self, data_dir: Path) -> None:
        super().__init__(data_dir=data_dir)

    def handle_run(self, msg):
        yield {"type": "progress", "stage": "warmup", "percent": 50}
        yield {"type": "result", "data": {"echoed_x": msg["input"]["x"]}}

    def handle_export(self, msg):
        return {"format": msg["format"], "outputPath": msg["outputPath"], "byteSize": 0}


def _drive_session(model: Model, lines_in: list[str]) -> tuple[list[dict], int]:
    """Run a session against a stub stdin; return parsed stdout lines + exit code."""
    stdin = io.StringIO("\n".join(lines_in) + "\n")
    stdout = io.StringIO()
    exit_code = model.serve(stdin=stdin, stdout=stdout)
    output_lines = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
    return output_lines, exit_code


def test_default_handle_spec_returns_spec_yaml(fixture_data_dir: Path) -> None:
    """
    GIVEN a model with fixture data/spec.yaml
    WHEN a 'spec' message is dispatched
    THEN the response is the parsed spec.yaml validated against spec.schema.json
    """
    output, exit_code = _drive_session(_StubModel(fixture_data_dir), [json.dumps({"type": "spec"})])
    assert exit_code == 0
    assert len(output) == 1
    assert_valid("spec.schema.json", output[0])
    assert output[0]["name"] == "fixture-model"


def test_default_handle_ui_returns_ui_yaml(fixture_data_dir: Path) -> None:
    """
    GIVEN a model with fixture data/ui.yaml
    WHEN a 'ui' message is dispatched
    THEN the response is the parsed ui.yaml validated against ui.schema.json
    """
    output, _ = _drive_session(_StubModel(fixture_data_dir), [json.dumps({"type": "ui"})])
    assert_valid("ui.schema.json", output[0])


def test_default_handle_i18n_supported_locale(fixture_data_dir: Path) -> None:
    """
    GIVEN a model with data/i18n/en.yaml
    WHEN an 'i18n' message with locale='en' is dispatched
    THEN the response validates against i18n.schema.json
    """
    output, _ = _drive_session(
        _StubModel(fixture_data_dir),
        [json.dumps({"type": "i18n", "locale": "en"})],
    )
    assert_valid("i18n.schema.json", output[0])


def test_default_handle_i18n_unsupported_locale_emits_error(fixture_data_dir: Path) -> None:
    """
    GIVEN a model without data/i18n/fr.yaml
    WHEN an 'i18n' message with locale='fr' is dispatched
    THEN a per-message error with code='UNSUPPORTED_LOCALE' is emitted
      AND the session continues (a subsequent message is processed normally)
    """
    output, exit_code = _drive_session(
        _StubModel(fixture_data_dir),
        [
            json.dumps({"type": "i18n", "locale": "fr"}),
            json.dumps({"type": "spec"}),
        ],
    )
    assert exit_code == 0
    assert output[0]["type"] == "error"
    assert output[0]["code"] == "UNSUPPORTED_LOCALE"
    assert output[0]["details"] == {"locale": "fr"}
    # Second message processed normally.
    assert "name" in output[1]


def test_default_handle_validate_passes_valid_input(fixture_data_dir: Path) -> None:
    """
    GIVEN a model with inputSchema requiring x: integer
    WHEN a 'validate' message with x=42 is dispatched
    THEN the response is {valid: true, errors: []}
    """
    output, _ = _drive_session(
        _StubModel(fixture_data_dir),
        [json.dumps({"type": "validate", "input": {"x": 42}})],
    )
    assert output[0] == {"valid": True, "errors": []}


def test_default_handle_validate_reports_invalid_input(fixture_data_dir: Path) -> None:
    """
    GIVEN a model with inputSchema requiring x
    WHEN a 'validate' message with input={} is dispatched
    THEN the response is {valid: false, errors: [...one error...]}
    """
    output, _ = _drive_session(
        _StubModel(fixture_data_dir),
        [json.dumps({"type": "validate", "input": {}})],
    )
    assert output[0]["valid"] is False
    assert len(output[0]["errors"]) == 1


def test_run_auto_validates_input_and_short_circuits(fixture_data_dir: Path) -> None:
    """
    GIVEN a model whose inputSchema requires x
    WHEN a 'run' message with input={} is dispatched
    THEN the SDK emits a single-line ValidateResponse
      AND does NOT invoke handle_run (no progress/result lines)
    """
    output, _ = _drive_session(
        _StubModel(fixture_data_dir),
        [json.dumps({"type": "run", "input": {}})],
    )
    assert len(output) == 1
    assert output[0]["valid"] is False


def test_run_valid_input_streams_progress_then_result(fixture_data_dir: Path) -> None:
    """
    GIVEN a model whose handle_run yields progress + result
    WHEN a 'run' message with valid input is dispatched
    THEN STDOUT contains the progress line(s) followed by the terminal result line
    """
    output, _ = _drive_session(
        _StubModel(fixture_data_dir),
        [json.dumps({"type": "run", "input": {"x": 7}})],
    )
    assert len(output) == 2
    assert output[0]["type"] == "progress"
    assert output[1]["type"] == "result"
    assert output[1]["data"]["echoed_x"] == 7


def test_unknown_command_emits_per_message_error(fixture_data_dir: Path) -> None:
    """
    GIVEN an unknown command type
    WHEN it is dispatched
    THEN the SDK emits a per-message error with code='UNKNOWN_COMMAND'
      AND the session continues
    """
    output, exit_code = _drive_session(
        _StubModel(fixture_data_dir),
        [
            json.dumps({"type": "definitely-not-a-real-command"}),
            json.dumps({"type": "spec"}),
        ],
    )
    assert exit_code == 0
    assert output[0]["type"] == "error"
    assert output[0]["code"] == "UNKNOWN_COMMAND"
    assert "name" in output[1]


def test_export_unsupported_format_emits_error(fixture_data_dir: Path) -> None:
    """
    GIVEN a model whose spec declares supportedExportFormats=['json']
    WHEN an 'export' message with format='pdf' is dispatched
    THEN a per-message error with code='UNSUPPORTED_FORMAT' is emitted
      AND the session continues
    """
    output, exit_code = _drive_session(
        _StubModel(fixture_data_dir),
        [json.dumps({
            "type": "export",
            "input": {"x": 7},
            "outputPath": "/tmp/out",
            "format": "pdf",
        })],
    )
    assert exit_code == 0
    assert output[0]["type"] == "error"
    assert output[0]["code"] == "UNSUPPORTED_FORMAT"
    assert output[0]["details"] == {"format": "pdf"}


def test_base_class_handle_run_not_implemented_emits_error(fixture_data_dir: Path) -> None:
    """
    GIVEN a Model subclass that does NOT override handle_run
    WHEN a 'run' message with valid input is dispatched
    THEN the SDK catches NotImplementedError and emits RUNTIME_ERROR
      AND the session continues
    """

    class _NoRunModel(Model):
        def __init__(self, data_dir: Path) -> None:
            super().__init__(data_dir=data_dir)

    output, exit_code = _drive_session(
        _NoRunModel(fixture_data_dir),
        [json.dumps({"type": "run", "input": {"x": 1}})],
    )
    assert exit_code == 0
    assert output[0]["type"] == "error"
    assert output[0]["code"] == "RUNTIME_ERROR"


def test_empty_lines_are_ignored(fixture_data_dir: Path) -> None:
    """
    GIVEN a session that sends empty lines between messages
    WHEN the loop reads them
    THEN they produce no output and the session continues
    """
    stdin = io.StringIO("\n\n" + json.dumps({"type": "spec"}) + "\n\n\n")
    stdout = io.StringIO()
    exit_code = _StubModel(fixture_data_dir).serve(stdin=stdin, stdout=stdout)
    assert exit_code == 0
    lines = [line for line in stdout.getvalue().splitlines() if line.strip()]
    assert len(lines) == 1


def test_run_handler_exception_mid_stream_emits_error_and_terminal_result(fixture_data_dir: Path) -> None:
    """
    GIVEN a handle_run that yields one progress line then raises an exception
    WHEN the SDK drives the generator
    THEN STDOUT contains: progress line, error envelope, AND a terminal result line
      AND a streaming client waiting for type=='result' does not hang
    """

    class _CrashMidRun(Model):
        def __init__(self, data_dir: Path) -> None:
            super().__init__(data_dir=data_dir)

        def handle_run(self, msg):
            yield {"type": "progress", "stage": "compute", "percent": 50}
            raise RuntimeError("kaboom mid-stream")

    output, exit_code = _drive_session(
        _CrashMidRun(fixture_data_dir),
        [json.dumps({"type": "run", "input": {"x": 1}})],
    )
    assert exit_code == 0
    assert len(output) == 3
    assert output[0]["type"] == "progress"
    assert output[1]["type"] == "error"
    assert output[2]["type"] == "result"


def test_run_handler_returning_list_streams_each_element(fixture_data_dir: Path) -> None:
    """
    GIVEN a handle_run that returns a list (not a generator) of dicts
    WHEN the SDK processes the response
    THEN each list element is emitted as a separate JSON line, not as a JSON array
    """

    class _ListReturnModel(Model):
        def __init__(self, data_dir: Path) -> None:
            super().__init__(data_dir=data_dir)

        def handle_run(self, msg):
            return [
                {"type": "progress", "stage": "step1", "percent": 30},
                {"type": "progress", "stage": "step2", "percent": 60},
                {"type": "result", "data": {"echoed_x": msg["input"]["x"]}},
            ]

    output, _ = _drive_session(
        _ListReturnModel(fixture_data_dir),
        [json.dumps({"type": "run", "input": {"x": 9}})],
    )
    assert len(output) == 3
    assert output[0]["type"] == "progress"
    assert output[2]["type"] == "result"
    assert output[2]["data"]["echoed_x"] == 9


def test_malformed_json_emits_input_error_and_continues(fixture_data_dir: Path) -> None:
    """
    GIVEN a session that receives a non-JSON line
    WHEN the loop tries to parse it
    THEN an INPUT_ERROR is emitted
      AND the next valid message is processed normally
    """
    stdin = io.StringIO("not valid json\n" + json.dumps({"type": "spec"}) + "\n")
    stdout = io.StringIO()
    exit_code = _StubModel(fixture_data_dir).serve(stdin=stdin, stdout=stdout)
    assert exit_code == 0
    lines = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
    assert lines[0]["type"] == "error"
    assert lines[0]["code"] == "INPUT_ERROR"
    assert "name" in lines[1]
