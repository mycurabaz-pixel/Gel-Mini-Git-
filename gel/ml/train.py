"""Commit türü sınıflandırıcısı eğitimi ve değerlendirmesi (Kişi 2 — ML).

Kullanım:
    python3 -m gel.ml.train --data /tmp/gel_ml_data/dataset.jsonl
"""

from __future__ import annotations

import argparse
import collections
import json
import os

from gel.ml.features import (
    LABELS,
    batch_diff_body,
    batch_numeric_features,
    batch_path_tokens,
)

DEFAULT_MODEL_PATH = os.path.join(os.path.dirname(__file__), "model.joblib")
DEFAULT_METRICS_PATH = os.path.join(os.path.dirname(__file__), "metrics.json")


def _build_vectorizer():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import FeatureUnion, Pipeline
    from sklearn.preprocessing import FunctionTransformer, MaxAbsScaler

    return FeatureUnion(
        transformer_list=[
            (
                "paths",
                Pipeline(
                    [
                        ("extract", FunctionTransformer(batch_path_tokens, validate=False)),
                        (
                            "tfidf",
                            TfidfVectorizer(
                                ngram_range=(1, 2),
                                min_df=2,
                                max_features=3000,
                                sublinear_tf=True,
                            ),
                        ),
                    ]
                ),
            ),
            (
                "diff",
                Pipeline(
                    [
                        ("extract", FunctionTransformer(batch_diff_body, validate=False)),
                        (
                            "tfidf",
                            TfidfVectorizer(
                                ngram_range=(1, 2),
                                min_df=3,
                                max_features=8000,
                                sublinear_tf=True,
                                token_pattern=r"(?u)\b[a-zA-Z_][a-zA-Z0-9_]{1,}\b",
                            ),
                        ),
                    ]
                ),
            ),
            (
                "numeric",
                Pipeline(
                    [
                        ("extract", FunctionTransformer(batch_numeric_features, validate=False)),
                        ("scale", MaxAbsScaler()),
                    ]
                ),
            ),
        ],
        transformer_weights={"paths": 1.4, "diff": 1.0, "numeric": 1.2},
    )


def load_dataset(path: str) -> tuple[list[str], list[str], dict[str, int]]:
    diffs: list[str] = []
    labels: list[str] = []
    per_repo: collections.Counter[str] = collections.Counter()

    with open(path, encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row["label"] in LABELS and row["diff"]:
                diffs.append(row["diff"])
                labels.append(row["label"])
                per_repo[row.get("repo", "unknown")] += 1

    return diffs, labels, dict(per_repo)


def train_and_evaluate(
    data_path: str,
    model_out: str = DEFAULT_MODEL_PATH,
    metrics_out: str = DEFAULT_METRICS_PATH,
) -> dict:
    import joblib
    from sklearn.dummy import DummyClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
    from sklearn.model_selection import train_test_split
    from sklearn.naive_bayes import ComplementNB
    from sklearn.pipeline import Pipeline
    from sklearn.svm import LinearSVC

    diffs, labels, per_repo = load_dataset(data_path)
    present_labels = [lbl for lbl in LABELS if lbl in set(labels)]

    X_train, X_test, y_train, y_test = train_test_split(
        diffs,
        labels,
        test_size=0.2,
        random_state=42,
        stratify=labels,
    )

    candidates = {
        "baseline_most_frequent": DummyClassifier(strategy="most_frequent"),
        "logistic_regression": LogisticRegression(max_iter=1000, C=1.5),
        "naive_bayes_complement": ComplementNB(alpha=0.5),
        "linear_svc": LinearSVC(C=0.5, max_iter=2000),
    }

    results: dict[str, dict] = {}
    trained_pipelines: dict[str, Pipeline] = {}

    for name, clf in candidates.items():
        pipe = Pipeline([("features", _build_vectorizer()), ("clf", clf)])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)

        acc = float(accuracy_score(y_test, preds))
        macro_f1 = float(f1_score(y_test, preds, average="macro", zero_division=0))
        weighted_f1 = float(f1_score(y_test, preds, average="weighted", zero_division=0))
        cm = confusion_matrix(y_test, preds, labels=present_labels).tolist()
        cls_rep = classification_report(
            y_test, preds, labels=present_labels, output_dict=True, zero_division=0
        )

        results[name] = {
            "accuracy": round(acc, 4),
            "macro_f1": round(macro_f1, 4),
            "weighted_f1": round(weighted_f1, 4),
            "confusion_matrix": cm,
            "per_class": {
                lbl: {
                    "precision": round(float(cls_rep[lbl]["precision"]), 4),
                    "recall": round(float(cls_rep[lbl]["recall"]), 4),
                    "f1": round(float(cls_rep[lbl]["f1-score"]), 4),
                    "support": int(cls_rep[lbl]["support"]),
                }
                for lbl in present_labels
            },
        }
        trained_pipelines[name] = pipe

    # Olasılık (güven skoru) desteği olduğu için ana model olarak Logistic Regression kaydedilir
    selected_name = "logistic_regression"
    artifact = {
        "model_name": selected_name,
        "labels": present_labels,
        "pipeline": trained_pipelines[selected_name],
        "metrics": {
            "accuracy": results[selected_name]["accuracy"],
            "macro_f1": results[selected_name]["macro_f1"],
            "weighted_f1": results[selected_name]["weighted_f1"],
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(model_out)), exist_ok=True)
    joblib.dump(artifact, model_out, compress=3)

    summary = {
        "dataset": {
            "total_samples": len(diffs),
            "train_samples": len(X_train),
            "test_samples": len(X_test),
            "per_repo": per_repo,
            "class_distribution": dict(collections.Counter(labels)),
            "labels": present_labels,
        },
        "selected_model": selected_name,
        "model_size_kb": round(os.path.getsize(model_out) / 1024, 1),
        "models": results,
    }
    with open(metrics_out, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"\nVeri seti: {len(diffs)} örnek (Eğitim: {len(X_train)}, Test: {len(X_test)})")
    print(f"Model dosyası: {model_out} ({summary['model_size_kb']} KB)\n")
    print(f"{'Model':<26} {'Accuracy':>10} {'Macro F1':>10} {'Weighted F1':>12}")
    print("-" * 62)
    for name, res in results.items():
        print(f"{name:<26} {res['accuracy']:>10.4f} {res['macro_f1']:>10.4f} {res['weighted_f1']:>12.4f}")

    print(f"\nConfusion Matrix ({selected_name}, satır=gerçek, sütun=tahmin):")
    print("           " + " ".join(f"{lbl:>8}" for lbl in present_labels))
    for lbl, row in zip(present_labels, results[selected_name]["confusion_matrix"]):
        print(f"{lbl:<10} " + " ".join(f"{val:>8}" for val in row))

    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="gel ML commit türü sınıflandırıcı eğitimi")
    parser.add_argument("--data", default="/tmp/gel_ml_data/dataset.jsonl", help="Veri seti JSONL yolu")
    parser.add_argument("--model-out", default=DEFAULT_MODEL_PATH, help="Kaydedilecek joblib modeli")
    parser.add_argument("--metrics-out", default=DEFAULT_METRICS_PATH, help="Değerlendirme metrik JSON dosyası")
    args = parser.parse_args(argv)
    train_and_evaluate(args.data, model_out=args.model_out, metrics_out=args.metrics_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
