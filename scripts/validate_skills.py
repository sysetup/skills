#!/usr/bin/env python3
# validate_skills.py - Version 1.0.0
# Created: 2026-12-16
# Read-only repository validator for Agent Skill packages and skills/README.md.
#
# Usage:
#   python3 -I -B skills/scripts/validate_skills.py [--repo-root PATH]
#   python3 -I -B skills/scripts/validate_skills.py --skill <name> --format json
#
# Features:
#   - Audits repository hygiene, file permissions, and root/per-skill MIT licenses.
#   - Validates SKILL.md frontmatter, skeleton, links, openai.yaml, and portability.
#   - Verifies skills/README.md catalog, resource, and runtime parity without writes.
#
# Author: Carlos HRG
# Role: Software Developer
# Organization: SYSETUP.COM
# License: MIT

"""Read-only validator for first-party Agent Skill packages and skills/README.md."""

from __future__ import annotations

import argparse
from collections.abc import Iterator, Sequence
import dataclasses
import json
import os
import pathlib
import posixpath
import re
import stat
import sys
import types
from typing import Any

try:
    import yaml
except ModuleNotFoundError:
    yaml = None

VERSION = "1.0.0"
_MAX_FILE_BYTES = 4 * 1024 * 1024
_MAX_SKILL_LINES = 500
_MAX_DESCRIPTION_LEN = 1024
_MAX_COMPATIBILITY_LEN = 500
_MIN_SHORT_DESC_LEN = 25
_MAX_SHORT_DESC_LEN = 64
_EXPECTED_AUTHOR = "Carlos HRG"
_EXPECTED_LICENSE = "MIT"

_RESERVED_TOP_LEVEL: frozenset[str] = frozenset(
    (".git", ".gitattributes", ".gitignore", "LICENSE", "README.md", "scripts")
)
_RETIRED_TOP_LEVEL: frozenset[str] = frozenset(
    (
        "ops-markdown",
        "ops-markdown-test",
        "ops-performer",
        "networking",
        "systems-engineering",
    )
)
_NON_EXECUTABLE_SUFFIXES: frozenset[str] = frozenset((".md", ".json", ".yaml", ".yml"))
_TEXT_FILE_SUFFIXES: frozenset[str] = frozenset(
    (".md", ".sh", ".py", ".yaml", ".yml", ".json", ".txt")
)
_RESOURCE_DIRS: tuple[str, ...] = (
    "agents",
    "assets",
    "references",
    "schemas",
    "scripts",
)
_ALLOWED_FRONTMATTER_KEYS: frozenset[str] = frozenset(
    ("name", "description", "license", "compatibility", "metadata", "allowed-tools")
)
_CANONICAL_H2_ORDER: tuple[str, ...] = (
    "Trigger and Scope Boundaries",
    "Inputs and Argument Contract",
    "Resource Routing (Progressive Disclosure)",
    "Permissions and Authority Boundaries",
    "Execution Workflow",
    "Output Contract",
    "Failure Modes and Edge Cases",
    "Completion Verification",
)
_REQUIRED_H2: frozenset[str] = frozenset(
    ("Execution Workflow", "Output Contract", "Completion Verification")
)
_OPENAI_TOP_KEYS: frozenset[str] = frozenset(("interface", "policy", "dependencies"))
_OPENAI_INTERFACE_KEYS: frozenset[str] = frozenset(
    (
        "display_name",
        "short_description",
        "default_prompt",
        "icon_small",
        "icon_large",
        "brand_color",
    )
)
_OPENAI_POLICY_KEYS: frozenset[str] = frozenset(("allow_implicit_invocation",))
_OPENAI_DEPENDENCY_KEYS: frozenset[str] = frozenset(("tools",))
_OPENAI_TOOL_KEYS: frozenset[str] = frozenset(
    ("type", "value", "description", "transport", "url")
)
_COMMON_FORBIDDEN_TOKENS: tuple[str, ...] = (
    "doc-operations",
    "INDEX.csv",
    "passive dataset map",
    "doc-creator",
    "doc-specs",
    "doc-requests",
    "doc-host-local",
    "SYSETUP-DOC",
    "Workstation",
    "/home/",
    "ops-language-select",
    "ops-markdown",
    "ops-markdown-test",
    "ops-performer",
    "CarlosHRG",
    "validate-skill.py",
    "ops-validation",
    "ai-data",
    "media-web",
    "doc-processing",
    "sec-audit",
    "<repo-name>",
)
_FORBIDDEN_SKILL_TOKENS: tuple[str, ...] = _COMMON_FORBIDDEN_TOKENS
_FORBIDDEN_README_TOKENS: tuple[str, ...] = _COMMON_FORBIDDEN_TOKENS
_PYTHON3_PROSE_WORDS: frozenset[str] = frozenset(
    (
        "is",
        "are",
        "was",
        "were",
        "or",
        "and",
        "with",
        "for",
        "to",
        "in",
        "on",
        "of",
        "by",
        "as",
        "if",
        "when",
        "that",
        "which",
        "can",
        "must",
        "may",
        "should",
        "will",
        "has",
        "have",
        "needs",
        "requires",
        "supports",
        "standard",
        "stdlib",
        "packages",
        "package",
        "runtime",
        "interpreter",
        "binary",
        "executable",
        "scripts",
        "script",
        "helpers",
        "helper",
        "tools",
        "tool",
        "version",
        "environment",
        "environments",
        "code",
        "modules",
        "module",
        "files",
        "file",
        "only",
        "not",
        "without",
    )
)

