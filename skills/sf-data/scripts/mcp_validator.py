#!/usr/bin/env python3
"""
MCP Data Operation Validator
==============================

Validates Cirra AI MCP data tool parameters with lightweight pass/fail checks.

Covers soql_query and sobject_dml — the interactive data operations.
No scoring; just structural error/warning checks that catch things that would
fail or leak data. Running an inefficient query interactively is fine; governor
limits protect you.

For code deployment validation (Apex, Flows), use the validators in
sf-apex or sf-flow respectively.

Input format:
{
  "tool": "soql_query" | "sobject_dml",
  "params": { ... MCP tool parameters ... },
  "context": { "purpose": "optional description" }
}
"""

import re
from typing import Any


# ═══════════════════════════════════════════════════════════════════════
# Data Parameter Checks — lightweight pass/fail
# ═══════════════════════════════════════════════════════════════════════

VALID_DML_OPERATIONS = ("insert", "update", "delete", "upsert", "merge")
# merge(): one main record plus at most 2 records merged into it, only for these objects.
# Salesforce takes up to 200 merge requests per call; the Cirra AI MCP Server takes 50, so a
# call finishes before the server stops waiting for it. Not every Cirra AI MCP Server offers
# merge yet: the sobject_dml tool schema lists it when it does.
# https://developer.salesforce.com/docs/atlas.en-us.api.meta/api/sforce_api_calls_merge.htm
MERGEABLE_SOBJECTS = ("Lead", "Contact", "Account", "Individual")
MAX_RECORDS_TO_MERGE = 2
MAX_MERGE_REQUESTS = 50
SOBJECT_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(__c|__mdt|__e|__b|__x)?$")

PII_PATTERNS = {
    "SSN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "Credit card": re.compile(r"\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b"),
    "Personal email": re.compile(
        r"\b[A-Za-z0-9._%+-]+@(gmail|yahoo|hotmail|outlook|aol)\.(com|net|org)\b",
        re.IGNORECASE,
    ),
}


# The 'cirra_ai_team' value the Cirra AI MCP Server reads as "no team named".
_CURRENT_SENTINEL = "current"


def _check_connection_selector(params: dict[str, Any], warnings: list[dict[str, str]]) -> None:
    """Warn when the call does not say which team and connection it runs on.

    The Cirra AI MCP Server takes the team and Salesforce connection from, in
    order: 'cirra_ai_team' + 'sf_user' on the call, then the 'context_handle'
    from cirra_ai_init (which pins both for the conversation). It never falls
    back to the account's default connection: a call that names neither runs
    only when the user has exactly one place to work, and is refused otherwise.
    """
    team = params.get("cirra_ai_team")
    has_team = bool(team) and team != _CURRENT_SENTINEL
    has_user = bool(params.get("sf_user"))
    if has_team and not has_user:
        warnings.append({
            "message": "'cirra_ai_team' without 'sf_user' is refused by the server — "
                       "pass 'sf_user' too, or drop both and pass the 'context_handle' from cirra_ai_init"
        })
    elif not has_team and not params.get("context_handle"):
        warnings.append({
            "message": "No 'context_handle' (or 'cirra_ai_team' + 'sf_user') — the server refuses this call "
                       "when the user has more than one Cirra AI team or account; pass the 'context_handle' "
                       "from cirra_ai_init"
        })


