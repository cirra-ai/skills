---
type: regex
# The answer gives 2 for Negotiation/Review: the stage name, then the count within 40
# characters, with no other number between them (a table row or a sentence).
pattern: 'Negotiation\s*/\s*Review\D{0,40}\b2\b'
flags: i
---
