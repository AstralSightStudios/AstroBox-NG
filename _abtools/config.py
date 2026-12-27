# -*- coding: utf-8 -*-
"""repos.xml parsing and the pinned Cargo workspace content.

The root ``src-tauri/Cargo.toml`` is *pinned* to a single, static, wildcard
workspace. Because ``members = ["modules/*", "plugins/*"]`` globs whatever is
actually present on disk, the exact same committed file works for both:

- the open-source checkout (private module dirs simply aren't there), and
- the full private checkout (every module dir is present),

so both ``cargo check`` cleanly with no per-checkout rewriting. The private vs.
public distinction is therefore expressed by *which directories exist*, not by
editing this file. ``default-members`` is intentionally omitted: the private
``modules/app`` crate doesn't exist in a public checkout, and the tauri build
(``scripts/tauri-runner.mjs``) ``cd``s into ``modules/app`` anyway, so it never
relied on it.

Vendored dependency patches are explicit members of this same pinned workspace.
The pinned lists below are a *minimum*: when ``dev`` re-pins the file it carries
over any ``exclude`` entry or ``[patch.crates-io]`` line it doesn't know about,
(nor a ``members`` entry outside ``modules/`` and ``plugins/``), so a vendored
patch committed without touching abtools is never stripped again.
"""

import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from . import ui

# Crates that must stay out of the default workspace:
# - app_esp32s3 needs a dedicated toolchain (still globbed by members, so excluded);
# - the vendored bluest is patched in below; as a member its dev-dependencies would
#   land in the lockfile;
# - the vendored CEF runtime is only a Linux dependency of app. As a path dependency
#   inside the workspace it would otherwise become a member, and `cargo check
#   --workspace` on macOS/Windows would download the whole CEF distribution.
WORKSPACE_STATIC_EXCLUDES = [
    "modules/app_esp32s3",
    "vendor/bluest-0.6.9",
    "vendor/tauri-runtime-cef",
    "vendor/tauri-runtime-wry",
]

# Dependency patches and nested workspace crates outside the top-level module/plugin
# globs must survive dev's repair. Using a wildcard for ``protected-logic`` ensures
# public checkouts (without ``modules/app``) still evaluate cleanly.
JIT_DEBUG_PATH = "vendor/wasmtime-internal-jit-debug"
LEGACY_JIT_DEBUG_PATH = f"{JIT_DEBUG_PATH}-48.0.2"
PROTECTED_LOGIC_GLOB = "modules/*/protected-logic"
LEGACY_PROTECTED_LOGIC_PATH = "modules/app/protected-logic"
WORKSPACE_STATIC_MEMBERS = [PROTECTED_LOGIC_GLOB, JIT_DEBUG_PATH]

# Default release profiles pinned at the workspace root so dev's self-heal never
# strips release hardening (LTO, strip, panic=abort) or fast-release settings.
DEFAULT_PROFILE_SECTIONS = {
    "profile.release": "\n".join(
        [
            "lto = true",
            "codegen-units = 1",
            'panic = "abort"',
            "strip = true",
            "debug = false",
        ]
    ),
    "profile.fast-release": "\n".join(
        [
            'inherits = "release"',
            'lto = "thin"',
            "codegen-units = 16",
        ]
    ),
}

# [patch.crates-io] pins required by the workspace.
PATCH_CRATES = [
    # Deeper CoreBluetooth event buffers (vendor/bluest-0.6.9/README.md).
    'bluest = { path = "vendor/bluest-0.6.9" }',
    'system-interface = { git = "https://github.com/bytecodealliance/system-interface", rev = "ec07f4951fe8e8b2fd5889977e8a53f94a42a5da" }',
    'wasmtime-internal-fiber = { git = "https://github.com/Searchstars/wasmtime", branch = "astrobox-38.0.4-android-fiber-fix" }',
    # Both dev and release need the shared Windows JIT debug registry.
    f'wasmtime-internal-jit-debug = {{ path = "{JIT_DEBUG_PATH}" }}',
    'tauri-runtime-wry = { path = "vendor/tauri-runtime-wry" }',
]


@dataclass
class RepoEntry:
    name: str
    path: Path
    is_private: bool


# Stable key for the root repo inside dev profiles.
ROOT_KEY = "."


@dataclass
class WorkspaceRepo:
    name: str
    path: Path
    key: str  # ROOT_KEY for the root repo, otherwise the repos.xml ``path``
    url: Optional[str]  # None for the root repo (never cloned)
    branch: str  # default branch from repos.xml (or the root's current branch)
    is_private: bool


def list_workspace(
    xml_path: Path, project_root: Path, root_branch: str
) -> List["WorkspaceRepo"]:
    """The root repo plus every <repo> in repos.xml, as a uniform list.

    ``root_branch`` is passed in (callers know it via git) so this stays pure XML.
    """
    repos: List[WorkspaceRepo] = [
        WorkspaceRepo("Root repository", project_root, ROOT_KEY, None, root_branch, False)
    ]
    xml_root = load_xml(xml_path)
    for repo in xml_root.findall("repo"):
        url = repo.get("url")
        path_attr = repo.get("path")
        name = repo.get("name") or (path_attr or "(unnamed)")
        if not url or not path_attr:
            ui.err(f"Skip: {name}, missing url or path.")
            continue
        repos.append(
            WorkspaceRepo(
                name=name,
                path=(project_root / path_attr).resolve(),
                key=path_attr,
                url=url,
                branch=safe_branch(repo),
                is_private=get_repo_priv_flag(repo),
            )
        )
    return repos


def _toml_array(items: List[str]) -> str:
    if not items:
        return "[]"
    body = "\n".join(f'    "{item}",' for item in items)
    return "[\n" + body + "\n]"


