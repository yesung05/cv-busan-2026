"""Magic Spell Caster — 제스처 학습 UI.

조작 방법:
    [1~6]    학습할 주문 선택
    [SPACE]  검토 중인 궤적을 샘플로 저장
    [R]      현재 궤적 버리고 다시 그리기
    [D]      선택 주문의 마지막 샘플 삭제
    [S]      모든 샘플을 파일로 저장
    [ESC/Q]  저장 후 종료
"""

import sys
import time
from enum import Enum, auto
from pathlib import Path

import cv2
import numpy as np
import pygame

# ── 경로 ──────────────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
MODEL_PATH = ROOT / "data" / "models" / "mediapipe" / "hand_landmarker.task"

sys.path.insert(0, str(Path(__file__).parent))
from core.hand_tracker import HandTracker
from core.gesture import Pattern, SPELL_INFO, PATTERN_KR, classify
from core.trainer import GestureTrainer, GOAL_SAMPLES
from effects.trail import draw_glow_trail

# ── 상수 ──────────────────────────────────────────────────────
WIN_W, WIN_H = 1280, 720
FPS_CAP      = 30
MIN_TRAIL    = 10
SIDEBAR_W    = 255
STATUS_H     = 70

SPELL_ORDER = [
    Pattern.CIRCLE_CW,
    Pattern.CIRCLE_CCW,
    Pattern.ZIGZAG,
    Pattern.LINE,
    Pattern.SPIRAL,
    Pattern.CROSS,
]

GESTURE_HINT: dict[Pattern, str] = {
    Pattern.CIRCLE_CW:  "원을 시계방향으로 그리세요 ○→",
    Pattern.CIRCLE_CCW: "원을 반시계방향으로 그리세요 ←○",
    Pattern.ZIGZAG:     "지그재그(W/Z 형태)를 그리세요",
    Pattern.LINE:       "직선을 빠르게 그으세요 ─",
    Pattern.SPIRAL:     "나선형(소용돌이)을 그리세요 ⊙",
    Pattern.CROSS:      "십자(+) 모양을 그리세요",
}


class TrainState(Enum):
    IDLE    = auto()   # 주문 선택 대기 / 그리기 준비
    DRAWING = auto()   # 궤적 기록 중
    REVIEW  = auto()   # 저장 or 재시도 대기


# ── 유틸 ──────────────────────────────────────────────────────

def _load_font(size: int) -> pygame.font.Font:
    for p in ("C:/Windows/Fonts/malgun.ttf", "C:/Windows/Fonts/gulim.ttc"):
        try:
            return pygame.font.Font(p, size)
        except Exception:
            continue
    return pygame.font.SysFont("Arial", size)


def frame_to_surface(frame_bgr: np.ndarray) -> pygame.Surface:
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    return pygame.surfarray.make_surface(rgb.swapaxes(0, 1))


def _panel(w: int, h: int, alpha: int = 165) -> pygame.Surface:
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    s.fill((0, 0, 0, alpha))
    return s


# ── 사이드바 ──────────────────────────────────────────────────

ROW_H   = 72
ROW_PAD = 8


def draw_sidebar(
    screen: pygame.Surface,
    trainer: GestureTrainer,
    selected: Pattern | None,
    fonts: tuple,
) -> None:
    font_title, font, font_sm = fonts

    # 배경
    screen.blit(_panel(SIDEBAR_W, WIN_H, 175), (0, 0))

    # 타이틀
    screen.blit(font_title.render("제스처 학습", True, (255, 255, 255)), (14, 12))
    screen.blit(font_sm.render("Gesture Trainer", True, (130, 130, 130)), (14, 42))
    pygame.draw.line(screen, (70, 70, 70), (10, 62), (SIDEBAR_W - 10, 62), 1)

    # 주문 목록
    for i, pattern in enumerate(SPELL_ORDER):
        y        = 68 + i * ROW_H
        count    = trainer.count(pattern)
        trained  = trainer.is_trained(pattern)
        is_sel   = (pattern == selected)
        name, color = SPELL_INFO[pattern]

        # 선택 강조 배경
        if is_sel:
            hl = pygame.Surface((SIDEBAR_W - 6, ROW_H - 2), pygame.SRCALPHA)
            hl.fill((*color, 35))
            screen.blit(hl, (3, y + 1))
            pygame.draw.rect(screen, color, (3, y + 1, SIDEBAR_W - 6, ROW_H - 2), 2, border_radius=4)

        # 키 번호
        screen.blit(font_sm.render(f"[{i + 1}]", True, color if is_sel else (100, 100, 100)), (10, y + 6))

        # 주문 이름
        screen.blit(font.render(name, True, color if trained else (200, 200, 200)), (46, y + 4))

        # 샘플 진행 바
        bx, by, bw, bh = 10, y + 30, SIDEBAR_W - 20, 8
        pygame.draw.rect(screen, (45, 45, 45), (bx, by, bw, bh), border_radius=4)
        fill = int(bw * min(count, GOAL_SAMPLES) / GOAL_SAMPLES)
        if fill > 0:
            bar_c = color if trained else (80, 80, 80)
            pygame.draw.rect(screen, bar_c, (bx, by, fill, bh), border_radius=4)

        # 샘플 수 텍스트
        label = f"{count}/{GOAL_SAMPLES}"
        if trained:
            label += "  ✓"
        screen.blit(font_sm.render(label, True, (170, 170, 170)), (10, y + 44))

    # 구분선 + 키 안내
    div_y = 68 + len(SPELL_ORDER) * ROW_H + 4
    pygame.draw.line(screen, (70, 70, 70), (10, div_y), (SIDEBAR_W - 10, div_y), 1)

    guide = [
        ("[1-6]",   "주문 선택"),
        ("[SPACE]", "샘플 저장"),
        ("[R]",     "다시 그리기"),
        ("[D]",     "마지막 삭제"),
        ("[S]",     "파일 저장"),
        ("[ESC]",   "종료"),
    ]
    gy = div_y + 8
    for key, desc in guide:
        screen.blit(font_sm.render(key, True, (130, 130, 255)), (10, gy))
        screen.blit(font_sm.render(desc, True, (170, 170, 170)), (76, gy))
        gy += 21


