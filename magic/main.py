"""Magic Spell Caster — Phase 2: 손 추적 + 궤적 시각화 + 패턴 인식."""

import sys
import time
from enum import Enum, auto
from pathlib import Path

import cv2
import numpy as np
import pygame

# ── 경로 설정 ─────────────────────────────────────────────────
ROOT = Path(__file__).parent.parent          # cv-busan-2026/
MODEL_PATH = ROOT / "data" / "models" / "mediapipe" / "hand_landmarker.task"

sys.path.insert(0, str(Path(__file__).parent))
from core.hand_tracker import HandTracker
from core.gesture import Pattern, SPELL_INFO, PATTERN_KR
from core.trainer import GestureTrainer
from effects.trail import draw_glow_trail

# ── 상수 ──────────────────────────────────────────────────────
WIN_W, WIN_H  = 1280, 720
FPS_CAP       = 30
DONE_HOLD     = 2.5    # 결과 표시 유지 시간 (초)
FLASH_HOLD    = 0.5    # 인식 성공 시 플래시 지속 시간 (초)
MIN_TRAIL     = 10

COLOR_IDLE    = (150, 150, 150)
COLOR_DRAWING = ( 80, 220, 120)
COLOR_SHORT   = (220,  80,  80)
COLOR_UNKNOWN = (160, 160, 160)

TRAIL_ACTIVE  = (255, 120,  40)   # 그리는 중: 주황


class State(Enum):
    IDLE    = auto()
    DRAWING = auto()
    DONE    = auto()


# ── 유틸 ──────────────────────────────────────────────────────

def _load_font(size: int) -> pygame.font.Font:
    for path in ("C:/Windows/Fonts/malgun.ttf", "C:/Windows/Fonts/gulim.ttc"):
        try:
            return pygame.font.Font(path, size)
        except Exception:
            continue
    return pygame.font.SysFont("Arial", size)


def frame_to_surface(frame_bgr: np.ndarray) -> pygame.Surface:
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    return pygame.surfarray.make_surface(rgb.swapaxes(0, 1))


# ── HUD ──────────────────────────────────────────────────────

def draw_hud(
    screen: pygame.Surface,
    state: State,
    fps: float,
    trail_len: int,
    too_short: bool,
    pattern: Pattern,
    font: pygame.font.Font,
    font_sm: pygame.font.Font,
) -> None:
    known = pattern not in (Pattern.UNKNOWN, None) and state == State.DONE
    panel_h = 104 if known else 78
    panel = pygame.Surface((300, panel_h), pygame.SRCALPHA)
    panel.fill((0, 0, 0, 155))
    screen.blit(panel, (10, 10))

    screen.blit(font_sm.render(f"FPS  {fps:4.1f}", True, (180, 180, 180)), (18, 16))

    # 상태 줄
    if too_short:
        label, color = "너무 짧습니다", COLOR_SHORT
    elif state == State.IDLE:
        label, color = "대기 중", COLOR_IDLE
    elif state == State.DRAWING:
        label, color = f"그리는 중  [{trail_len}pt]", COLOR_DRAWING
    elif pattern == Pattern.UNKNOWN:
        label, color = "패턴 미인식", COLOR_UNKNOWN
    else:
        spell_name, spell_color = SPELL_INFO[pattern]
        label, color = spell_name + "!", spell_color

    screen.blit(font.render(label, True, color), (18, 42))

    # 패턴 세부 레이블 (인식 성공 시)
    if known:
        pattern_label = PATTERN_KR.get(pattern, "")
        screen.blit(font_sm.render(pattern_label, True, (210, 210, 210)), (18, 76))


def draw_hint(screen: pygame.Surface, font_sm: pygame.font.Font) -> None:
    """우측 상단 마법 가이드 카드."""
    guide = [
        ("○→", "파이어볼",      "fire"),
        ("○←", "아이스 스피어", "ice"),
        ("/\\/\\", "라이트닝",  "thunder"),
        ("→",   "윈드 블레이드", "wind"),
        ("⊙",   "다크 볼",      "darkness"),
        ("+",   "힐",           "heal"),
    ]
    row_h  = 20
    pad    = 10
    w      = 310
    h      = pad * 2 + row_h * len(guide)

    panel = pygame.Surface((w, h), pygame.SRCALPHA)
    panel.fill((0, 0, 0, 130))
    screen.blit(panel, (WIN_W - w - 10, 10))

    for i, (gesture, spell, voice) in enumerate(guide):
        y = 10 + pad + i * row_h
        x = WIN_W - w
        g_surf  = font_sm.render(gesture, True, (180, 180, 180))
        sp_surf = font_sm.render(spell,   True, (230, 230, 230))
        vo_surf = font_sm.render(f'"{voice}"', True, (130, 200, 255))
        screen.blit(g_surf,  (x + 8,   y))
        screen.blit(sp_surf, (x + 60,  y))
        screen.blit(vo_surf, (x + 195, y))


