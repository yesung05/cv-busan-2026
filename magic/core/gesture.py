"""궤적 패턴 인식 — 규칙 기반 분류기.

알고리즘 흐름:
    원시 포인트 → 이동평균 스무딩 → 64pt 리샘플링 → 특징 추출 → 규칙 분류
"""

from enum import Enum

import numpy as np


class Pattern(Enum):
    UNKNOWN    = "unknown"
    CIRCLE_CW  = "circle_cw"   # 시계방향 원  → 파이어볼
    CIRCLE_CCW = "circle_ccw"  # 반시계방향 원 → 아이스 스피어
    ZIGZAG     = "zigzag"      # 지그재그     → 라이트닝
    LINE       = "line"        # 직선         → 윈드 블레이드
    SPIRAL     = "spiral"      # 나선형        → 다크 볼
    CROSS      = "cross"       # 십자          → 힐


# 패턴 → (주문 이름,  RGB 색상)
SPELL_INFO: dict[Pattern, tuple[str, tuple[int, int, int]]] = {
    Pattern.CIRCLE_CW:  ("파이어볼",      (255,  80,  20)),
    Pattern.CIRCLE_CCW: ("아이스 스피어", ( 80, 200, 255)),
    Pattern.ZIGZAG:     ("라이트닝",      (255, 230,  50)),
    Pattern.LINE:       ("윈드 블레이드", (150, 255, 150)),
    Pattern.SPIRAL:     ("다크 볼",       (180,  50, 255)),
    Pattern.CROSS:      ("힐",            (100, 255, 160)),
    Pattern.UNKNOWN:    ("???",           (150, 150, 150)),
}

PATTERN_KR: dict[Pattern, str] = {
    Pattern.CIRCLE_CW:  "원 (시계방향)",
    Pattern.CIRCLE_CCW: "원 (반시계)",
    Pattern.ZIGZAG:     "지그재그",
    Pattern.LINE:       "직선",
    Pattern.SPIRAL:     "나선형",
    Pattern.CROSS:      "십자 (+)",
    Pattern.UNKNOWN:    "미인식",
}


# ── 전처리 ────────────────────────────────────────────────────

def _smooth(
    points: list[tuple[int, int]], window: int = 5
) -> list[tuple[int, int]]:
    if len(points) <= window:
        return points
    pts = np.array(points, dtype=float)
    k = np.ones(window) / window
    xs = np.convolve(pts[:, 0], k, mode="same")
    ys = np.convolve(pts[:, 1], k, mode="same")
    return [(int(x), int(y)) for x, y in zip(xs, ys)]


def _resample(points: list[tuple[int, int]], n: int = 64) -> np.ndarray:
    pts = np.array(points, dtype=float)
    diffs = np.diff(pts, axis=0)
    dists = np.hypot(diffs[:, 0], diffs[:, 1])
    cumlen = np.concatenate([[0.0], np.cumsum(dists)])
    total = cumlen[-1]
    if total < 1.0:
        return pts
    targets = np.linspace(0, total, n)
    xs = np.interp(targets, cumlen, pts[:, 0])
    ys = np.interp(targets, cumlen, pts[:, 1])
    return np.column_stack([xs, ys])


# ── 특징 추출 ─────────────────────────────────────────────────

def _total_signed_angle(pts: np.ndarray) -> float:
    """궤적 전체 부호 각도 합 (degrees).

    화면 좌표계 기준: 시계방향 = 양수, 반시계 = 음수.
    완전한 원 → ±360° 근방.
    """
    total = 0.0
    for i in range(1, len(pts) - 1):
        v1 = pts[i] - pts[i - 1]
        v2 = pts[i + 1] - pts[i]
        n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
        if n1 < 1e-6 or n2 < 1e-6:
            continue
        cross = v1[0] * v2[1] - v1[1] * v2[0]
        dot   = float(np.dot(v1, v2))
        total += np.degrees(np.arctan2(cross, dot))
    return total


def _closure_ratio(pts: np.ndarray) -> float:
    """끝점-시작점 거리 / 바운딩박스 대각선.

    원 ≈ 0.0  (시작·끝이 거의 같은 곳),  직선 ≈ 1.0.
    """
    bbox_diag = np.linalg.norm(pts.max(axis=0) - pts.min(axis=0))
    end_dist  = np.linalg.norm(pts[-1] - pts[0])
    return float(end_dist / (bbox_diag + 1e-6))