_SKILL_NAME_RE = re.compile(
    r"^(?:dev|doc|ops|prompt|vcs|vm|workflow)-[a-z0-9]+(?:-[a-z0-9]+)*$",
    re.ASCII,
)
_VERSION_RE = re.compile(r"^[1-9]\d*\.\d+(?:\.\d+)?$", re.ASCII)
_MIT_COPYRIGHT_LINE_RE = re.compile(
    r"^Copyright \(c\) \d{4}(?:-\d{4})? Carlos HRG\.?$",
    re.ASCII,
)
_BRAND_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$", re.ASCII)
_YAML_DOC_MARKER_RE = re.compile(r"^(?:---|\.\.\.)(?:\s|$)")
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_INLINE_CODE_RE = re.compile(r"(`+)(?!`)(?:(?!\1).)+?\1(?!`)")
_MD_LINK_RE = re.compile(r"!?\[([^\]]*)\]\(([^)\n]+)\)")
_URI_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
_CATALOG_LINK_RE = re.compile(r"\[([a-z0-9-]+)\]\(([a-z0-9-]+)/SKILL\.md\)")
_RESOURCE_BACKTICK_RE = re.compile(r"`(agents|assets|references|schemas|scripts)/`")
_HEADING_SUBTOTAL_RE = re.compile(r"^#{2,6}\s+.*\(\s*\d+\s*\)\s*$")
_RATIO_COUNT_RE = re.compile(
    r"(?<![A-Za-z0-9._-])`?\b\d+\b`?\s+of\s+`?\b\d+\b`?(?![A-Za-z0-9._-])",
    re.IGNORECASE,
)
_COLLECTION_COUNT_RE = re.compile(
    r"(?<![A-Za-z0-9._-])(`?\b\d+\b`?)\s+(?:(?:[A-Za-z][A-Za-z0-9-]*\s+){0,3})?"
    r"(?:skills?|packages?)\b",
    re.IGNORECASE,
)
_REMAINING_COUNT_RE = re.compile(
    r"\bremaining\s+`?\b\d+\b`?\s+(?:skills?|packages?|inherit)\b",
    re.IGNORECASE,
)
_ORDERED_LIST_PREFIX_RE = re.compile(r"^\s*\d+\.\s+")
_VERSION_PREFIX_RE = re.compile(
    r"\b(?:python|bash|node(?:\.js)?|pyyaml|version)\s+$",
    re.IGNORECASE,
)
_PYTHON3_PREFIX_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])(?:/[^\s`\"'()]*/)?python3(?=[ \t]+)"
)
_PYTHON3_PROBE_BEFORE_RE = re.compile(
    r"(?:^|[\s;|&!(])(?:command[ \t]+-v|which|type(?:[ \t]+-[A-Za-z]+)*|hash)[ \t]+$"
)
_PYTHON3_INFO_PROBE_RE = re.compile(
    r"^(?:--version|-V|--help|-h)(?=$|[ \t`\"'|;&>),.])"
)
_ISOLATED_PYTHON3_RE = re.compile(
    r"^(?:-I[ \t]+-B|-B[ \t]+-I|-IB|-BI"
    r"|-E[ \t]+-s[ \t]+-B|-E[ \t]+-B[ \t]+-s"
    r"|-s[ \t]+-E[ \t]+-B|-s[ \t]+-B[ \t]+-E"
    r"|-B[ \t]+-E[ \t]+-s|-B[ \t]+-s[ \t]+-E"
    r"|-EsB|-EBs|-sEB|-sBE|-BEs|-BsE)"
    r"(?=$|[ \t`\"'|;&>),.])"
)


class PrerequisiteError(Exception):
    """Signals a fail-closed prerequisite or runtime boundary error (exit 2)."""


@dataclasses.dataclass(frozen=True)
class ValidationFinding:
    """Represents one deterministic validation violation.

    Attributes:
        scope: Logical target area (`repo`, `readme`, or skill directory name).
        rule: Identifier of the violated rule or criterion.
        path: Repository-relative POSIX path associated with the finding.
        message: Concise human-readable defect description.
    """

    scope: str
    rule: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """Returns a JSON-serializable mapping of this finding.

        Returns:
            Dictionary containing `scope`, `rule`, `path`, and `message`.
        """
        return {
            "scope": self.scope,
            "rule": self.rule,
            "path": self.path,
            "message": self.message,
        }


@dataclasses.dataclass(frozen=True)
class ValidationReport:
    """Holds immutable validation results for one execution run.

    Attributes:
        repo_root: Canonical absolute repository root path string.
        mode: Execution mode (`full` or `targeted`).
        skills_checked: Sorted tuple of validated skill directory names.
        readme_checked: Whether full-repository README parity ran.
        findings: Ordered tuple of recorded validation findings.
    """

    repo_root: str
    mode: str
    skills_checked: tuple[str, ...]
    readme_checked: bool
    findings: tuple[ValidationFinding, ...]

    def is_valid(self) -> bool:
        """Returns whether zero validation findings were recorded.

        Returns:
            True when `findings` is empty, otherwise False.
        """
        return not self.findings

    def to_dict(self) -> dict[str, object]:
        """Returns a JSON-serializable summary of the validation run.

        Returns:
            Structured report dictionary suitable for `json.dumps`.
        """
        return {
            "version": VERSION,
            "repo_root": self.repo_root,
            "mode": self.mode,
            "status": "pass" if self.is_valid() else "fail",
            "skills_checked": list(self.skills_checked),
            "readme_checked": self.readme_checked,
            "error_count": len(self.findings),
            "errors": [item.to_dict() for item in self.findings],
        }

    def format_text(self) -> str:
        """Formats the report as concise human-readable text.

        Returns:
            Multiline text summary including any itemized findings.
        """
        status = "PASS" if self.is_valid() else "FAIL"
        readme_state = "checked" if self.readme_checked else "skipped"
        header = (
            f"validate_skills ({VERSION}): {status} "
            f"[mode={self.mode}, skills={len(self.skills_checked)}, "
            f"readme={readme_state}, errors={len(self.findings)}]"
        )
        if self.is_valid():
            return header
        lines = [header]
        for item in self.findings:
            lines.append(f"- [{item.scope}] {item.rule} ({item.path}): {item.message}")
        return "\n".join(lines)


def _add(
    findings: list[ValidationFinding],
    scope: str,
    rule: str,
    path: str,
    message: str,
) -> None:
    """Appends one `ValidationFinding` entry to `findings`.

    Args:
        findings: Mutable list collecting findings.
        scope: Logical scope (`repo`, `readme`, or skill name).
        rule: Criterion or rule identifier.
        path: Repository-relative POSIX path or `path:line` reference.
        message: Human-readable violation message.
    """
    findings.append(ValidationFinding(scope, rule, path, message))


def _require_yaml() -> types.ModuleType:
    """Returns the imported PyYAML module or fails closed.

    Returns:
        Imported `yaml` module object.

    Raises:
        PrerequisiteError: When `PyYAML` is absent.
    """
    if yaml is None:
        raise PrerequisiteError("PyYAML (import yaml) is required")
    return yaml


def _create_unique_loader(yaml_module: types.ModuleType) -> type[Any]:
    """Builds a SafeLoader subclass that rejects duplicate mapping keys.

    Args:
        yaml_module: Verified `yaml` module object.

    Returns:
        Subclass of `yaml.SafeLoader` enforcing unique mapping keys.
    """
    base_loader: Any = yaml_module.SafeLoader
    ctor_error = yaml_module.constructor.ConstructorError

    class _UniqueKeySafeLoader(base_loader):
        """SafeLoader subclass rejecting duplicate or unhashable mapping keys."""

        def construct_mapping(self, node: Any, deep: bool = False) -> dict[Any, Any]:
            """Constructs a mapping while failing on duplicate keys.

            Args:
                node: YAML mapping AST node.
                deep: Whether nested objects should be constructed deeply.

            Returns:
                Constructed Python dictionary.

            Raises:
                yaml.constructor.ConstructorError: On duplicate or unhashable keys.
            """
            seen: set[tuple[type[object], object]] = set()
            for key_node, _ in node.value:
                key = self.construct_object(key_node, deep=deep)
                marker = (type(key), key)
                try:
                    is_duplicate = marker in seen
                except TypeError as error:
                    raise ctor_error(
                        "while constructing a mapping",
                        node.start_mark,
                        "found unhashable key",
                        key_node.start_mark,
                    ) from error
                if is_duplicate:
                    raise ctor_error(
                        "while constructing a mapping",
                        node.start_mark,
                        f"duplicate key: {key!r}",
                        key_node.start_mark,
                    )
                seen.add(marker)
            return super().construct_mapping(node, deep=deep)

    return _UniqueKeySafeLoader


def _load_yaml_unique(text: str, yaml_module: types.ModuleType) -> object:
    """Parses YAML with a duplicate-key-rejecting SafeLoader subclass.

    Args:
        text: Raw YAML text content.
        yaml_module: Verified `yaml` module object.

    Returns:
        Parsed Python value from the YAML document.
    """
    loader = _create_unique_loader(yaml_module)
    return yaml_module.load(text, Loader=loader)


def _resolve_canonical_repo_root(path: pathlib.Path) -> pathlib.Path:
    """Verifies that a repository root and every ancestor are canonical non-symlinks.

    Args:
        path: Candidate repository root directory path.

    Returns:
        Canonical absolute `pathlib.Path` for the verified directory.

    Raises:
        PrerequisiteError: When the root is missing, unreadable, non-directory,
            symlinked, or under a symlinked ancestor.
    """
    absolute = pathlib.Path(os.path.abspath(path))
    for part in (absolute, *absolute.parents):
        try:
            info = part.lstat()
        except OSError as error:
            raise PrerequisiteError(
                f"unreadable or missing path component: {part}"
            ) from error
        if stat.S_ISLNK(info.st_mode):
            raise PrerequisiteError(f"symlinked repo root or ancestor: {part}")
    if os.path.realpath(absolute) != str(absolute):
        raise PrerequisiteError(f"non-canonical repo root: {absolute}")
    try:
        root_info = absolute.lstat()
    except OSError as error:
        raise PrerequisiteError(f"cannot stat repo root: {absolute}") from error
    if not stat.S_ISDIR(root_info.st_mode):
        raise PrerequisiteError(f"repo root is not a directory: {absolute}")
    if not os.access(absolute, os.R_OK | os.X_OK):
        raise PrerequisiteError(f"repo root is not readable: {absolute}")
    return absolute


def _rel_posix(path: pathlib.Path, root: pathlib.Path) -> str:
    """Returns a repository-relative POSIX string for a path.

    Args:
        path: Target file or directory path inside `root`.
        root: Base repository root path.

    Returns:
        Relative POSIX path string, or `.` when equal to `root`.
    """
    return path.relative_to(root).as_posix()


def _lstat_optional(
    path: pathlib.Path,
) -> tuple[os.stat_result | None, OSError | None]:
    """Inspects `path` via `lstat()` without raising on missing or unreadable paths.

    Args:
        path: Filesystem path to inspect without following symlinks.

    Returns:
        Tuple `(stat_result, error)` where missing paths return `(None, None)`
        and non-ENOENT `OSError` failures return `(None, error)`.
    """
    try:
        return path.lstat(), None
    except FileNotFoundError:
        return None, None
    except OSError as error:
        return None, error


def _open_file_nofollow(path: pathlib.Path) -> bytes:
    """Reads one bounded regular non-symlink file without following symlinks.

    Args:
        path: Target file path to read.

    Returns:
        Raw bytes read from the regular file.

    Raises:
        OSError: When the path is a symlink, non-regular file, unreadable,
            or exceeds the size bound.
    """
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise OSError(f"not a regular file: {path}")
        if info.st_size > _MAX_FILE_BYTES:
            raise OSError(f"file exceeds size limit ({_MAX_FILE_BYTES} bytes): {path}")
        data = stream.read(_MAX_FILE_BYTES + 1)
        if len(data) > _MAX_FILE_BYTES:
            raise OSError(f"file exceeded size limit during read: {path}")
    return data


def _decode_utf8_lf(
    raw: bytes,
    rel_path: str,
    scope: str,
    rule: str,
    findings: list[ValidationFinding],
) -> str | None:
    """Decodes UTF-8 bytes and records BOM, NUL, CR, and final-LF violations.

    Args:
        raw: Raw file bytes.
        rel_path: Repository-relative POSIX path for reporting.
        scope: Logical finding scope.
        rule: Rule identifier assigned to encoding findings.
        findings: Mutable list receiving any recorded findings.

    Returns:
        Decoded text string, or None when UTF-8 decoding fails.
    """
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        _add(findings, scope, rule, rel_path, f"invalid UTF-8: {error}")
        return None
    if text.startswith("\ufeff"):
        _add(findings, scope, rule, rel_path, "UTF-8 BOM forbidden")
    if "\x00" in text:
        _add(findings, scope, rule, rel_path, "NUL byte forbidden")
    if "\r" in text:
        _add(findings, scope, rule, rel_path, "CR byte forbidden (LF-only required)")
    if not text.endswith("\n"):
        _add(findings, scope, rule, rel_path, "missing single final LF")
    elif text.endswith("\n\n"):
        _add(
            findings,
            scope,
            rule,
            rel_path,
            "multiple trailing newlines (single LF required)",
        )
    return text


def _read_utf8_lf(
    path: pathlib.Path,
    repo_root: pathlib.Path,
    scope: str,
    rule: str,
    findings: list[ValidationFinding],
) -> str | None:
    """Reads a regular non-symlink file and verifies UTF-8 LF encoding.

    Args:
        path: File path to read.
        repo_root: Canonical repository root for relative path formatting.
        scope: Logical finding scope.
        rule: Rule identifier for read or encoding findings.
        findings: Mutable list receiving any recorded findings.

    Returns:
        Decoded file text, or None on read or UTF-8 failure.
    """
    rel_path = _rel_posix(path, repo_root)
    try:
        raw = _open_file_nofollow(path)
    except OSError as error:
        _add(findings, scope, rule, rel_path, f"unreadable regular file: {error}")
        return None
    return _decode_utf8_lf(raw, rel_path, scope, rule, findings)


def _check_entry_mode(
    path: pathlib.Path,
    mode: int,
    is_reg: bool,
    rel_path: str,
    scope: str,
    findings: list[ValidationFinding],
) -> None:
    """Validates Unix permission bits for one regular file or directory.

    Args:
        path: Filesystem path being assessed.
        mode: Raw `st_mode` value from `lstat()`.
        is_reg: True when the entry is a regular file.
        rel_path: Repository-relative POSIX path for reporting.
        scope: Logical finding scope.
        findings: Mutable list receiving mode findings.
    """
    perm = stat.S_IMODE(mode)
    if is_reg and (perm & 0o400) == 0:
        _add(
            findings,
            scope,
            "PERMISSIONS",
            rel_path,
            f"file lacks owner-read permission: {perm:04o}",
        )
    if not is_reg and (perm & 0o500) != 0o500:
        _add(
            findings,
            scope,
            "PERMISSIONS",
            rel_path,
            f"directory lacks owner read/exec permission: {perm:04o}",
        )
    if perm & 0o002:
        _add(
            findings, scope, "PERMISSIONS", rel_path, f"world-writable mode {perm:04o}"
        )
    if perm & 0o020:
        _add(
            findings, scope, "PERMISSIONS", rel_path, f"group-writable mode {perm:04o}"
        )
    if ((perm & 0o007) & ~((perm & 0o070) >> 3)) != 0:
        _add(
            findings,
            scope,
            "PERMISSIONS",
            rel_path,
            f"anomalous permissions (other exceeds group): {perm:04o}",
        )
    if (
        is_reg
        and (path.suffix.lower() in _NON_EXECUTABLE_SUFFIXES or path.name == "LICENSE")
        and (perm & 0o111) != 0
    ):
        _add(
            findings,
            scope,
            "PERMISSIONS",
            rel_path,
            f"unexpected execute bit on data/doc file: {perm:04o}",
        )


def _inspect_tree_entry(
    entry: pathlib.Path,
    repo_root: pathlib.Path,
    scope: str,
    findings: list[ValidationFinding],
    stack: list[pathlib.Path],
    regular_files: list[pathlib.Path],
) -> None:
    """Inspects one filesystem entry during non-following hygiene traversal.

    Args:
        entry: Candidate filesystem path to classify.
        repo_root: Canonical repository root for relative path reporting.
        scope: Logical scope label for findings.
        findings: Mutable list receiving hygiene and permission findings.
        stack: Traversal directory stack updated for subdirectories.
        regular_files: Accumulator receiving regular non-symlink files.
    """
    rel = _rel_posix(entry, repo_root)
    if entry.name in ("__pycache__", ".DS_Store") or entry.name.endswith(
        (".pyc", ".pyo")
    ):
        _add(findings, scope, "HYGIENE", rel, f"forbidden artifact entry: {entry.name}")
    try:
        info = entry.lstat()
    except OSError as error:
        _add(findings, scope, "HYGIENE", rel, f"cannot stat entry: {error}")
        return
    if stat.S_ISLNK(info.st_mode):
        _add(findings, scope, "HYGIENE", rel, "symlink is forbidden")
        return
    if stat.S_ISDIR(info.st_mode):
        _check_entry_mode(entry, info.st_mode, False, rel, scope, findings)
        stack.append(entry)
    elif stat.S_ISREG(info.st_mode):
        _check_entry_mode(entry, info.st_mode, True, rel, scope, findings)
        regular_files.append(entry)
    else:
        _add(findings, scope, "HYGIENE", rel, "non-regular/non-directory entry")


def _walk_tree_hygiene(
    root_dir: pathlib.Path,
    repo_root: pathlib.Path,
    scope: str,
    findings: list[ValidationFinding],
    *,
    skip_git: bool = False,
) -> list[pathlib.Path]:
    """Walks a directory without following symlinks to check hygiene and modes.

    Args:
        root_dir: Starting directory to traverse.
        repo_root: Canonical repository root for relative reporting.
        scope: Logical scope label for hygiene findings.
        findings: Mutable list receiving hygiene and permission findings.
        skip_git: Whether to skip a top-level `.git` entry inside `root_dir`.

    Returns:
        Sorted list of regular non-symlink files discovered under `root_dir`.
    """
    regular_files: list[pathlib.Path] = []
    if root_dir != repo_root:
        try:
            root_info = root_dir.lstat()
        except OSError as error:
            _add(
                findings,
                scope,
                "HYGIENE",
                _rel_posix(root_dir, repo_root),
                f"cannot stat dir: {error}",
            )
            return []
        _check_entry_mode(
            root_dir,
            root_info.st_mode,
            False,
            _rel_posix(root_dir, repo_root),
            scope,
            findings,
        )
    stack = [root_dir]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(current.iterdir(), key=lambda item: item.name)
        except OSError as error:
            _add(
                findings,
                scope,
                "HYGIENE",
                _rel_posix(current, repo_root),
                f"unreadable dir: {error}",
            )
            continue
        if not entries and current != repo_root:
            _add(
                findings,
                scope,
                "HYGIENE",
                _rel_posix(current, repo_root),
                "empty directory",
            )
            continue
        for entry in entries:
            if skip_git and current == repo_root and entry.name == ".git":
                continue
            _inspect_tree_entry(entry, repo_root, scope, findings, stack, regular_files)
    return sorted(regular_files)


def _discover_repo_entries(
    repo_root: pathlib.Path,
    findings: list[ValidationFinding],
    *,
    check_top_level: bool,
) -> tuple[dict[str, pathlib.Path], bool]:
    """Discovers top-level skill directories and checks top-level layout rules.

    Args:
        repo_root: Canonical repository root directory.
        findings: Mutable list receiving top-level layout findings.
        check_top_level: Whether to enforce full-repo top-level entry rules.

    Returns:
        Tuple of `(discovered_skills, saw_retired_dir)` where `discovered_skills`
        maps sorted skill names to their directory paths.

    Raises:
        PrerequisiteError: When `repo_root` cannot be listed or top-level
            entries cannot be stated.
    """
    skills: dict[str, pathlib.Path] = {}
    saw_retired = False
    try:
        top_entries = sorted(repo_root.iterdir(), key=lambda item: item.name)
    except OSError as error:
        raise PrerequisiteError(
            f"unreadable repo root directory {repo_root}: {error}"
        ) from error
    for entry in top_entries:
        name = entry.name
        if name == ".git":
            continue
        try:
            info = entry.lstat()
        except OSError as error:
            raise PrerequisiteError(
                f"cannot stat top-level entry {entry}: {error}"
            ) from error
        if name in _RESERVED_TOP_LEVEL:
            if check_top_level and name == "scripts" and not stat.S_ISDIR(info.st_mode):
                _add(findings, "repo", "HYGIENE", name, "scripts must be a dir")
            elif (
                check_top_level and name != "scripts" and not stat.S_ISREG(info.st_mode)
            ):
                _add(
                    findings,
                    "repo",
                    "HYGIENE",
                    name,
                    f"reserved entry {name} must be a file",
                )
            continue
        if name in _RETIRED_TOP_LEVEL:
            saw_retired = True
            if check_top_level:
                _add(
                    findings,
                    "repo",
                    "HYGIENE",
                    name,
                    f"retired/old top-level directory name: {name}",
                )
            continue
        if stat.S_ISDIR(info.st_mode):
            skill_md_info, skill_md_err = _lstat_optional(entry / "SKILL.md")
            if skill_md_info is not None or skill_md_err is not None:
                skills[name] = entry
            elif check_top_level:
                _add(
                    findings,
                    "repo",
                    "HYGIENE",
                    name,
                    "unknown top-level directory lacking SKILL.md",
                )
        elif check_top_level and not stat.S_ISLNK(info.st_mode):
            _add(
                findings,
                "repo",
                "HYGIENE",
                name,
                f"unexpected top-level entry: {name}",
            )
    return skills, saw_retired


def _validate_license_file(
    license_path: pathlib.Path,
    repo_root: pathlib.Path,
    scope: str,
    rule: str,
    findings: list[ValidationFinding],
    *,
    expected_bytes: bytes | None = None,
) -> bytes | None:
    """Verifies LICENSE existence, UTF-8 LF encoding, MIT clauses, and byte parity.

    Args:
        license_path: Path to the LICENSE file to check.
        repo_root: Canonical repository root for relative reporting.
        scope: Logical finding scope (`repo` or skill name).
        rule: Portable rule identifier assigned to findings.
        findings: Mutable list receiving license findings.
        expected_bytes: Optional repository root `LICENSE` bytes for exact parity.

    Returns:
        Raw bytes read from `license_path`, or None if missing or unreadable.
    """
    rel_path = _rel_posix(license_path, repo_root)
    info, stat_error = _lstat_optional(license_path)
    if stat_error is not None:
        _add(findings, scope, rule, rel_path, f"unreadable LICENSE path: {stat_error}")
        return None
    if info is None:
        _add(findings, scope, rule, rel_path, "missing required LICENSE file")
        return None
    try:
        raw = _open_file_nofollow(license_path)
    except OSError as error:
        _add(findings, scope, rule, rel_path, f"unreadable regular file: {error}")
        return None
    text = _decode_utf8_lf(raw, rel_path, scope, rule, findings)
    if text is None:
        return None
    required_clauses = (
        "MIT License",
        "Copyright (c) ",
        _EXPECTED_AUTHOR,
        "Permission is hereby granted",
        'THE SOFTWARE IS PROVIDED "AS IS"',
    )
    missing_clauses = [clause for clause in required_clauses if clause not in text]
    if missing_clauses:
        _add(
            findings,
            scope,
            rule,
            rel_path,
            f"LICENSE missing required MIT text: {', '.join(missing_clauses)}",
        )
    copyright_lines = [
        line for line in text.split("\n") if line.startswith("Copyright (c) ")
    ]
    if not copyright_lines:
        _add(findings, scope, rule, rel_path, "LICENSE missing Copyright (c) line")
    else:
        for line in copyright_lines:
            if "SYSETUP.COM" in line or "CarlosHRG" in line:
                _add(
                    findings,
                    scope,
                    rule,
                    rel_path,
                    f"invalid copyright holder in LICENSE: {line!r}",
                )
            elif not _MIT_COPYRIGHT_LINE_RE.fullmatch(line):
                _add(
                    findings,
                    scope,
                    rule,
                    rel_path,
                    f"LICENSE copyright line must name {_EXPECTED_AUTHOR!r}: {line!r}",
                )
    if "CarlosHRG" in text:
        _add(findings, scope, rule, rel_path, "forbidden token 'CarlosHRG' in LICENSE")
    if expected_bytes is not None and raw != expected_bytes:
        _add(
            findings,
            scope,
            rule,
            rel_path,
            "skill LICENSE bytes diverge from repository root LICENSE",
        )
    return raw


def _iter_non_fenced_lines(text: str) -> Iterator[tuple[int, str]]:
    """Yields 1-based `(line_number, line)` pairs outside fenced code blocks.

    Args:
        text: Markdown document text.

    Yields:
        Tuples of 1-based physical line number and line text outside code fences.
    """
    fence_char = ""
    fence_len = 0
    for line_no, line in enumerate(text.split("\n"), 1):
        if fence_char:
            close_pattern = rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
            if re.match(close_pattern, line):
                fence_char = ""
                fence_len = 0
            continue
        match = _FENCE_OPEN_RE.match(line)
        if match:
            marker, info = match.group(1), match.group(2)
            if not (marker[0] == "`" and "`" in info):
                fence_char = marker[0]
                fence_len = len(marker)
                continue
        yield line_no, line


def _check_unclosed_fences(
    text: str,
    rel_path: str,
    scope: str,
    rule: str,
    findings: list[ValidationFinding],
    *,
    start_line: int = 1,
) -> None:
    """Records a finding when a Markdown fenced code block stays open at EOF.

    Args:
        text: Markdown document text to scan.
        rel_path: Repository-relative POSIX path for reporting.
        scope: Logical finding scope.
        rule: Portable rule identifier assigned to fence findings.
        findings: Mutable list receiving any unclosed-fence finding.
        start_line: 1-based physical file line number of the first line in `text`.
    """
    fence_char = ""
    fence_len = 0
    open_line = 0
    for line_no, line in enumerate(text.split("\n"), start_line):
        if fence_char:
            close_pattern = rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
            if re.match(close_pattern, line):
                fence_char = ""
                fence_len = 0
                open_line = 0
            continue
        match = _FENCE_OPEN_RE.match(line)
        if match:
            marker, info = match.group(1), match.group(2)
            if not (marker[0] == "`" and "`" in info):
                fence_char = marker[0]
                fence_len = len(marker)
                open_line = line_no
    if fence_char:
        _add(
            findings,
            scope,
            rule,
            f"{rel_path}:{open_line}",
            "unclosed fenced code block at EOF",
        )


def _extract_markdown_links(text: str) -> list[tuple[int, str, str]]:
    """Extracts `(line_number, label, raw_target)` tuples outside code blocks/spans.

    Args:
        text: Markdown document text.

    Returns:
        List of `(line_number, label, raw_target)` entries in document order.
    """
    links: list[tuple[int, str, str]] = []
    for line_no, line in _iter_non_fenced_lines(text):
        cleaned = _INLINE_CODE_RE.sub("", line)
        for match in _MD_LINK_RE.finditer(cleaned):
            links.append((line_no, match.group(1), match.group(2)))
    return links


def _extract_section(text: str, heading: str) -> str | None:
    """Extracts the body text under a specific H2 Markdown heading.

    Args:
        text: Markdown document text.
        heading: Exact H2 heading title (without leading `## `).

    Returns:
        Body text under the requested H2 heading, or None if not found.
    """
    in_section = False
    found = False
    captured: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.split("\n"):
        if fence_char:
            if in_section:
                captured.append(line)
            close_pattern = rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
            if re.match(close_pattern, line):
                fence_char = ""
                fence_len = 0
            continue
        match = _FENCE_OPEN_RE.match(line)
        if match:
            marker, info = match.group(1), match.group(2)
            if not (marker[0] == "`" and "`" in info):
                fence_char = marker[0]
                fence_len = len(marker)
                if in_section:
                    captured.append(line)
                continue
        if line.startswith("## "):
            if line[3:].strip() == heading:
                in_section = True
                found = True
                continue
            if in_section:
                break
        elif in_section:
            captured.append(line)
    return "\n".join(captured) if found else None


def _normalize_link_target(raw_target: str) -> str | None:
    """Extracts the relative path component from a raw Markdown link destination.

    Args:
        raw_target: Unparsed destination string from inside `(...)`.

    Returns:
        Relative POSIX path string, or None for external URIs and pure anchors.
    """
    target = raw_target.strip()
    if not target:
        return None
    if target.startswith("<"):
        end_bracket = target.find(">")
        if end_bracket > 0:
            target = target[1:end_bracket]
    else:
        target = target.split()[0]
    if not target or target.startswith("#") or _URI_SCHEME_RE.match(target):
        return None
    rel = target.split("#", 1)[0].split("?", 1)[0]
    return rel or None


def _validate_relative_link(
    md_file: pathlib.Path,
    boundary_dir: pathlib.Path,
    raw_target: str,
    line_no: int,
    repo_root: pathlib.Path,
    scope: str,
    rule: str,
    findings: list[ValidationFinding],
    *,
    require_file: bool = True,
) -> None:
    """Validates that a relative Markdown link resolves strictly inside a boundary.

    Args:
        md_file: Markdown file containing the link.
        boundary_dir: Canonical directory boundary the target cannot escape.
        raw_target: Raw destination text from the Markdown link.
        line_no: 1-based line number of the link inside `md_file`.
        repo_root: Canonical repository root for relative reporting.
        scope: Logical finding scope.
        rule: Rule identifier assigned to link findings.
        findings: Mutable list receiving link findings.
        require_file: Whether the target must resolve to a regular file.
    """
    rel_target = _normalize_link_target(raw_target)
    if rel_target is None:
        return
    loc = f"{_rel_posix(md_file, repo_root)}:{line_no}"
    if rel_target.startswith("/"):
        _add(findings, scope, rule, loc, f"absolute link forbidden: {raw_target}")
        return
    boundary_str = str(boundary_dir)
    lexical = os.path.normpath(os.path.join(str(md_file.parent), rel_target))
    if os.path.commonpath([boundary_str, lexical]) != boundary_str:
        _add(findings, scope, rule, loc, f"link escapes boundary: {raw_target}")
        return
    target_path = pathlib.Path(lexical)
    current = boundary_dir
    last_info: os.stat_result | None = None
    for part in target_path.relative_to(boundary_dir).parts:
        current = current / part
        try:
            last_info = current.lstat()
        except OSError:
            _add(findings, scope, rule, loc, f"broken relative link: {raw_target}")
            return
        if stat.S_ISLNK(last_info.st_mode):
            _add(findings, scope, rule, loc, f"link traverses symlink: {raw_target}")
            return
    if require_file:
        if last_info is None:
            try:
                last_info = target_path.lstat()
            except OSError:
                _add(findings, scope, rule, loc, f"broken relative link: {raw_target}")
                return
        if not stat.S_ISREG(last_info.st_mode):
            _add(
                findings,
                scope,
                rule,
                loc,
                f"link target is not a regular file: {raw_target}",
            )


def _split_frontmatter(text: str) -> tuple[str, str, int] | None:
    """Splits leading YAML frontmatter from the Markdown body.

    Args:
        text: Full `SKILL.md` UTF-8 text.

    Returns:
        Tuple `(yaml_text, body_text, body_start_line)`, or None when delimiters
        are missing.
    """
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        return None
    for index in range(1, len(lines)):
        if lines[index] == "---":
            return (
                "\n".join(lines[1:index]),
                "\n".join(lines[index + 1 :]),
                index + 2,
            )
    return None


def _validate_metadata(
    metadata: object,
    skill_name: str,
    rel_path: str,
    findings: list[ValidationFinding],
) -> None:
    """Validates `SKILL.md` frontmatter `metadata` version and attribution fields.

    Args:
        metadata: Parsed value of the frontmatter `metadata` field.
        skill_name: Skill directory name used as finding scope.
        rel_path: Repository-relative path to `SKILL.md`.
        findings: Mutable list receiving metadata findings.
    """
    if not isinstance(metadata, dict):
        _add(
            findings,
            skill_name,
            "FRONTMATTER",
            rel_path,
            "metadata must be str-to-str mapping",
        )
        return
    for key, value in metadata.items():
        if not isinstance(key, str) or not isinstance(value, str):
            _add(
                findings,
                skill_name,
                "FRONTMATTER",
                rel_path,
                f"metadata entry {key!r} must map str to str",
            )
        elif "CarlosHRG" in key or "CarlosHRG" in value:
            _add(
                findings,
                skill_name,
                "ATTRIBUTION",
                rel_path,
                f"forbidden token 'CarlosHRG' in metadata.{key}",
            )
    version = metadata.get("version")
    if not isinstance(version, str) or not _VERSION_RE.fullmatch(version):
        _add(
            findings,
            skill_name,
            "FRONTMATTER",
            rel_path,
            "metadata.version must match ^[1-9]\\d*\\.\\d+(?:\\.\\d+)?$ (>= 1.0)",
        )
    if metadata.get("author") != _EXPECTED_AUTHOR:
        _add(
            findings,
            skill_name,
            "ATTRIBUTION",
            rel_path,
            f"metadata.author must equal {_EXPECTED_AUTHOR!r}",
        )
    for field_name in ("author-role", "organization"):
        value = metadata.get(field_name)
        if not isinstance(value, str) or not value.strip():
            _add(
                findings,
                skill_name,
                "ATTRIBUTION",
                rel_path,
                f"metadata.{field_name} must be a non-empty string",
            )


def _validate_frontmatter_optional(
    frontmatter: dict[str, Any],
    skill_name: str,
    rel_path: str,
    findings: list[ValidationFinding],
) -> None:
    """Validates optional `compatibility` and `allowed-tools` frontmatter fields.

    Args:
        frontmatter: Validated frontmatter dictionary.
        skill_name: Skill directory name used as finding scope.
        rel_path: Repository-relative path to `SKILL.md`.
        findings: Mutable list receiving frontmatter findings.
    """
    if "compatibility" in frontmatter:
        comp = frontmatter["compatibility"]
        if (
            not isinstance(comp, str)
            or not comp.strip()
            or comp != comp.strip()
            or len(comp) > _MAX_COMPATIBILITY_LEN
        ):
            _add(
                findings,
                skill_name,
                "COMPATIBILITY",
                rel_path,
                "compatibility must be non-empty str (1..500 chars, "
                "no leading/trailing whitespace)",
            )
    if "allowed-tools" in frontmatter:
        allowed = frontmatter["allowed-tools"]
        valid_str = isinstance(allowed, str) and bool(allowed.strip())
        valid_list = (
            isinstance(allowed, list)
            and bool(allowed)
            and all(isinstance(item, str) and bool(item.strip()) for item in allowed)
        )
        if not (valid_str or valid_list):
            _add(
                findings,
                skill_name,
                "COMPATIBILITY",
                rel_path,
                "allowed-tools must be a non-empty string or list of strings",
            )


def _validate_frontmatter(
    frontmatter: object,
    skill_name: str,
    rel_path: str,
    findings: list[ValidationFinding],
) -> dict[str, Any] | None:
    """Validates `SKILL.md` frontmatter keys, types, and field constraints.

    Args:
        frontmatter: Parsed YAML frontmatter value.
        skill_name: Skill directory name used as scope and expected `name`.
        rel_path: Repository-relative path to `SKILL.md`.
        findings: Mutable list receiving frontmatter findings.

    Returns:
        Validated frontmatter dictionary, or None if root is not a mapping.
    """
    if not isinstance(frontmatter, dict):
        _add(
            findings,
            skill_name,
            "FRONTMATTER",
            rel_path,
            "frontmatter must be a mapping",
        )
        return None
    extra_keys = sorted(set(frontmatter) - _ALLOWED_FRONTMATTER_KEYS)
    if extra_keys:
        _add(
            findings,
            skill_name,
            "FRONTMATTER",
            rel_path,
            f"unexpected frontmatter keys: {', '.join(extra_keys)}",
        )
    fm_name = frontmatter.get("name")
    if not isinstance(fm_name, str) or not fm_name.strip():
        _add(
            findings,
            skill_name,
            "FRONTMATTER",
            rel_path,
            "name must be a non-empty string",
        )
    elif fm_name != skill_name:
        _add(
            findings,
            skill_name,
            "NAME",
            rel_path,
            f"frontmatter name {fm_name!r} does not match dir {skill_name!r}",
        )
    description = frontmatter.get("description")
    if (
        not isinstance(description, str)
        or not description.strip()
        or description != description.strip()
        or len(description) > _MAX_DESCRIPTION_LEN
    ):
        _add(
            findings,
            skill_name,
            "FRONTMATTER",
            rel_path,
            "description must be non-empty str (1..1024 chars, "
            "no leading/trailing whitespace)",
        )
    _validate_frontmatter_optional(frontmatter, skill_name, rel_path, findings)
    if frontmatter.get("license") != _EXPECTED_LICENSE:
        _add(
            findings,
            skill_name,
            "LICENSE",
            rel_path,
            f"license must equal {_EXPECTED_LICENSE!r}",
        )
    _validate_metadata(frontmatter.get("metadata"), skill_name, rel_path, findings)
    return frontmatter


def _validate_skill_headings(
    body: str,
    skill_name: str,
    rel_path: str,
    has_bundled: bool,
    has_compat: bool,
    findings: list[ValidationFinding],
) -> None:
    """Validates H1 identity and canonical H2 skeleton order in `SKILL.md`.

    Args:
        body: Markdown body text after frontmatter.
        skill_name: Skill directory name.
        rel_path: Repository-relative path to `SKILL.md`.
        has_bundled: True when bundled non-agent resource files exist.
        has_compat: True when `compatibility` is declared in frontmatter.
        findings: Mutable list receiving skeleton findings.
    """
    h1_headings: list[str] = []
    h2_headings: list[str] = []
    for _, line in _iter_non_fenced_lines(body):
        if line.startswith("# "):
            h1_headings.append(line[2:].strip())
        elif line.startswith("## "):
            h2_headings.append(line[3:].strip())
    if h1_headings != [skill_name]:
        _add(
            findings,
            skill_name,
            "NAME",
            rel_path,
            f"expected single H1 '# {skill_name}', found {h1_headings!r}",
        )
    order_index = {title: idx for idx, title in enumerate(_CANONICAL_H2_ORDER)}
    seen: set[str] = set()
    indices: list[int] = []
    for heading in h2_headings:
        if heading not in order_index:
            _add(
                findings,
                skill_name,
                "SKELETON",
                rel_path,
                f"non-template H2: {heading!r}",
            )
        elif heading in seen:
            _add(
                findings,
                skill_name,
                "SKELETON",
                rel_path,
                f"duplicate H2: {heading!r}",
            )
        else:
            seen.add(heading)
            indices.append(order_index[heading])
    if indices != sorted(indices):
        _add(
            findings,
            skill_name,
            "SKELETON",
            rel_path,
            "H2 headings out of template order",
        )
    for required in sorted(_REQUIRED_H2):
        if required not in seen:
            _add(
                findings,
                skill_name,
                "SKELETON",
                rel_path,
                f"missing core H2: {required!r}",
            )
    permissions_heading = "Permissions and Authority Boundaries"
    if (has_bundled or has_compat) and permissions_heading not in seen:
        _add(
            findings,
            skill_name,
            "SKELETON",
            rel_path,
            f"missing required H2 '{permissions_heading}' for bundled/compat skill",
        )


def _validate_resource_routing(
    body: str,
    skill_name: str,
    rel_path: str,
    bundled_files: list[str],
    findings: list[ValidationFinding],
) -> None:
    """Verifies Resource Routing presence, absence on zero-bundle skills, and links.

    Args:
        body: Markdown body of `SKILL.md`.
        skill_name: Skill directory name.
        rel_path: Repository-relative path to `SKILL.md`.
        bundled_files: Sorted skill-relative paths of bundled non-agent files.
        findings: Mutable list receiving resource-routing findings.
    """
    section_title = "Resource Routing (Progressive Disclosure)"
    section = _extract_section(body, section_title)
    if not bundled_files:
        if section is not None:
            _add(
                findings,
                skill_name,
                "ROUTING",
                rel_path,
                f"stale '{section_title}' section on skill without bundled files",
            )
        return
    if section is None:
        _add(
            findings,
            skill_name,
            "ROUTING",
            rel_path,
            f"missing required H2 '{section_title}' for bundled files",
        )
        return
    routed_targets: set[str] = set()
    for _, _, raw_target in _extract_markdown_links(section):
        rel_target = _normalize_link_target(raw_target)
        if rel_target is None or rel_target.startswith("/"):
            continue
        normalized = posixpath.normpath(rel_target)
        if not normalized.startswith(".."):
            routed_targets.add(normalized)
    for bundled in bundled_files:
        if bundled not in routed_targets:
            _add(
                findings,
                skill_name,
                "ROUTING",
                rel_path,
                f"bundled file not linked in '{section_title}': {bundled}",
            )


def _check_openai_node_quoting(
    node: Any,
    yaml_module: types.ModuleType,
    rel_path: str,
    scope: str,
    findings: list[ValidationFinding],
) -> None:
    """Enforces unquoted mapping keys and double-quoted string values in openai.yaml.

    Args:
        node: YAML AST node from `yaml.compose`.
        yaml_module: Verified `yaml` module object.
        rel_path: Repository-relative POSIX path to `agents/openai.yaml`.
        scope: Skill directory name used as finding scope.
        findings: Mutable list receiving quoting findings.
    """
    if isinstance(node, yaml_module.MappingNode):
        for key_node, val_node in node.value:
            if (
                not isinstance(key_node, yaml_module.ScalarNode)
                or key_node.style is not None
            ):
                _add(
                    findings,
                    scope,
                    "OPENAI-YAML",
                    rel_path,
                    f"mapping key must be unquoted: {key_node.value!r}",
                )
            _check_openai_node_quoting(val_node, yaml_module, rel_path, scope, findings)
    elif isinstance(node, yaml_module.SequenceNode):
        for item_node in node.value:
            _check_openai_node_quoting(
                item_node, yaml_module, rel_path, scope, findings
            )
    elif isinstance(node, yaml_module.ScalarNode):
        if node.tag == "tag:yaml.org,2002:str" and node.style != '"':
            _add(
                findings,
                scope,
                "OPENAI-YAML",
                rel_path,
                f"string value must be double-quoted: {node.value!r}",
            )


def _validate_openai_icons(
    interface: dict[str, Any],
    skill_dir: pathlib.Path,
    rel_path: str,
    skill_name: str,
    findings: list[ValidationFinding],
) -> None:
    """Validates optional `icon_small` and `icon_large` package paths in openai.yaml.

    Args:
        interface: Parsed `interface` section dictionary.
        skill_dir: Canonical skill package directory.
        rel_path: Repository-relative path to `agents/openai.yaml`.
        skill_name: Skill directory name used as finding scope.
        findings: Mutable list receiving `OPENAI-YAML` findings.
    """
    for icon_key in ("icon_small", "icon_large"):
        if icon_key not in interface:
            continue
        icon_val = interface[icon_key]
        if not isinstance(icon_val, str) or not icon_val or icon_val.startswith("/"):
            _add(
                findings,
                skill_name,
                "OPENAI-YAML",
                rel_path,
                f"interface.{icon_key} must be a package-relative path",
            )
            continue
        lexical = os.path.normpath(os.path.join(str(skill_dir), icon_val))
        if os.path.commonpath([str(skill_dir), lexical]) != str(skill_dir):
            _add(
                findings,
                skill_name,
                "OPENAI-YAML",
                rel_path,
                f"interface.{icon_key} escapes skill package: {icon_val}",
            )
            continue
        icon_path = pathlib.Path(lexical)
        icon_info, icon_err = _lstat_optional(icon_path)
        if (
            icon_err is not None
            or icon_info is None
            or stat.S_ISLNK(icon_info.st_mode)
            or not stat.S_ISREG(icon_info.st_mode)
        ):
            _add(
                findings,
                skill_name,
                "OPENAI-YAML",
                rel_path,
                f"interface.{icon_key} missing regular file: {icon_val}",
            )


def _validate_openai_interface(
    interface: object,
    skill_dir: pathlib.Path,
    rel_path: str,
    skill_name: str,
    findings: list[ValidationFinding],
) -> None:
    """Validates the `interface` mapping inside `agents/openai.yaml`.

    Args:
        interface: Parsed `interface` section value.
        skill_dir: Canonical skill package directory.
        rel_path: Repository-relative path to `agents/openai.yaml`.
        skill_name: Expected skill identifier.
        findings: Mutable list receiving `OPENAI-YAML` findings.
    """
    if not isinstance(interface, dict):
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            "interface must be a YAML mapping",
        )
        return
    extra = sorted(set(interface) - _OPENAI_INTERFACE_KEYS)
    if extra:
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            f"unexpected interface keys: {', '.join(extra)}",
        )
    if interface.get("display_name") != skill_name:
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            f"interface.display_name must equal {skill_name!r}",
        )
    short_desc = interface.get("short_description")
    if (
        not isinstance(short_desc, str)
        or not short_desc.strip()
        or not (_MIN_SHORT_DESC_LEN <= len(short_desc) <= _MAX_SHORT_DESC_LEN)
    ):
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            "interface.short_description must be 25..64 characters",
        )
    if "default_prompt" in interface:
        prompt = interface["default_prompt"]
        pattern = rf"\${re.escape(skill_name)}(?![a-z0-9-])"
        if not isinstance(prompt, str) or not re.search(pattern, prompt):
            _add(
                findings,
                skill_name,
                "OPENAI-YAML",
                rel_path,
                f"interface.default_prompt must reference ${skill_name}",
            )
    if "brand_color" in interface:
        color = interface["brand_color"]
        if not isinstance(color, str) or not _BRAND_COLOR_RE.fullmatch(color):
            _add(
                findings,
                skill_name,
                "OPENAI-YAML",
                rel_path,
                "interface.brand_color must match ^#[0-9A-Fa-f]{6}$",
            )
    _validate_openai_icons(interface, skill_dir, rel_path, skill_name, findings)


