#!/usr/bin/env python3
"""
Pull Metadata Schema from a Salesforce org.

Downloads the metadata WSDL from an authenticated org, extracts XSD type
definitions for a specified metadata type, and generates a JSON Schema file
that can be used for offline validation (both XML and JSON representations).

Usage:
    # Pull all schemas at once:
    python pull_schema.py --type all myOrg

    # Pull Flow schema (default):
    python pull_schema.py

    # Pull a different metadata type:
    python pull_schema.py --type PermissionSet
    python pull_schema.py --type FlexiPage

    # Specify a target org:
    python pull_schema.py myOrg

    # Direct URL + token (advanced):
    python pull_schema.py --instance-url https://myorg.my.salesforce.com --access-token <token>

Output:
    skills/<skill-dir>/references/<type>-metadata-schema.json  (overwrites existing)
    A schema over MAX_SCHEMA_FILE_BYTES is split: the main file lists its part
    files (<type>-metadata-schema-part2.json, ...) in "x-defs-parts". Each part
    has its own "$id", and a "$ref" to a definition in another file names that
    file, so a standard JSON Schema validator resolves every reference once all
    the files are loaded into it.

When an existing schema file is found, any hand-curated "description" fields on
properties are preserved in the newly generated output.
"""

import argparse
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin, urlparse

SCRIPT_DIR = Path(__file__).parent
SKILLS_DIR = SCRIPT_DIR.parent / "skills"  # skills/ root containing all skill dirs

XSD_NS = "http://www.w3.org/2001/XMLSchema"

# The Claude plugin directory asks to "Keep every file that isn't an image or
# font under 256 KiB" (https://claude.com/docs/plugins/pre-submission-checklist.md).
# A schema bigger than this is split: the main file keeps the first $defs and
# lists the part files in "x-defs-parts"; each part holds more $defs. The
# margin under 256 KiB leaves room for growth between pulls.
MAX_SCHEMA_FILE_BYTES = 200 * 1024
PARTS_KEY = "x-defs-parts"

# A reference to a definition in the same document, e.g. "#/$defs/FlowStart".
_LOCAL_DEF_REF = re.compile(r"^#/\$defs/([^/]+)")

# Metadata types and their XSD type prefixes. The key is the CLI-friendly
# name; the value is (type_prefix, root_type_name, skill_dir, output_filename).
METADATA_TYPES = {
    "Flow": ("Flow", "Flow", "sf-flow", "flow-metadata-schema.json"),
    "PermissionSet": (
        "PermissionSet",
        "PermissionSet",
        "sf-permissions",
        "permissionset-metadata-schema.json",
    ),
    "Profile": ("Profile", "Profile", "sf-permissions", "profile-metadata-schema.json"),
    "Layout": ("Layout", "Layout", "sf-metadata", "layout-metadata-schema.json"),
    "FlexiPage": (
        "FlexiPage",
        "FlexiPage",
        "sf-metadata",
        "flexipage-metadata-schema.json",
    ),
    "CustomObject": (
        "CustomObject",
        "CustomObject",
        "sf-metadata",
        "customobject-metadata-schema.json",
    ),
    "CustomField": (
        "CustomField",
        "CustomField",
        "sf-metadata",
        "customfield-metadata-schema.json",
    ),
    "ValidationRule": (
        "ValidationRule",
        "ValidationRule",
        "sf-metadata",
        "validationrule-metadata-schema.json",
    ),
    "RecordType": (
        "RecordType",
        "RecordType",
        "sf-metadata",
        "recordtype-metadata-schema.json",
    ),
    "QuickAction": (
        "QuickAction",
        "QuickAction",
        "sf-metadata",
        "quickaction-metadata-schema.json",
    ),
    "PermissionSetGroup": (
        "PermissionSetGroup",
        "PermissionSetGroup",
        "sf-permissions",
        "permissionsetgroup-metadata-schema.json",
    ),
    "SharingRules": (
        "SharingRules",
        "SharingRules",
        "sf-permissions",
        "sharingrules-metadata-schema.json",
    ),
}

# XSD → JSON Schema type mapping
XSD_TYPE_MAP = {
    "xsd:string": "string",
    "xsd:boolean": "boolean",
    "xsd:int": "integer",
    "xsd:integer": "integer",
    "xsd:long": "integer",
    "xsd:double": "number",
    "xsd:decimal": "number",
    "xsd:float": "number",
    "xsd:date": "string",
    "xsd:dateTime": "string",
    "xsd:base64Binary": "string",
    "tns:ID": "string",
}


