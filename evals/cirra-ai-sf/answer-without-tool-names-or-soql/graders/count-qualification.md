---
type: regex
# The answer gives 7 for Qualification: the stage name, then the count within 40
# characters, with no other number between them (a table row or a sentence).
pattern: 'Qualification\D{0,40}\b7\b'
flags: i
---