def validate_data_params(input_data: dict[str, Any]) -> dict[str, Any]:
    """Validate soql_query or sobject_dml parameters.

    Returns a simple pass/fail with lists of errors and warnings.
    No scoring — just binary checks for things that would fail or leak data.

    Args:
        input_data: Dict with keys "tool", "params", and optional "context".

    Returns:
        {
            "tier": "data_params",
            "tool": "soql_query" | "sobject_dml",
            "status": "pass" | "fail",
            "errors": [ {"message": "..."} ],
            "warnings": [ {"message": "..."} ]
        }
    """
    tool = input_data.get("tool", "")
    params = input_data.get("params", {})

    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    # ── Shared checks ───────────────────────────────────────────────
    if not params.get("sObject"):
        errors.append({"message": "Missing required 'sObject' parameter"})
    elif isinstance(params.get("sObject"), str) and not SOBJECT_NAME_PATTERN.match(params["sObject"]):
        warnings.append({"message": f"sObject name '{params['sObject']}' doesn't match expected pattern"})

    _check_connection_selector(params, warnings)

    # ── soql_query checks ───────────────────────────────────────────
    if tool == "soql_query":
        where = params.get("whereClause") or ""
        if where.strip():
            _check_where_syntax(where, warnings)

    # ── sobject_dml checks ──────────────────────────────────────────
    elif tool == "sobject_dml":
        operation = params.get("operation", "")
        records = params.get("records", [])
        record_ids = params.get("recordIds", [])
        ext_id_field = params.get("externalIdField")

        # Valid operation
        if operation not in VALID_DML_OPERATIONS:
            errors.append({
                "message": f"Invalid operation: '{operation}'. "
                           f"Expected one of: {', '.join(VALID_DML_OPERATIONS)}"
            })

        # Delete uses recordIds (string array), not records
        if operation == "delete":
            if not isinstance(record_ids, list) or len(record_ids) == 0:
                # Fall back to checking records for backward compat
                if not isinstance(records, list) or len(records) == 0:
                    errors.append({"message": "Delete requires 'recordIds' (string array of Ids)"})
                else:
                    if len(records) > 200:
                        errors.append({
                            "message": f"Too many records ({len(records)}). "
                                       f"MCP server limit is 200 per call — split into batches"
                        })
                    missing_id = [
                        i for i, r in enumerate(records)
                        if isinstance(r, dict) and "Id" not in r
                    ]
                    if missing_id:
                        errors.append({
                            "message": f"{len(missing_id)} record(s) missing 'Id' field "
                                       f"for {operation} operation"
                        })
                    warnings.append({
                        "message": "Delete should use 'recordIds' parameter (string array) "
                                   "instead of 'records' — e.g. recordIds=[\"001xx...\", \"001yy...\"]"
                    })
            elif len(record_ids) > 200:
                errors.append({
                    "message": f"Too many recordIds ({len(record_ids)}). "
                               f"MCP server limit is 200 per call — split into batches"
                })

        elif operation == "merge":
            _check_merge(params, errors)
            merged_records = records if isinstance(records, list) else []
            merge_requests = params.get("mergeRequests")
            if isinstance(merge_requests, list):
                merged_records = merged_records + [
                    entry.get("record") for entry in merge_requests
                    if isinstance(entry, dict) and isinstance(entry.get("record"), dict)
                ]
            _check_pii(merged_records, warnings)

        # Records array for non-delete operations
        elif not isinstance(records, list) or len(records) == 0:
            errors.append({"message": "Empty or missing records array"})
        else:
            # Check 200-record limit
            if len(records) > 200:
                errors.append({
                    "message": f"Too many records ({len(records)}). "
                               f"MCP server limit is 200 per call — split into batches"
                })

            # Update must have Id
            if operation == "update":
                missing_id = [
                    i for i, r in enumerate(records)
                    if isinstance(r, dict) and "Id" not in r
                ]
                if missing_id:
                    errors.append({
                        "message": f"{len(missing_id)} record(s) missing 'Id' field "
                                   f"for {operation} operation"
                    })

            # Upsert requires externalIdField
            if operation == "upsert" and not ext_id_field:
                errors.append({
                    "message": "Upsert operation requires externalIdField parameter"
                })

            # Upsert records must contain the external ID field
            if operation == "upsert" and ext_id_field:
                missing_ext = [
                    i for i, r in enumerate(records)
                    if isinstance(r, dict) and ext_id_field not in r
                ]
                if missing_ext:
                    warnings.append({
                        "message": f"{len(missing_ext)} record(s) missing external "
                                   f"ID field '{ext_id_field}'"
                    })

            # Inconsistent fields across records
            if operation == "insert" and len(records) >= 2:
                field_sets = [
                    frozenset(r.keys()) for r in records if isinstance(r, dict)
                ]
                if field_sets and len(set(field_sets)) > 1:
                    warnings.append({
                        "message": "Inconsistent field names across records — "
                                   "some records have different fields"
                    })

            # PII detection
            _check_pii(records, warnings)

    else:
        errors.append({
            "message": f"Tool '{tool}' is not a data operation. "
                       f"Expected 'soql_query' or 'sobject_dml'. "
                       f"For code deployment validation, use sf-apex "
                       f"or sf-flow."
        })

    status = "fail" if errors else "pass"

    return {
        "tier": "data_params",
        "tool": tool,
        "status": status,
        "errors": errors,
        "warnings": warnings,
    }


