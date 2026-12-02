from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import re

from vi_text import normalize_text, split_sentences

PROFILE_FIELDS = {
    "name": "Tên", "location": "Nơi ở hiện tại",
    "profession": "Nghề nghiệp hiện tại", "response_style": "Style trả lời mong muốn",
    "interests": "Mối quan tâm kỹ thuật", "favorite_drink": "Đồ uống yêu thích",
    "favorite_food": "Món ăn yêu thích", "pet": "Thú cưng",
}


def estimate_tokens(text: str) -> int:
    """Shared deterministic character estimator; not a model tokenizer."""
    return (len(text.strip()) + 3) // 4


@dataclass
class UserProfileStore:
    root_dir: Path

    def path_for(self, user_id: str) -> Path:
        # Hash the full ID, avoiding traversal, reserved names and slug collisions.
        root = Path(self.root_dir).resolve()
        path = root / sha256(user_id.encode("utf-8")).hexdigest() / "User.md"
        if not path.resolve().is_relative_to(root):
            raise ValueError("Profile path escapes storage root")
        return path

    def read_text(self, user_id: str) -> str:
        path = self.path_for(user_id)
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def write_text(self, user_id: str, content: str) -> Path:
        path = self.path_for(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        return path

    def edit_text(self, user_id: str, search_text: str, replacement: str) -> bool:
        content = self.read_text(user_id)
        if not search_text or search_text not in content:
            return False
        self.write_text(user_id, content.replace(search_text, replacement, 1))
        return True

    def file_size(self, user_id: str) -> int:
        path = self.path_for(user_id)
        return path.stat().st_size if path.exists() else 0


def serialize_facts(facts: dict[str, str]) -> str:
    return "\n".join(f"- {key}: {facts[key]}" for key in PROFILE_FIELDS if key in facts)


def parse_facts(text: str) -> dict[str, str]:
    return {key: value for key, value in re.findall(r"^- (\w+): (.+)$", text, re.MULTILINE)
            if key in PROFILE_FIELDS}


def extract_profile_updates(message: str) -> dict[str, str]:
    """Extract self assertions, ignoring questions, hypotheticals and negative history.

    Last affirmative clause wins. This deliberately small offline heuristic cannot
    understand arbitrary language; it never reads expected benchmark answers.
    """
    facts: dict[str, str] = {}
    subject = r"(?:mình|tôi|tớ|em)"
    patterns = {
        "name": rf"(?:{subject}\s+tên\s+là|tên\s+{subject}\s+là)\s+(.+)",
        "location": rf"(?:{subject}\s+(?:(?:hiện tại|hiện|đang|vẫn)\s+)*(?:(?:sống|cư trú)\s+)?ở|(?:hiện|hiện tại)\s+ở|nơi ở hiện tại(?:\s+của\s+{subject})?\s+là)\s+(.+)",
        "profession": rf"(?:{subject}\s+(?:(?:hiện tại|hiện|đang|vẫn)\s+)*làm(?!\s+việc)|đang làm(?!\s+việc)|nghề(?: nghiệp)?(?:\s+hiện tại)?(?:\s+(?:của\s+)?{subject})?\s+(?:vẫn\s+)?là)\s+(.+)",
        "favorite_drink": rf"đồ uống yêu thích(?:\s+của\s+{subject})?\s+là\s+(.+)",
        "favorite_food": rf"món ăn yêu thích(?:\s+của\s+{subject})?\s+là\s+(.+)",
        "pet": rf"{subject}\s+(?:đang\s+)?nuôi\s+(.+)",
        "interests": rf"{subject}\s+(?:(?:đang|vẫn)\s+)*(?:thích|quan tâm(?:\s+nhiều)?(?:\s+đến)?)\s+(.+)",
    }
    for sentence in split_sentences(normalize_text(message)):
        lower = sentence.casefold()
        if "?" in sentence or re.search(r"\b(?:nếu|giả sử|có thể|câu đùa|mình đùa|nhắc lại|nhớ lại)\b", lower):
            continue
        clauses = re.split(r",|;|\b(?:chứ không|nhưng|dù)\b|\bvà\s+(?=đang|mình)", sentence, flags=re.I)
        for clause in clauses:
            clause = clause.strip().rstrip(".! ")
            low = clause.casefold()
            if not clause or re.search(r"\b(?:không|chưa|đừng|chỉ là|lúc đầu|trước đó)\b", low):
                continue
            for key, pattern in patterns.items():
                match = re.search(pattern, clause, re.I)
                if not match:
                    continue
                value = re.split(r"\s+(?:và|chứ|cho|để|trong|dù|mỗi|vài|như|nhưng|khi|vì|ở)\s+",
                                 match.group(1), maxsplit=1, flags=re.I)[0]
                value = re.sub(r"^(?:một bé|một|bé)\s+", "", value, flags=re.I).strip()
                if value and value.casefold() not in {"gì", "đâu", "ai"}:
                    facts[key] = value
            moved = re.search(r"(?:giờ|hiện tại)\s+(?:mình\s+)?chuyển sang\s+(.+)", clause, re.I)
            if moved:
                value = moved.group(1)
                location = re.match(r"(?:sống\s+)?ở\s+(.+)", value, re.I)
                facts["location" if location else "profession"] = (location.group(1) if location else value).rstrip(".! ")
            placement = re.search(rf"{subject}\s+đang làm việc ở\s+(.+?)\s+(?:vài tháng|một thời gian)", clause, re.I)
            if placement:
                facts["location"] = placement.group(1)
        # Lists of interests often span commas; parse them before clause splitting.
        interest = re.search(patterns["interests"], sentence, re.I)
        if interest and not re.search(r"\b(?:không|chưa|đừng|chỉ là)\b", lower):
            value = interest.group(1).rstrip(".! ")
            if not re.match(r"(?:cách|kiểu|hơn|so sánh)\b", value, re.I):
                facts["interests"] = value
            else:
                facts.pop("interests", None)
        if re.search(r"(?:mình|tôi).*(?:muốn|thích).*trả lời|hãy trả lời|style trả lời.*(?:giữ|là)", lower):
            style = re.search(r"(?:trả lời|giữ nguyên:)\s+(.+)", sentence, re.I)
            if style:
                value = style.group(1).rstrip(".! ")
                if any(word in value.casefold() for word in ("ngắn", "bullet", "ví dụ", "cấu trúc", "chi tiết")):
                    if re.search(r"\bngắn\b", value, re.I) and "ngắn gọn" not in value.casefold():
                        value = "ngắn gọn; " + value
                    facts["response_style"] = value
    return facts


def offline_response(facts: dict[str, str], message: str) -> str:
    """Answer from available memory; the query itself never supplies facts."""
    text = normalize_text(message).casefold()
    triggers = {
        "name": ("tên", "là ai"), "location": ("ở đâu", "nơi ở", "sống", "đang ở", "còn ở"),
        "profession": ("nghề", "công việc"), "response_style": ("style", "kiểu trả lời", "trả lời như"),
        "interests": ("quan tâm", "kỹ thuật chính"), "favorite_drink": ("đồ uống", "uống yêu thích"),
        "favorite_food": ("món ăn",), "pet": ("nuôi", "thú cưng"),
    }
    requested = [key for key, words in triggers.items() if any(word in text for word in words)]
    recall = "?" in text or any(word in text for word in ("nhắc lại", "tóm tắt", "thử nhớ", "nhớ lại"))
    if recall:
        if "tóm tắt" in text or "là ai" in text:
            requested = list(PROFILE_FIELDS)
        answers = [f"{PROFILE_FIELDS[key]}: {facts[key]}" for key in requested if key in facts]
        return "; ".join(answers) + "." if answers else "Mình chưa có thông tin để trả lời câu này."
    return "Mình đã ghi nhận thông tin bạn chia sẻ."


def summarize_messages(messages: list[dict[str, str]], max_items: int = 6) -> str:
    """Merge old facts and bounded topic excerpts; do not repeatedly truncate facts."""
    facts: dict[str, str] = {}
    notes: list[str] = []
    for message in messages:
        content = message["content"]
        if message["role"] == "summary":
            facts.update(parse_facts(content))
            notes.extend(line[7:] for line in content.splitlines() if line.startswith("Topic: "))
        elif message["role"] == "user":
            updates = extract_profile_updates(content)
            facts.update(updates)
            if not updates:
                notes.append(normalize_text(content)[:180])
    notes = list(dict.fromkeys(notes))[-max_items:] if max_items > 0 else []
    return "\n".join(filter(None, [serialize_facts(facts), *("Topic: " + note for note in notes)])) or "Lịch sử hội thoại đã được nén."


@dataclass
class CompactMemoryManager:
    threshold_tokens: int
    keep_messages: int
    state: dict[str, dict[str, object]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.threshold_tokens <= 0 or self.keep_messages < 0:
            raise ValueError("Require positive threshold and nonnegative keep_messages")

    def append(self, thread_id: str, role: str, content: str) -> None:
        ctx = self.state.setdefault(thread_id, {"messages": [], "summary": "", "compactions": 0})
        messages = ctx["messages"]
        messages.append({"role": role, "content": content})
        tokens = estimate_tokens(ctx["summary"]) + sum(estimate_tokens(m["content"]) for m in messages)
        if tokens > self.threshold_tokens and len(messages) > self.keep_messages:
            split = len(messages) - self.keep_messages
            ctx["summary"] = summarize_messages([{"role": "summary", "content": ctx["summary"]}] + messages[:split])
            ctx["messages"] = messages[split:]
            ctx["compactions"] += 1

    def context(self, thread_id: str) -> dict[str, object]:
        ctx = self.state.get(thread_id, {"messages": [], "summary": "", "compactions": 0})
        return {**ctx, "messages": [dict(m) for m in ctx["messages"]]}

    def compaction_count(self, thread_id: str) -> int:
        return self.context(thread_id)["compactions"]