def _validate_openai_policy(
    policy: object,
    rel_path: str,
    skill_name: str,
    findings: list[ValidationFinding],
) -> None:
    """Validates optional `policy` section inside `agents/openai.yaml`.

    Args:
        policy: Parsed `policy` value.
        rel_path: Repository-relative path to `agents/openai.yaml`.
        skill_name: Skill directory name used as finding scope.
        findings: Mutable list receiving `OPENAI-YAML` findings.
    """
    if not isinstance(policy, dict) or not policy:
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            "policy must be non-empty mapping",
        )
        return
    extra = sorted(set(policy) - _OPENAI_POLICY_KEYS)
    if extra:
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            f"unexpected policy keys: {', '.join(extra)}",
        )
    if "allow_implicit_invocation" in policy and not isinstance(
        policy["allow_implicit_invocation"], bool
    ):
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            "policy.allow_implicit_invocation must be a boolean",
        )


def _validate_openai_dependencies(
    deps: object,
    rel_path: str,
    skill_name: str,
    findings: list[ValidationFinding],
) -> None:
    """Validates optional `dependencies` section inside `agents/openai.yaml`.

    Args:
        deps: Parsed `dependencies` value.
        rel_path: Repository-relative path to `agents/openai.yaml`.
        skill_name: Skill directory name used as finding scope.
        findings: Mutable list receiving `OPENAI-YAML` findings.
    """
    if not isinstance(deps, dict) or set(deps) != _OPENAI_DEPENDENCY_KEYS:
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            "dependencies must contain strictly key 'tools'",
        )
        return
    tools = deps["tools"]
    if not isinstance(tools, list) or not tools:
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            "dependencies.tools must be a non-empty list",
        )
        return
    for idx, tool in enumerate(tools):
        if not isinstance(tool, dict) or not tool:
            _add(
                findings,
                skill_name,
                "OPENAI-YAML",
                rel_path,
                f"dependencies.tools[{idx}] must be a non-empty mapping",
            )
            continue
        extra_tool = sorted(set(tool) - _OPENAI_TOOL_KEYS)
        if extra_tool:
            _add(
                findings,
                skill_name,
                "OPENAI-YAML",
                rel_path,
                f"unexpected tools[{idx}] keys: {', '.join(extra_tool)}",
            )
        for tkey, tval in tool.items():
            if not isinstance(tval, str) or not tval.strip():
                _add(
                    findings,
                    skill_name,
                    "OPENAI-YAML",
                    rel_path,
                    f"dependencies.tools[{idx}].{tkey} must be non-empty str",
                )