def draw_flash(
    screen: pygame.Surface,
    pattern: Pattern,
    now: float,
    flash_until: float,
) -> None:
    """패턴 인식 직후 화면 전체에 주문 색상 플래시를 덧입힌다."""
    if now >= flash_until or pattern == Pattern.UNKNOWN:
        return
    t     = (flash_until - now) / FLASH_HOLD   # 1.0 → 0.0
    alpha = int(110 * t)
    color = SPELL_INFO[pattern][1]
    surf  = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
    surf.fill((*color, alpha))
    screen.blit(surf, (0, 0))


# ── 메인 루프 ─────────────────────────────────────────────────

def main() -> None:
    if not MODEL_PATH.exists():
        print(f"[오류] 모델 파일 없음: {MODEL_PATH}")
        return

    pygame.init()
    screen  = pygame.display.set_mode((WIN_W, WIN_H))
    pygame.display.set_caption("Magic Spell Caster — Phase 2")
    clock   = pygame.time.Clock()
    font    = _load_font(26)
    font_sm = _load_font(18)

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  WIN_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, WIN_H)
    cap.set(cv2.CAP_PROP_FPS, FPS_CAP)

    trainer = GestureTrainer()
    if trainer.trained_class_count() >= 2:
        print(f"[분류기] 학습 데이터 로드됨 — {trainer.trained_class_count()}종 KNN 활성")
    else:
        print("[분류기] 학습 데이터 없음 — 규칙 기반 분류 사용")

    state: State                     = State.IDLE
    done_at: float                   = 0.0
    flash_until: float               = 0.0
    finalized: list[tuple[int, int]] = []
    current_pattern: Pattern         = Pattern.UNKNOWN
    too_short_until: float           = 0.0

    with HandTracker(MODEL_PATH) as tracker:
        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return
                if event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_q, pygame.K_ESCAPE):
                        return

            ret, frame = cap.read()
            if not ret:
                continue
            frame = cv2.flip(frame, 1)
            ts_ms = int(time.monotonic() * 1000)

            tip_px, is_drawing = tracker.process(frame, ts_ms)
            now = time.monotonic()

            # ── 상태 머신 ────────────────────────────
            if state == State.IDLE:
                if tip_px and is_drawing:
                    state = State.DRAWING
                    tracker.trail.clear()

            elif state == State.DRAWING:
                if tip_px and is_drawing:
                    tracker.add_to_trail(tip_px)
                else:
                    trail = tracker.pop_trail()
                    if len(trail) >= MIN_TRAIL:
                        finalized       = trail
                        current_pattern = trainer.classify(trail)
                        state           = State.DONE
                        done_at         = now
                        flash_until     = now + FLASH_HOLD
                        spell_name      = SPELL_INFO[current_pattern][0]
                        print(f"[패턴] {PATTERN_KR[current_pattern]} → {spell_name}  ({len(trail)}pt)")
                    else:
                        too_short_until = now + 1.2
                        state = State.IDLE

            elif state == State.DONE:
                if now - done_at >= DONE_HOLD:
                    state           = State.IDLE
                    finalized       = []
                    current_pattern = Pattern.UNKNOWN

            # ── 렌더링 ──────────────────────────────
            screen.blit(frame_to_surface(frame), (0, 0))

            if state == State.DRAWING:
                draw_glow_trail(screen, tracker.trail, TRAIL_ACTIVE)
            elif state == State.DONE:
                trail_color = SPELL_INFO[current_pattern][1]
                draw_glow_trail(screen, finalized, trail_color)

            draw_flash(screen, current_pattern, now, flash_until)

            too_short = now < too_short_until
            draw_hud(screen, state, clock.get_fps(), len(tracker.trail),
                     too_short, current_pattern, font, font_sm)
            draw_hint(screen, font_sm)

            pygame.display.flip()
            clock.tick(FPS_CAP)

    cap.release()
    pygame.quit()


if __name__ == "__main__":
    main()
