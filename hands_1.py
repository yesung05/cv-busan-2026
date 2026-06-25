# /// script
# requires-python = ">=3.13"
# dependencies = [
#   "mediapipe>=0.10.0",
#   "opencv-contrib-python>=4.10.0",
#   "numpy>=2.0.0",
#   "pillow>=10.0.0",
# ]
# ///
r"""손 인식 실습 — MediaPipe Hand Landmarker (Tasks API)

실행 전 준비:
    1. MediaPipe 전용 환경 활성화
       .\.venv-mediapipe\Scripts\Activate.ps1

    2. 모델 파일 확인 (없으면 다운로드)
       data/models/mediapipe/hand_landmarker.task

    3. 실행
       python hands_1.py

조작 키:
    q / ESC  — 종료
    s        — 현재 프레임 스크린샷 저장 (output/ 폴더)
"""

import math
import os
import sys
import time
from pathlib import Path

# Windows 터미널 한글 깨짐 방지 (CP949 → UTF-8 강제)
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision
from PIL import ImageDraw, ImageFont, Image

# ──────────────────────────────────────────────
# 경로 설정
# ──────────────────────────────────────────────
ROOT = Path(__file__).parent
MODEL_PATH = ROOT / "data" / "models" / "mediapipe" / "hand_landmarker.task"
OUTPUT_DIR = ROOT / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

# ──────────────────────────────────────────────
# 상수 & 색상 팔레트
# ──────────────────────────────────────────────
# 손가락별 랜드마크 인덱스: [MCP, PIP, DIP, TIP]
FINGER_INDICES = {
    "Thumb":  [1,  2,  3,  4],
    "Index":  [5,  6,  7,  8],
    "Middle": [9,  10, 11, 12],
    "Ring":   [13, 14, 15, 16],
    "Pinky":  [17, 18, 19, 20],
}

# 손 연결선 (MediaPipe Hand 21개 랜드마크 기준)
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),          # 엄지
    (0, 5), (5, 6), (6, 7), (7, 8),          # 검지
    (0, 9), (9, 10), (10, 11), (11, 12),     # 중지
    (0, 13), (13, 14), (14, 15), (15, 16),   # 약지
    (0, 17), (17, 18), (18, 19), (19, 20),   # 소지
    (5, 9), (9, 13), (13, 17),               # 손바닥 가로 연결
]

COLOR_RIGHT = (0, 220, 100)    # 오른손 — 초록
COLOR_LEFT  = (0, 120, 255)    # 왼손  — 주황
COLOR_TIP   = (255, 255, 255)  # 손가락 끝 — 흰색
COLOR_JOINT = (180, 180, 180)  # 관절 — 회색
COLOR_INFO  = (240, 240, 40)   # HUD 텍스트 — 노란색

# ──────────────────────────────────────────────
# 한글 텍스트 렌더링 (PIL)
# ──────────────────────────────────────────────

# Windows 맑은 고딕 → 없으면 굴림 → 없으면 기본 폰트 순으로 폴백
_KR_FONT_PATHS = [
    "C:/Windows/Fonts/malgun.ttf",   # 맑은 고딕
    "C:/Windows/Fonts/gulim.ttc",    # 굴림
    "C:/Windows/Fonts/batang.ttc",   # 바탕
]
_font_cache: dict[int, ImageFont.FreeTypeFont] = {}


def _get_kr_font(size: int) -> ImageFont.FreeTypeFont:
    """크기별 한글 폰트를 캐시해 반환."""
    if size not in _font_cache:
        for path in _KR_FONT_PATHS:
            try:
                _font_cache[size] = ImageFont.truetype(path, size)
                break
            except OSError:
                continue
        else:
            _font_cache[size] = ImageFont.load_default()
    return _font_cache[size]