def _validate_openai_yaml(
    openai_path: pathlib.Path,
    skill_dir: pathlib.Path,
    repo_root: pathlib.Path,
    skill_name: str,
    yaml_module: types.ModuleType,
    findings: list[ValidationFinding],
) -> None:
    """Validates `agents/openai.yaml` encoding, quoting, markers, and schema.

    Args:
        openai_path: Path to `agents/openai.yaml`.
        skill_dir: Canonical skill directory path.
        repo_root: Canonical repository root path.
        skill_name: Skill directory name.
        yaml_module: Verified `yaml` module object.
        findings: Mutable list receiving `OPENAI-YAML` findings.
    """
    rel_path = _rel_posix(openai_path, repo_root)
    text = _read_utf8_lf(openai_path, repo_root, skill_name, "OPENAI-YAML", findings)
    if text is None:
        return
    for line_no, line in enumerate(text.split("\n"), 1):
        if _YAML_DOC_MARKER_RE.match(line):
            _add(
                findings,
                skill_name,
                "OPENAI-YAML",
                f"{rel_path}:{line_no}",
                "YAML document markers ('---'/'...') are forbidden",
            )
    loader = _create_unique_loader(yaml_module)
    try:
        for event in yaml_module.parse(text, Loader=loader):
            if (
                isinstance(
                    event,
                    (yaml_module.DocumentStartEvent, yaml_module.DocumentEndEvent),
                )
                and event.explicit
            ):
                _add(
                    findings,
                    skill_name,
                    "OPENAI-YAML",
                    rel_path,
                    "explicit YAML document markers are forbidden",
                )
        root_node = yaml_module.compose(text, Loader=loader)
        data = _load_yaml_unique(text, yaml_module)
    except yaml_module.YAMLError as error:
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            f"invalid openai.yaml: {error}",
        )
        return
    if root_node is not None:
        _check_openai_node_quoting(
            root_node, yaml_module, rel_path, skill_name, findings
        )
    if not isinstance(data, dict) or not data:
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            "openai.yaml root must be mapping",
        )
        return
    extra_top = sorted(set(data) - _OPENAI_TOP_KEYS)
    if extra_top:
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            rel_path,
            f"unexpected top-level keys: {', '.join(extra_top)}",
        )
    _validate_openai_interface(
        data.get("interface"), skill_dir, rel_path, skill_name, findings
    )
    if "policy" in data:
        _validate_openai_policy(data["policy"], rel_path, skill_name, findings)
    if "dependencies" in data:
        _validate_openai_dependencies(
            data["dependencies"], rel_path, skill_name, findings
        )