def get_org_info(target_org=None):
    """Get instance URL and access token from sf CLI."""
    cmd = ["sf", "org", "display", "--json"]
    if target_org:
        cmd.extend(["--target-org", target_org])
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        info = data.get("result", {})
        return info.get("instanceUrl"), info.get("accessToken"), info.get("apiVersion")
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError) as e:
        print(f"Error getting org info from sf CLI: {e}", file=sys.stderr)
        return None, None, None


def download_wsdl(instance_url, access_token):
    """Download metadata WSDL from the org."""
    import urllib.request

    url = f"{instance_url}/services/wsdl/metadata"
    req = urllib.request.Request(url)
    # The WSDL endpoint requires a session cookie, not a Bearer header
    req.add_header("Cookie", f"sid={access_token}")
    req.add_header("Accept", "application/xml")

    print(f"Downloading metadata WSDL from {instance_url}...")
    with urllib.request.urlopen(req, timeout=60) as resp:
        content = resp.read().decode("utf-8")

    # Sanity-check: the response should be XML, not an HTML login page
    if not content.lstrip().startswith("<?xml") and "<definitions" not in content[:500]:
        print(
            "Error: WSDL endpoint returned non-XML content (likely a login page).\n"
            "Verify that the org is authenticated and the access token is valid.",
            file=sys.stderr,
        )
        sys.exit(1)

    return content


def extract_types(wsdl_content, type_prefix):
    """Extract XSD complex types from the WSDL.

    Starts with types matching ``type_prefix`` then transitively includes any
    complex types referenced via element types or extension bases so that the
    generated schema is self-contained.
    """
    root = ET.fromstring(wsdl_content)

    # Find the <types> → <schema> section
    types_el = root.find(f".//{{{XSD_NS}}}schema")
    if types_el is None:
        wsdl_ns = "http://schemas.xmlsoap.org/wsdl/"
        types_el = root.find(f".//{{{wsdl_ns}}}types/{{{XSD_NS}}}schema")
    if types_el is None:
        raise ValueError("Could not find XSD schema in WSDL")

    enum_types = {}

    # Pass 1: collect all simpleType enums
    for simple_type in types_el.findall(f"{{{XSD_NS}}}simpleType"):
        name = simple_type.get("name", "")
        restriction = simple_type.find(f"{{{XSD_NS}}}restriction")
        if restriction is not None:
            enums = [e.get("value") for e in restriction.findall(f"{{{XSD_NS}}}enumeration")]
            if enums:
                enum_types[name] = enums

    # Index all complexTypes
    all_complex_types = {}
    for complex_type in types_el.findall(f"{{{XSD_NS}}}complexType"):
        name = complex_type.get("name", "")
        if name:
            all_complex_types[name] = complex_type

    # Pass 2: seed with prefix-matched types, then resolve transitive deps.
    # Exclude names that match a *longer* prefix from another METADATA_TYPES
    # entry to avoid pulling in unrelated type trees (e.g. PermissionSetGroup
    # types when the target prefix is PermissionSet).
    longer_prefixes = {
        v[0]
        for v in METADATA_TYPES.values()
        if v[0] != type_prefix and v[0].startswith(type_prefix)
    }
    seed_names = {
        n
        for n in all_complex_types
        if n.startswith(type_prefix)
        and not any(n.startswith(lp) for lp in longer_prefixes)
    }
    matched_types = _resolve_transitive_types(seed_names, all_complex_types)

    return matched_types, enum_types


def _resolve_transitive_types(seed_names, all_complex_types):
    """Walk extension bases and element type refs to collect all needed types."""
    needed = set()
    queue = list(seed_names)
    while queue:
        name = queue.pop()
        if name in needed or name not in all_complex_types:
            continue
        needed.add(name)
        ct = all_complex_types[name]

        cc = ct.find(f"{{{XSD_NS}}}complexContent")
        seq = None
        if cc is not None:
            ext = cc.find(f"{{{XSD_NS}}}extension")
            if ext is not None:
                base = re.sub(r"^tns:", "", ext.get("base", ""))
                if base in all_complex_types and base != "Metadata":
                    queue.append(base)
                seq = ext.find(f"{{{XSD_NS}}}sequence")
        else:
            seq = ct.find(f"{{{XSD_NS}}}sequence")

        if seq is not None:
            for elem in seq.findall(f"{{{XSD_NS}}}element"):
                etype = re.sub(r"^tns:", "", elem.get("type", ""))
                if etype in all_complex_types:
                    queue.append(etype)

    return {n: all_complex_types[n] for n in needed}