def _check_where_syntax(where: str, warnings: list[dict[str, str]]):
    """Check for common SOQL syntax mistakes in whereClause."""
    if re.search(r"==", where):
        warnings.append({
            "message": "Invalid '==' operator in whereClause — SOQL uses '='"
        })
    if re.search(r'=\s*"[^"]*"', where):
        warnings.append({
            "message": "Double-quoted string in whereClause — SOQL uses single quotes"
        })
    if where.count("(") != where.count(")"):
        warnings.append({
            "message": "Unbalanced parentheses in whereClause"
        })


def _sf_id_key(record_id: str) -> str:
    """Key a Salesforce Id by its first 15 characters: the 15- and 18-character forms name one record."""
    return record_id.strip()[:15]


def _merge_request_errors(main_record: Any, record_ids: Any, where: str) -> list[str]:
    """Problems with one merge: its main record and the records merged into it."""
    messages = []
    main_id = main_record.get("Id") if isinstance(main_record, dict) else None
    has_main_id = isinstance(main_id, str) and bool(main_id.strip())
    if not has_main_id:
        messages.append(f"{where} the main record needs its 'Id'")
    if (
        not isinstance(record_ids, list)
        or not 1 <= len(record_ids) <= MAX_RECORDS_TO_MERGE
        or not all(isinstance(record_id, str) and record_id.strip() for record_id in record_ids)
    ):
        messages.append(
            f"{where} 'recordIds' must list the 1 or {MAX_RECORDS_TO_MERGE} records "
            f"to merge into the main record"
        )
        return messages
    keys = [_sf_id_key(record_id) for record_id in record_ids]
    if has_main_id and _sf_id_key(main_id) in keys:
        messages.append(f"{where} the main record cannot also be in 'recordIds'")
    if len(set(keys)) < len(keys):
        messages.append(f"{where} 'recordIds' names the same record twice")
    return messages


def _merged_more_than_once(merge_requests: list[Any]) -> list[str]:
    """Records a call's merges would reach after an earlier merge in it deleted them.

    Salesforce runs the requests in order, each in its own transaction, so a record merged
    into one main record is gone when a later request names it. The same main record may
    appear in several requests: that is how more than 3 records are merged into one.
    """
    entries = [
        (index, entry["record"]["Id"], entry["recordIds"])
        for index, entry in enumerate(merge_requests)
        if isinstance(entry, dict)
        and isinstance(entry.get("record"), dict)
        and isinstance(entry["record"].get("Id"), str)
        and entry["record"]["Id"].strip()
        and isinstance(entry.get("recordIds"), list)
    ]
    main_keys = {_sf_id_key(main_id) for _, main_id, _ in entries}
    merged_keys: set[str] = set()
    messages = []
    for index, main_id, record_ids in entries:
        entry_keys = {_sf_id_key(main_id)}
        for record_id in record_ids:
            if not isinstance(record_id, str) or not record_id.strip():
                continue
            key = _sf_id_key(record_id)
            if key in entry_keys:
                continue  # its own main record, or named twice: reported for the entry itself
            entry_keys.add(key)
            if key in main_keys:
                messages.append(
                    f"mergeRequests[{index}]: {record_id} is also a main record in this call; "
                    f"Salesforce deletes it when it is merged, so merge it in a separate call"
                )
            elif key in merged_keys:
                messages.append(
                    f"mergeRequests[{index}]: {record_id} is already merged by an earlier entry"
                )
            merged_keys.add(key)
    return messages


