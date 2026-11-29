from functools import lru_cache
from random import Random

from sklearn.linear_model import SGDClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

# A signed flag records the version of the scorer that produced it.  An appeal may
# only be re-scored with that same version; anything else is a missing basis rather
# than a licence to use a newer model.
MODEL_VERSION = 'sgd-hinge-441-44-v1'
FEATURES = ('gap', 'capture_claim', 'repeat_move')
LABELS = ('正常', '核对提子', '疑似重复落点')


class UnknownModel(ValueError):
    """The scoring basis names a model this build cannot reproduce."""


@lru_cache(maxsize=1)
def _dataset():
    rng = Random(441)
    signals = []
    labels = []
    for case in range(90):
        category = case % 3
        signals.append([rng.uniform(2, 12) + category * 4, rng.randint(0, 1) + category * 2,
                        int(category == 2)])
        labels.append(['正常', '核对提子', '疑似重复落点'][category])
    return train_test_split(signals, labels, test_size=.3, random_state=44, stratify=labels)


@lru_cache(maxsize=1)
def _trained():
    train, hold, ytrain, yhold = _dataset()
    pipeline = make_pipeline(StandardScaler(), SGDClassifier(loss='hinge', alpha=.01, random_state=44))
    pipeline.fit(train, ytrain)
    return pipeline, hold, yhold


def _bundle(version):
    if version == MODEL_VERSION:
        return _trained()
    raise UnknownModel(version)


def available(version):
    return version == MODEL_VERSION


def vector(source):
    return [float(source['gap']), int(source['capture_claim']), int(bool(source['repeat_move']))]


def classify_with(version, sources):
    """Score sources with the exact model version named by a flag's basis."""
    if not sources:
        return [], []
    pipeline, _, _ = _bundle(version)
    query = [vector(source) for source in sources]
    labels = pipeline.predict(query)
    margins = pipeline.decision_function(query)
    return ([str(label) for label in labels],
            [[round(float(value), 4) for value in row] for row in margins])


def classify_many(sources):
    return classify_with(MODEL_VERSION, sources)


def classify(source):
    labels, margins = classify_many([source])
    return labels[0], margins[0]


def calculate(data):
    pipeline, hold, yhold = _trained()
    label, margin = classify(data['source'])
    return {'label': label, 'held_accuracy': round(float(pipeline.score(hold, yhold)), 4),
            'margin': margin, 'n_holdout': len(hold), 'model_version': MODEL_VERSION}
