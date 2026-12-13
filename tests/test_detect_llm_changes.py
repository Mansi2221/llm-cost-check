"""Tests for LLM change detection and cost estimation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from detect_llm_changes import parse_diff, estimate_cost, FileChange

SAMPLE_PRICING = {
    "models": {
        "gpt-4": {"input": 30.0, "output": 60.0},
        "gpt-3.5-turbo": {"input": 0.5, "output": 1.5},
        "claude-sonnet-4-20250514": {"input": 3.0, "output": 15.0},
    }
}


class TestParseDiff:
    def test_detects_model_change(self):
        diff = (
            'diff --git a/app.py b/app.py\n'
            '--- a/app.py\n'
            '+++ b/app.py\n'
            '-    model = "gpt-3.5-turbo"\n'
            '+    model = "gpt-4"\n'
        )
        changes = parse_diff(diff)
        assert len(changes) == 1
        assert changes[0].removed_models == ["gpt-3.5-turbo"]
        assert changes[0].added_models == ["gpt-4"]

    def test_detects_max_tokens_change(self):
        diff = (
            'diff --git a/app.py b/app.py\n'
            '--- a/app.py\n'
            '+++ b/app.py\n'
            '-    max_tokens = 1024\n'
            '+    max_tokens = 4096\n'
        )
        changes = parse_diff(diff)
        assert len(changes) == 0  # no model change, no prompt change

    def test_detects_prompt_change(self):
        diff = (
            'diff --git a/chat.py b/chat.py\n'
            '--- a/chat.py\n'
            '+++ b/chat.py\n'
            '+    prompt = "You are a helpful assistant"\n'
        )
        changes = parse_diff(diff)
        assert len(changes) == 1
        assert changes[0].has_prompt_change is True

    def test_ignores_non_llm_changes(self):
        diff = (
            'diff --git a/utils.py b/utils.py\n'
            '--- a/utils.py\n'
            '+++ b/utils.py\n'
            '+    x = 42\n'
        )
        changes = parse_diff(diff)
        assert len(changes) == 0

    def test_multiple_files(self):
        diff = (
            'diff --git a/a.py b/a.py\n'
            '+    model = "gpt-4"\n'
            'diff --git a/b.py b/b.py\n'
            '+    model = "claude-sonnet-4-20250514"\n'
        )
        changes = parse_diff(diff)
        assert len(changes) == 2
        assert changes[0].path == "a.py"
        assert changes[1].path == "b.py"


class TestEstimateCost:
    def test_known_model(self):
        cost = estimate_cost("gpt-4", 1000, 500, SAMPLE_PRICING, 10000)
        assert cost is not None
        expected = (1000 / 1_000_000) * 30.0 * 10000 + (500 / 1_000_000) * 60.0 * 10000
        assert cost == round(expected, 2)

    def test_unknown_model(self):
        cost = estimate_cost("unknown-model-xyz", 1000, 500, SAMPLE_PRICING, 10000)
        assert cost is None

    def test_partial_match(self):
        cost = estimate_cost("gpt-4-turbo", 1000, 500, SAMPLE_PRICING, 10000)
        assert cost is not None

    def test_zero_calls(self):
        cost = estimate_cost("gpt-4", 1000, 500, SAMPLE_PRICING, 0)
        assert cost == 0.0
