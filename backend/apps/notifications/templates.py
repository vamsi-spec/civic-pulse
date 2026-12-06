"""
Text messages to citizens (phase P4), in English and Telugu.

India requires every commercial SMS to match a template registered on DLT (TRAI) under the sender's 6-letter
header. Register these texts exactly, with each {name} replaced by the gateway's variable ({#var#} on DLT,
VAR1, VAR2 … in MSG91, in the order of `vars`). Then put each approved template ID in SMS_TEMPLATE_IDS.
The Telugu wording should be checked by a native speaker before registration.
"""

SMS = {
    "otp": {
        "vars": ["code"],
        "en": "{code} is your CivicPulse sign-in code. It is valid for 5 minutes. Do not share it with anyone. - GVMC",
        "te": "{code} మీ CivicPulse లాగిన్ కోడ్. ఇది 5 నిమిషాలు చెల్లుతుంది. ఎవరితోనూ పంచుకోవద్దు. - GVMC",
    },
    "received": {
        "vars": ["code", "category", "link"],
        "en": "GVMC CivicPulse: Your complaint {code} ({category}) is registered. Track it at {link}",
        "te": "GVMC CivicPulse: మీ ఫిర్యాదు {code} ({category}) నమోదైంది. స్థితి చూడండి: {link}",
    },
    "assigned": {
        "vars": ["code", "link"],
        "en": "GVMC CivicPulse: A field team has been assigned to your complaint {code}. Track it at {link}",
        "te": "GVMC CivicPulse: మీ ఫిర్యాదు {code} కోసం క్షేత్ర బృందాన్ని కేటాయించాము. స్థితి: {link}",
    },
    "on_hold": {
        "vars": ["code", "link"],
        "en": "GVMC CivicPulse: Complaint {code} needs some information from you. Please see {link}",
        "te": "GVMC CivicPulse: ఫిర్యాదు {code} కోసం మీ నుండి కొంత సమాచారం అవసరం. దయచేసి చూడండి: {link}",
    },
    "resolved": {
        "vars": ["code", "link"],
        "en": "GVMC CivicPulse: Complaint {code} is marked as fixed. Rate the work, or tell us within 7 days "
              "if it is not fixed: {link}",
        "te": "GVMC CivicPulse: ఫిర్యాదు {code} పరిష్కరించబడింది. పనికి రేటింగ్ ఇవ్వండి, లేదా పరిష్కారం కాకపోతే "
              "7 రోజుల్లో తెలపండి: {link}",
    },
    "closed": {
        "vars": ["code", "link"],
        "en": "GVMC CivicPulse: Complaint {code} is closed. Please rate the work at {link}",
        "te": "GVMC CivicPulse: ఫిర్యాదు {code} ముగిసింది. దయచేసి పనికి రేటింగ్ ఇవ్వండి: {link}",
    },
    "reopened": {
        "vars": ["code", "link"],
        "en": "GVMC CivicPulse: Complaint {code} has been reopened and will be worked on again. Track it at {link}",
        "te": "GVMC CivicPulse: ఫిర్యాదు {code} మళ్లీ తెరవబడింది, పని మళ్లీ చేపడతాము. స్థితి: {link}",
    },
    "merged": {
        "vars": ["other", "code", "link"],
        "en": "GVMC CivicPulse: Your report {other} was joined with {code} about the same problem. Track it at {link}",
        "te": "GVMC CivicPulse: మీ ఫిర్యాదు {other} అదే సమస్యపై ఉన్న {code}తో కలపబడింది. స్థితి: {link}",
    },
    "message": {
        "vars": ["code", "link"],
        "en": "GVMC CivicPulse: You have a new message about complaint {code}. Read it at {link}",
        "te": "GVMC CivicPulse: ఫిర్యాదు {code} గురించి మీకు కొత్త సందేశం ఉంది. చదవండి: {link}",
    },
}


def render(key, language, values):
    """(text, ordered variable values) for one template; English if the language is missing."""
    t = SMS[key]
    lang = language if language in t else "en"
    return t[lang].format(**values), [str(values[v]) for v in t["vars"]], lang
