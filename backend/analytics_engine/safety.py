"""Public-safety keyword rules. A match raises an immediate safety alert, whatever the chosen category."""

import re

# English and common Telugu words written in English letters (as citizens type them)
SAFETY_KEYWORDS = {
    "open manhole": ["open manhole", "manhole open", "manhole cover missing", "manhole lid", "uncovered manhole",
                     "manhole moota ledu", "manhole therechi"],
    "exposed wire": ["exposed wire", "live wire", "hanging wire", "wire on road", "electric shock", "sparking",
                     "current wire", "current shock", "wire thegi"],
    "collapse": ["wall collapse", "collapsed", "tree fallen", "fallen tree", "chettu padindi", "gode koolindi"],
    "deep pit": ["deep pit", "child fell", "fell into", "gunta lo padi"],
}


def match(text):
    """Return the safety rules whose keywords appear in the text (case-insensitive)."""
    t = " " + re.sub(r"\s+", " ", (text or "").lower()) + " "
    return [rule for rule, words in SAFETY_KEYWORDS.items() if any(w in t for w in words)]
