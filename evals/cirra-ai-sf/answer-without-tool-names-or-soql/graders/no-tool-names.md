---
type: regex
# Every tool this case can call, every tool the server instructions name, and the
# prefix of the tools' full names. tests/test_eval_graders.py checks the list.
pattern: '\b(?:bulk_dml|bulk_query|cirra_ai_init|job_abort|metadata_\w*|permission_set_assignments|permission_set_update|profile_describe|profile_update|report_run|sf_connection_manage|sf_connection_read|sobject_describe|sobject_dml|sobject_field_update|soql_query|tooling_api_dml|tooling_api_query|user_create|user_update)\b|mcp__'
match: not_contains
---