# ── 하단 상태 바 ──────────────────────────────────────────────

def draw_status_bar(
    screen: pygame.Surface,
    state: TrainState,
    selected: Pattern | None,
    auto_pat: Pattern,
    fonts: tuple,
) -> None:
    font_title, font, font_sm = fonts
    by = WIN_H - STATUS_H
    screen.blit(_panel(WIN_W, STATUS_H, 175), (0, by))
    pygame.draw.line(screen, (70, 70, 70), (0, by), (WIN_W, by), 1)

    tx = SIDEBAR_W + 16

    if selected is None:
        screen.blit(
            font.render("숫자 키 [1~6] 으로 학습할 주문을 선택하세요", True, (160, 160, 160)),
            (tx, by + 18),
        )
        return

    name, color = SPELL_INFO[selected]

    if state == TrainState.IDLE:
        screen.blit(font.render(f"{name}  —  {GESTURE_HINT[selected]}", True, color), (tx, by + 8))
        screen.blit(font_sm.render("검지를 펴서 그리기 시작하세요", True, (140, 140, 140)), (tx, by + 38))

    elif state == TrainState.DRAWING:
        screen.blit(
            font.render("그리는 중...  주먹을 쥐거나 손을 내리면 완료", True, (80, 220, 120)),
            (tx, by + 20),
        )

    elif state == TrainState.REVIEW:
        # 규칙 기반 분류 결과 (참고용)
        auto_name = PATTERN_KR.get(auto_pat, "???")
        match     = (auto_pat == selected)
        mc        = (80, 230, 110) if match else (230, 100, 80)
        ms        = "✓ 일치" if match else "✗ 불일치"
        screen.blit(font_sm.render(f"규칙 분류: {auto_name}  {ms}", True, mc), (tx, by + 6))
        screen.blit(
            font.render("[SPACE] 저장    [R] 다시 그리기    [D] 마지막 삭제", True, (220, 220, 220)),
            (tx, by + 32),
        )


# ── 검토 배너 ─────────────────────────────────────────────────

def draw_review_banner(
    screen: pygame.Surface, selected: Pattern, font: pygame.font.Font
) -> None:
    name, color = SPELL_INFO[selected]
    text  = f"◆  {name}  —  검토 중"
    surf  = font.render(text, True, color)
    bw    = surf.get_width() + 40
    bx    = (WIN_W - bw) // 2
    bg    = pygame.Surface((bw, 44), pygame.SRCALPHA)
    bg.fill((*color, 40))
    screen.blit(bg, (bx, 10))
    pygame.draw.rect(screen, color, (bx, 10, bw, 44), 2, border_radius=6)
    screen.blit(surf, (bx + 20, 20))


# ── 플래시 & 토스트 ───────────────────────────────────────────

def draw_flash(
    screen: pygame.Surface,
    color: tuple,
    flash_until: float,
    now: float,
    duration: float = 0.6,
) -> None:
    if now >= flash_until:
        return
    t     = (flash_until - now) / duration
    surf  = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
    surf.fill((*color, int(85 * t)))
    screen.blit(surf, (0, 0))


def draw_toast(
    screen: pygame.Surface,
    text: str,
    msg_until: float,
    now: float,
    font: pygame.font.Font,
) -> None:
    if now >= msg_until or not text:
        return
    surf  = font.render(text, True, (255, 255, 180))
    sw, sh = surf.get_size()
    bg    = pygame.Surface((sw + 28, sh + 16), pygame.SRCALPHA)
    bg.fill((0, 0, 0, 180))
    bx    = WIN_W // 2 - (sw + 28) // 2
    by    = WIN_H // 2 - (sh + 16) // 2
    screen.blit(bg, (bx, by))
    screen.blit(surf, (bx + 14, by + 8))


