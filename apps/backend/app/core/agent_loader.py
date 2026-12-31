"""Progressive-disclosure Agent & Skill loader reading from restaurant-api/harness/.

Zero hardcoded prompt instructions in Python:
`harness/instructions/system-prompt.md` is the single source of truth, with
`{{ORCHESTRATOR_INSTRUCTIONS}}` and `{{SUBAGENTS_INDEX}}` filled dynamically
using metadata only (name + role/description).
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from app.core.config import BASE_DIR

HARNESS_ROOT = BASE_DIR
SYSTEM_PROMPT_PATH = HARNESS_ROOT / "instructions" / "system-prompt.md"
ROOT_AGENT = "orchestrator"


def _parse_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    """Minimal YAML-subset parser: `key: value`, folded blocks (`>-`, `>`, `|`) and `- item` lists."""
    if not raw.startswith("---"):
        return {}, raw.strip()
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return {}, raw.strip()
    meta_raw, body = parts[1], parts[2].strip()
    meta: dict[str, Any] = {}
    current_key: str | None = None
    block_style: str | None = None  # ">" folded | "|" literal | "list"
    buffer: list[str] = []

    def flush() -> None:
        nonlocal current_key, block_style, buffer
        if current_key is not None and block_style in (">", "|"):
            joiner = " " if block_style == ">" else "\n"
            meta[current_key] = joiner.join(buffer).strip()
        current_key, block_style, buffer = None, None, []

    for line in meta_raw.splitlines():
        if not line.strip():
            continue
        indented = line[:1] in (" ", "\t")
        if indented and current_key is not None:
            stripped = line.strip()
            if block_style == "list" or stripped.startswith("- "):
                if not isinstance(meta.get(current_key), list):
                    meta[current_key] = []
                meta[current_key].append(stripped[2:].strip() if stripped.startswith("- ") else stripped)
                block_style = "list"
            else:
                buffer.append(stripped)
            continue
        flush()
        if ":" in line:
            k, v = line.split(":", 1)
            k, v = k.strip(), v.strip()
            if v in (">-", ">", "|", "|-"):
                current_key, block_style = k, v[0]
            elif not v:
                current_key, block_style = k, "list"
                meta[k] = []
            else:
                meta[k] = v
    flush()
    return meta, body


def _load_dir(subdir: str, pattern: str = "*.md") -> dict[str, dict[str, Any]]:
    """Đọc các file markdown trong `harness/<subdir>/` khớp `pattern` thành `{name: {name, path, meta, body}}`."""
    folder = HARNESS_ROOT / subdir
    items: dict[str, dict[str, Any]] = {}
    for md_file in sorted(folder.glob(pattern)):
        meta, body = _parse_frontmatter(md_file.read_text(encoding="utf-8"))
        default_name = md_file.parent.name if md_file.name.upper() == "SKILL.MD" else md_file.stem
        name = str(meta.get("name", default_name))
        items[name] = {"name": name, "path": str(md_file.relative_to(BASE_DIR)), "meta": meta, "body": body}
    return items


def load_agents(include_root: bool = False) -> dict[str, dict[str, Any]]:
    """Nạp agent trong `harness/agents/`. Mặc định chỉ trả subagent; `include_root=True` kèm `orchestrator`."""
    agents = _load_dir("agents")
    if include_root:
        return agents
    return {name: doc for name, doc in agents.items() if name != ROOT_AGENT}


def parse_allowed_tools(raw_value: Any) -> list[str]:
    """Parse `allowed-tools` frontmatter (space/comma-separated string or YAML list) into unique tool names."""
    if isinstance(raw_value, list):
        tokens = [str(item).strip() for item in raw_value]
    elif isinstance(raw_value, str):
        tokens = re.split(r"[\s,]+", raw_value.strip())
    else:
        return []
    return list(dict.fromkeys(t for t in tokens if t))


ALLOWED_SKILL_RESOURCE_DIRS: tuple[str, ...] = ("references", "assets")


def _list_skill_subdir_files(skill_dir: Path, subdir: str) -> list[str]:
    """Liệt kê đường dẫn tương đối các file trong thư mục con của skill (Tier-1 metadata)."""
    target = skill_dir / subdir
    if not target.exists() or not target.is_dir():
        return []
    return sorted(
        f"{subdir}/{p.relative_to(target).as_posix()}"
        for p in target.rglob("*")
        if p.is_file()
    )


def load_skills() -> dict[str, dict[str, Any]]:
    """Load skills following `harness/skills/<skill-name>/SKILL.md`, `allowed-tools`, and Tier-3 resource paths."""
    skills = _load_dir("skills", "*/SKILL.md")
    for doc in skills.values():
        doc["allowed_tools"] = parse_allowed_tools(doc["meta"].get("allowed-tools"))
        skill_dir = (BASE_DIR / doc["path"]).parent
        doc["references"] = _list_skill_subdir_files(skill_dir, "references")
        doc["assets"] = _list_skill_subdir_files(skill_dir, "assets")
        doc["scripts"] = _list_skill_subdir_files(skill_dir, "scripts")
        doc["resources"] = doc["references"] + doc["assets"]
    return skills


def read_skill_resource(
    skill_name: str,
    rel_path: str,
    skills: dict[str, dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """Tier-3 loading: đọc an toàn file trong `references/` hoặc `assets/` của skill (chặn path traversal)."""
    catalog = skills if skills is not None else load_skills()
    doc = catalog.get(skill_name)
    if doc is None:
        raise FileNotFoundError(f"Không tìm thấy skill '{skill_name}'.")

    normalized = rel_path.strip().replace("\\", "/")
    parts = [p for p in normalized.split("/") if p]
    if not normalized or normalized.startswith("/") or ".." in parts:
        raise PermissionError("Đường dẫn tài nguyên không hợp lệ (chặn path traversal).")
    if parts[0] not in ALLOWED_SKILL_RESOURCE_DIRS:
        raise PermissionError(f"Chỉ được đọc tài nguyên trong {ALLOWED_SKILL_RESOURCE_DIRS}.")

    skill_root = (BASE_DIR / doc["path"]).parent.resolve()
    target = (skill_root / normalized).resolve()
    try:
        target.relative_to(skill_root)
    except ValueError as exc:
        raise PermissionError("Đường dẫn tài nguyên vượt ra ngoài thư mục skill.") from exc
    if not target.is_file():
        raise FileNotFoundError(f"Không tìm thấy tài nguyên '{normalized}' trong skill '{skill_name}'.")

    return normalized, target.read_text(encoding="utf-8")


def _format_index(items: dict[str, dict[str, Any]], empty_label: str) -> str:
    """Tạo danh mục metadata gồm tên và mô tả cho system prompt."""
    if not items:
        return f"- ({empty_label})"
    lines = []
    for item in items.values():
        meta = item["meta"]
        desc = meta.get("description") or meta.get("role", "")
        lines.append(f"- `{item['name']}`: {desc}")
    return "\n".join(lines)


def load_instructions(exclude: set[str] | None = None) -> str:
    """Đọc các file chỉ dẫn bổ sung (`.xml`, `.md`) trong `harness/instructions/` theo thứ tự tên."""
    folder = HARNESS_ROOT / "instructions"
    if not folder.exists():
        return ""
    skip = exclude or set()
    blocks: list[str] = []
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.suffix.lower() in (".xml", ".md") and f.name not in skip:
            content = f.read_text(encoding="utf-8").strip()
            if content:
                blocks.append(content)
    return "\n\n".join(blocks)


TEMPLATES_DIR = HARNESS_ROOT / "templates"


def render_prompt_template(path: Path, variables: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
    """Render a versioned prompt template strictly and return `(rendered_text, metadata)`.

    Raises `ValueError` if any `{{PLACEHOLDER}}` remains unresolved.
    """
    raw = path.read_text(encoding="utf-8") if path.exists() else ""
    meta, template = _parse_frontmatter(raw)
    prompt = template
    for key, value in (variables or {}).items():
        placeholder = key if key.startswith("{{") else f"{{{{{key}}}}}"
        prompt = prompt.replace(placeholder, value)
    unresolved = sorted(set(re.findall(r"\{\{[A-Z0-9_]+\}\}", prompt)))
    if unresolved:
        raise ValueError(f"Unresolved prompt template placeholder(s) in {path.name}: {', '.join(unresolved)}")
    prompt = prompt.strip()
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]
    metadata = {
        "template_id": str(meta.get("template_id", path.stem)),
        "version": str(meta.get("version", "0.0.0")),
        "sha256": digest,
    }
    return prompt, metadata


def render_harness_template(template_name: str, variables: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
    """Render a versioned template file from `harness/templates/<template_name>`."""
    return render_prompt_template(TEMPLATES_DIR / template_name, variables)


def render_harness_system_prompt() -> tuple[str, dict[str, str]]:
    """Render `harness/instructions/system-prompt.md` strictly and return `(prompt_text, metadata)`.

    Raises `ValueError` if any `{{PLACEHOLDER}}` remains unresolved.
    """
    root = load_agents(include_root=True).get(ROOT_AGENT)
    variables = {
        "ORCHESTRATOR_INSTRUCTIONS": root["body"] if root else "",
        "SUBAGENTS_INDEX": _format_index(load_agents(), "Không có subagent"),
    }
    prompt, metadata = render_prompt_template(SYSTEM_PROMPT_PATH, variables)
    extra_instructions = load_instructions(exclude={SYSTEM_PROMPT_PATH.name})
    if extra_instructions:
        prompt = f"{prompt.strip()}\n\n{extra_instructions}"
        metadata["sha256"] = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]
    return prompt, metadata


def build_harness_system_prompt() -> str:
    """Backward-compatible wrapper returning only the rendered system prompt text."""
    prompt, _ = render_harness_system_prompt()
    return prompt