def _check_forbidden_tokens(
    files: Sequence[pathlib.Path],
    repo_root: pathlib.Path,
    skill_name: str,
    findings: list[ValidationFinding],
) -> None:
    """Scans UTF-8 text files inside a skill for forbidden portability tokens.

    Args:
        files: Regular non-symlink files belonging to the skill.
        repo_root: Canonical repository root path.
        skill_name: Skill directory name used as finding scope.
        findings: Mutable list receiving portability and text-hygiene findings.
    """
    for file_path in files:
        rel_path = _rel_posix(file_path, repo_root)
        try:
            raw = _open_file_nofollow(file_path)
        except OSError as error:
            _add(
                findings,
                skill_name,
                "PORTABILITY",
                rel_path,
                f"unreadable file during token scan: {error}",
            )
            continue
        is_text_file = (
            file_path.suffix.lower() in _TEXT_FILE_SUFFIXES
            or file_path.name == "LICENSE"
        )
        if b"\x00" in raw:
            if is_text_file:
                _add(
                    findings,
                    skill_name,
                    "HYGIENE",
                    rel_path,
                    "NUL byte forbidden in text file",
                )
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            if is_text_file:
                _add(
                    findings,
                    skill_name,
                    "HYGIENE",
                    rel_path,
                    f"invalid UTF-8 in text file: {error}",
                )
            continue
        lower_text = text.lower()
        for token in _FORBIDDEN_SKILL_TOKENS:
            matched = (
                token in lower_text if token == "passive dataset map" else token in text
            )
            if matched:
                _add(
                    findings,
                    skill_name,
                    "PORTABILITY",
                    rel_path,
                    f"forbidden host/retired token found: {token!r}",
                )


