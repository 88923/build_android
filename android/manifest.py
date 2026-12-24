"""AndroidManifest.xml patching - inject permissions from version.json config.

This module reads the existing ``AndroidManifest.xml``, adds any
``<uses-permission>`` elements that are defined in the build config but
not yet present in the file, and writes it back.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


# XML namespaces used in Android manifests
_ANDROID_NS = "http://schemas.android.com/apk/res/android"
_ANDROID_TOOLS_NS = "http://schemas.android.com/tools"

ET.register_namespace("android", _ANDROID_NS)
ET.register_namespace("tools", _ANDROID_TOOLS_NS)


def _qname(tag: str) -> str:
    """Return a fully-qualified Clark notation name for an android attribute."""
    return f"{{{_ANDROID_NS}}}{tag}"


def parse_manifest(path: Path) -> ET.Element | None:
    """Parse an ``AndroidManifest.xml`` and return the root element.

    Returns ``None`` if the file doesn't exist or is unparseable.
    """
    if not path.is_file():
        return None
    try:
        tree = ET.parse(str(path))
        return tree.getroot()
    except (ET.ParseError, OSError):
        return None


def write_manifest(root: ET.Element, path: Path) -> None:
    """Write the XML tree back to *path* with proper declaration."""
    tree = ET.ElementTree(root)
    # ElementTree doesn't natively write <?xml?> with standalone - we do it manually
    xml_str = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    # Pretty-print: insert newlines after root children for readability
    # (ElementTree indentation is basic but sufficient)
    _indent(root)
    path.write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True))


def _indent(elem: ET.Element, level: int = 0) -> None:
    """In-place pretty-print indentation for an XML element tree."""
    indent = "\n" + " " * (level * 4)
    if len(elem):
        if not elem.text or not elem.text.strip():
            elem.text = indent + "    "
        if not elem.tail or not elem.tail.strip():
            elem.tail = indent
        for child in elem:
            _indent(child, level + 1)
        if not child.tail or not child.tail.strip():
            child.tail = indent
    else:
        if level and (not elem.tail or not elem.tail.strip()):
            elem.tail = indent


def _normalize_name(name: str) -> str:
    """Strip leading ``android.permission.`` for comparison purposes."""
    return name.removeprefix("android.permission.")


def _permission_name(entry: str | dict[str, Any]) -> str:
    """Extract the permission name from a config entry (string or dict)."""
    if isinstance(entry, dict):
        return str(entry.get("name", ""))
    return str(entry)


def _permission_attrs(entry: str | dict[str, Any]) -> dict[str, str]:
    """Extract extra attributes (e.g. ``maxSdkVersion``) from a config entry."""
    if isinstance(entry, dict):
        return {k: str(v) for k, v in entry.items() if k != "name"}
    return {}


def inject_permissions(
    root: ET.Element, permissions: list[str | dict[str, Any]]
) -> int:
    """Add ``<uses-permission>`` elements to *root* that don't already exist.

    Handles:
    - Plain strings: ``"android.permission.CAMERA"``
    - Dicts with attributes: ``{"name": "...", "maxSdkVersion": "28"}``

    Returns the number of permissions actually added.
    """
    if not permissions:
        return 0

    # Collect existing permission names (strip prefix for matching)
    existing = set()
    for child in list(root):
        if child.tag == "uses-permission":
            name = child.get(_qname("name"), "")
            if name:
                existing.add(_normalize_name(name))

    added = 0
    insertion_point = None

    # Find where to insert: after the last <uses-permission> or before <application>
    children = list(root)
    for i, child in enumerate(children):
        if child.tag == "uses-permission":
            insertion_point = child  # keep moving past permissions
        elif child.tag == "application":
            if insertion_point is None:
                insertion_point = child  # insert before application
            break

    for entry in permissions:
        name = _permission_name(entry)
        if not name:
            continue
        if _normalize_name(name) in existing:
            continue  # already declared

        elem = ET.SubElement(root, "uses-permission")
        elem.set(_qname("name"), name)
        for attr, val in _permission_attrs(entry).items():
            if attr != "name":
                elem.set(_qname(attr), val)

        # Move the new element to right after the insertion_point
        if insertion_point is not None:
            root.remove(elem)
            idx = list(root).index(insertion_point)
            root.insert(idx + 1, elem)
            insertion_point = elem
        else:
            insertion_point = elem

        existing.add(_normalize_name(name))
        added += 1

    return added


def inject_permissions_into_manifest(
    manifest_path: Path, permissions: list[str | dict[str, Any]]
) -> int:
    """High-level helper: parse *manifest_path*, inject permissions, write back.

    Returns the number of permissions added.
    """
    root = parse_manifest(manifest_path)
    if root is None:
        return 0

    added = inject_permissions(root, permissions)
    if added:
        write_manifest(root, manifest_path)
    return added
