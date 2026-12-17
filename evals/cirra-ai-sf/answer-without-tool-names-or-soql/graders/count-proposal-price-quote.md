---
type: regex
# The answer gives 5 for Proposal/Price Quote: the stage name, then the count within 40
# characters, with no other number between them (a table row or a sentence).
pattern: 'Proposal\s*/\s*Price\s+Quote\D{0,40}\b5\b'
flags: i
---