def _straightness(pts: np.ndarray) -> float:
    """직접 거리 / 경로 길이. 1.0 = 완전 직선."""
    direct = np.linalg.norm(pts[-1] - pts[0])
    path   = float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))
    return float(direct / (path + 1e-6))


def _x_reversals(pts: np.ndarray) -> int:
    """x 방향 전환 횟수 (지그재그 감지)."""
    dx    = np.diff(pts[:, 0])
    signs = np.sign(dx[np.abs(dx) > 0.5])
    if len(signs) < 2:
        return 0
    return int(np.sum(np.diff(signs) != 0))


def _spiral_correlation(pts: np.ndarray) -> float:
    """중심에서 반지름 변화의 상관계수 (-1 ~ 1).

    |값| > 0.5 이면 단조 증감 → 나선형.
    양수 = 바깥으로 확장, 음수 = 안으로 수축.
    """
    centroid = pts.mean(axis=0)
    radii    = np.linalg.norm(pts - centroid, axis=1)
    if radii.std() < 1e-6:
        return 0.0
    idx = np.arange(len(radii), dtype=float)
    return float(np.corrcoef(idx, radii)[0, 1])


def _cross_score(pts: np.ndarray) -> float:
    """십자 패턴 점수 (0 ~ 1).

    두 연속 구간의 주방향이 수직에 가깝고 길이가 균형 잡힐수록 높음.
    스플릿 위치를 전체 20~80% 구간에서 탐색해 최댓값을 반환한다.
    """
    n = len(pts)
    best = 0.0
    for split in range(n // 5, 4 * n // 5):
        seg1, seg2 = pts[:split], pts[split:]
        if len(seg1) < 5 or len(seg2) < 5:
            continue
        d1, d2 = seg1[-1] - seg1[0], seg2[-1] - seg2[0]
        n1, n2 = np.linalg.norm(d1), np.linalg.norm(d2)
        if n1 < 1.0 or n2 < 1.0:
            continue
        perp    = 1.0 - abs(float(np.dot(d1 / n1, d2 / n2)))  # 0=평행, 1=수직
        balance = min(n1, n2) / (max(n1, n2) + 1e-6)          # 두 구간 길이 균형
        best    = max(best, perp * balance)
    return best


# ── 분류 ──────────────────────────────────────────────────────

def classify(raw_points: list[tuple[int, int]]) -> Pattern:
    """원시 궤적 포인트를 마법 패턴으로 분류한다.

    분류 우선순위:
        1. 직선 (LINE)
        2. 지그재그 (ZIGZAG)
        3. 원/나선 (CIRCLE_CW / CIRCLE_CCW / SPIRAL)
        4. 십자 (CROSS)
        5. 미인식 (UNKNOWN)
    """
    if len(raw_points) < 15:
        return Pattern.UNKNOWN

    pts = _resample(_smooth(raw_points), 64)

    angle_sum = _total_signed_angle(pts)
    closure   = _closure_ratio(pts)
    straight  = _straightness(pts)
    x_rev     = _x_reversals(pts)

    # 1. 직선
    if straight > 0.78 and closure > 0.55:
        return Pattern.LINE

    # 2. 지그재그
    if x_rev >= 4 and straight < 0.45:
        return Pattern.ZIGZAG

    # 3. 원 / 나선 (시작-끝이 가깝고 총 각도 변화가 큼)
    if closure < 0.30 and abs(angle_sum) > 250:
        sp = abs(_spiral_correlation(pts))
        if sp > 0.55:
            return Pattern.SPIRAL
        return Pattern.CIRCLE_CW if angle_sum > 0 else Pattern.CIRCLE_CCW

    # 4. 십자
    if _cross_score(pts) > 0.55:
        return Pattern.CROSS

    return Pattern.UNKNOWN


# ── 외부 공개 특징 추출 ───────────────────────────────────────

def extract_features(raw_points: list[tuple[int, int]]) -> list[float] | None:
    """원시 궤적에서 6차원 특징 벡터를 추출한다.

    trainer.py 와 classify() 가 공유하는 공용 인터페이스.
    반환: [angle_norm, closure, straightness, xrev_norm, spiral_corr, cross_score]
    포인트 부족 시 None.
    """
    if len(raw_points) < 15:
        return None
    pts = _resample(_smooth(raw_points), 64)
    return [
        _total_signed_angle(pts) / 360.0,
        _closure_ratio(pts),
        _straightness(pts),
        min(_x_reversals(pts) / 10.0, 1.0),
        _spiral_correlation(pts),
        _cross_score(pts),
    ]
