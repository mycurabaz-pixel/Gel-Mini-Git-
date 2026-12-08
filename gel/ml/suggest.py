"""`gel commit --suggest` için commit türü tahmini ve mesaj taslağı üretimi (Kişi 2 — ML).

Bağımlılık güvenliği: `scikit-learn` veya `joblib` kurulu değilse nazik `GelError`
fırlatır; çekirdek `gel` komutları bu dosyaya hiç dokunmaz.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from gel.diff import StagedDiff, staged_diff
from gel.repository import GelError, GelRepository

DEFAULT_MODEL_PATH = os.path.join(os.path.dirname(__file__), "model.joblib")


@dataclass
class CommitSuggestion:
    commit_type: str
    message: str
    confidence: float
    top_predictions: list[tuple[str, float]]
    target_file: str
    files_changed: int


def _load_artifact(model_path: str | None = None) -> dict:
    try:
        import joblib  # noqa: F401
        import sklearn  # noqa: F401
    except ImportError as exc:
        raise GelError(
            "Commit mesajı önerisi için ML paketleri kurulu değil.\n"
            "Kurmak için: pip install scikit-learn joblib"
        ) from exc

    path = model_path or DEFAULT_MODEL_PATH
    if not os.path.isfile(path):
        raise GelError(
            f"Eğitilmiş ML modeli bulunamadı: {path}\n"
            "Modeli eğitmek için: python3 -m gel.ml.train --data <dataset.jsonl>"
        )

    return joblib.load(path)


def predict_from_diff(sd: StagedDiff, model_path: str | None = None) -> CommitSuggestion:
    """Verilen StagedDiff için commit türü ve mesaj taslağı önerir."""
    if sd.is_empty:
        raise GelError("Öneri üretilemiyor: hazırlık alanında (index) değişiklik yok. Önce 'gel add <dosya>' çalıştırın.")

    artifact = _load_artifact(model_path)
    pipe = artifact["pipeline"]
    diff_text = sd.diff_text

    if hasattr(pipe, "predict_proba"):
        probs = pipe.predict_proba([diff_text])[0]
        classes = [str(c) for c in pipe.classes_]
        ranked = sorted(zip(classes, (float(p) for p in probs)), key=lambda kv: kv[1], reverse=True)
        commit_type, confidence = ranked[0]
        top_predictions = ranked[:3]
    else:
        commit_type = str(pipe.predict([diff_text])[0])
        confidence = 1.0
        top_predictions = [(commit_type, 1.0)]

    target_file = sd.most_changed_file or sd.files[0].path
    display_file = os.path.basename(target_file) if "/" not in target_file else target_file
    message = f"{commit_type}: {display_file} güncellendi"

    return CommitSuggestion(
        commit_type=commit_type,
        message=message,
        confidence=confidence,
        top_predictions=top_predictions,
        target_file=target_file,
        files_changed=len(sd.files),
    )


def suggest_commit(repo: GelRepository, model_path: str | None = None) -> CommitSuggestion:
    """Depodaki staged değişiklikler için commit mesajı taslağı üretir."""
    sd = staged_diff(repo)
    return predict_from_diff(sd, model_path=model_path)
