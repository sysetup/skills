# SYSETUP Skills

```console
   ____             __
  / __/_ _____ ___ / /___ _____ _/|
 _\ \/ // (_-</ -_) __/ // / _ > _<
/___/\_, /___/\__/\__/\_,_/ .__//
    /___/                /_/
> Systems development company.
```

[SYSETUP.COM](https://sysetup.com/) · [Quickstart](#quickstart) · [Skill catalog](#skill-catalog) · [Repository layout](#repository-layout) · [Runtime requirements](#runtime-requirements) · [License](LICENSE)

A first-party collection of modular Agent Skill packages maintained by `SYSETUP.COM` (`Carlos HRG`) following the [Agent Skills specification](https://agentskills.io/specification). Each `<skill-name>/` directory is a self-contained, portable skill package centered on `SKILL.md` for software engineering, systems engineering, DevOps operations, technical writing, research, translation, and prompt workflows.

- **Lifecycle status:** `active` (maintained on the `main` branch; no formal release tags are currently published).
- **Intended audiences:** Software engineers, systems engineers, DevOps operators, technical writers, researchers, and AI agent platforms adopting reusable skill packages.
- **Portability and governance precedence:** Skill packages are portable across external hosts and remain subordinate to active host or project operational governance whenever a conflict arises.
- **Scope boundaries:** This repository distributes standalone skill directories, optional per-skill helper utilities, and a read-only repository validator at [scripts/validate_skills.py](scripts/validate_skills.py). It does not provide an automated installer, an agent runtime, hosted CI workflows, or a universal cross-agent compatibility claim.

## Contents

- [Key highlights](#key-highlights)
- [Repository layout](#repository-layout)
- [Skill catalog](#skill-catalog)
- [Quickstart](#quickstart)
- [Runtime requirements](#runtime-requirements)
- [Documentation, support, and legal](#documentation-support-and-legal)

## Key highlights

- **Self-contained, portable Agent Skill packages:** Every skill directory ships a `SKILL.md` entrypoint declaring its `name`, `description`, activation boundaries, exclusions, `license`, and `metadata` alongside optional supporting directories; packages stay portable across external hosts and defer to active host or project operational governance on conflict.
- **Progressive disclosure by design:** Domain-heavy skills separate compact trigger and workflow contracts in `SKILL.md` from deeper reference material under `references/` so receiving agents load context selectively.
- **Minimal runtime footprint with explicit boundaries:** Most skills declare no bundled scripts or host tool prerequisites beyond an Agent Skills-compatible reader; script-backed and tool-dependent skills state their runtime requirements explicitly in `SKILL.md`.
- **Consistent MIT licensing and read-only validation:** Every skill package declares `license: MIT` and includes a per-directory MIT `LICENSE` copy matching the repository root [LICENSE](LICENSE), while [scripts/validate_skills.py](scripts/validate_skills.py) verifies repository hygiene, package contracts, and `README.md` parity without modifying files.

## Repository layout

Root files govern repository-wide presentation, line endings, ignore patterns, licensing, and read-only validation, while each `<skill-name>/` directory is an independent package uniformly following the naming prefixes `dev-`, `doc-`, `ops-`, `prompt-`, `vcs-`, `vm-`, and `workflow-`.

| Path | Role | Notes |
| --- | --- | --- |
| [README.md](README.md) | Repository presentation | Top-level overview, catalog, adoption guide, and navigation. |
| [LICENSE](LICENSE) | Controlling license | MIT License (`Copyright (c) 2026 Carlos HRG`). |
| [.gitattributes](.gitattributes) | Line-ending policy | Enforces LF line endings for Markdown, shell, Python, JSON, YAML, and text files. |
| [.gitignore](.gitignore) | Repository hygiene | Ignores local agent state, secrets, build caches, reports, and packaged archives. |
| [scripts/validate_skills.py](scripts/validate_skills.py) | Repository validator | Read-only Python CLI auditing hygiene, licenses, `SKILL.md` contracts, portability, and `README.md` parity. |
| [scripts/test_validate_skills.py](scripts/test_validate_skills.py) | Validator test suite | Offline `unittest` regression suite covering validator rules, fail-closed guards, and edge cases. |
| `<skill-name>/SKILL.md` | Package entrypoint | Authoritative activation contract, workflow, compatibility, and package version. |
| `<skill-name>/references/` | Supplemental docs | Optional progressive-disclosure reference guides and decision tables. |
| `<skill-name>/scripts/` | Local helper scripts | Optional local verification, lookup, analysis, or solver utilities bundled with script-backed skills. |
| `<skill-name>/assets/` | Templates and fixtures | Optional structured examples, checklists, and reusable templates. |
| `<skill-name>/agents/` | Agent metadata | Optional client-facing agent metadata and invocation descriptors. |
| `<skill-name>/schemas/` | Data schemas | Optional machine-readable validation schemas (present in `workflow-ask/`). |
| `<skill-name>/LICENSE` | Package license copy | Every skill package includes a per-directory MIT `LICENSE` copy matching the repository root [LICENSE](LICENSE). |

## Skill catalog

Every skill link below resolves directly to its controlling `SKILL.md`. Keep a selected skill's full directory intact when copying or loading it.

### Software engineering, operations, and documentation

| Skill | Purpose | Bundled resources |
| --- | --- | --- |
| [dev-migration](dev-migration/SKILL.md) | Assess, plan, or execute incremental ports of working software across programming languages while preserving observable behavior. | `references/` |
| [doc-context7](doc-context7/SKILL.md) | Retrieve version-matched external library, framework, and SDK documentation via Context7 when authorized local sources are insufficient. | `SKILL.md` only |
| [ops-algorithmic](ops-algorithmic/SKILL.md) | Design, review, debug, and optimize algorithms and data structures against correctness, invariant, and complexity contracts. | `agents/`, `references/` |
| [ops-audit](ops-audit/SKILL.md) | Audit system configurations, application scripts, and projects for correctness, security posture, and operational readiness. | `SKILL.md` only |
| [ops-man](ops-man/SKILL.md) | Retrieve authoritative host-local Debian and POSIX man page text for installed commands, system calls, and library functions. | `references/`, `scripts/` |
| [ops-oop](ops-oop/SKILL.md) | Design, implement, review, and refactor object-oriented software using SOLID/GRASP contracts, patterns, architecture, and legacy seams. | `agents/`, `references/` |
| [ops-patch](ops-patch/SKILL.md) | Generate, validate, or apply minimal Git-compatible unified diffs (`.patch`) with strict whitespace checks. | `SKILL.md` only |
| [ops-python](ops-python/SKILL.md) | Enforce portable Python execution-plane selection, interpreter isolation, and fail-closed dependency guardrails subordinated to active host operational governance. | `SKILL.md` only |
| [ops-refactor](ops-refactor/SKILL.md) | Implement requested code and instruction changes with minimal viable code, simplicity, secure defaults, and reviewable diffs. | `SKILL.md` only |
| [ops-rules-checker](ops-rules-checker/SKILL.md) | Audit directories of agent-facing operational and instructional documents for ambiguity, conflicts, and missing workflow branches. | `SKILL.md` only |
| [ops-shaguard](ops-shaguard/SKILL.md) | Generate and verify local SHA-256 checksums and recursive integrity manifests with the bundled `shaguard` Bash script. | `agents/`, `references/`, `scripts/` |
| [ops-shortest-path](ops-shortest-path/SKILL.md) | Model and solve non-negative shortest-path problems with Dijkstra and Yen's algorithms using the bundled Node.js solver. | `agents/`, `references/`, `scripts/` |

### Systems, infrastructure, and version control

| Skill | Purpose | Bundled resources |
| --- | --- | --- |
| [ops-networking](ops-networking/SKILL.md) | Perform network engineering analysis covering CIDR/VLSM addressing, topology, routing, switching, protocols, security, testing, and lifecycle operations. | `agents/`, `assets/`, `references/`, `scripts/` |
| [ops-systems-engineering](ops-systems-engineering/SKILL.md) | Provide a portable systems-engineering artifact template, traceability, and validation workbench across needs, requirements, SysML/ICDs, trade studies, FMEA, V&V, and lifecycle reviews, subordinated to active host operational governance. | `agents/`, `assets/`, `references/`, `scripts/` |
| [vcs-squash](vcs-squash/SKILL.md) | Keep intermediate Git commits local on a short-lived prefixed working branch with scoped staging and publish one clean imperative `<type>: <summary>` squash commit per delivery. | `SKILL.md` only |
| [vcs-squash-worktree](vcs-squash-worktree/SKILL.md) | Develop inside explicitly authorized linked Git worktrees on prefixed working branches with scoped staging and integrate completed changes via one imperative `<type>: <summary>` squash commit. | `SKILL.md` only |
| [vm-qemu](vm-qemu/SKILL.md) | Explain, configure, and troubleshoot QEMU virtual machines, disk images, storage services, devices, networking, displays, QMP, and guest agents. | `references/` |

### Prompt authoring and session workflows

| Skill | Purpose | Bundled resources |
| --- | --- | --- |
| [prompt-author](prompt-author/SKILL.md) | Create, adapt, convert, migrate, or consolidate task prompts, reusable actions, agent definitions, and persistent repository rules. | `agents/`, `references/` |
| [prompt-export](prompt-export/SKILL.md) | Export the current conversation to Markdown as User/Agent dialogue, including questionnaire Q&A, without reasoning or tool traces. | `SKILL.md` only |
| [prompt-handoff](prompt-handoff/SKILL.md) | Compact an active conversation into a secret-redacted continuation handoff preserving decisions, progress, references, and next actions. | `agents/` |
| [prompt-review](prompt-review/SKILL.md) | Assess, lint, check contradictions in, or improve existing prompts and instruction files while preserving authority and contracts. | `agents/`, `references/` |
| [prompt-splitter](prompt-splitter/SKILL.md) | Split a supplied prompt or message into concise, self-contained, text-illustrated didactic micro-parts. | `SKILL.md` only |
| [prompt-stages](prompt-stages/SKILL.md) | Produce bounded worker assignments or phased multi-session execution packs with dependencies, checkpoints, and return evidence. | `agents/`, `assets/`, `references/` |
| [prompt-style](prompt-style/SKILL.md) | Apply one of seven defined communication styles to a supplied prompt or assistant responses in the current conversation. | `agents/` |
| [prompt-succinct](prompt-succinct/SKILL.md) | Rewrite a prompt or message for maximum concision, clarity, and readability while preserving its original meaning. | `SKILL.md` only |
| [prompt-verdict](prompt-verdict/SKILL.md) | Compile the latest settled technical decision in a conversation into an execution prompt for a fresh implementation session. | `agents/` |
| [prompt-zip](prompt-zip/SKILL.md) | Package authorized task deliverables into a verified ZIP archive and provide its actual download link. | `agents/` |

### Reasoning, discovery, and research workflows

| Skill | Purpose | Bundled resources |
| --- | --- | --- |
| [workflow-analogy](workflow-analogy/SKILL.md) | Explain topics, problems, proposals, and decisions through accurate analogies, metaphors, and concrete examples across five age modes. | `agents/`, `references/` |
| [workflow-ask](workflow-ask/SKILL.md) | Gather remaining material requirements upfront through available native user-input tools before answer-dependent work. | `assets/`, `references/`, `schemas/`, `scripts/` |
| [workflow-cognitive](workflow-cognitive/SKILL.md) | Structure reasoning, decomposition, alternatives, and prioritization for complex decisions, plans, synthesis, and creative work. | `SKILL.md` only |
| [workflow-research](workflow-research/SKILL.md) | Design and execute formal research studies, literature reviews, thesis chapters, protocols, and methodological analyses. | `assets/`, `references/` |

### Translation and language workflows

| Skill | Purpose | Bundled resources |
| --- | --- | --- |
| [workflow-translator](workflow-translator/SKILL.md) | Translate or back-translate supplied written text faithfully while preserving meaning, register, terminology, structure, and protected tokens. | `SKILL.md` only |
| [workflow-translator-checker](workflow-translator-checker/SKILL.md) | Proofread, copyedit, or audit existing text in its current language while preserving meaning, voice, variety, and protected tokens. | `SKILL.md` only |
| [workflow-translator-glossary](workflow-translator-glossary/SKILL.md) | Extract, build, reconcile, or update concept-based monolingual, bilingual, or multilingual glossaries and termbases. | `SKILL.md` only |
| [workflow-translator-localize](workflow-translator-localize/SKILL.md) | Adapt existing target-language prose or UI strings to a regional variety, audience, or channel while preserving facts and syntax. | `SKILL.md` only |
| [workflow-translator-recreate](workflow-translator-recreate/SKILL.md) | Recreate or transcreate messages, slogans, and wordplay for a target audience and communicative effect while preserving substantive claims. | `SKILL.md` only |
| [workflow-translator-review](workflow-translator-review/SKILL.md) | Assess an existing translation against its source and brief, reporting evidenced errors, terminology drift, and proposed corrections. | `SKILL.md` only |

## Quickstart

Clone the repository to a local working directory (expected outcome: creates a local `./skills` checkout without modifying any agent installation path; cloning requires no elevated privileges):

```bash
git clone https://github.com/sysetup/skills.git
cd skills
```

Then adopt the selected packages:

1. Choose one or more skills from the [Skill catalog](#skill-catalog) and read each skill's `SKILL.md` frontmatter, portability notice, and scope boundaries before enabling it.
1. Copy or link the entire `<skill-name>/` directory—including `LICENSE` and any bundled `references/`, `scripts/`, `assets/`, `agents/`, or `schemas/` directories—into the skills discovery path configured by your receiving agent.
1. For script-backed or tool-dependent skills, confirm that your host environment satisfies the requirements listed in [Runtime requirements](#runtime-requirements) and follow the package-specific invocation instructions inside `SKILL.md`.

### Verify the repository locally

Run the read-only repository validator and its unit test suite from the repository root (requires Python 3.10+ and `PyYAML 6.x`; performs no repository writes or network access):

```bash
python3 -I -B scripts/validate_skills.py
python3 -I -B -m unittest discover -s scripts -p 'test_*.py'
```

Pass `--skill <name>` (repeatable) to validate selected packages without full-repository `README.md` parity checks, or `--format json` for structured output.

> **Note:** Installation paths, discovery precedence, and activation mechanics depend on the receiving agent. Skill packages are portable across external hosts and remain subordinate to active host or project operational governance on conflict. This repository provides no automated installer and makes no universal cross-agent compatibility claim.

## Runtime requirements

Most skills declare no bundled scripts or host tool prerequisites beyond an Agent Skills-compatible reader. The skills below bundle optional local scripts under `scripts/` or declare host tool prerequisites in `SKILL.md`.

| Skill | Bundled scripts | Declared runtime or host requirements |
| --- | --- | --- |
| [ops-man](ops-man/SKILL.md) | `scripts/` | Debian with Bash, GNU coreutils, `man-db`, `col`, and `awk`; no package installation is performed. |
| [ops-networking](ops-networking/SKILL.md) | `scripts/` | Python 3.10+ (`python3 -I -B`) and Bash 4+ standard library only with no external dependencies (optional offline script execution). |
| [ops-shaguard](ops-shaguard/SKILL.md) | `scripts/` | Linux, Bash 4+, `sha256sum` or BusyBox; manifests also require `find`, `sort`, `mktemp`, `dirname`, `basename`, `ln`/`mv` with `-T`, and hard-link support when creating without `-f`. |
| [ops-shortest-path](ops-shortest-path/SKILL.md) | `scripts/` | Local Node.js runtime with ESM and `node:` built-in module support for the bundled solver and unit tests. |
| [ops-systems-engineering](ops-systems-engineering/SKILL.md) | `scripts/` | Python 3.10+ standard library only (`python3 -E -s -B` for optional `scripts/validate-artifacts.py` checks; no external packages or network access). |
| [prompt-export](prompt-export/SKILL.md) | None | Access to original messages from the active conversation plus local file creation and read-back tools. |
| [prompt-zip](prompt-zip/SKILL.md) | None | Local file read/write and ZIP creation/read-back tools; downloadable delivery also requires a verified attachment or link channel. |
| [workflow-ask](workflow-ask/SKILL.md) | `scripts/` | Core skill requires no local tools; optional bundled helpers require Bash 4.3+ and `PyYAML 6.x` (`scripts/load-skill.sh`), Python 3.10+ standard library (`scripts/validate-question-set.py`), and `jsonschema` (`scripts/test_validate_question_set.py`). |

Repository-wide validation runs read-only through [scripts/validate_skills.py](scripts/validate_skills.py), which requires Python 3.10+ and `PyYAML 6.x` (`python3 -I -B scripts/validate_skills.py`), alongside offline regression tests in [scripts/test_validate_skills.py](scripts/test_validate_skills.py) (`python3 -I -B -m unittest discover -s scripts -p 'test_*.py'`). Per-skill helper verification continues to run using the utilities documented inside each package's `SKILL.md` and `scripts/` directory. No repository-wide build script, package installer, or hosted CI workflow exists at the repository root.

## Documentation, support, and legal

- **Authoritative documentation:** Each package's `SKILL.md` is the controlling specification for its triggers, scope, compatibility, and version. Supplemental helper documentation exists at [ops-shaguard/scripts/README.md](ops-shaguard/scripts/README.md). Package layout follows the [Agent Skills specification](https://agentskills.io/specification), and every portable skill package remains subordinate to active host or project operational governance on conflict.
- **Maintainer and contacts:** Maintained by `SYSETUP.COM` (`Carlos HRG`). Repository home: [SYSETUP skills on GitHub](https://github.com/sysetup/skills). Organization website: [SYSETUP.COM](https://sysetup.com/).
- **Support and repository gaps:** Bug reports and usage questions belong on [SYSETUP skills on GitHub](https://github.com/sysetup/skills). This repository does not currently include `CONTRIBUTING.md`, `CHANGELOG.md`, or hosted CI workflows; local read-only validation runs via [scripts/validate_skills.py](scripts/validate_skills.py), and Git commit history on `main` serves as the change history.
- **Security reporting:** No `SECURITY.md` or dedicated private vulnerability-reporting channel is currently declared in this repository. Do not post sensitive vulnerability details or credentials in public issues; establishing a private disclosure channel remains an open action owned by the repository maintainer (`SYSETUP.COM` / `Carlos HRG`).
- **Material limits:** Adopting a skill does not grant filesystem, network, privilege, or deployment authorization beyond what the receiving host permits. Whenever a skill conflicts with active host or project operational governance, active operational governance takes binding precedence.
- **License:** Distributed under the MIT License. See the controlling [LICENSE](LICENSE) file (`Copyright (c) 2026 Carlos HRG`) for complete terms; every skill package includes a matching per-directory MIT `LICENSE` copy, and this summary does not modify or supersede the license text.
