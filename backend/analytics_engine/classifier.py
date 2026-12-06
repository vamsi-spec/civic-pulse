"""
Complaint category classifier: suggests a category from the description the citizen types.

Model: TF-IDF on words (1–2 grams) + character pieces (3–5 letters, which copes with spelling variants and
Telugu written in English letters), then multinomial logistic regression with balanced class weights.
Training data: past complaint descriptions + a small domain word list (analytics_engine/data/
classifier_vocabulary.json) so the model knows everyday and Telugu words the synthetic complaints never use.

Evaluation (the synthetic descriptions come from ~70 templates, so a random split would just test memory):
    unseen templates  – hold out 25% of the templates entirely and test on them
    external set      – 60 hand-written complaints in varied wording (data/classifier_external_test.json)
"""

import json
import re
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import make_pipeline, make_union

DATA = Path(__file__).parent / "data"
VOCAB_REPEAT = 3


def load_json(name):
    with open(DATA / name, encoding="utf-8") as f:
        return json.load(f)


def vocabulary():
    phrases = load_json("classifier_vocabulary.json")["phrases"]
    return [p for ps in phrases.values() for p in ps], [k for k, ps in phrases.items() for _ in ps]


def external_set():
    items = load_json("classifier_external_test.json")["items"]
    return [t for t, _ in items], [label for _, label in items]


def template_of(text):
    """The part before 'near/beside/opposite… <landmark>': the generator's template."""
    return re.split(r"\b(?:near|beside|opposite|behind|in front of|at)\b", text.lower())[0].strip(" ,")


def new_model():
    features = make_union(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                          TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True))
    return make_pipeline(features, LogisticRegression(max_iter=3000, C=5, class_weight="balanced"))


def train(texts, labels, use_vocabulary=True):
    vx, vy = vocabulary() if use_vocabulary else ([], [])
    model = new_model()
    model.fit(list(texts) + vx * VOCAB_REPEAT, list(labels) + vy * VOCAB_REPEAT)
    return model


def scores(model, texts, labels):
    pred = model.predict(texts)
    return {"accuracy": round(float(accuracy_score(labels, pred)), 3),
            "macroF1": round(float(f1_score(labels, pred, average="macro")), 3), "n": len(labels)}


def evaluate(texts, labels, seed=1):
    """Compare: majority class, classifier without the word list, classifier with it."""
    templates = [template_of(t) for t in texts]
    unique = sorted(set(templates))
    ext_x, ext_y = external_set()
    if len(unique) < 4:  # too little variety to hold any templates out (e.g. a fresh database)
        model = train(texts, labels)
        return {"models": [{"model": "… + domain word list", "type": "ML", "unseenTemplates": None,
                            "external": scores(model, ext_x, ext_y), "selected": True}],
                "templates": len(unique), "heldOutTemplates": 0, "note": "Too few templates to hold any out."}
    np.random.RandomState(seed).shuffle(unique)
    held = set(unique[: max(1, len(unique) // 4)])
    tr = [i for i, t in enumerate(templates) if t not in held]
    te = [i for i, t in enumerate(templates) if t in held]
    tr_x, tr_y = [texts[i] for i in tr], [labels[i] for i in tr]
    te_x, te_y = [texts[i] for i in te], [labels[i] for i in te]
    majority = max(set(tr_y), key=tr_y.count)
    rows = [{"model": "Majority class", "type": "Baseline",
             "unseenTemplates": {"accuracy": round(te_y.count(majority) / len(te_y), 3), "n": len(te_y)},
             "external": {"accuracy": round(ext_y.count(majority) / len(ext_y), 3), "n": len(ext_y)}}]
    for name, vocab in (("TF-IDF + logistic regression", False), ("… + domain word list", True)):
        m = train(tr_x, tr_y, use_vocabulary=vocab)
        rows.append({"model": name, "type": "ML", "unseenTemplates": scores(m, te_x, te_y),
                     "external": scores(m, ext_x, ext_y)})
    rows[-1]["selected"] = True
    return {"models": rows, "templates": len(unique), "heldOutTemplates": len(held),
            "note": "The word list and the external test set were written by the same person, so the external "
                    "score is an optimistic estimate; add your own test sentences to check it."}


def suggest(model, text, k=3):
    probs = model.predict_proba([text])[0]
    order = np.argsort(probs)[::-1][:k]
    return [{"category": str(model.classes_[i]), "probability": round(float(probs[i]), 3)} for i in order]