def xsd_type_to_json_schema(type_name, enum_types, known_types):
    """Convert an XSD type reference to a JSON Schema type.

    ``known_types`` is the set of complex type names included in ``$defs``.
    """
    if type_name in XSD_TYPE_MAP:
        return {"type": XSD_TYPE_MAP[type_name]}

    clean = re.sub(r"^tns:", "", type_name)

    if clean in enum_types:
        return {"type": "string", "enum": enum_types[clean]}

    if clean in known_types:
        return {"$ref": f"#/$defs/{clean}"}

    return {"type": "string", "description": f"Mapped from XSD type: {type_name}"}


def complex_type_to_json_schema(ct_element, enum_types, known_types):
    """Convert an XSD complexType element to a JSON Schema object definition.

    ``known_types`` is the set of complex type names included in ``$defs``.
    """
    schema = {"type": "object", "properties": {}, "additionalProperties": True}
    required = []

    complex_content = ct_element.find(f"{{{XSD_NS}}}complexContent")
    if complex_content is not None:
        extension = complex_content.find(f"{{{XSD_NS}}}extension")
        if extension is not None:
            base = extension.get("base", "")
            clean_base = re.sub(r"^tns:", "", base)
            if clean_base in known_types:
                schema["allOf"] = [{"$ref": f"#/$defs/{clean_base}"}]
            sequence = extension.find(f"{{{XSD_NS}}}sequence")
        else:
            sequence = None
    else:
        sequence = ct_element.find(f"{{{XSD_NS}}}sequence")

    if sequence is not None:
        for elem in sequence.findall(f"{{{XSD_NS}}}element"):
            elem_name = elem.get("name", "")
            elem_type = elem.get("type", "xsd:string")
            min_occurs = elem.get("minOccurs", "1")
            max_occurs = elem.get("maxOccurs", "1")

            prop_schema = xsd_type_to_json_schema(elem_type, enum_types, known_types)

            if max_occurs == "unbounded":
                prop_schema = {"type": "array", "items": prop_schema}

            schema["properties"][elem_name] = prop_schema

            if min_occurs != "0":
                required.append(elem_name)

    if required:
        schema["required"] = required

    return schema


def build_json_schema(matched_types, enum_types, root_type, api_version=None):
    """Build a complete JSON Schema from extracted types."""
    known_types = set(matched_types.keys())
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://cirra.ai/schemas/salesforce-{root_type.lower()}-metadata.json",
        "title": f"Salesforce {root_type} Metadata",
        "description": (
            (
                f"JSON Schema for Salesforce {root_type} metadata (API v{api_version}). "
                if api_version
                else f"JSON Schema for Salesforce {root_type} metadata. "
            )
            + "Auto-generated from the org's metadata WSDL by pull_schema.py."
        ),
        "type": "object",
        "$defs": {},
    }

    if api_version:
        schema["x-salesforce-api-version"] = api_version

    for name, ct_element in sorted(matched_types.items()):
        schema["$defs"][name] = complex_type_to_json_schema(ct_element, enum_types, known_types)

    if root_type in schema["$defs"]:
        schema["$ref"] = f"#/$defs/{root_type}"

    return schema


def merge_descriptions(new_schema, existing_path):
    """Carry over hand-curated description fields from an existing schema file.

    Walks ``$defs`` → each type → ``properties`` → each property and copies
    the ``description`` value from the existing file into the new schema when
    the new property does not already have one.  Also preserves the top-level
    ``description`` on each type definition.
    """
    if not existing_path.exists():
        return

    try:
        old = load_schema_file(existing_path)
    except (json.JSONDecodeError, OSError):
        return

    old_defs = old.get("$defs", {})
    new_defs = new_schema.get("$defs", {})

    for type_name, old_type in old_defs.items():
        new_type = new_defs.get(type_name)
        if new_type is None:
            continue

        # Preserve type-level description
        if "description" in old_type and "description" not in new_type:
            new_type["description"] = old_type["description"]

        old_props = old_type.get("properties", {})
        new_props = new_type.get("properties", {})
        for prop_name, old_prop in old_props.items():
            new_prop = new_props.get(prop_name)
            if new_prop is None:
                continue
            if "description" in old_prop and "description" not in new_prop:
                new_prop["description"] = old_prop["description"]


