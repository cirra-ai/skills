---
type: regex
# A SOQL query: SELECT, a field list (an AS alias included), FROM and an object,
# on one line or several, in any case.
pattern: '\bSELECT\s+[\w.]+(?:\(\s*[\w.]*\s*\)(?:\s+(?:AS\s+)?\w+)?)?(?:\s+AS\s+\w+)?(?:\s*,\s*[\w.]+(?:\(\s*[\w.]*\s*\)(?:\s+(?:AS\s+)?\w+)?)?(?:\s+AS\s+\w+)?)*\s+FROM\s+\w'
flags: i
match: not_contains
---