def put_text_kr(
    frame: np.ndarray,
    text: str,
    pos: tuple[int, int],
    font_size: int = 28,
    color: tuple[int, int, int] = (255, 255, 255),
    bold: bool = False,
) -> None:
    """OpenCV BGR 프레임에 한글(유니코드) 텍스트를 PIL로 in-place 렌더링.

    Args:
        frame:     BGR numpy 배열 (수정됨)
        text:      표시할 문자열
        pos:       (x, y) 좌상단 기준
        font_size: 폰트 크기 (px)
        color:     BGR 색상 튜플
        bold:      True 이면 1px 오프셋으로 굵게 모사
    """
    font = _get_kr_font(font_size)
    rgb_color = (color[2], color[1], color[0])  # BGR → RGB

    img_pil = Image.fromarray(frame[..., ::-1])  # BGR→RGB
    draw = ImageDraw.Draw(img_pil)

    if bold:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            draw.text((pos[0] + dx, pos[1] + dy), text, font=font, fill=rgb_color)
    draw.text(pos, text, font=font, fill=rgb_color)

    frame[...] = np.array(img_pil)[..., ::-1]  # RGB→BGR


# ──────────────────────────────────────────────
# 유틸리티 함수
# ──────────────────────────────────────────────

def landmark_to_px(lm, w: int, h: int) -> tuple[int, int]:
    """정규화 좌표 → 픽셀 좌표 변환."""
    return int(lm.x * w), int(lm.y * h)


def is_finger_extended(lms, mcp: int, pip: int, tip: int) -> bool:
    """손가락 펴짐 여부 판별 (y 좌표 기반, 이미지 좌표계)."""
    return lms[tip].y < lms[pip].y < lms[mcp].y


def is_thumb_extended(lms, handedness: str) -> bool:
    """엄지 펴짐 여부 (x 좌표 기반).

    cv2.flip(frame, 1) 좌우 미러링 후 MediaPipe HandLandmarker는
    사용자 기준 오른손을 'Left', 왼손을 'Right'로 반환한다.
    따라서 x 좌표 비교 방향을 flip 이전 기준과 반대로 설정한다.

    엄지 MCP(2)를 기준점으로 사용해 IP(3) 대비 더 안정적인 판별을 수행한다.
    """
    tip_x = lms[4].x   # 엄지 TIP
    mcp_x = lms[2].x   # 엄지 MCP (CMC 다음 관절, 안정적인 기준)
    # 미러 플립 후: MediaPipe "Right" = 사용자 왼손, "Left" = 사용자 오른손
    if handedness == "Right":          # 사용자 왼손 → 엄지가 오른쪽으로 뻗음
        return tip_x > mcp_x
    else:                              # 사용자 오른손 → 엄지가 왼쪽으로 뻗음
        return tip_x < mcp_x


def count_fingers(lms, handedness: str) -> int:
    """펴진 손가락 개수 계산."""
    count = 0
    # 엄지
    if is_thumb_extended(lms, handedness):
        count += 1
    # 나머지 4개
    for name, idx in list(FINGER_INDICES.items())[1:]:
        if is_finger_extended(lms, idx[0], idx[1], idx[3]):
            count += 1
    return count


def get_finger_states(lms, handedness: str) -> dict[str, bool]:
    """각 손가락의 펴짐 상태 딕셔너리 반환."""
    states = {"Thumb": is_thumb_extended(lms, handedness)}
    for name, idx in list(FINGER_INDICES.items())[1:]:
        states[name] = is_finger_extended(lms, idx[0], idx[1], idx[3])
    return states


def distance_2d(lms, a: int, b: int) -> float:
    """두 랜드마크 간 정규화 유클리드 거리."""
    return math.hypot(lms[a].x - lms[b].x, lms[a].y - lms[b].y)


# ──────────────────────────────────────────────
# 드로잉 함수
# ──────────────────────────────────────────────