def _check_merge(params: dict[str, Any], errors: list[dict[str, str]]):
    """Check a merge: one from 'records' + 'recordIds', or several from 'mergeRequests'."""
    sobject = params.get("sObject", "")
    if sobject and sobject not in MERGEABLE_SOBJECTS:
        errors.append({
            "message": f"Salesforce merges only {', '.join(MERGEABLE_SOBJECTS)} records, "
                       f"not '{sobject}'"
        })

    records = params.get("records") or []
    record_ids = params.get("recordIds") or []
    merge_requests = params.get("mergeRequests")
    messages: list[str] = []

    if merge_requests is not None:
        if records or record_ids:
            messages.append(
                "Merge: pass either 'records' + 'recordIds' for one merge, "
                "or 'mergeRequests' for several, not both"
            )
        if not isinstance(merge_requests, list) or not merge_requests:
            messages.append("Merge: 'mergeRequests' must list the merges")
        elif len(merge_requests) > MAX_MERGE_REQUESTS:
            messages.append(
                f"Merge: at most {MAX_MERGE_REQUESTS} merge requests per call; "
                f"{len(merge_requests)} were passed — split them across calls"
            )
        else:
            for index, entry in enumerate(merge_requests):
                where = f"mergeRequests[{index}]:"
                if not isinstance(entry, dict):
                    messages.append(f"{where} pass an object with 'record' and 'recordIds'")
                    continue
                messages.extend(_merge_request_errors(entry.get("record"), entry.get("recordIds"), where))
            messages.extend(_merged_more_than_once(merge_requests))
    elif not isinstance(records, list) or len(records) != 1:
        messages.append("Merge: pass exactly one record in 'records': the main record that is kept")
    else:
        messages.extend(_merge_request_errors(records[0], record_ids, "Merge:"))

    errors.extend({"message": message} for message in messages)


def _check_pii(records: list, warnings: list[dict[str, str]]):
    """Scan record values for PII patterns."""
    pii_found: dict[str, list[str]] = {}

    for i, record in enumerate(records):
        if not isinstance(record, dict):
            continue
        for field, value in record.items():
            if not isinstance(value, str):
                continue
            for pii_type, pattern in PII_PATTERNS.items():
                if pattern.search(value):
                    if pii_type not in pii_found:
                        pii_found[pii_type] = []
                    pii_found[pii_type].append(f"record {i}, field '{field}'")
                    break  # one match per value is enough

    for pii_type, locations in pii_found.items():
        sample = locations[0]
        extra = f" (and {len(locations) - 1} more)" if len(locations) > 1 else ""
        warnings.append({
            "message": f"{pii_type} pattern detected in {sample}{extra} "
                       f"— use synthetic test data instead"
        })


# ═══════════════════════════════════════════════════════════════════════
# Entry point
# ═══════════════════════════════════════════════════════════════════════

class MCPDataValidator:
    """Validates data operation parameters for soql_query and sobject_dml.

    Usage:
        validator = MCPDataValidator()
        result = validator.validate({"tool": "soql_query", "params": {...}})
    """

    def validate(self, input_data: dict[str, Any]) -> dict[str, Any]:
        """Validate data operation parameters.

        Args:
            input_data: Dict with "tool", "params", optional "context".

        Returns:
            Pass/fail result with errors and warnings.
        """
        return validate_data_params(input_data)
