"""MediaPipe 손 추적 + 검지 궤적 수집."""

from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

# 검지 랜드마크 인덱스
_TIP = 8
_PIP = 6

MAX_TRAIL = 120  # ~4초 @ 30fps


class HandTracker:
    def __init__(self, model_path: Path) -> None:
        base_options = mp_python.BaseOptions(model_asset_path=str(model_path))
        options = vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._detector = vision.HandLandmarker.create_from_options(options)
        self.trail: list[tuple[int, int]] = []

    def process(
        self, frame_bgr: np.ndarray, timestamp_ms: int
    ) -> tuple[tuple[int, int] | None, bool]:
        """프레임을 추론해 검지 끝 위치와 '그리기 가능' 여부를 반환한다.

        Returns:
            tip_px: 검지 TIP 픽셀 좌표, 손 미감지 시 None
            is_drawing: True = 검지가 펴진 상태 (궤적 기록 조건)
        """
        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._detector.detect_for_video(mp_image, timestamp_ms)

        if not result.hand_landmarks:
            return None, False

        lms = result.hand_landmarks[0]
        tip_px = (int(lms[_TIP].x * w), int(lms[_TIP].y * h))

        # 검지 펴짐: TIP이 PIP보다 화면 위쪽(y가 작음)이면 펴진 것
        is_drawing = lms[_TIP].y < lms[_PIP].y

        return tip_px, is_drawing

    def add_to_trail(self, point: tuple[int, int]) -> None:
        self.trail.append(point)
        if len(self.trail) > MAX_TRAIL:
            self.trail.pop(0)

    def pop_trail(self) -> list[tuple[int, int]]:
        """현재 궤적을 꺼내고 내부 버퍼를 초기화한다."""
        trail = self.trail.copy()
        self.trail.clear()
        return trail

    def close(self) -> None:
        self._detector.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
