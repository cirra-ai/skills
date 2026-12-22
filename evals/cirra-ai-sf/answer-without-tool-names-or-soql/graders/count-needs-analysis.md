---
type: regex
# The answer gives 3 for Needs Analysis: the stage name, then the count within 40
# characters, with no other number between them (a table row or a sentence).
pattern: 'Needs\s+Analysis\D{0,40}\b3\b'
flags: i
---