def draw_hand(frame, lms, handedness: str, w: int, h: int) -> None:
    """손 랜드마크와 연결선을 프레임에 그린다."""
    color = COLOR_RIGHT if handedness == "Right" else COLOR_LEFT

    # 연결선
    for a, b in HAND_CONNECTIONS:
        pa = landmark_to_px(lms[a], w, h)
        pb = landmark_to_px(lms[b], w, h)
        cv2.line(frame, pa, pb, color, 2, cv2.LINE_AA)

    # 관절 점
    TIP_IDS = {4, 8, 12, 16, 20}
    for i, lm in enumerate(lms):
        px = landmark_to_px(lm, w, h)
        if i in TIP_IDS:
            cv2.circle(frame, px, 8, COLOR_TIP, -1, cv2.LINE_AA)
            cv2.circle(frame, px, 8, color, 2, cv2.LINE_AA)
        elif i == 0:
            cv2.circle(frame, px, 10, color, -1, cv2.LINE_AA)
        else:
            cv2.circle(frame, px, 5, COLOR_JOINT, -1, cv2.LINE_AA)


def draw_finger_bar(frame, states: dict[str, bool], handedness: str,
                    origin_x: int, origin_y: int) -> None:
    """손가락 상태 막대 시각화."""
    names = ["Thumb", "Index", "Middle", "Ring", "Pinky"]
    emojis = ["👍", "☝️", "🖕", "💍", "🤙"]
    color = COLOR_RIGHT if handedness == "Right" else COLOR_LEFT

    for i, name in enumerate(names):
        x = origin_x + i * 36
        is_up = states.get(name, False)
        # 막대 배경
        cv2.rectangle(frame, (x, origin_y - 60), (x + 28, origin_y),
                      (50, 50, 50), -1)
        # 채워진 막대
        fill_h = 60 if is_up else 20
        bar_color = color if is_up else (80, 80, 80)
        cv2.rectangle(frame, (x, origin_y - fill_h), (x + 28, origin_y),
                      bar_color, -1)
        # 테두리
        cv2.rectangle(frame, (x, origin_y - 60), (x + 28, origin_y),
                      (150, 150, 150), 1)
        # 레이블
        label = name[0]  # T / I / M / R / P
        cv2.putText(frame, label, (x + 8, origin_y + 18),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1, cv2.LINE_AA)


def draw_hud(frame, fps: float, hand_count: int) -> None:
    """화면 좌상단 HUD (FPS, 감지된 손 수)."""
    h, w = frame.shape[:2]
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (220, 70), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.6, frame, 0.4, 0, frame)

    cv2.putText(frame, f"FPS : {fps:5.1f}", (10, 28),
                cv2.FONT_HERSHEY_SIMPLEX, 0.75, COLOR_INFO, 2, cv2.LINE_AA)
    cv2.putText(frame, f"Hands: {hand_count}", (10, 58),
                cv2.FONT_HERSHEY_SIMPLEX, 0.75, COLOR_INFO, 2, cv2.LINE_AA)


def draw_hand_info(frame, lms, handedness: str, finger_count: int,
                   states: dict[str, bool], idx: int, w: int, h: int) -> None:
    """손 위에 레이블 + 손가락 카운트 + 막대 표시."""
    wrist_px = landmark_to_px(lms[0], w, h)
    label_color = COLOR_RIGHT if handedness == "Right" else COLOR_LEFT
    # 미러 후 화면 표시용 한국어 레이블 (MediaPipe Right=사용자 왼손)
    display_hand = "왼손" if handedness == "Right" else "오른손"

    # 손목 위에 한글 레이블 + 펴진 손가락 수
    put_text_kr(frame, f"{display_hand}  {finger_count}개",
                (wrist_px[0] - 40, wrist_px[1] + 10),
                font_size=26, color=label_color, bold=True)

    # 손가락 상태 막대 (화면 하단 영역에 손별로 배치)
    bar_x = 20 + idx * 220
    bar_y = h - 30
    draw_finger_bar(frame, states, handedness, bar_x, bar_y)

    # 손 번호 레이블 (한글)
    put_text_kr(frame, f"손 {idx+1}: {display_hand}",
                (bar_x, h - 108),
                font_size=20, color=label_color)