def _check_python3_isolation(
    files: Sequence[pathlib.Path],
    skill_dir: pathlib.Path,
    repo_root: pathlib.Path,
    skill_name: str,
    findings: list[ValidationFinding],
) -> None:
    """Ensures `python3` invocations pass `-I -B` or `-E -s -B`.

    Args:
        files: Regular non-symlink files inside the skill package.
        skill_dir: Canonical skill directory path.
        repo_root: Canonical repository root path.
        skill_name: Skill directory name used as finding scope.
        findings: Mutable list receiving isolation findings.
    """
    for file_path in files:
        rel_skill = file_path.relative_to(skill_dir)
        parts = rel_skill.parts
        is_skill_md = rel_skill.as_posix() == "SKILL.md"
        is_ref_md = (
            len(parts) >= 2 and parts[0] == "references" and file_path.suffix == ".md"
        )
        is_script_sh = (
            len(parts) >= 2 and parts[0] == "scripts" and file_path.suffix == ".sh"
        )
        if not (is_skill_md or is_ref_md or is_script_sh):
            continue
        rel_path = _rel_posix(file_path, repo_root)
        try:
            raw = _open_file_nofollow(file_path)
        except OSError as error:
            _add(
                findings,
                skill_name,
                "PYTHON-ISOLATION",
                rel_path,
                f"unreadable file during python3 isolation scan: {error}",
            )
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            _add(
                findings,
                skill_name,
                "PYTHON-ISOLATION",
                rel_path,
                f"invalid UTF-8 during python3 isolation scan: {error}",
            )
            continue
        for line_no, line in enumerate(text.split("\n"), 1):
            stripped = line.lstrip()
            if stripped.startswith("#!/usr/bin/env python3"):
                continue
            if is_script_sh and stripped.startswith("#"):
                continue
            for match in _PYTHON3_PREFIX_RE.finditer(line):
                before = line[: match.start()]
                if _PYTHON3_PROBE_BEFORE_RE.search(before):
                    continue
                after = line[match.end() :].lstrip(" \t")
                if not after or after[0] in (">", "<", "|", "&", ")", "`"):
                    continue
                first_tok = after.split(None, 1)[0].strip("`\"'(),;")
                if first_tok.lower() in _PYTHON3_PROSE_WORDS:
                    continue
                if _PYTHON3_INFO_PROBE_RE.match(after):
                    continue
                if not _ISOLATED_PYTHON3_RE.match(after):
                    _add(
                        findings,
                        skill_name,
                        "PYTHON-ISOLATION",
                        f"{rel_path}:{line_no}",
                        "python3 invocation lacks '-I -B' or '-E -s -B' isolation",
                    )


