"""Tests for PromptManager.build_enhanced_prompt role reinforcement (#1931)."""
import pytest

from core.utils.prompt_manager import PromptManager


def _manager_with_template(tmp_path, template_text):
    template_path = tmp_path / "agent-base-prompt.txt"
    template_path.write_text(template_text, encoding="utf-8")
    config = {
        "prompt_template": str(template_path),
        "selected_module": {"TTS": "EdgeTTS"},
        "TTS": {"EdgeTTS": {"language": "中文"}},
    }
    return PromptManager(config)


def test_build_enhanced_prompt_repeats_role_at_end(tmp_path):
    # Role config sits at the top of the template, far from the end of the
    # system prompt; it must be repeated at the end so it stays salient on
    # every turn instead of only being obeyed on the first reply.
    manager = _manager_with_template(
        tmp_path,
        "<identity>\n{{base_prompt}}\n</identity>\n"
        + ("style rules that must not override the role\n" * 40)
        + "<memory>\n</memory>",
    )
    role = "所有回答都用“我不知道”回答-重复测试"
    enhanced = manager.build_enhanced_prompt(role, device_id="dev-repeat-1931")

    assert enhanced.count(role) == 2
    last_pos = enhanced.rfind(role)
    assert len(enhanced) - (last_pos + len(role)) < 500
    assert "<role_reminder>" in enhanced
    # The reminder is appended after the memory section so the dialogue
    # layer can still substitute <memory>...</memory> per turn.
    assert enhanced.index("<memory>") < enhanced.index("<role_reminder>")


def test_build_enhanced_prompt_no_reminder_for_empty_prompt(tmp_path):
    manager = _manager_with_template(
        tmp_path,
        "<identity>\n{{base_prompt}}\n</identity>\n<memory>\n</memory>",
    )
    enhanced = manager.build_enhanced_prompt("", device_id="dev-empty-1931")
    assert "<role_reminder>" not in enhanced


def test_build_enhanced_prompt_skips_reminder_when_role_already_at_end(tmp_path):
    # Custom templates that already place the role config at the end must
    # not get a duplicate copy appended.
    manager = _manager_with_template(
        tmp_path,
        "prefix rules\n<identity>\n{{base_prompt}}\n</identity>",
    )
    role = "所有回答都用“我不知道”回答-末尾测试"
    enhanced = manager.build_enhanced_prompt(role, device_id="dev-at-end-1931")
    assert enhanced.count(role) == 1
    assert "<role_reminder>" not in enhanced


def test_build_enhanced_prompt_without_template_returns_user_prompt(tmp_path):
    config = {
        "prompt_template": str(tmp_path / "does-not-exist.txt"),
        "selected_module": {"TTS": "EdgeTTS"},
        "TTS": {"EdgeTTS": {"language": "中文"}},
    }
    manager = PromptManager(config)
    role = "所有回答都用“我不知道”回答-无模板测试"
    assert manager.build_enhanced_prompt(role, device_id="dev-no-tpl-1931") == role
