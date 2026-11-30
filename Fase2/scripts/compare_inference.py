"""Mide el efecto de reutilizar el vector TF-IDF sin cambiar el modelo."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.model_selection import train_test_split

from app.inference import Predictor
from app.preprocessing import clean_text
from observabilidad.monitor import percentile95
from observabilidad.probes import CANARIES
from .rebuild_model import EXPECTED, ROOT, prepare, sha, write_json


def old_score(predictor, clean):
    features = predictor.vectorizer.transform([clean])
    if features.nnz:
        return float(predictor.model.predict_proba([clean])[0, predictor.positive_index])


def new_score(predictor, clean):
    features = predictor.vectorizer.transform([clean])
    if features.nnz:
        return float(predictor.classifier.predict_proba(features)[0, predictor.positive_index])


def compare(predictor, dataset):
    texts = [clean_text(text) for text, _ in CANARIES] * 16
    for text in texts:
        assert old_score(predictor, text) == new_score(predictor, text)
    timings = {function.__name__: [] for function in (old_score, new_score)}
    for round_index in range(5):
        methods = (old_score, new_score) if round_index % 2 == 0 else (new_score, old_score)
        for method in methods:
            elapsed = []
            for text in texts:
                started = perf_counter_ns()
                method(predictor, text)
                elapsed.append((perf_counter_ns() - started) / 1e6)
            timings[method.__name__].append(percentile95(elapsed))
    base, improved = (median(values) for values in timings.values())
    result = {
        'executed_at_utc': datetime.now(timezone.utc).isoformat(),
        'revision': os.environ.get('APP_REVISION', 'local'),
        'model_sha256': predictor.metadata['model_sha256'],
        'runtime': 'puntuación local sin HTTP, texto normalizado y modelo precargado',
        'samples_per_round': len(texts), 'rounds': 5,
        'p95_per_round_ms': timings, 'p95_base_ms': round(base, 4),
        'p95_optimized_ms': round(improved, 4), 'improvement_pct': round((1 - improved / base) * 100, 2),
        'matched_canary_scores': len(texts),
    }
    if dataset is not None:
        if sha(dataset) != EXPECTED:
            raise ValueError('El CSV no coincide con la revisión fijada de Bitext')
        clean = prepare(pd.read_csv(dataset, dtype=str))
        _, test = train_test_split(clean, test_size=.2, random_state=42, stratify=clean.intent_clean)
        features = predictor.vectorizer.transform(test.text_clean)
        actual = predictor.classifier.predict_proba(features)[:, predictor.positive_index]
        expected = predictor.model.predict_proba(test.text_clean)[:, predictor.positive_index]
        np.testing.assert_array_equal(actual, expected)
        # El procedimiento histórico evaluó el estimador incluso si el vector quedó vacío.
        # En la API ambos caminos se abstienen antes de puntuar esa entrada.
        accepted = features.getnnz(axis=1) > 0
        old_api = [old_score(predictor, text) for text in test.text_clean]
        new_api = [new_score(predictor, text) for text in test.text_clean]
        assert old_api == new_api
        labels = actual >= predictor.threshold
        result['historical_test'] = {
            'samples': len(actual), 'identical_scores': len(actual),
            'api_parity_on_normalized_texts': len(new_api),
            'api_abstentions_no_vocabulary': int((~accepted).sum()),
            'f1_estimator': float(f1_score(test.y, labels)),
            'confusion_matrix_estimator': confusion_matrix(test.y, labels).tolist(),
        }
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, help='CSV opcional de la revisión histórica fijada')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    write_json(args.output, compare(Predictor(ROOT / 'models'), args.csv))
