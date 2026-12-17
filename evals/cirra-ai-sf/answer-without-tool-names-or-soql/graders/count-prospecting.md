---
type: regex
# The answer gives 4 for Prospecting: the stage name, then the count within 40
# characters, with no other number between them (a table row or a sentence).
pattern: 'Prospecting\D{0,40}\b4\b'
flags: i
---