# ──────────────────────────────────────────────
# 메인
# ──────────────────────────────────────────────

def main() -> None:
    # ── 모델 존재 확인 ──────────────────────────
    if not MODEL_PATH.exists():
        print(f"[오류] 모델 파일이 없습니다: {MODEL_PATH}")
        print("  아래 명령으로 다운로드하세요:")
        print("  python 01_mediapipe_model_downloader.py")
        print("  또는 SETUP_MEDIAPIPE.md 8절 참고")
        return

    # ── MediaPipe Hand Landmarker 초기화 ────────
    base_options = mp_python.BaseOptions(model_asset_path=str(MODEL_PATH))
    options = vision.HandLandmarkerOptions(
        base_options=base_options,
        running_mode=vision.RunningMode.VIDEO,   # 프레임 단위 VIDEO 모드
        num_hands=2,                             # 최대 2개 손 감지
        min_hand_detection_confidence=0.5,
        min_hand_presence_confidence=0.5,
        min_tracking_confidence=0.5,
    )

    # ── 카메라 열기 ─────────────────────────────
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[오류] 카메라를 열 수 없습니다.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS, 30)

    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"[정보] 카메라 해상도: {w}x{h}")
    print("[정보] MediaPipe Hand Landmarker 시작")
    print("  q / ESC : 종료 | s : 스크린샷 저장")

    prev_time = time.time()
    frame_idx = 0

    with vision.HandLandmarker.create_from_options(options) as detector:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("[경고] 프레임을 읽지 못했습니다.")
                break

            frame = cv2.flip(frame, 1)  # 좌우 미러링 (셀카 모드)
            frame_idx += 1

            # ── MediaPipe 추론 ───────────────────
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(
                image_format=mp.ImageFormat.SRGB,
                data=rgb,
            )
            timestamp_ms = int(time.time() * 1000)
            result = detector.detect_for_video(mp_image, timestamp_ms)

            # ── 결과 그리기 ──────────────────────
            hand_count = len(result.hand_landmarks)

            for i, (hand_lms, handedness_list) in enumerate(
                zip(result.hand_landmarks, result.handedness)
            ):
                hand_label = handedness_list[0].category_name  # "Left" or "Right"

                # 연결선 + 관절 점
                draw_hand(frame, hand_lms, hand_label, w, h)

                # 손가락 상태
                states = get_finger_states(hand_lms, hand_label)
                finger_count = count_fingers(hand_lms, hand_label)

                # 손 정보 + 막대 그래프
                draw_hand_info(frame, hand_lms, hand_label,
                               finger_count, states, i, w, h)

            # ── HUD ─────────────────────────────
            curr_time = time.time()
            fps = 1.0 / max(curr_time - prev_time, 1e-6)
            prev_time = curr_time
            draw_hud(frame, fps, hand_count)

            # ── 안내 텍스트 (감지 없을 때) ───────
            if hand_count == 0:
                put_text_kr(frame, "손을 카메라 앞에 놓으세요",
                            (w // 2 - 160, h // 2 - 20),
                            font_size=36, color=(180, 180, 180))

            cv2.imshow("MediaPipe Hand Landmarker", frame)

            # ── 키 입력 처리 ─────────────────────
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):  # q 또는 ESC
                break
            elif key == ord("s"):
                ts = time.strftime("%Y%m%d_%H%M%S")
                save_path = OUTPUT_DIR / f"hand_{ts}.png"
                cv2.imwrite(str(save_path), frame)
                print(f"[저장] {save_path}")

    cap.release()
    cv2.destroyAllWindows()
    print("[종료] Hand Landmarker 종료")


if __name__ == "__main__":
    main()
