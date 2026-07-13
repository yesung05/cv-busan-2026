"""학습 데이터 관리 + KNN 분류기.

학습 흐름:
    GestureTrainer.add_sample() 호출 → _rebuild() 로 KNN 재학습
    → classify() 에서 KNN 우선, 학습 부족 시 규칙 기반 폴백

저장 형식:
    magic/data/gesture_training.json
    {"CIRCLE_CW": [[f0,f1,...], ...], "LINE": [...], ...}
"""

import json
from pathlib import Path

import numpy as np

from .gesture import Pattern, classify, extract_features

DATA_PATH   = Path(__file__).parent.parent / "data" / "gesture_training.json"
MIN_SAMPLES = 3   # 한 클래스를 KNN에 포함시킬 최소 샘플 수
GOAL_SAMPLES = 5  # UI 진행 바 목표치


class GestureTrainer:
    def __init__(self) -> None:
        # 패턴 이름 → 특징 벡터 목록
        self.samples: dict[str, list[list[float]]] = {
            p.name: [] for p in Pattern if p != Pattern.UNKNOWN
        }
        self._clf    = None
        self._scaler = None
        self.load()

    # ── 조회 ──────────────────────────────────────────────────

    def count(self, pattern: Pattern) -> int:
        return len(self.samples.get(pattern.name, []))

    def is_trained(self, pattern: Pattern) -> bool:
        return self.count(pattern) >= MIN_SAMPLES

    def trained_class_count(self) -> int:
        return sum(1 for p in Pattern if p != Pattern.UNKNOWN and self.is_trained(p))

    # ── 샘플 관리 ─────────────────────────────────────────────

    def add_sample(self, pattern: Pattern, raw_points: list) -> bool:
        """궤적을 특징 벡터로 변환해 저장하고 분류기를 재학습한다.

        Returns:
            True  = 저장 성공
            False = 포인트 부족으로 특징 추출 실패
        """
        fv = extract_features(raw_points)
        if fv is None:
            return False
        self.samples[pattern.name].append(fv)
        self._rebuild()
        return True

    def remove_last(self, pattern: Pattern) -> bool:
        """해당 패턴의 마지막 샘플을 삭제하고 분류기를 재학습한다."""
        lst = self.samples.get(pattern.name, [])
        if not lst:
            return False
        lst.pop()
        self._rebuild()
        return True

    # ── 분류기 재학습 ─────────────────────────────────────────

    def _rebuild(self) -> None:
        """학습된 클래스(≥ MIN_SAMPLES)만으로 StandardScaler + KNN 재학습."""
        try:
            from sklearn.neighbors import KNeighborsClassifier
            from sklearn.preprocessing import StandardScaler
        except ImportError:
            return

        X, y = [], []
        for name, vecs in self.samples.items():
            if len(vecs) >= MIN_SAMPLES:
                for fv in vecs:
                    X.append(fv)
                    y.append(name)

        unique_classes = len(set(y))
        if unique_classes < 2:
            self._clf = None
            return

        k = max(1, min(3, len(X) // unique_classes))
        scaler = StandardScaler()
        X_sc   = scaler.fit_transform(np.array(X))
        clf    = KNeighborsClassifier(n_neighbors=k, metric="euclidean")
        clf.fit(X_sc, y)

        self._scaler = scaler
        self._clf    = clf

    # ── 분류 ──────────────────────────────────────────────────

    def classify(self, raw_points: list) -> Pattern:
        """학습 데이터 우선 분류, 부족 시 규칙 기반 폴백.

        KNN 분류기가 활성화돼 있으면 해당 결과를 반환.
        학습 클래스가 2개 미만이면 기존 규칙 기반 classify() 를 사용.
        """
        fv = extract_features(raw_points)
        if self._clf is not None and fv is not None:
            fv_sc = self._scaler.transform([fv])
            label = self._clf.predict(fv_sc)[0]
            try:
                return Pattern[label]
            except KeyError:
                pass
        return classify(raw_points)

    # ── 파일 입출력 ───────────────────────────────────────────

    def save(self) -> None:
        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(DATA_PATH, "w", encoding="utf-8") as f:
            json.dump(self.samples, f, ensure_ascii=False, indent=2)
        print(f"[저장] {DATA_PATH}")

    def load(self) -> None:
        if not DATA_PATH.exists():
            return
        try:
            with open(DATA_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            for key, val in data.items():
                if key in self.samples:
                    self.samples[key] = val
            self._rebuild()
            print(f"[로드] {DATA_PATH}  (학습 클래스: {self.trained_class_count()}종)")
        except Exception as e:
            print(f"[경고] 학습 데이터 로드 실패: {e}")
