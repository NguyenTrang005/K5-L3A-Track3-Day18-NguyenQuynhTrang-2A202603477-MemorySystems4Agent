from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import pytest

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config
from memory_store import CompactMemoryManager, UserProfileStore, extract_profile_updates


def make_config(tmp_path: Path):
    return replace(load_config(tmp_path), state_dir=tmp_path / "state", compact_threshold_tokens=100, compact_keep_messages=2)


def test_user_markdown_read_write_edit(tmp_path: Path) -> None:
    store = UserProfileStore(tmp_path / "profiles")
    assert store.read_text("a") == ""
    path = store.write_text("a", "Quy Nhơn và Quy Nhơn")
    store.write_text("b", "Lào Cai")
    assert path.name == "User.md"
    assert store.edit_text("a", "Quy Nhơn", "Lào Cai")
    assert not store.edit_text("a", "không tồn tại", "x")
    assert UserProfileStore(store.root_dir).read_text("a") == "Lào Cai và Quy Nhơn"
    assert store.read_text("b") == "Lào Cai"
    assert store.file_size("a") == len(store.read_text("a").encode("utf-8"))
    assert store.path_for("a/b") != store.path_for("a_b")
    assert store.path_for("../../escape").resolve().is_relative_to(store.root_dir.resolve())


def test_compact_trigger(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    memory = CompactMemoryManager(config.compact_threshold_tokens, config.compact_keep_messages)
    memory.append("long", "user", "Tôi tên là Hải Yến.")
    for index in range(15):
        memory.append("long", "user", f"Lịch sử dài số {index}. " * 50)
    memory.append("long", "user", "Tin gần nhất một")
    memory.append("long", "assistant", "Tin gần nhất hai")
    ctx = memory.context("long")
    assert memory.compaction_count("long") > 1
    assert "Hải Yến" in ctx["summary"]
    assert ctx["messages"] == [
        {"role": "user", "content": "Tin gần nhất một"},
        {"role": "assistant", "content": "Tin gần nhất hai"},
    ]
    assert memory.compaction_count("other") == 0
    assert memory.context("other")["summary"] == ""


def test_cross_session_recall(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    baseline, advanced = BaselineAgent(config, True), AdvancedAgent(config, True)
    for agent in (baseline, advanced):
        agent.reply("y", "learn", "Tôi tên là Hải Yến. Tôi đang sống ở Quy Nhơn.")
        assert "Hải Yến" in agent.reply("y", "learn", "Tên tôi là gì?")["response"]
    advanced.reply("y", "learn", "Tôi không còn ở Quy Nhơn, giờ mình chuyển sang sống ở Lào Cai.")
    restarted = AdvancedAgent(config, True)
    answer = restarted.reply("y", "fresh", "Tên tôi và nơi tôi đang sống là gì?")["response"]
    assert "Hải Yến" in answer and "Lào Cai" in answer and "Quy Nhơn" not in answer
    assert "Hải Yến" not in baseline.reply("y", "fresh", "Tên tôi là gì?")["response"]
    assert "Hải Yến" not in restarted.reply("other", "separate", "Tên tôi là gì?")["response"]
    with pytest.raises(ValueError):
        restarted.reply("other", "fresh", "Tên tôi là gì?")


def test_compact_reduces_prompt_load_on_long_thread(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    baseline, advanced = BaselineAgent(config, True), AdvancedAgent(config, True)
    for index in range(24):
        message = ("Bối cảnh về kiến trúc hàng đợi và xử lý sự kiện. " * 25) + str(index)
        baseline.reply("y", "long", message)
        advanced.reply("y", "long", message)
    assert 0 < advanced.prompt_token_usage("long") < baseline.prompt_token_usage("long")
    assert advanced.compaction_count("long") > 0
    assert baseline.compaction_count("long") == 0


def test_questions_noise_and_unseen_correction(tmp_path: Path) -> None:
    agent = AdvancedAgent(make_config(tmp_path), True)
    agent.reply("u", "one", "Tôi đang sống ở Lào Cai. Tôi làm data engineer.")
    agent.reply("u", "two", "Tôi không còn làm data engineer nữa, giờ chuyển sang research engineer.")
    agent.reply("u", "two", "Tokyo chỉ là nơi đi họp, mình không sống ở đó.")
    assert extract_profile_updates("Mình đang ở Tokyo phải không?") == {}
    answer = agent.reply("u", "three", "Hiện tại tôi ở đâu và làm nghề gì?")["response"]
    assert "Lào Cai" in answer and "research engineer" in answer
    assert "Tokyo" not in answer and "data engineer" not in answer


def test_recall_request_without_question_mark_does_not_change_profile(tmp_path: Path) -> None:
    agent = AdvancedAgent(make_config(tmp_path), True)
    agent.reply("u", "learn", "Tôi tên là Mai Chi. Tôi thích Rust, cơ sở dữ liệu và hệ phân tán.")
    before = agent.profile_store.read_text("u")
    answer = agent.reply("u", "recall", "Nhắc lại giúp mình tên và mối quan tâm mình thích.")["response"]
    assert agent.profile_store.read_text("u") == before
    assert all(value in answer for value in ("Mai Chi", "Rust", "cơ sở dữ liệu", "hệ phân tán"))


def test_work_arrangement_does_not_overwrite_profession(tmp_path: Path) -> None:
    agent = AdvancedAgent(make_config(tmp_path), True)
    agent.reply("u", "learn", "Tôi làm research engineer.")
    agent.reply("u", "learn", "Tôi vẫn làm việc từ xa với team cũ.")
    assert "research engineer" in agent.reply("u", "fresh", "Hiện tại tôi làm nghề gì?")["response"]


def test_corrected_profile_overrides_old_summary_and_preserves_notes(tmp_path: Path) -> None:
    agent = AdvancedAgent(make_config(tmp_path), True)
    agent.profile_store.write_text("u", "# User profile\n- Ghi chú riêng: cần khả năng truy cập.\n")
    agent.reply("u", "old", "Tôi đang sống ở Quy Nhơn.")
    for index in range(5):
        agent.reply("u", "old", ("Bối cảnh kỹ thuật rất dài. " * 40) + str(index))
    assert "Quy Nhơn" in agent.compact_memory.context("old")["summary"]
    agent.reply("u", "update", "Tôi không còn ở Quy Nhơn, giờ mình chuyển sang sống ở Lào Cai.")
    answer = agent.reply("u", "old", "Hiện tại tôi đang ở đâu?")["response"]
    assert "Lào Cai" in answer and "Quy Nhơn" not in answer
    assert "Ghi chú riêng: cần khả năng truy cập." in agent.profile_store.read_text("u")
