"""Tests for LLM change detection and cost estimation."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from detect_llm_changes import parse_diff, estimate_cost, build_report, FileChange

SAMPLE_PRICING = {
    "models": {
        "gpt-4": {"input": 30.0, "output": 60.0},
        "gpt-4.1": {"input": 2.0, "output": 8.0},
        "gpt-3.5-turbo": {"input": 0.5, "output": 1.5},
        "claude-sonnet-4-20250514": {"input": 3.0, "output": 15.0},
        "deepseek-r1": {"input": 0.55, "output": 2.19},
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

    def test_newer_model_gpt41(self):
        cost = estimate_cost("gpt-4.1", 1000, 500, SAMPLE_PRICING, 10000)
        assert cost is not None
        expected = (1000 / 1_000_000) * 2.0 * 10000 + (500 / 1_000_000) * 8.0 * 10000
        assert cost == round(expected, 2)

    def test_deepseek_model(self):
        cost = estimate_cost("deepseek-r1", 1000, 500, SAMPLE_PRICING, 10000)
        assert cost is not None
        expected = (1000 / 1_000_000) * 0.55 * 10000 + (500 / 1_000_000) * 2.19 * 10000
        assert cost == round(expected, 2)

    def test_case_insensitive_lookup(self):
        cost = estimate_cost("GPT-4", 1000, 500, SAMPLE_PRICING, 10000)
        assert cost is not None


class TestBuildReport:
    def test_empty_changes_returns_empty(self):
        report = build_report([], SAMPLE_PRICING, 10000)
        assert report == ""

    def test_model_swap_report(self):
        changes = [
            FileChange(
                path="app.py",
                removed_models=["gpt-4"],
                added_models=["gpt-4.1"],
            )
        ]
        report = build_report(changes, SAMPLE_PRICING, 10000)
        assert "model swap" in report
        assert "gpt-4.1" in report
        assert "LLM Cost Check" in report

    def test_prompt_only_change(self):
        changes = [
            FileChange(
                path="chat.py",
                has_prompt_change=True,
                added_prompt_chars=200,
                removed_prompt_chars=100,
            )
        ]
        report = build_report(changes, SAMPLE_PRICING, 10000)
        assert "prompt change" in report


class TestPricingJsonValid:
    def test_pricing_file_loads(self):
        pricing_path = Path(__file__).resolve().parent.parent / "scripts" / "pricing.json"
        data = json.loads(pricing_path.read_text(encoding="utf-8"))
        assert "models" in data
        for model, prices in data["models"].items():
            assert "input" in prices, f"{model} missing input price"
            assert "output" in prices, f"{model} missing output price"
            assert prices["input"] >= 0, f"{model} has negative input price"
            assert prices["output"] >= 0, f"{model} has negative output price"