def _validate_skill_markdown(
    skill_name: str,
    skill_dir: pathlib.Path,
    bundled_files: list[str],
    repo_root: pathlib.Path,
    yaml_module: types.ModuleType,
    findings: list[ValidationFinding],
) -> str | None:
    """Validates `SKILL.md` bytes, line budget, frontmatter, headings, and routing.

    Args:
        skill_name: Skill directory name.
        skill_dir: Canonical skill directory path.
        bundled_files: Sorted skill-relative paths of bundled non-agent files.
        repo_root: Canonical repository root path.
        yaml_module: Verified `yaml` module object.
        findings: Mutable list receiving `SKILL.md` findings.

    Returns:
        Decoded `SKILL.md` text when readable as UTF-8, otherwise None.
    """
    skill_md = skill_dir / "SKILL.md"
    rel_md = _rel_posix(skill_md, repo_root)
    text = _read_utf8_lf(skill_md, repo_root, skill_name, "HYGIENE", findings)
    if text is None:
        return None
    lines = text.split("\n")[:-1] if text.endswith("\n") else text.split("\n")
    if len(lines) > _MAX_SKILL_LINES:
        _add(
            findings,
            skill_name,
            "BUDGET",
            rel_md,
            f"SKILL.md exceeds {_MAX_SKILL_LINES} lines ({len(lines)})",
        )
    for line_no, line in _iter_non_fenced_lines(text):
        if line.endswith((" ", "\t")):
            _add(
                findings,
                skill_name,
                "HYGIENE",
                f"{rel_md}:{line_no}",
                "trailing whitespace outside fenced code block",
            )
    split_result = _split_frontmatter(text)
    if split_result is None:
        _check_unclosed_fences(text, rel_md, skill_name, "SKELETON", findings)
        _add(
            findings,
            skill_name,
            "FRONTMATTER",
            rel_md,
            "missing YAML frontmatter delimiters",
        )
        return text
    fm_text, body, body_start_line = split_result
    _check_unclosed_fences(
        body, rel_md, skill_name, "SKELETON", findings, start_line=body_start_line
    )
    frontmatter: dict[str, Any] | None = None
    try:
        parsed_fm = _load_yaml_unique(fm_text, yaml_module)
    except yaml_module.YAMLError as error:
        _add(
            findings,
            skill_name,
            "FRONTMATTER",
            rel_md,
            f"invalid YAML frontmatter: {error}",
        )
    else:
        frontmatter = _validate_frontmatter(parsed_fm, skill_name, rel_md, findings)
    has_compat = bool(frontmatter and "compatibility" in frontmatter)
    _validate_skill_headings(
        body, skill_name, rel_md, bool(bundled_files), has_compat, findings
    )
    _validate_resource_routing(body, skill_name, rel_md, bundled_files, findings)
    return text


def _validate_skill_links(
    skill_name: str,
    skill_dir: pathlib.Path,
    skill_files: Sequence[pathlib.Path],
    repo_root: pathlib.Path,
    findings: list[ValidationFinding],
    *,
    skill_md_text: str | None = None,
) -> None:
    """Verifies UTF-8 LF encoding and relative Markdown links across all `.md` files.

    Args:
        skill_name: Skill directory name.
        skill_dir: Canonical skill directory path.
        skill_files: Regular non-symlink files inside `skill_dir`.
        repo_root: Canonical repository root path.
        findings: Mutable list receiving encoding and link findings.
        skill_md_text: Pre-validated `SKILL.md` text from `_validate_skill_markdown`
            to avoid re-reading `SKILL.md`.
    """
    skill_md_path = skill_dir / "SKILL.md"
    for file_path in skill_files:
        if file_path.suffix.lower() != ".md":
            continue
        if file_path == skill_md_path:
            md_text = skill_md_text
        else:
            md_text = _read_utf8_lf(
                file_path, repo_root, skill_name, "HYGIENE", findings
            )
        if md_text is None:
            continue
        for line_no, _, raw_target in _extract_markdown_links(md_text):
            _validate_relative_link(
                file_path,
                skill_dir,
                raw_target,
                line_no,
                repo_root,
                skill_name,
                "LINKS",
                findings,
                require_file=True,
            )


def _validate_skill(
    skill_name: str,
    skill_dir: pathlib.Path,
    skill_files: list[pathlib.Path],
    repo_root: pathlib.Path,
    yaml_module: types.ModuleType,
    findings: list[ValidationFinding],
    *,
    root_license_bytes: bytes | None = None,
) -> None:
    """Runs all per-skill checks for one discovered skill package.

    Args:
        skill_name: Skill directory name.
        skill_dir: Canonical skill directory path.
        skill_files: Sorted regular non-symlink files inside `skill_dir`.
        repo_root: Canonical repository root path.
        yaml_module: Verified `yaml` module object.
        findings: Mutable list receiving skill validation findings.
        root_license_bytes: Optional repository root `LICENSE` bytes for parity.
    """
    if len(skill_name) > 64 or not _SKILL_NAME_RE.fullmatch(skill_name):
        _add(
            findings,
            skill_name,
            "NAME",
            skill_name,
            f"invalid skill directory identifier: {skill_name!r}",
        )
    bundled_files: list[str] = []
    for file_path in skill_files:
        rel_skill = file_path.relative_to(skill_dir).as_posix()
        if rel_skill not in ("SKILL.md", "LICENSE") and not rel_skill.startswith(
            "agents/"
        ):
            bundled_files.append(rel_skill)
    bundled_files.sort()
    skill_md_text = _validate_skill_markdown(
        skill_name, skill_dir, bundled_files, repo_root, yaml_module, findings
    )
    _validate_license_file(
        skill_dir / "LICENSE",
        repo_root,
        skill_name,
        "LICENSE",
        findings,
        expected_bytes=root_license_bytes,
    )
    _validate_skill_links(
        skill_name,
        skill_dir,
        skill_files,
        repo_root,
        findings,
        skill_md_text=skill_md_text,
    )
    openai_path = skill_dir / "agents" / "openai.yaml"
    openai_info, openai_err = _lstat_optional(openai_path)
    if openai_err is not None:
        _add(
            findings,
            skill_name,
            "OPENAI-YAML",
            _rel_posix(openai_path, repo_root),
            f"unreadable openai.yaml path: {openai_err}",
        )
    elif openai_info is not None:
        _validate_openai_yaml(
            openai_path, skill_dir, repo_root, skill_name, yaml_module, findings
        )
    _check_forbidden_tokens(skill_files, repo_root, skill_name, findings)
    _check_python3_isolation(skill_files, skill_dir, repo_root, skill_name, findings)


def _actual_skill_resource_dirs(skill_dir: pathlib.Path) -> set[str]:
    """Returns non-empty bundled resource directory names for one skill.

    Args:
        skill_dir: Canonical skill package directory.

    Returns:
        Set of directory names in `_RESOURCE_DIRS` containing at least one file.
    """
    present: set[str] = set()
    for res_name in _RESOURCE_DIRS:
        res_path = skill_dir / res_name
        res_info, res_err = _lstat_optional(res_path)
        if (
            res_err is not None
            or res_info is None
            or not stat.S_ISDIR(res_info.st_mode)
        ):
            continue
        stack = [res_path]
        has_file = False
        while stack and not has_file:
            current = stack.pop()
            try:
                children = list(current.iterdir())
            except OSError:
                continue
            for child in children:
                child_info, child_err = _lstat_optional(child)
                if child_err is not None or child_info is None:
                    continue
                if stat.S_ISREG(child_info.st_mode):
                    has_file = True
                    break
                if stat.S_ISDIR(child_info.st_mode):
                    stack.append(child)
        if has_file:
            present.add(res_name)
    return present


def _parse_pipe_row(line: str) -> list[str] | None:
    """Splits a Markdown pipe-table row into stripped cell strings.

    Args:
        line: Single Markdown line.

    Returns:
        List of stripped cells, or None when the line is not a pipe row.
    """
    stripped = line.strip()
    if not (stripped.startswith("|") and stripped.endswith("|")):
        return None
    cells = [cell.strip() for cell in stripped.strip("|").split("|")]
    if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
        return None
    return cells


def _validate_readme_catalog(
    readme_text: str,
    discovered_skills: dict[str, pathlib.Path],
    findings: list[ValidationFinding],
) -> None:
    """Checks `## Skill catalog` parity and bundled resource accuracy in README.md.

    Args:
        readme_text: Full UTF-8 text of `skills/README.md`.
        discovered_skills: Mapping of discovered skill names to directories.
        findings: Mutable list receiving README catalog findings.
    """
    section = _extract_section(readme_text, "Skill catalog")
    if section is None:
        _add(
            findings,
            "readme",
            "README",
            "README.md",
            "missing '## Skill catalog' section",
        )
        return
    cataloged: dict[str, set[str]] = {}
    for _, line in _iter_non_fenced_lines(section):
        cells = _parse_pipe_row(line)
        if not cells or len(cells) < 3:
            continue
        match = _CATALOG_LINK_RE.search(cells[0])
        if not match:
            continue
        label, target_dir = match.group(1), match.group(2)
        if label != target_dir:
            _add(
                findings,
                "readme",
                "README",
                "README.md",
                f"catalog label {label!r} disagrees with target {target_dir!r}",
            )
        if target_dir in cataloged:
            _add(
                findings,
                "readme",
                "README",
                "README.md",
                f"duplicate catalog entry for skill {target_dir!r}",
            )
            continue
        cataloged[target_dir] = set(_RESOURCE_BACKTICK_RE.findall(cells[2]))
    discovered_names = set(discovered_skills)
    cataloged_names = set(cataloged)
    for missing in sorted(discovered_names - cataloged_names):
        _add(
            findings,
            "readme",
            "README",
            "README.md",
            f"Skill catalog is missing discovered skill: {missing}",
        )
    for stale in sorted(cataloged_names - discovered_names):
        _add(
            findings,
            "readme",
            "README",
            "README.md",
            f"Skill catalog lists nonexistent/retired skill: {stale}",
        )
    for skill_name in sorted(discovered_names & cataloged_names):
        actual_dirs = _actual_skill_resource_dirs(discovered_skills[skill_name])
        advertised_dirs = cataloged[skill_name]
        if advertised_dirs != actual_dirs:
            _add(
                findings,
                "readme",
                "README",
                "README.md",
                f"catalog resources mismatch for {skill_name}: "
                f"listed={sorted(advertised_dirs)}, actual={sorted(actual_dirs)}",
            )