_SECTION_RE = re.compile(r"^\[([^\]]+)\]\s*$", re.M)
_ARRAY_RE = r"^{}\s*=\s*\[(.*?)\]"
_PATCH_KEY_RE = re.compile(r"^([A-Za-z0-9_.-]+)\s*=")


def _sections(text: str) -> dict:
    """``{header: body}`` for each top-level ``[header]`` table in ``text``."""
    matches = list(_SECTION_RE.finditer(text))
    return {
        m.group(1).strip(): text[m.end() : matches[i + 1].start() if i + 1 < len(matches) else len(text)]
        for i, m in enumerate(matches)
    }


def _workspace_array(workspace: str, key: str) -> List[str]:
    m = re.search(_ARRAY_RE.format(key), workspace, re.M | re.S)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


def _is_top_level_glob_member(item: str) -> bool:
    """True for direct ``modules/<name>`` or ``plugins/<name>`` entries already covered by globs."""
    parts = item.split("/")
    return len(parts) == 2 and parts[0] in ("modules", "plugins")


def _carried_over(current: str):
    """Members, excludes, patch lines and extra sections of ``current`` that must survive a re-pin."""
    sections = _sections(current)
    workspace = sections.get("workspace", "")
    # Direct per-module/plugin members are covered by ``modules/*`` and ``plugins/*``;
    # nested crates (e.g. ``modules/app/subcrate``) are not, so keep them.
    members = [
        item
        for item in _workspace_array(workspace, "members")
        if not _is_top_level_glob_member(item)
        and item not in (LEGACY_JIT_DEBUG_PATH, LEGACY_PROTECTED_LOGIC_PATH)
    ]
    excludes = _workspace_array(workspace, "exclude")
    patches = {}
    for line in sections.get("patch.crates-io", "").splitlines():
        line = line.strip()
        key = _PATCH_KEY_RE.match(line)
        if key:
            # Earlier dev runs could leave the retired versioned directory in both sections.
            if key.group(1) == "wasmtime-internal-jit-debug":
                line = line.replace(f'"{LEGACY_JIT_DEBUG_PATH}"', f'"{JIT_DEBUG_PATH}"')
            patches[key.group(1)] = line
    extra_sections = {
        header: body.strip()
        for header, body in sections.items()
        if header not in ("workspace", "patch.crates-io") and body.strip()
    }
    return members, excludes, patches, extra_sections


def canonical_cargo_toml(current: Optional[str] = None) -> str:
    """The pinned content of ``src-tauri/Cargo.toml`` (with trailing newline).

    ``resolver`` and the ``modules/*`` / ``plugins/*`` globs are always the
    pinned values. Everything else starts from the pinned lists; given the
    file's ``current`` text, entries it has beyond those (its own value for a
    pinned patch, nested workspace members, and extra tables such as
    ``[profile.*]``) are kept rather than stripped.
    """
    members = ["modules/*", "plugins/*", *WORKSPACE_STATIC_MEMBERS]
    excludes = list(WORKSPACE_STATIC_EXCLUDES)
    patches = {_PATCH_KEY_RE.match(line).group(1): line for line in PATCH_CRATES}
    extra_sections = dict(DEFAULT_PROFILE_SECTIONS)
    if current:
        extra_members, extra_excludes, current_patches, current_extra_sections = _carried_over(current)
        members += [item for item in extra_members if item not in members]
        excludes += [item for item in extra_excludes if item not in excludes]
        patches.update(current_patches)
        extra_sections.update(current_extra_sections)

    lines = [
        "[workspace]",
        f"members = {_toml_array(members)}",
    ]
    if excludes:
        lines.append(f"exclude = {_toml_array(excludes)}")
    lines += [
        'resolver = "3"',
        "",
        "[patch.crates-io]",
        *patches.values(),
    ]
    for header, body in extra_sections.items():
        lines += ["", f"[{header}]", body]
    lines.append("")
    return "\n".join(lines)


def load_xml(xml_path: Path) -> ET.Element:
    if not xml_path.exists():
        ui.err(f"Error: XML not found: {xml_path}")
        sys.exit(2)
    try:
        tree = ET.parse(str(xml_path))
        return tree.getroot()
    except ET.ParseError as ex:
        ui.err(f"Error: XML parse failed: {ex}")
        sys.exit(2)


def parse_bool(val) -> bool:
    if val is None:
        return False
    return val.strip().lower() in ("1", "true", "yes", "y")


def get_repo_priv_flag(elem: ET.Element) -> bool:
    """Support both visibility='public|private' and private='true|false'."""
    vis = (elem.get("visibility") or "").strip().lower()
    if vis:
        if vis not in ("public", "private"):
            ui.err(f"Warning: visibility='{vis}' is invalid; treat as public.")
            return False
        return vis == "private"
    return parse_bool(elem.get("private"))


def safe_branch(elem: ET.Element) -> str:
    return (elem.get("branch") or "main").strip()


def collect_repo_entries(xml_path: Path, include_private: bool = True) -> List[RepoEntry]:
    root_dir = xml_path.parent.resolve()
    xml_root = load_xml(xml_path)
    entries: List[RepoEntry] = []

    for repo in xml_root.findall("repo"):
        name = repo.get("name") or (repo.get("path") or "(unnamed)")
        path_attr = repo.get("path")
        if not path_attr:
            ui.err(f"Skip: {name}, missing path attribute.")
            continue

        repo_path = (root_dir / path_attr).resolve()
        is_private = get_repo_priv_flag(repo)
        if is_private and not include_private:
            continue

        entries.append(RepoEntry(name=name, path=repo_path, is_private=is_private))

    return entries
