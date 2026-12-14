---
type: regex
# A SOQL query: SELECT, a field list, FROM and an object, on one line or several, in any case.
pattern: '\bSELECT\s+[\w.]+(?:\(\s*[\w.]*\s*\)(?:\s+\w+)?)?(?:\s*,\s*[\w.]+(?:\(\s*[\w.]*\s*\)(?:\s+\w+)?)?)*\s+FROM\s+\w'
flags: i
match: not_contains
---