def _validate_readme_runtime(
    readme_text: str,
    discovered_skills: dict[str, pathlib.Path],
    findings: list[ValidationFinding],
) -> None:
    """Checks `## Runtime requirements` script-backed skill parity in README.md.

    Args:
        readme_text: Full UTF-8 text of `skills/README.md`.
        discovered_skills: Mapping of discovered skill names to directories.
        findings: Mutable list receiving README runtime table findings.
    """
    section = _extract_section(readme_text, "Runtime requirements")
    if section is None:
        _add(
            findings,
            "readme",
            "README",
            "README.md",
            "missing '## Runtime requirements' section",
        )
        return
    listed_with_scripts: set[str] = set()
    for _, line in _iter_non_fenced_lines(section):
        cells = _parse_pipe_row(line)
        if not cells or len(cells) < 2:
            continue
        match = _CATALOG_LINK_RE.search(cells[0])
        if not match:
            continue
        skill_name = match.group(2)
        if skill_name not in discovered_skills:
            _add(
                findings,
                "readme",
                "README",
                "README.md",
                f"Runtime requirements lists nonexistent skill: {skill_name}",
            )
            continue
        if "`scripts/`" in cells[1]:
            listed_with_scripts.add(skill_name)
    actual_with_scripts = {
        name
        for name, skill_dir in discovered_skills.items()
        if "scripts" in _actual_skill_resource_dirs(skill_dir)
    }
    for missing in sorted(actual_with_scripts - listed_with_scripts):
        _add(
            findings,
            "readme",
            "README",
            "README.md",
            f"Runtime requirements omits script-backed skill: {missing}",
        )
    for extra in sorted(listed_with_scripts - actual_with_scripts):
        _add(
            findings,
            "readme",
            "README",
            "README.md",
            f"Runtime requirements falsely claims scripts/ for: {extra}",
        )


def _validate_readme_counts(
    readme_text: str,
    findings: list[ValidationFinding],
) -> None:
    """Flags fragile hand-maintained numeric counts inside README.md.

    Args:
        readme_text: Full UTF-8 text of `skills/README.md`.
        findings: Mutable list receiving count-drift findings.
    """
    for line_no, line in _iter_non_fenced_lines(readme_text):
        loc = f"README.md:{line_no}"
        if _HEADING_SUBTOTAL_RE.match(line):
            _add(
                findings,
                "readme",
                "README",
                loc,
                f"fragile numeric category subtotal heading: {line.strip()!r}",
            )
            continue
        cleaned = _ORDERED_LIST_PREFIX_RE.sub("", line)
        if _RATIO_COUNT_RE.search(cleaned):
            _add(
                findings,
                "readme",
                "README",
                loc,
                "fragile hardcoded ratio count in README.md",
            )
            continue
        if _REMAINING_COUNT_RE.search(cleaned):
            _add(
                findings,
                "readme",
                "README",
                loc,
                "fragile hardcoded remaining skill/package count",
            )
            continue
        for match in _COLLECTION_COUNT_RE.finditer(cleaned):
            if _VERSION_PREFIX_RE.search(cleaned[: match.start()]):
                continue
            _add(
                findings,
                "readme",
                "README",
                loc,
                f"fragile hardcoded skill/package count: {match.group(0)!r}",
            )


def _validate_readme(
    repo_root: pathlib.Path,
    discovered_skills: dict[str, pathlib.Path],
    findings: list[ValidationFinding],
) -> None:
    """Validates `skills/README.md` encoding, fences, links, catalog, and counts.

    Args:
        repo_root: Canonical repository root directory.
        discovered_skills: Mapping of discovered skill names to directories.
        findings: Mutable list receiving README validation findings.
    """
    readme_path = repo_root / "README.md"
    info, stat_error = _lstat_optional(readme_path)
    if stat_error is not None:
        _add(
            findings,
            "readme",
            "README",
            "README.md",
            f"unreadable README.md path: {stat_error}",
        )
        return
    if info is None:
        _add(findings, "readme", "README", "README.md", "missing required README.md")
        return
    text = _read_utf8_lf(readme_path, repo_root, "readme", "README", findings)
    if text is None:
        return
    _check_unclosed_fences(text, "README.md", "readme", "README", findings)
    lower_text = text.lower()
    for token in _FORBIDDEN_README_TOKENS:
        matched = (
            token in lower_text if token == "passive dataset map" else token in text
        )
        if matched:
            _add(
                findings,
                "readme",
                "PORTABILITY",
                "README.md",
                f"forbidden host/retired token in README.md: {token!r}",
            )
    for line_no, _, raw_target in _extract_markdown_links(text):
        _validate_relative_link(
            readme_path,
            repo_root,
            raw_target,
            line_no,
            repo_root,
            "readme",
            "README",
            findings,
            require_file=False,
        )
    _validate_readme_catalog(text, discovered_skills, findings)
    _validate_readme_runtime(text, discovered_skills, findings)
    _validate_readme_counts(text, findings)


def validate_repository(
    repo_root: pathlib.Path,
    selected_skills: Sequence[str] | None = None,
) -> ValidationReport:
    """Validates an Agent Skills repository or a targeted subset of skills.

    Args:
        repo_root: Repository root directory path.
        selected_skills: Optional sequence of specific skill directory names to
            validate; when None or empty, validates the full repository and
            `README.md`.

    Returns:
        Immutable `ValidationReport` summarizing all checks and findings.

    Raises:
        PrerequisiteError: When `PyYAML` is absent, `repo_root` is invalid, no
            skills exist, or a requested `--skill` is unknown.
    """
    yaml_module = _require_yaml()
    canonical_root = _resolve_canonical_repo_root(repo_root)
    targeted = bool(selected_skills)
    findings: list[ValidationFinding] = []
    discovered_skills, saw_retired = _discover_repo_entries(
        canonical_root, findings, check_top_level=not targeted
    )
    if not discovered_skills and not saw_retired:
        raise PrerequisiteError(f"no skill directories found under {canonical_root}")
    root_license_path = canonical_root / "LICENSE"
    root_license_bytes: bytes | None = None
    if targeted and selected_skills is not None:
        requested = sorted(set(selected_skills))
        for name in requested:
            if name not in discovered_skills:
                raise PrerequisiteError(f"unknown skill: {name}")
        target_names = requested
        files_by_skill: dict[str, list[pathlib.Path]] = {}
        for name in target_names:
            files_by_skill[name] = _walk_tree_hygiene(
                discovered_skills[name], canonical_root, name, findings
            )
        root_lic_info, root_lic_err = _lstat_optional(root_license_path)
        if (
            root_lic_err is None
            and root_lic_info is not None
            and stat.S_ISREG(root_lic_info.st_mode)
        ):
            try:
                root_license_bytes = _open_file_nofollow(root_license_path)
            except OSError:
                root_license_bytes = None
    else:
        target_names = sorted(discovered_skills)
        all_files = _walk_tree_hygiene(
            canonical_root, canonical_root, "repo", findings, skip_git=True
        )
        root_license_bytes = _validate_license_file(
            root_license_path, canonical_root, "repo", "LICENSE", findings
        )
        files_by_skill = {name: [] for name in target_names}
        for file_path in all_files:
            top_name = file_path.relative_to(canonical_root).parts[0]
            if top_name in files_by_skill:
                files_by_skill[top_name].append(file_path)
    for name in target_names:
        _validate_skill(
            name,
            discovered_skills[name],
            files_by_skill[name],
            canonical_root,
            yaml_module,
            findings,
            root_license_bytes=root_license_bytes,
        )
    if not targeted:
        _validate_readme(canonical_root, discovered_skills, findings)
    return ValidationReport(
        repo_root=str(canonical_root),
        mode="targeted" if targeted else "full",
        skills_checked=tuple(target_names),
        readme_checked=not targeted,
        findings=tuple(findings),
    )


def _build_parser() -> argparse.ArgumentParser:
    """Builds the CLI argument parser for `validate_skills.py`.

    Returns:
        Configured `argparse.ArgumentParser` with `allow_abbrev=False`.
    """
    parser = argparse.ArgumentParser(
        description=(
            "Read-only validator for Agent Skill packages and skills/README.md."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument(
        "--repo-root",
        type=pathlib.Path,
        default=None,
        help="Canonical skills repository root (default: parent of scripts/).",
    )
    parser.add_argument(
        "--skill",
        action="append",
        default=None,
        metavar="NAME",
        help=(
            "Validate only the named skill directory (repeatable; skips "
            "full-repo README parity)."
        ),
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
        help="Report output format (default: text).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Executes the CLI validator and returns a deterministic exit status.

    Args:
        argv: Optional sequence of CLI arguments excluding the program name.

    Returns:
        Exit code `0` on clean pass, `1` on validation errors, or `2` on
        prerequisite/runtime errors.
    """
    parser = _build_parser()
    arguments = parser.parse_args(argv)
    if arguments.repo_root is None:
        script_path = pathlib.Path(os.path.abspath(__file__))
        repo_root = script_path.parent.parent
    else:
        repo_root = arguments.repo_root
    try:
        report = validate_repository(repo_root, selected_skills=arguments.skill)
    except PrerequisiteError as error:
        print(f"validate_skills prerequisite error: {error}", file=sys.stderr)
        return 2
    if arguments.output_format == "json":
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(report.format_text())
    return 0 if report.is_valid() else 1


if __name__ == "__main__":
    raise SystemExit(main())