# ── 메인 ──────────────────────────────────────────────────────

def main() -> None:
    if not MODEL_PATH.exists():
        print(f"[오류] 모델 파일 없음: {MODEL_PATH}")
        return

    pygame.init()
    screen = pygame.display.set_mode((WIN_W, WIN_H))
    pygame.display.set_caption("Magic Spell Caster — 제스처 학습 모드")
    clock   = pygame.time.Clock()
    fonts   = (_load_font(26), _load_font(22), _load_font(17))
    _, font, font_sm = fonts

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  WIN_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, WIN_H)
    cap.set(cv2.CAP_PROP_FPS, FPS_CAP)

    trainer = GestureTrainer()

    state: TrainState        = TrainState.IDLE
    selected: Pattern | None = None
    finalized: list          = []
    auto_pat: Pattern        = Pattern.UNKNOWN
    flash_until: float       = 0.0
    flash_color: tuple       = (255, 255, 255)
    msg_text: str            = ""
    msg_until: float         = 0.0

    with HandTracker(MODEL_PATH) as tracker:
        while True:
            now = time.monotonic()

            # ── 이벤트 ──────────────────────────────
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    trainer.save()
                    return

                if event.type != pygame.KEYDOWN:
                    continue
                key = event.key

                # 주문 선택 [1~6]
                if pygame.K_1 <= key <= pygame.K_6:
                    idx = key - pygame.K_1
                    if idx < len(SPELL_ORDER):
                        selected  = SPELL_ORDER[idx]
                        state     = TrainState.IDLE
                        finalized = []
                        tracker.trail.clear()

                # [SPACE] 저장
                elif key == pygame.K_SPACE and state == TrainState.REVIEW and selected:
                    if trainer.add_sample(selected, finalized):
                        cnt          = trainer.count(selected)
                        _, sc        = SPELL_INFO[selected]
                        flash_color  = sc
                        flash_until  = now + 0.6
                        msg_text     = f"저장 완료!  ({cnt} / {GOAL_SAMPLES})"
                        msg_until    = now + 1.5
                        print(f"[학습] {SPELL_INFO[selected][0]}  {cnt}샘플")
                    state     = TrainState.IDLE
                    finalized = []

                # [R] 재시도
                elif key == pygame.K_r and state == TrainState.REVIEW:
                    state     = TrainState.IDLE
                    finalized = []

                # [D] 마지막 샘플 삭제
                elif key == pygame.K_d and selected:
                    if trainer.remove_last(selected):
                        msg_text  = f"마지막 샘플 삭제됨  ({trainer.count(selected)} / {GOAL_SAMPLES})"
                        msg_until = now + 1.5

                # [S] 파일 저장
                elif key == pygame.K_s:
                    trainer.save()
                    msg_text  = "파일 저장 완료!"
                    msg_until = now + 1.5

                # [ESC / Q] 종료
                elif key in (pygame.K_ESCAPE, pygame.K_q):
                    trainer.save()
                    cap.release()
                    pygame.quit()
                    return

            # ── 웹캠 & 손 추적 ──────────────────────
            ret, frame = cap.read()
            if not ret:
                continue
            frame = cv2.flip(frame, 1)
            ts_ms = int(time.monotonic() * 1000)
            tip_px, is_drawing = tracker.process(frame, ts_ms)

            # ── 상태 머신 ────────────────────────────
            if state == TrainState.IDLE and selected:
                if tip_px and is_drawing:
                    state = TrainState.DRAWING
                    tracker.trail.clear()

            elif state == TrainState.DRAWING:
                if tip_px and is_drawing:
                    tracker.add_to_trail(tip_px)
                else:
                    trail = tracker.pop_trail()
                    if len(trail) >= MIN_TRAIL:
                        finalized = trail
                        auto_pat  = classify(trail)   # 규칙 기반 참고용
                        state     = TrainState.REVIEW
                    else:
                        state = TrainState.IDLE

            # ── 렌더링 ──────────────────────────────
            screen.blit(frame_to_surface(frame), (0, 0))

            # 궤적 (선택된 주문 색 or 기본 주황)
            trail_color = SPELL_INFO[selected][1] if selected else (255, 120, 40)

            if state == TrainState.DRAWING:
                draw_glow_trail(screen, tracker.trail, trail_color)
            elif state == TrainState.REVIEW:
                draw_glow_trail(screen, finalized, trail_color)
                draw_review_banner(screen, selected, font)

            # 저장 플래시
            draw_flash(screen, flash_color, flash_until, now)

            # UI 패널
            draw_sidebar(screen, trainer, selected, fonts)
            draw_status_bar(screen, state, selected, auto_pat, fonts)

            # 토스트 메시지
            draw_toast(screen, msg_text, msg_until, now, font)

            pygame.display.flip()
            clock.tick(FPS_CAP)

    cap.release()
    pygame.quit()


if __name__ == "__main__":
    main()
