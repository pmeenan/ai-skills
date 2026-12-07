#!/usr/bin/env python3
"""Resolve in-tree Chromium experimental-code-review capabilities for a pinned CL diff.

Detects whether `internal/agents/skills/experimental-code-review` is present in
the checkout (including when running from a detached git worktree where
`internal/` lives in the main checkout), optionally loads locally configured
extra rule bundles from `.agents/chromium-code-review.json`, and generates a
deterministic `internal-review-capabilities.md` artifact for the `ICRR` runner
subagent.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


EXPERIMENTAL_SKILL_RELPATH = Path(
    "internal/agents/skills/experimental-code-review"
)
GENERAL_RULES_RELPATH = Path("agents/knowledge_base/rules/general")
LOCAL_CONFIG_RELPATH = Path(".agents/chromium-code-review.json")
_MAX_READ_WORKERS = 16


def resolve_main_checkout(worktree: Path) -> Path:
    """Return the main checkout path for `worktree` via `git worktree list`."""
    proc = subprocess.run(
        ["git", "-C", str(worktree), "worktree", "list", "--porcelain"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
        for line in proc.stdout.splitlines():
            if line.startswith("worktree "):
                candidate = Path(line.split(" ", 1)[1].strip())
                if candidate.is_dir():
                    return candidate.resolve()
    return worktree.resolve()


def locate_experimental_skill_dir(
    worktree: Path, main_checkout: Path
) -> Path | None:
    """Locate `internal/agents/skills/experimental-code-review` if present."""
    override = os.environ.get("CHROMIUM_REVIEW_INTERNAL_SKILL_DIR")
    if override is not None:
        cleaned = override.strip()
        if not cleaned or cleaned.lower() in {"0", "false", "none", "off"}:
            return None
        candidate = Path(cleaned).resolve()
        if (candidate / "SKILL.md").is_file():
            return candidate
        return None

    for root in (worktree, main_checkout):
        candidate = root / EXPERIMENTAL_SKILL_RELPATH
        if (candidate / "SKILL.md").is_file():
            return candidate.resolve()
    return None


def locate_local_config_file(
    worktree: Path, main_checkout: Path
) -> Path | None:
    """Locate optional local config (`.agents/chromium-code-review.json`)."""
    override = os.environ.get("CHROMIUM_REVIEW_CONFIG")
    if override is not None:
        cleaned = override.strip()
        if not cleaned or cleaned.lower() in {"0", "false", "none", "off"}:
            return None
        candidate = Path(cleaned).expanduser().resolve()
        return candidate if candidate.is_file() else None

    for root in (worktree, main_checkout):
        candidate = root / LOCAL_CONFIG_RELPATH
        if candidate.is_file():
            return candidate.resolve()
    return None


def _resolve_config_path(raw: str, base_dir: Path) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = base_dir / path
    return Path(os.path.abspath(str(path)))


def _load_extra_rule_configs(
    worktree: Path, main_checkout: Path
) -> list[dict[str, Any]]:
    """Load `extra_rule_configs` from local `.agents/chromium-code-review.json`."""
    config_file = locate_local_config_file(worktree, main_checkout)
    if config_file is None:
        return []
    try:
        payload = json.loads(config_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(payload, dict):
        return []
    raw_entries = payload.get("extra_rule_configs", [])
    if not isinstance(raw_entries, list):
        return []

    configs: list[dict[str, Any]] = []
    base_dir = config_file.parent
    for idx, entry in enumerate(raw_entries):
        if not isinstance(entry, dict):
            continue
        raw_cfg = entry.get("config_path")
        raw_root = entry.get("rules_root")
        if not isinstance(raw_cfg, str) or not isinstance(raw_root, str):
            continue
        if not raw_cfg.strip() or not raw_root.strip():
            continue
        cfg_path = _resolve_config_path(raw_cfg.strip(), base_dir)
        rules_root = _resolve_config_path(raw_root.strip(), base_dir)
        if not cfg_path.is_file() or not rules_root.is_dir():
            continue
        raw_skills_root = entry.get("skills_root")
        if isinstance(raw_skills_root, str) and raw_skills_root.strip():
            skills_root = _resolve_config_path(raw_skills_root.strip(), base_dir)
        else:
            skills_root = rules_root
        mode = str(entry.get("mode", "compact_index")).strip().lower()
        if mode not in {"compact_index", "full"}:
            mode = "compact_index"
        name = str(entry.get("name") or cfg_path.stem or f"extra-{idx + 1}").strip()
        configs.append(
            {
                "name": name,
                "config_path": cfg_path,
                "rules_root": rules_root,
                "skills_root": skills_root,
                "mode": mode,
            }
        )
    return configs


def _unescape_textproto_string(raw: str) -> str:
    """Unescape a single- or double-quoted textproto string literal."""
    return re.sub(
        r"\\(.)",
        lambda m: {
            "n": "\n",
            "t": "\t",
            "r": "\r",
            '"': '"',
            "'": "'",
            "\\": "\\",
        }.get(m.group(1), "\\" + m.group(1)),
        raw,
    )


def _extract_string_list_from_block(block: str, field_name: str) -> list[str]:
    results: list[str] = []
    list_pattern = re.compile(
        rf"\b{re.escape(field_name)}\s*:\s*\[(.*?)\]", re.DOTALL
    )
    for match in list_pattern.finditer(block):
        content = match.group(1)
        for str_match in re.finditer(
            r'"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'', content
        ):
            val = (
                str_match.group(1)
                if str_match.group(1) is not None
                else str_match.group(2)
            )
            results.append(_unescape_textproto_string(val))

    block_without_lists = list_pattern.sub("", block)
    single_pattern = re.compile(
        rf'\b{re.escape(field_name)}\s*:\s*(?:"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\')'
    )
    for match in single_pattern.finditer(block_without_lists):
        val = (
            match.group(1)
            if match.group(1) is not None
            else match.group(2)
        )
        results.append(_unescape_textproto_string(val))
    return results


def _parse_capability_groups_from_textproto(
    text: str, source_tag: str
) -> list[dict[str, Any]]:
    """Extract `capability_groups` blocks from textproto `COMMON_METADATA`."""
    groups: list[dict[str, Any]] = []
    pattern = re.compile(r"\bcapability_groups\s*:?\s*\{")
    pos = 0
    while True:
        match = pattern.search(text, pos)
        if not match:
            break
        start = match.end()
        depth = 1
        idx = start
        in_double = False
        in_single = False
        escaped = False
        while idx < len(text) and depth > 0:
            ch = text[idx]
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"' and not in_single:
                in_double = not in_double
            elif ch == "'" and not in_double:
                in_single = not in_single
            elif not in_double and not in_single:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
            idx += 1
        block = text[start : idx - 1]
        pos = idx
        names = _extract_string_list_from_block(block, "name")
        skills = _extract_string_list_from_block(
            block, "review_capability_skills"
        ) + _extract_string_list_from_block(block, "skills")
        groups.append(
            {
                "name": names[0] if names else "",
                "path_expressions": _extract_string_list_from_block(
                    block, "path_expression"
                ),
                "path_expression_exclusions": _extract_string_list_from_block(
                    block, "path_expression_exclusion"
                ),
                "content_patterns": _extract_string_list_from_block(
                    block, "content_patterns"
                ),
                "rules": _extract_string_list_from_block(block, "rules"),
                "skills": skills,
                "source": source_tag,
            }
        )
    return groups


def _get_modified_files_and_lines(
    worktree: Path, parent_sha: str, revision_sha: str
) -> dict[str, list[str]]:
    """Run two-dot `git diff` between `parent_sha` and `revision_sha`."""
    proc = subprocess.run(
        [
            "git",
            "-C",
            str(worktree),
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--unified=0",
            parent_sha,
            revision_sha,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return {}
    file_changes: dict[str, list[str]] = {}
    current_file: str | None = None
    for line in proc.stdout.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
            file_changes.setdefault(current_file, [])
        elif line.startswith("+++ /dev/null"):
            current_file = None
        elif (
            current_file is not None
            and line.startswith("+")
            and not line.startswith("+++")
        ):
            file_changes[current_file].append(line[1:])
    return file_changes


def _query_dirmd_groups(
    worktree: Path, main_checkout: Path, directories: list[str]
) -> list[dict[str, Any]]:
    if not directories:
        return []
    existing_dirs: set[str] = set()
    for rel_dir in directories:
        cur = Path(rel_dir) if rel_dir else Path(".")
        while True:
            wt_candidate = worktree / cur
            mc_candidate = main_checkout / cur
            if wt_candidate.is_dir() or mc_candidate.is_dir():
                existing_dirs.add(
                    "." if cur == Path(".") else cur.as_posix()
                )
                break
            if cur == Path(".") or cur.parent == cur:
                existing_dirs.add(".")
                break
            cur = cur.parent

    if not existing_dirs:
        return []

    groups: list[dict[str, Any]] = []
    for repo_root in (worktree, main_checkout):
        valid_for_root = sorted(
            d for d in existing_dirs if (repo_root / d).is_dir()
        )
        if not valid_for_root:
            continue
        try:
            proc = subprocess.run(
                ["dirmd", "read", "-form", "sparse", *valid_for_root],
                cwd=str(repo_root),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
        except OSError:
            continue
        if proc.returncode != 0 or not proc.stdout.strip():
            continue
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError:
            continue
        for dir_key, dir_data in payload.get("dirs", {}).items():
            agentic = dir_data.get("agenticReview", {})
            for cg in agentic.get("capabilityGroups", []):
                cg_skills = cg.get("reviewCapabilitySkills") or cg.get(
                    "skills", []
                )
                groups.append(
                    {
                        "name": cg.get("name", ""),
                        "path_expressions": cg.get("pathExpression", []),
                        "path_expression_exclusions": cg.get(
                            "pathExpressionExclusion", []
                        ),
                        "content_patterns": cg.get("contentPatterns", []),
                        "rules": cg.get("rules", []),
                        "skills": cg_skills,
                        "source": f"dirmd:{dir_key}",
                    }
                )
        if groups:
            break
    return groups


def _load_general_common_metadata_groups(
    worktree: Path, main_checkout: Path
) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    seen_relpaths: set[str] = set()
    for root in (worktree, main_checkout):
        base = root / GENERAL_RULES_RELPATH
        if not base.is_dir():
            continue
        for meta_path in sorted(base.glob("*/COMMON_METADATA")):
            rel = meta_path.relative_to(root).as_posix()
            if rel in seen_relpaths:
                continue
            seen_relpaths.add(rel)
            try:
                text = meta_path.read_text(encoding="utf-8")
            except OSError:
                continue
            groups.extend(
                _parse_capability_groups_from_textproto(text, f"general:{rel}")
            )
    return groups


def _compile_regexes(patterns: list[str]) -> list[re.Pattern[str]]:
    compiled: list[re.Pattern[str]] = []
    for pat in patterns:
        try:
            compiled.append(re.compile(pat))
        except re.error:
            continue
    return compiled


def _group_matches_changes(
    group: dict[str, Any], file_changes: dict[str, list[str]]
) -> tuple[bool, bool, list[str]]:
    """Return `(matched, matched_by_content_or_dir_specific, matched_files)`."""
    raw_path_exprs = group.get("path_expressions", [])
    path_exprs = _compile_regexes(raw_path_exprs)
    if raw_path_exprs and not path_exprs:
        return False, False, []
    excl_exprs = _compile_regexes(group.get("path_expression_exclusions", []))
    raw_content_pats = group.get("content_patterns", [])
    content_regexes = _compile_regexes(raw_content_pats)
    if raw_content_pats and not content_regexes:
        return False, False, []

    matched_files: list[str] = []
    for file_path, added_lines in file_changes.items():
        if path_exprs and not any(r.fullmatch(file_path) for r in path_exprs):
            continue
        if excl_exprs and any(r.fullmatch(file_path) for r in excl_exprs):
            continue
        if not content_regexes:
            matched_files.append(file_path)
            continue
        if any(
            r.search(line) for line in added_lines for r in content_regexes
        ):
            matched_files.append(file_path)

    if not matched_files:
        return False, False, []

    is_general = str(group.get("source", "")).startswith("general:")
    high_signal = bool(content_regexes) or not is_general
    return True, high_signal, matched_files


def _resolve_repo_file(
    rel_path: str, worktree: Path, main_checkout: Path
) -> Path | None:
    cleaned = rel_path.lstrip("/")
    for root in (worktree, main_checkout):
        candidate = root / cleaned
        if candidate.is_file():
            return candidate.resolve()
    return None


def _parse_rule_summary(text: str, fallback_name: str) -> dict[str, str]:
    name = fallback_name
    severity = "UNKNOWN"
    description = ""
    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.DOTALL)
    body = text
    if fm_match:
        fm_text, body = fm_match.group(1), fm_match.group(2)
        for line in fm_text.splitlines():
            if line.startswith("name:"):
                name = line.split(":", 1)[1].strip()
            elif line.startswith("severity:"):
                severity = line.split(":", 1)[1].strip()
            elif line.startswith("description:"):
                description = line.split(":", 1)[1].strip()
    bold_rule = re.search(
        r"\*\*Rule\.\*\*\s*(.*?)(?:\n\s*\n|\n+\*\*Why\.\*\*|\n+##\s+|\Z)",
        body,
        re.DOTALL,
    )
    rule_sec = re.search(
        r"##\s+Rule\s*\n+(.*?)(?:\n+##\s+|\Z)", body, re.DOTALL
    )
    rule_line = ""
    if bold_rule:
        rule_line = " ".join(bold_rule.group(1).strip().split())
    elif rule_sec:
        rule_line = " ".join(rule_sec.group(1).strip().split())
    summary = rule_line or description or name
    if len(summary) > 85:
        summary = summary[:82] + "..."
    return {
        "name": name,
        "severity": severity,
        "description": description,
        "summary": summary,
    }


def _resolve_external_candidate(rel_path: str, root: Path) -> Path | None:
    cleaned = rel_path.lstrip("/")
    if not cleaned:
        return None
    rel = Path(cleaned)
    if rel.is_absolute() or ".." in rel.parts:
        return None
    return root / rel


def _read_rule_summary_entry(
    item: tuple[str, Path, bool],
) -> tuple[str, bool, dict[str, str]] | None:
    rule_rel, rule_path, content_matched = item
    try:
        rule_text = rule_path.read_text(encoding="utf-8")
    except OSError:
        return None
    return (
        rule_rel,
        content_matched,
        _parse_rule_summary(rule_text, rule_path.stem),
    )


def _read_rule_summaries_parallel(
    items: list[tuple[str, Path, bool]],
) -> list[tuple[str, bool, dict[str, str]]]:
    if not items:
        return []
    if len(items) <= 4:
        return [
            r for r in (_read_rule_summary_entry(it) for it in items) if r is not None
        ]
    workers = min(_MAX_READ_WORKERS, len(items))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        return [
            r for r in executor.map(_read_rule_summary_entry, items) if r is not None
        ]


def _render_compact_index_sections(
    sections: list[dict[str, Any]],
    current_bytes: int,
    max_bytes: int | None,
) -> list[str]:
    """Render one or more compact summary index tables within `max_bytes`."""
    if not sections:
        return []

    section_headers: list[list[str]] = []
    section_rows: list[list[str]] = []
    for sec in sections:
        header = [
            "",
            sec["heading"],
            "",
            f"- Base directory for rules: `{sec['base_dir']}`",
            "- Read `<base-directory>/<rel_path>` if any rule below is potentially violated by the changed code:",
            "",
            "| rel_path | severity | summary |",
            "|---|---|---|",
        ]
        rows: list[str] = []
        strip_prefix = sec.get("strip_prefix", "")
        for rule_rel, _content_matched, parsed in sec["entries"]:
            safe_summary = parsed["summary"].replace("|", r"\|")
            short_rel = (
                rule_rel.removeprefix(strip_prefix) if strip_prefix else rule_rel
            )
            rows.append(
                f"| `{short_rel}` | `{parsed['severity']}` | {safe_summary} |"
            )
        section_headers.append(header)
        section_rows.append(rows)

    header_bytes = sum(
        sum(len(line.encode("utf-8")) + 1 for line in hdr)
        for hdr in section_headers
    )
    row_byte_totals = [
        sum(len(r.encode("utf-8")) + 1 for r in rows) for rows in section_rows
    ]
    total_row_bytes = sum(row_byte_totals)

    # Reserve small footer headroom per section for omission notes if capping.
    reserve = 256 * len(sections)
    if max_bytes is None or current_bytes + header_bytes + total_row_bytes + reserve <= max_bytes:
        section_budgets: list[int | None] = [None] * len(sections)
    else:
        available = max(0, max_bytes - current_bytes - header_bytes - reserve)
        # Allocate fair shares with spillover of any unused budget from smaller sections.
        section_budgets = [0] * len(sections)
        remaining_indices = list(range(len(sections)))
        remaining_budget = available
        while remaining_indices and remaining_budget > 0:
            share = remaining_budget // len(remaining_indices)
            if share <= 0:
                break
            next_indices: list[int] = []
            progressed = False
            for idx in remaining_indices:
                need = row_byte_totals[idx] - section_budgets[idx]
                if need <= share:
                    section_budgets[idx] += need
                    remaining_budget -= need
                    progressed = True
                else:
                    next_indices.append(idx)
            if not progressed:
                # Every remaining section needs more than `share`; split evenly.
                for idx in next_indices:
                    section_budgets[idx] += share
                    remaining_budget -= share
                break
            remaining_indices = next_indices

    out_lines: list[str] = []
    for idx, sec in enumerate(sections):
        out_lines.extend(section_headers[idx])
        budget = section_budgets[idx]
        used = 0
        omitted = 0
        for row_line in section_rows[idx]:
            row_bytes = len(row_line.encode("utf-8")) + 1
            if budget is not None and used + row_bytes > budget:
                omitted += 1
                continue
            out_lines.append(row_line)
            used += row_bytes
        if omitted:
            out_lines.append("")
            out_lines.append(
                f"_(Omitted {omitted} additional {sec['omission_label']} to stay within the worker input budget; see `{sec['base_dir']}`.)_"
            )
    return out_lines


def resolve_internal_review_capabilities(
    worktree: Path,
    parent_sha: str,
    revision_sha: str,
    output_md: Path | None = None,
    max_bytes: int | None = 45000,
) -> dict[str, Any]:
    """Detect `experimental-code-review` and optionally write capabilities markdown."""
    worktree = worktree.resolve()
    main_checkout = resolve_main_checkout(worktree)
    skill_dir = locate_experimental_skill_dir(worktree, main_checkout)
    if skill_dir is None:
        return {"available": False}

    file_changes = _get_modified_files_and_lines(
        worktree, parent_sha, revision_sha
    )
    directories = sorted(
        {os.path.dirname(f) or "." for f in file_changes.keys()}
    )

    all_groups = _query_dirmd_groups(
        worktree, main_checkout, directories
    ) + _load_general_common_metadata_groups(worktree, main_checkout)

    high_signal_rules: dict[str, dict[str, Any]] = {}
    path_only_rules: dict[str, dict[str, Any]] = {}
    matched_skills: dict[str, dict[str, Any]] = {}

    for group in all_groups:
        matched, high_signal, matched_files = _group_matches_changes(
            group, file_changes
        )
        if not matched:
            continue
        for rule_rel in group.get("rules", []):
            cleaned_rule = rule_rel.lstrip("/")
            resolved_path = _resolve_repo_file(
                cleaned_rule, worktree, main_checkout
            )
            if resolved_path is None:
                continue
            if high_signal:
                entry = high_signal_rules.setdefault(
                    cleaned_rule,
                    {
                        "rel_path": cleaned_rule,
                        "abs_path": str(resolved_path),
                        "group_names": [],
                        "matched_files": set(),
                    },
                )
                entry["group_names"].append(group.get("name", ""))
                entry["matched_files"].update(matched_files)
                path_only_rules.pop(cleaned_rule, None)
            elif cleaned_rule not in high_signal_rules:
                entry = path_only_rules.setdefault(
                    cleaned_rule,
                    {
                        "rel_path": cleaned_rule,
                        "abs_path": str(resolved_path),
                        "group_names": [],
                        "matched_files": set(),
                    },
                )
                entry["group_names"].append(group.get("name", ""))
                entry["matched_files"].update(matched_files)

        for skill_rel in group.get("skills", []):
            cleaned_skill = skill_rel.lstrip("/")
            resolved_path = _resolve_repo_file(
                cleaned_skill, worktree, main_checkout
            )
            if resolved_path is None:
                continue
            entry = matched_skills.setdefault(
                cleaned_skill,
                {
                    "rel_path": cleaned_skill,
                    "abs_path": str(resolved_path),
                    "group_names": [],
                    "matched_files": set(),
                },
            )
            entry["group_names"].append(group.get("name", ""))
            entry["matched_files"].update(matched_files)

    extra_configs = _load_extra_rule_configs(worktree, main_checkout)
    extra_compact_sections: list[dict[str, Any]] = []
    extra_config_names: list[str] = []
    matched_extra_rule_count = 0

    for extra_cfg in extra_configs:
        cfg_name = extra_cfg["name"]
        cfg_path = extra_cfg["config_path"]
        rules_root = extra_cfg["rules_root"]
        skills_root = extra_cfg["skills_root"]
        mode = extra_cfg["mode"]
        try:
            cfg_text = cfg_path.read_text(encoding="utf-8")
        except OSError:
            continue
        extra_config_names.append(cfg_name)
        extra_groups = _parse_capability_groups_from_textproto(
            cfg_text, f"extra:{cfg_name}"
        )
        cfg_compact_candidates: dict[str, tuple[Path, bool]] = {}
        for group in extra_groups:
            matched, _high_signal, matched_files = _group_matches_changes(
                group, file_changes
            )
            if not matched:
                continue
            is_content_matched = bool(group.get("content_patterns"))
            for rule_rel in group.get("rules", []):
                cleaned_rule = rule_rel.lstrip("/")
                candidate = _resolve_external_candidate(cleaned_rule, rules_root)
                if candidate is None:
                    continue
                if mode == "full":
                    if not candidate.is_file():
                        continue
                    key = f"{cfg_name}:{cleaned_rule}"
                    entry = high_signal_rules.setdefault(
                        key,
                        {
                            "rel_path": cleaned_rule,
                            "abs_path": str(candidate),
                            "group_names": [],
                            "matched_files": set(),
                        },
                    )
                    entry["group_names"].append(group.get("name", ""))
                    entry["matched_files"].update(matched_files)
                else:
                    prev = cfg_compact_candidates.get(cleaned_rule)
                    if prev is None or (is_content_matched and not prev[1]):
                        cfg_compact_candidates[cleaned_rule] = (
                            candidate,
                            is_content_matched,
                        )
            for skill_rel in group.get("skills", []):
                cleaned_skill = skill_rel.lstrip("/")
                candidate = _resolve_external_candidate(
                    cleaned_skill, skills_root
                )
                if candidate is None or not candidate.is_file():
                    continue
                key = f"{cfg_name}:{cleaned_skill}"
                entry = matched_skills.setdefault(
                    key,
                    {
                        "rel_path": cleaned_skill,
                        "abs_path": str(candidate),
                        "group_names": [],
                        "matched_files": set(),
                    },
                )
                entry["group_names"].append(group.get("name", ""))
                entry["matched_files"].update(matched_files)

        if cfg_compact_candidates:
            # Sort content-matched rules before path-only rules so tighter
            # matches take priority if the output budget is ever constrained.
            ordered_items = [
                (rule_rel, path, content_matched)
                for rule_rel, (path, content_matched) in sorted(
                    cfg_compact_candidates.items(),
                    key=lambda kv: (not kv[1][1], kv[0]),
                )
            ]
            parsed_entries = _read_rule_summaries_parallel(ordered_items)
            if parsed_entries:
                matched_extra_rule_count += len(parsed_entries)
                extra_compact_sections.append(
                    {
                        "heading": f"## Extra Configured Rules: `{cfg_name}` (Compact Summary Index)",
                        "base_dir": rules_root,
                        "entries": parsed_entries,
                        "omission_label": f"extra rules from `{cfg_name}`",
                    }
                )

    category_refs = sorted((skill_dir / "references").glob("*.md"))

    if output_md is not None:
        lines: list[str] = [
            "# In-Tree Experimental Code Review Capabilities",
            "",
            f"- Main checkout: `{main_checkout}`",
            f"- Worktree: `{worktree}`",
            f"- Experimental skill directory: `{skill_dir}`",
            f"- Experimental SKILL.md: `{skill_dir / 'SKILL.md'}`",
            f"- High-signal (content/directory-matched) rules: `{len(high_signal_rules)}`",
            f"- General path-matched rules (compact index): `{len(path_only_rules)}`",
            f"- Extra configured rules (compact index): `{matched_extra_rule_count}`",
            f"- Triggered domain skills: `{len(matched_skills)}`",
            "",
            "## Category Reference Checklists",
            "",
        ]
        for ref in category_refs:
            lines.append(f"- `{ref}`")

        lines.extend(
            [
                "",
                "## High-Signal Triggered Rules (Full Content)",
                "",
            ]
        )
        if not high_signal_rules:
            lines.append(
                "_No content-pattern or directory-specific rules matched the added lines._"
            )
        else:
            for rule_rel, info in sorted(high_signal_rules.items()):
                rule_path = Path(info["abs_path"])
                try:
                    rule_text = rule_path.read_text(encoding="utf-8").strip()
                except OSError:
                    continue
                if len(high_signal_rules) > 10:
                    rule_text = re.sub(
                        r"\n+##\s+Examples\b.*",
                        "\n\n_(Read `Full path` above for code examples.)_",
                        rule_text,
                        flags=re.DOTALL,
                    )
                sample_files = ", ".join(sorted(info["matched_files"])[:5])
                lines.extend(
                    [
                        f"### Rule: `{rule_rel}` (matched: `{sample_files}`)",
                        "",
                        rule_text,
                        "",
                    ]
                )

        lines.extend(
            [
                "## Triggered Domain Skills (Full Content)",
                "",
            ]
        )
        if not matched_skills:
            lines.append("_No domain-specific review skills matched._")
        else:
            for skill_rel, info in sorted(matched_skills.items()):
                skill_path = Path(info["abs_path"])
                try:
                    skill_text = skill_path.read_text(encoding="utf-8").strip()
                except OSError:
                    continue
                sample_files = ", ".join(sorted(info["matched_files"])[:5])
                lines.extend(
                    [
                        f"### Skill: `{skill_rel}`",
                        f"- Full path: `{skill_path}`",
                        f"- Matched files: `{sample_files}`",
                        "",
                        skill_text,
                        "",
                    ]
                )

        general_base = (
            worktree / GENERAL_RULES_RELPATH
            if (worktree / GENERAL_RULES_RELPATH).is_dir()
            else main_checkout / GENERAL_RULES_RELPATH
        )
        general_items = [
            (rule_rel, Path(info["abs_path"]), False)
            for rule_rel, info in sorted(path_only_rules.items())
        ]
        general_entries = _read_rule_summaries_parallel(general_items)

        compact_sections: list[dict[str, Any]] = list(extra_compact_sections)
        compact_sections.append(
            {
                "heading": "## General Path-Matched Rules (Compact Summary Index)",
                "base_dir": general_base,
                "strip_prefix": GENERAL_RULES_RELPATH.as_posix() + "/",
                "entries": general_entries,
                "omission_label": "path-matched general rules",
            }
        )

        current_bytes = sum(len(line.encode("utf-8")) + 1 for line in lines)
        lines.extend(
            _render_compact_index_sections(
                compact_sections, current_bytes, max_bytes
            )
        )

        output_md.parent.mkdir(parents=True, exist_ok=True)
        output_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "available": True,
        "main_checkout": str(main_checkout),
        "skill_dir": str(skill_dir),
        "skill_md": str(skill_dir / "SKILL.md"),
        "category_references": [str(p) for p in category_refs],
        "capabilities_artifact": (
            output_md.name if output_md is not None else "internal-review-capabilities.md"
        ),
        "matched_content_rule_count": len(high_signal_rules),
        "matched_path_rule_count": len(path_only_rules),
        "matched_extra_rule_count": matched_extra_rule_count,
        "extra_rule_config_names": extra_config_names,
        "matched_skill_count": len(matched_skills),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worktree", type=Path, help="Pinned worktree directory")
    parser.add_argument("--base", required=True, help="Parent SHA")
    parser.add_argument(
        "--revision", default="HEAD", help="Revision SHA (default: HEAD)"
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output Markdown path (e.g. <review-dir>/internal-review-capabilities.md)",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional JSON metadata output path",
    )
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=45000,
        help="Maximum output markdown size in bytes for compact indexes (default: 45000; 0 disables cap)",
    )
    args = parser.parse_args()
    max_bytes = None if args.max_bytes <= 0 else args.max_bytes
    metadata = resolve_internal_review_capabilities(
        args.worktree,
        args.base,
        args.revision,
        output_md=args.output.resolve(),
        max_bytes=max_bytes,
    )
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(metadata, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
