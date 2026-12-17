"""Skills: `SKILL.md` papkalari (docs/06-skills.md). Agent Skills formati bilan mos."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", re.S)


class SkillError(ValueError):
    pass


@dataclass
class Skill:
    name: str
    description: str
    path: Path
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def body(self) -> str:
        return parse_skill_md(self.path / "SKILL.md")[1]

    def resources(self) -> list[str]:
        return sorted(str(p.relative_to(self.path)) for p in self.path.rglob("*")
                      if p.is_file() and p.name != "SKILL.md")

    def read_resource(self, rel: str) -> str:
        target = (self.path / rel).resolve()
        if self.path.resolve() not in target.parents:
            raise SkillError("Skill papkasidan tashqariga chiqish taqiqlangan")
        if not target.is_file():
            raise SkillError(f"Resurs topilmadi: {rel}")
        return target.read_text(encoding="utf-8", errors="replace")

    def summary(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "path": str(self.path),
                "version": self.meta.get("version"), "tools": self.meta.get("tools", []),
                "resources": self.resources()}


def parse_skill_md(path: Path) -> tuple[dict[str, Any], str]:
    text = path.read_text(encoding="utf-8")
    m = FRONTMATTER_RE.match(text)
    if not m:
        raise SkillError(f"{path}: YAML frontmatter (--- ... ---) topilmadi")
    meta = yaml.safe_load(m.group(1)) or {}
    if not isinstance(meta, dict):
        raise SkillError(f"{path}: frontmatter lug'at bo'lishi kerak")
    return meta, m.group(2).strip()


def validate_skill_dir(path: Path) -> Skill:
    md = path / "SKILL.md"
    if not md.is_file():
        raise SkillError(f"{path}: SKILL.md yo'q")
    meta, body = parse_skill_md(md)
    name, desc = meta.get("name"), meta.get("description")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise SkillError(f"{md}: 'name' kichik harf, raqam va '-' dan iborat bo'lishi kerak")
    if not isinstance(desc, str) or not desc.strip():
        raise SkillError(f"{md}: 'description' majburiy")
    if len(desc) > 1024:
        raise SkillError(f"{md}: 'description' 1024 belgidan oshmasin")
    if not body:
        raise SkillError(f"{md}: ko'rsatma matni bo'sh")
    return Skill(name=name, description=desc.strip(), path=path, meta=meta)


class SkillLibrary:
    """Qidiruv tartibi: avval berilgan yo'llar (foydalanuvchi), oxirida tayyor skill'lar."""

    def __init__(self, paths: list[Path]):
        self.paths = [Path(p).expanduser() for p in paths]
        self.skills: dict[str, Skill] = {}
        self.errors: list[str] = []
        self.reload()

    def reload(self) -> None:
        self.skills.clear()
        self.errors.clear()
        for root in self.paths:
            if not root.is_dir():
                continue
            for d in sorted(p for p in root.iterdir() if p.is_dir()):
                if not (d / "SKILL.md").exists():
                    continue
                try:
                    skill = validate_skill_dir(d)
                except SkillError as exc:
                    self.errors.append(str(exc))
                    continue
                self.skills.setdefault(skill.name, skill)  # oldingi yo'l ustun

    def get(self, name: str) -> Skill:
        if name not in self.skills:
            raise KeyError(f"Skill topilmadi: {name}")
        return self.skills[name]

    def list(self) -> list[Skill]:
        return sorted(self.skills.values(), key=lambda s: s.name)

    def prompt_index(self) -> str:
        if not self.skills:
            return "(skill'lar yo'q)"
        return "\n".join(f"- {s.name}: {s.description}" for s in self.list())


SKILL_TEMPLATE = """---
name: {name}
description: Bu skill nima qiladi va qachon ishlatiladi (bir-ikki gap).
version: 0.1.0
---

# {title}

1. Birinchi qadam...
2. Ikkinchi qadam...

## Natija
Natija qanday ko'rinishda bo'lishi kerak.
"""


def new_skill(root: Path, name: str) -> Path:
    if not NAME_RE.match(name):
        raise SkillError("Nom: kichik harf, raqam va '-'")
    d = root / name
    d.mkdir(parents=True, exist_ok=False)
    (d / "SKILL.md").write_text(SKILL_TEMPLATE.format(name=name, title=name.replace("-", " ").capitalize()),
                                encoding="utf-8")
    return d
