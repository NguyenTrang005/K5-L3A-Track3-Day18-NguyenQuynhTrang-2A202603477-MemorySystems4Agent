from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
import json
import unicodedata

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config


@dataclass
class BenchmarkRow:
    agent_name: str
    agent_tokens_only: int
    prompt_tokens_processed: int
    recall_score: float
    response_quality: float
    memory_growth_bytes: int
    compactions: int


def load_conversations(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def recall_points(answer: str, expected: list[str]) -> float:
    answer = unicodedata.normalize("NFC", answer).casefold()
    matches = sum(unicodedata.normalize("NFC", fact).casefold() in answer for fact in expected)
    return 1.0 if expected and matches == len(expected) else 0.5 if matches else 0.0


def heuristic_quality(answer: str, expected: list[str]) -> float:
    """Quality = 4 * recall + 0.5 * nonempty + 0.5 * concise (1..600 chars)."""
    return 4 * recall_points(answer, expected) + 0.5 * bool(answer.strip()) + 0.5 * (0 < len(answer.strip()) <= 600)


def run_agent_benchmark(agent_name: str, agent, conversations: list[dict[str, Any]], config) -> BenchmarkRow:
    users = {conv["user_id"] for conv in conversations}
    initial_size = sum(agent.memory_file_size(user) for user in users)
    threads: list[str] = []
    recall, quality = [], []
    for index, conv in enumerate(conversations):
        thread = f"train-{index}"
        threads.append(thread)
        for message in conv["turns"]:
            agent.reply(conv["user_id"], thread, message)
        for number, question in enumerate(conv["recall_questions"]):
            thread = f"recall-{index}-{number}"
            threads.append(thread)
            answer = agent.reply(conv["user_id"], thread, question["question"])["response"]
            recall.append(recall_points(answer, question["expected_contains"]))
            quality.append(heuristic_quality(answer, question["expected_contains"]))
    return BenchmarkRow(
        agent_name,
        sum(agent.token_usage(t) for t in threads),
        sum(agent.prompt_token_usage(t) for t in threads),
        sum(recall) / len(recall) if recall else 0.0,
        sum(quality) / len(quality) if quality else 0.0,
        sum(agent.memory_file_size(user) for user in users) - initial_size,
        sum(agent.compaction_count(t) for t in threads),
    )


def format_rows(rows: list[BenchmarkRow]) -> str:
    header = "| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |"
    lines = [header, "|---|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(f"| {row.agent_name} | {row.agent_tokens_only} | {row.prompt_tokens_processed} | {row.recall_score:.3f} | {row.response_quality:.3f} | {row.memory_growth_bytes} | {row.compactions} |")
    return "\n".join(lines)


def main() -> None:
    with TemporaryDirectory(prefix="memory-lab-") as temporary:
        config = load_config(Path(__file__).resolve().parents[2])
        for label, filename in (("Standard benchmark", "conversations.json"),
                                ("Long-context stress benchmark", "advanced_long_context.json")):
            conversations = load_conversations(config.data_dir / filename)
            rows = []
            for name, agent_class in (("Baseline", BaselineAgent), ("Advanced", AdvancedAgent)):
                suite_config = replace(config, state_dir=Path(temporary) / filename / name)
                agent = agent_class(suite_config, force_offline=True)
                rows.append(run_agent_benchmark(name, agent, conversations, suite_config))
            print(label)
            print(format_rows(rows))
            print()


if __name__ == "__main__":
    main()