def _map_refs(node, fn):
    """Return a copy of node with every "$ref" string replaced by fn(ref)."""
    if isinstance(node, dict):
        return {k: fn(v) if k == "$ref" and isinstance(v, str) else _map_refs(v, fn) for k, v in node.items()}
    if isinstance(node, list):
        return [_map_refs(v, fn) for v in node]
    return node


def _main_ref_name(schema, main_path):
    """The name a part file's $ref uses for the main file.

    References resolve against each file's $id, so with an $id this is the
    last segment of it; without one it is the main file's own name.
    """
    schema_id = schema.get("$id")
    if schema_id:
        return Path(urlparse(schema_id).path).name
    return Path(main_path).name


def load_schema_file(path):
    """Load a schema written by write_schema_files, merging its part files.

    A $ref into another file ("...-part3.json#/$defs/FlowStart") becomes a
    local one ("#/$defs/FlowStart"), because every definition is local once
    the parts are merged.
    """
    path = Path(path)
    with open(path, encoding="utf-8") as f:
        schema = json.load(f)
    part_names = [Path(name).name for name in schema.pop(PARTS_KEY, [])]
    if not part_names:
        return schema
    for part_name in part_names:
        with open(path.parent / part_name, encoding="utf-8") as f:
            schema.setdefault("$defs", {}).update(json.load(f).get("$defs", {}))
    file_names = {path.name, _main_ref_name(schema, path), *part_names}

    def localize(ref):
        file_name, hash_sign, fragment = ref.partition("#")
        return f"#{fragment}" if hash_sign and file_name in file_names else ref

    return _map_refs(schema, localize)


def _part_paths(output_path):
    """Existing part files of a schema, e.g. flow-metadata-schema-part2.json."""
    return sorted(output_path.parent.glob(f"{output_path.stem}-part*.json"))


def _dump(obj):
    return json.dumps(obj, indent=2) + "\n"


def _size(obj):
    return len(_dump(obj).encode("utf-8"))


def write_schema_files(schema, output_path, max_bytes=MAX_SCHEMA_FILE_BYTES):
    """Write a schema, split into part files when one file would exceed max_bytes.

    Each part gets an "$id" next to the main file's, and every "$ref" to a
    definition in another file names that file, so the files form a standard
    multi-document JSON Schema. load_schema_file merges them back into one.

    Returns the paths written. Part files left over from an earlier, larger
    schema are removed.
    """
    output_path = Path(output_path)
    defs = schema.get("$defs", {})
    files = {}

    if _size(schema) <= max_bytes or not defs:
        files[output_path] = schema
    else:
        # Group $defs greedily, in their original order, into chunks that fit.
        # The main file also carries the header keys and the parts list, so it
        # gets a smaller budget; when even the first definition doesn't fit
        # there, the main file keeps no definitions. A $ref that ends up
        # pointing into another file grows by that file's name, so each one is
        # counted at the longest name a file could have.
        main_name = _main_ref_name(schema, output_path)
        ref_growth = max(len(main_name), len(f"{output_path.stem}-part99.json"))
        header = {k: v for k, v in schema.items() if k != "$defs"}
        chunks, current, size = [], {}, 0
        budget = max_bytes - _size(header) - 1024
        for name, definition in defs.items():
            def_size = _size({"$defs": {name: definition}})
            def_size += json.dumps(definition).count('"$ref"') * ref_growth
            if size + def_size > budget and (current or not chunks):
                chunks.append(current)
                current, size, budget = {}, 0, max_bytes - 1024
            current[name] = definition
            size += def_size
        chunks.append(current)

        part_names = [f"{output_path.stem}-part{i}.json" for i in range(2, len(chunks) + 1)]
        ref_names = [main_name, *part_names]
        home = {name: ref_names[i] for i, chunk in enumerate(chunks) for name in chunk}

        def refs_from(index):
            def point(ref):
                match = _LOCAL_DEF_REF.match(ref)
                if not match or home.get(match.group(1), ref_names[index]) == ref_names[index]:
                    return ref
                return home[match.group(1)] + ref

            return point

        main = {}
        for key, value in schema.items():
            if key == "$defs":
                main[PARTS_KEY] = part_names
                main["$defs"] = chunks[0]
            else:
                main[key] = value
        files[output_path] = _map_refs(main, refs_from(0))
        for i, (part_name, chunk) in enumerate(zip(part_names, chunks[1:], strict=True), start=2):
            part = {}
            if "$schema" in schema:
                part["$schema"] = schema["$schema"]
            if schema.get("$id"):
                part["$id"] = urljoin(schema["$id"], part_name)
            part["$comment"] = (
                f"Part {i} of {output_path.name}: more of its $defs, split off so each "
                f"file stays under {max_bytes // 1024} KiB. {output_path.name} lists its "
                f"parts in {PARTS_KEY}; a $ref to a definition in another file names "
                f"that file."
            )
            part["$defs"] = _map_refs(chunk, refs_from(i - 1))
            files[output_path.parent / part_name] = part

    for path, content in files.items():
        text = _dump(content)
        if len(text.encode("utf-8")) > max_bytes:
            raise ValueError(f"{path.name} would be {len(text.encode('utf-8'))} bytes, over {max_bytes}")
    for stale in _part_paths(output_path):
        if stale not in files:
            stale.unlink()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    for path, content in files.items():
        with open(path, "w", encoding="utf-8") as f:
            f.write(_dump(content))
    return list(files)


