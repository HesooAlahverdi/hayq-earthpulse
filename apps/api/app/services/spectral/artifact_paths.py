"""Path-safety helpers for derived spectral-comparison artifacts
(Milestone 5C-2).

Every artifact is addressed by a *relative* path, stored in
`spectral_comparison_artifacts.relative_path`. This module is the single
place that turns such a relative path into a real filesystem path --
resolving it under the configured derived-data root
(`Settings.derived_data_root`) and rejecting, outright, any path that
would resolve outside that root (absolute paths, `..` traversal, or a
resolved symlink escape). No other module should call `Path.resolve()` on
a stored `relative_path` directly -- always go through
`resolve_artifact_path` so this guarantee holds everywhere.
"""

from __future__ import annotations

from pathlib import Path


class PathTraversalError(Exception):
    """Raised when a relative artifact path would resolve outside the
    configured derived-data root."""


def resolve_derived_data_root(derived_data_root: str) -> Path:
    root = Path(derived_data_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve_artifact_path(derived_data_root: str, relative_path: str) -> Path:
    """Resolves `relative_path` under `derived_data_root`.

    Rejects, before ever touching the filesystem: an absolute
    `relative_path`, and any path containing a `..` component. After
    resolution (which also collapses any symlinks), the result must still
    be located under the root -- checked explicitly rather than trusted,
    so a symlink planted inside the root that points outside of it is
    caught too.
    """
    root = resolve_derived_data_root(derived_data_root)
    candidate = Path(relative_path)

    if candidate.is_absolute():
        raise PathTraversalError(
            f"artifact path must be relative, got an absolute path: {relative_path!r}"
        )
    if ".." in candidate.parts:
        raise PathTraversalError(f"artifact path must not contain '..': {relative_path!r}")

    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise PathTraversalError(
            f"resolved artifact path {resolved} escapes the derived-data root {root}"
        ) from None
    return resolved


def build_relative_path(*parts: str) -> str:
    """Joins path parts with forward slashes (POSIX-style) -- the
    canonical form every stored `relative_path` uses, independent of the
    host OS this code happens to run on.
    """
    for part in parts:
        if not part or "/" in part or "\\" in part or part in (".", ".."):
            raise PathTraversalError(f"invalid relative path component: {part!r}")
    return "/".join(parts)