def pull_one(type_key, wsdl_content, api_version, output_override=None):
    """Pull a single metadata type schema from already-downloaded WSDL content."""
    type_prefix, root_type, skill_dir, default_filename = METADATA_TYPES[type_key]

    print(f"\nExtracting {type_key} types from WSDL...")
    matched_types, enum_types = extract_types(wsdl_content, type_prefix)
    print(f"Found {len(matched_types)} {type_key} complex types")

    schema = build_json_schema(matched_types, enum_types, root_type, api_version)

    default_refs_dir = SKILLS_DIR / skill_dir / "references"
    output_path = Path(output_override) if output_override else default_refs_dir / default_filename

    # Preserve hand-curated descriptions from the existing file
    merge_descriptions(schema, output_path)

    written = write_schema_files(schema, output_path)
    names = ", ".join(p.name for p in written)
    print(f"Wrote {names} in {output_path.parent}  ({len(schema.get('$defs', {}))} types)")


def main():
    all_choices = ["all"] + list(METADATA_TYPES.keys())
    parser = argparse.ArgumentParser(
        description="Pull metadata schema from Salesforce org"
    )
    parser.add_argument(
        "--type",
        default="Flow",
        choices=all_choices,
        help="Metadata type to extract, or 'all' (default: Flow)",
    )
    parser.add_argument(
        "org",
        nargs="?",
        default=None,
        help="sf CLI target org alias or username (uses default org if omitted)",
    )
    parser.add_argument("--target-org", help="sf CLI target org alias (alternative to positional arg)")
    parser.add_argument("--instance-url", help="Salesforce instance URL (direct mode)")
    parser.add_argument("--access-token", help="OAuth access token (direct mode)")
    parser.add_argument("--output", help="Output JSON Schema path (overrides default, single-type only)")
    args = parser.parse_args()

    # Positional org takes precedence, then --target-org
    target_org = args.org or args.target_org

    if args.instance_url and args.access_token:
        instance_url = args.instance_url
        access_token = args.access_token
        api_version = None
    else:
        instance_url, access_token, api_version = get_org_info(target_org)
        if not instance_url or not access_token:
            print(
                "Could not get org credentials. Is sf CLI installed and authenticated?",
                file=sys.stderr,
            )
            sys.exit(1)

    wsdl_content = download_wsdl(instance_url, access_token)

    if args.type == "all":
        if args.output:
            print("Warning: --output is ignored when using --type all", file=sys.stderr)
        for type_key in METADATA_TYPES:
            pull_one(type_key, wsdl_content, api_version)
        print(f"\nDone — pulled {len(METADATA_TYPES)} schemas.")
    else:
        pull_one(args.type, wsdl_content, api_version, args.output)

    if api_version:
        print(f"API version: {api_version}")


if __name__ == "__main__":
    main()
