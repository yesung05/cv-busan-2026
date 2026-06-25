import math
import time
import random
import os
import numpy as np
import cv2
from PIL import ImageDraw, ImageFont, Image
from state import GameStateEnum

# ──────────────────────────────────────────────
# 상수 & 색상 팔레트 (BGR 테마)
# ──────────────────────────────────────────────
COLOR_NEON_BLUE  = (255, 120, 50)   # 왼손 - 파란 계열
COLOR_NEON_GREEN = (80, 220, 80)    # 오른손 - 초록 계열
COLOR_GOLD       = (0, 215, 255)    # 최종 승리 골드
COLOR_RED        = (50, 50, 255)    # 경고 - 빨간색
COLOR_GRAY       = (180, 180, 180)  # 일반 회색
COLOR_DARK_GRAY  = (40, 40, 40)     # 게이지 배경용 어두운 회색
COLOR_WHITE      = (255, 255, 255)  # 흰색

# 손 연결선 및 랜드마크 매칭
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (0, 9), (9, 10), (10, 11), (11, 12),
    (0, 13), (13, 14), (14, 15), (15, 16),
    (0, 17), (17, 18), (18, 19), (19, 20),
    (5, 9), (9, 13), (13, 17),
]

# ──────────────────────────────────────────────
# 프리텐다드 및 이모지 폰트 패스 설정
# ──────────────────────────────────────────────
# 프로젝트 루트 실행 및 rock_paper_scissors 디렉토리 내 실행 둘 다 유연하게 감지할 수 있도록 설계
KR_FONT_PATHS = [
    "fonts/Pretendard-Regular.ttf",
    "rock_paper_scissors/fonts/Pretendard-Regular.ttf",
    "C:/Windows/Fonts/malgun.ttf",
]

KR_BOLD_FONT_PATHS = [
    "fonts/Pretendard-Bold.ttf",
    "rock_paper_scissors/fonts/Pretendard-Bold.ttf",
    "C:/Windows/Fonts/malgun.ttf",
]

EMOJI_FONT_PATH = "C:/Windows/Fonts/seguiemj.ttf" # Windows 이모지 전용 폰트

_font_cache = {}
_emoji_font_cache = {}

def get_kr_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """크기 및 스타일별 프리텐다드/한글 폰트 반환 (캐싱)."""
    key = f"kr_{size}_{'bold' if bold else 'reg'}"
    if key not in _font_cache:
        paths = KR_BOLD_FONT_PATHS if bold else KR_FONT_PATHS
        for path in paths:
            # 윈도우 환경 절대 경로 검사
            if os.path.exists(path):
                try:
                    _font_cache[key] = ImageFont.truetype(path, size)
                    break
                except OSError:
                    continue
        else:
            _font_cache[key] = ImageFont.load_default()
    return _font_cache[key]

def get_emoji_font(size: int) -> ImageFont.FreeTypeFont:
    """크기별 이모지 폰트 반환 (캐싱)."""
    key = f"emoji_{size}"
    if key not in _emoji_font_cache:
        if os.path.exists(EMOJI_FONT_PATH):
            try:
                _emoji_font_cache[key] = ImageFont.truetype(EMOJI_FONT_PATH, size)
            except OSError:
                _emoji_font_cache[key] = get_kr_font(size)
        else:
            _emoji_font_cache[key] = get_kr_font(size)
    return _emoji_font_cache[key]

# ──────────────────────────────────────────────
# 파티클 시뮬레이터 (우승 폭죽 효과)
# ──────────────────────────────────────────────
class Particle:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        angle = random.uniform(0, 2 * math.pi)
        speed = random.uniform(3, 10)
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed - random.uniform(2, 5)
        self.life = 1.0
        self.decay = random.uniform(0.015, 0.035)
        self.color = (random.randint(50, 255), random.randint(150, 255), random.randint(200, 255))
        self.size = random.randint(4, 9)

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.vy += 0.15
        self.life -= self.decay

# ──────────────────────────────────────────────
# 최적화된 스튜디오 렌더러
# ──────────────────────────────────────────────
class StudioRenderer:
    def __init__(self):
        self.particles = []
        self.pil_img = None
        self.draw = None

    def start_pil_draw(self, frame: np.ndarray) -> None:
        """OpenCV 프레임을 PIL 이미지로 변환하여 드로잉 컨텍스트 시작."""
        self.pil_img = Image.fromarray(frame[..., ::-1])
        self.draw = ImageDraw.Draw(self.pil_img)

    def end_pil_draw(self, frame: np.ndarray) -> None:
        """PIL 드로잉을 마치고 OpenCV 프레임으로 최종 복원."""
        if self.pil_img is not None:
            frame[...] = np.array(self.pil_img)[..., ::-1]
            self.pil_img = None
            self.draw = None

    def draw_text_pil(
        self,
        text: str,
        pos: tuple[int, int],
        font_size: int = 24,
        color: tuple[int, int, int] = (255, 255, 255),
        bold: bool = False,
        anchor: str = "la",
        is_emoji: bool = False
    ) -> None:
        """PIL 컨텍스트 위에 텍스트/이모지 렌더링. start_pil_draw() 이후 호출 가능."""
        if self.draw is None:
            return

        # 프리텐다드 전용 볼드 폰트를 사용할 경우, 자체 볼드 렌더링 수행
        font = get_emoji_font(font_size) if is_emoji else get_kr_font(font_size, bold=bold)
        rgb_color = (color[2], color[1], color[0])  # BGR → RGB

        draw_pos = pos
        if anchor == "mm":
            try:
                bbox = self.draw.textbbox((0, 0), text, font=font)
                w = bbox[2] - bbox[0]
                h = bbox[3] - bbox[1]
            except AttributeError:
                w, h = self.draw.textsize(text, font=font)
            draw_pos = (pos[0] - w // 2, pos[1] - h // 2)

        # 폰트 자체의 bold 스타일을 사용하되, 폰트 파일이 fallback되어 bold가 없는 경우에만 오프셋으로 굵기 모사
        if bold and not isinstance(font, ImageFont.FreeTypeFont):
            for dx, dy in ((-1, -1), (1, 1), (-1, 1), (1, -1), (-1, 0), (1, 0), (0, -1), (0, 1)):
                self.draw.text((draw_pos[0] + dx, draw_pos[1] + dy), text, font=font, fill=rgb_color)
        
        self.draw.text(draw_pos, text, font=font, fill=rgb_color)

    def draw_transparent_rect(self, frame, pt1, pt2, color, alpha) -> None:
        """반투명 사각형 오버레이 그리기."""
        overlay = frame.copy()
        cv2.rectangle(overlay, pt1, pt2, color, -1, cv2.LINE_AA)
        cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)

    def draw_transparent_circle(self, frame, center, radius, color, alpha) -> None:
        """반투명 원형 오버레이 그리기."""
        overlay = frame.copy()
        cv2.circle(overlay, center, radius, color, -1, cv2.LINE_AA)
        cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)

    def draw_game_scene(self, frame: np.ndarray, game_state, inference_result, 
                        left_probs: dict, right_probs: dict, 
                        display_left_ges: str, display_right_ges: str,
                        current_left_gesture: str, current_right_gesture: str) -> None:
        """카메라 프레임 위에 모든 도형(OpenCV)과 텍스트(PIL)를 1회 컨텍스트 변환으로 렌더링."""
        h, w = frame.shape[:2]
        center_x, center_y = w // 2, h // 2

        # ──────────────────────────────────────────────
        # 1. OpenCV 기하학적 도형 및 오버레이 그리기 (NumPy/OpenCV로 매우 고속 작동)
        # ──────────────────────────────────────────────

        # A. 중앙 VS 분할선 및 엠블럼 원형
        if game_state.state != GameStateEnum.GAME_OVER:
            for y_line in range(110, 680, 15):
                cv2.circle(frame, (center_x, y_line), 2, (180, 180, 180), -1, cv2.LINE_AA)
            self.draw_transparent_circle(frame, (center_x, center_y), 32, (30, 30, 30), 0.8)
            cv2.circle(frame, (center_x, center_y), 32, COLOR_WHITE, 1, cv2.LINE_AA)

        # B. 게임 대시보드 판넬 배경 (상단 스코어보드)
        if game_state.state != GameStateEnum.GAME_OVER:
            self.draw_transparent_rect(frame, (40, 15), (w - 40, 95), (20, 20, 20), 0.7)
            cv2.rectangle(frame, (40, 15), (w - 40, 95), (100, 100, 100), 1, cv2.LINE_AA)

            # 왼손 점수 (Progress bar segments)
            left_score_x = 100
            for i in range(5):
                x = left_score_x + i * 30
                color = COLOR_NEON_BLUE if i < game_state.left_score else COLOR_DARK_GRAY
                cv2.rectangle(frame, (x, 58), (x + 22, 75), color, -1, cv2.LINE_AA)
                cv2.rectangle(frame, (x, 58), (x + 22, 75), (120, 120, 120), 1, cv2.LINE_AA)

            # 오른손 점수
            right_score_x = w - 240
            for i in range(5):
                x = right_score_x + i * 30
                color = COLOR_NEON_GREEN if i < game_state.right_score else COLOR_DARK_GRAY
                cv2.rectangle(frame, (x, 58), (x + 22, 75), color, -1, cv2.LINE_AA)
                cv2.rectangle(frame, (x, 58), (x + 22, 75), (120, 120, 120), 1, cv2.LINE_AA)

        # C. 하단 히스토리 스트립 배경
        if game_state.state != GameStateEnum.GAME_OVER:
            strip_y = 695
            self.draw_transparent_rect(frame, (40, strip_y - 12), (w - 40, strip_y + 18), (15, 15, 15), 0.8)
            cv2.rectangle(frame, (40, strip_y - 12), (w - 40, strip_y + 18), (60, 60, 60), 1, cv2.LINE_AA)

        # D. 실시간 확률 바 차트 판넬 & 게이지 그리기
        if game_state.state != GameStateEnum.GAME_OVER:
            def draw_bars(probs, origin_x, color):
                self.draw_transparent_rect(frame, (origin_x - 15, 545), (origin_x + 380, 675), (20, 20, 20), 0.6)
                cv2.rectangle(frame, (origin_x - 15, 545), (origin_x + 380, 675), (80, 80, 80), 1, cv2.LINE_AA)
                
                order = ["바위", "가위", "보"]
                for idx, name in enumerate(order):
                    val = probs.get(name, 0.0)
                    y = 560 + idx * 36
                    bar_x = origin_x + 85
                    cv2.rectangle(frame, (bar_x, y + 2), (bar_x + 200, y + 18), COLOR_DARK_GRAY, -1, cv2.LINE_AA)
                    fill_w = int(val * 200)
                    if fill_w > 0:
                        cv2.rectangle(frame, (bar_x, y + 2), (bar_x + fill_w, y + 18), color, -1, cv2.LINE_AA)
                    cv2.rectangle(frame, (bar_x, y + 2), (bar_x + 200, y + 18), (100, 100, 100), 1, cv2.LINE_AA)

            draw_bars(left_probs, 70, COLOR_NEON_BLUE)
            draw_bars(right_probs, w - 430, COLOR_NEON_GREEN)

        # E. 양측 대형 이모지 서클 카드 배경
        if game_state.state != GameStateEnum.GAME_OVER:
            lx, ly = 75, 330
            self.draw_transparent_circle(frame, (lx, ly), 45, (30, 30, 30), 0.8)
            cv2.circle(frame, (lx, ly), 45, COLOR_NEON_BLUE, 2, cv2.LINE_AA)

            rx, ry = w - 75, 330
            self.draw_transparent_circle(frame, (rx, ry), 45, (30, 30, 30), 0.8)
            cv2.circle(frame, (rx, ry), 45, COLOR_NEON_GREEN, 2, cv2.LINE_AA)

        # F. WAITING 상태 가이드 원 실루엣
        if game_state.state == GameStateEnum.WAITING:
            self.draw_transparent_circle(frame, (300, center_y + 20), 80, (200, 100, 50), 0.15)
            cv2.circle(frame, (300, center_y + 20), 80, COLOR_NEON_BLUE, 2, cv2.LINE_AA)
            self.draw_transparent_circle(frame, (w - 300, center_y + 20), 80, (50, 200, 50), 0.15)
            cv2.circle(frame, (w - 300, center_y + 20), 80, COLOR_NEON_GREEN, 2, cv2.LINE_AA)

        # G. RESULT 상태 좌우 세로 스플릿 반투명 오버레이
        if game_state.state == GameStateEnum.RESULT:
            winner = game_state.round_winner
            left_ges = game_state.final_left_gesture
            right_ges = game_state.final_right_gesture

            if winner == "left":
                self.draw_transparent_rect(frame, (0, 110), (w // 2, 680), COLOR_NEON_BLUE, 0.2)
            elif winner == "right":
                self.draw_transparent_rect(frame, (w // 2, 110), (w, 680), COLOR_NEON_GREEN, 0.2)
            else:
                self.draw_transparent_rect(frame, (0, 110), (w, 680), (100, 100, 100), 0.15)

            # 결과 알림 띠 배경
            self.draw_transparent_rect(frame, (0, center_y - 50), (w, center_y + 50), (10, 10, 10), 0.8)
            cv2.rectangle(frame, (0, center_y - 50), (w, center_y + 50), (120, 120, 120), 1, cv2.LINE_AA)

            # 결과 보더 플래시
            border_alpha = max(0.0, 1.0 - (game_state.state_timer / 0.5))
            if border_alpha > 0:
                border_color = COLOR_NEON_BLUE if winner == "left" else (COLOR_NEON_GREEN if winner == "right" else COLOR_GRAY)
                cv2.rectangle(frame, (0, 0), (w, h), border_color, int(15 * border_alpha), cv2.LINE_AA)

        # H. 손 관절 랜드마크 선 렌더링 (OpenCV)
        self.draw_hand_landmarks(frame, inference_result, game_state)

        # I. 손 유실 경고창 배경
        if game_state.show_lost_warning:
            self.draw_transparent_rect(frame, (center_x - 300, center_y - 50), (center_x + 300, center_y + 50), COLOR_RED, 0.8)
            cv2.rectangle(frame, (center_x - 300, center_y - 50), (center_x + 300, center_y + 50), COLOR_WHITE, 2, cv2.LINE_AA)

        # J. GAME_OVER 최종 오버레이 및 파티클 그리기
        if game_state.state == GameStateEnum.GAME_OVER:
            self.draw_transparent_rect(frame, (0, 0), (w, h), (15, 15, 15), 0.85)
            self.update_and_draw_particles(frame, center_x, center_y)

            # 챔피언 박스
            champion_color = COLOR_NEON_BLUE if game_state.left_score >= 5 else COLOR_NEON_GREEN
            self.draw_transparent_rect(frame, (center_x - 380, center_y - 65), (center_x + 380, center_y + 15), (30, 30, 30), 0.7)
            cv2.rectangle(frame, (center_x - 380, center_y - 65), (center_x + 380, center_y + 15), champion_color, 2, cv2.LINE_AA)

        # ──────────────────────────────────────────────
        # 2. PIL 텍스트 및 이모지 고속 렌더링 시작 (단 1회 변환)
        # ──────────────────────────────────────────────
        self.start_pil_draw(frame)

        # A. 중앙 VS 텍스트 (위아래 쏠림 미세 조정 y-1 보정)
        if game_state.state != GameStateEnum.GAME_OVER:
            self.draw_text_pil("VS", (center_x, center_y - 1), font_size=24, color=COLOR_WHITE, bold=True, anchor="mm")

        # B. 상단 스코어보드 텍스트 및 라운드 표시 (수직 정렬을 위해 y좌표 30->32, 38->35, 68->65 보정)
        if game_state.state != GameStateEnum.GAME_OVER:
            self.draw_text_pil("왼손 (LEFT)", (100, 32), font_size=18, color=COLOR_NEON_BLUE, bold=True)
            self.draw_text_pil("오른손 (RIGHT)", (w - 240 + 35, 32), font_size=18, color=COLOR_NEON_GREEN, bold=True)
            
            round_txt = f"ROUND {game_state.round_count}"
            self.draw_text_pil(round_txt, (center_x, 35), font_size=22, color=COLOR_GOLD, bold=True, anchor="mm")
            
            ties = sum(1 for hm in game_state.round_history if hm["winner"] == "tie")
            self.draw_text_pil(f"무승부: {ties}회", (center_x, 65), font_size=16, color=COLOR_GRAY, anchor="mm")

            # 하단 최근 5게임 이력 텍스트 (y=strip_y+1 보정)
            self.draw_text_pil("최근 이력:", (70, strip_y + 1), font_size=15, color=COLOR_GRAY)
            for idx, item in enumerate(game_state.round_history):
                r_num = item["round"]
                winner = item["winner"]
                l_ges = item["left"]
                r_ges = item["right"]

                if winner == "left":
                    w_color, w_txt = COLOR_NEON_BLUE, "왼손 승"
                elif winner == "right":
                    w_color, w_txt = COLOR_NEON_GREEN, "오른손 승"
                else:
                    w_color, w_txt = COLOR_GRAY, "무승부"

                display_str = f"{r_num}R: {w_txt}({l_ges} vs {r_ges})"
                self.draw_text_pil(display_str, (180 + idx * 210, strip_y + 1), font_size=15, color=w_color)

        # C. 실시간 확률 바 차트의 이모지 및 라벨 텍스트 (수직 정렬 y+2 보정, 이모지는 y-2 보정)
        if game_state.state != GameStateEnum.GAME_OVER:
            def draw_bar_text(probs, origin_x):
                order = [("바위", "✊"), ("가위", "✌️"), ("보", "✋")]
                for idx, (name, icon) in enumerate(order):
                    val = probs.get(name, 0.0)
                    y = 560 + idx * 36
                    
                    # 이모지 폰트 높이 여백 보정 (y-2로 위로 치우치는 경향 방지)
                    self.draw_text_pil(icon, (origin_x, y - 2), font_size=18, color=COLOR_WHITE, is_emoji=True)
                    # 텍스트 라벨 (y+2로 게이지 바 수직 중심에 맞춤)
                    self.draw_text_pil(name, (origin_x + 25, y + 2), font_size=16, color=COLOR_WHITE)
                    # 퍼센트 텍스트 (y+2로 게이지 바 수직 중심에 맞춤)
                    self.draw_text_pil(f"{int(val * 100)}%", (origin_x + 300, y + 2), font_size=16, color=COLOR_WHITE)

            draw_bar_text(left_probs, 70)
            draw_bar_text(right_probs, w - 430)

        # D. 양측 대형 이모지 렌더링
        # Segoe UI Emoji 폰트의 글리프 세로 여백 때문에 중심에서 위로 올라가는 쏠림을 ly+6 오프셋으로 수직 중심 정렬
        if game_state.state != GameStateEnum.GAME_OVER:
            emoji_map = {"바위": "✊", "가위": "✌", "보": "✋", "???": "❓"}
            
            lx, ly = 75, 330
            left_emoji = emoji_map.get(display_left_ges, "❓")
            # 가위 이모지(✌)는 오른쪽으로 +5px 수평 치우침 오프셋 보정
            lx_offset = 5 if left_emoji == "✌" else 0
            self.draw_text_pil(left_emoji, (lx + lx_offset, ly + 6), font_size=40, color=COLOR_WHITE, anchor="mm", is_emoji=True)

            rx, ry = w - 75, 330
            right_emoji = emoji_map.get(display_right_ges, "❓")
            rx_offset = 5 if right_emoji == "✌" else 0
            self.draw_text_pil(right_emoji, (rx + rx_offset, ry + 6), font_size=40, color=COLOR_WHITE, anchor="mm", is_emoji=True)

        # E. 손 가이드라인 및 Floating 가이드 텍스트 (WAITING 상태)
        if game_state.state == GameStateEnum.WAITING:
            bounce_y = int(math.sin(time.time() * 3) * 12)
            self.draw_text_pil("양손을 카메라 앞에 올려주세요!", (center_x, center_y - 20 + bounce_y), 
                               font_size=32, color=COLOR_WHITE, bold=True, anchor="mm")
            # Pretendard 수직 쏠림 보정을 위해 y+1 추가
            self.draw_text_pil("왼 손", (300, center_y + 21), font_size=22, color=COLOR_NEON_BLUE, bold=True, anchor="mm")
            self.draw_text_pil("오 른 손", (w - 300, center_y + 21), font_size=22, color=COLOR_NEON_GREEN, bold=True, anchor="mm")

        # F. 카운트다운 펄스 텍스트 (COUNTDOWN 상태)
        elif game_state.state == GameStateEnum.COUNTDOWN:
            num = game_state.countdown_num
            t_fraction = game_state.state_timer % 1.0
            if num == "GO!":
                t_fraction = min(1.0, game_state.state_timer / 0.3)
            
            scale = 1.6 - (0.6 * t_fraction)
            f_size = int(80 * scale)
            color = COLOR_GOLD if num == "GO!" else COLOR_WHITE
            
            self.draw_text_pil(num, (center_x + 4, center_y + 4), font_size=f_size, color=(10, 10, 10), bold=True, anchor="mm", is_emoji=False)
            self.draw_text_pil(num, (center_x, center_y), font_size=f_size, color=color, bold=True, anchor="mm", is_emoji=False)

        # G. 결과 알림 배너 텍스트 (RESULT 상태)
        elif game_state.state == GameStateEnum.RESULT:
            winner = game_state.round_winner
            left_ges = game_state.final_left_gesture
            right_ges = game_state.final_right_gesture

            if winner == "left":
                result_txt = "왼손 라운드 승리!"
                txt_color = COLOR_NEON_BLUE
            elif winner == "right":
                result_txt = "오른손 라운드 승리!"
                txt_color = COLOR_NEON_GREEN
            else:
                if left_ges == "???" or right_ges == "???":
                    result_txt = "판정 불가! 다시 대결"
                else:
                    result_txt = "무승부 (TIE)"
                txt_color = COLOR_GRAY

            # 디테일 매치 텍스트와 메인 결과 텍스트의 간격을 세련되게 조정 (y-18, y+22)
            detail_txt = f"{left_ges}  vs  {right_ges}"
            self.draw_text_pil(detail_txt, (center_x, center_y - 18), font_size=20, color=COLOR_WHITE, anchor="mm")
            self.draw_text_pil(result_txt, (center_x, center_y + 22), font_size=32, color=txt_color, bold=True, anchor="mm")

        # H. 손가락 위의 👑 WIN! 이펙트 텍스트 렌더링 (RESULT 상태)
        # 겹침 방지를 위해 min_y_px - 30 -> min_y_px - 35로 상단 마진 확보
        if game_state.state == GameStateEnum.RESULT:
            winner = game_state.round_winner
            hand_count = len(inference_result.hand_landmarks)
            for i, (lms, handedness_list) in enumerate(
                zip(inference_result.hand_landmarks, inference_result.handedness)
            ):
                hand_label = handedness_list[0].category_name
                is_right_hand = (hand_label == "Left")
                if (winner == "left" and not is_right_hand) or (winner == "right" and is_right_hand):
                    min_y_px = min(int(lm.y * h) for lm in lms)
                    mean_x_px = int(sum(lm.x * w for lm in lms) / 21)
                    bounce_y = int(math.sin(time.time() * 8) * 8)
                    self.draw_text_pil("👑 WIN!", (mean_x_px, min_y_px - 35 + bounce_y), 
                                       font_size=24, color=COLOR_GOLD, bold=True, anchor="mm", is_emoji=False)

        if game_state.show_lost_warning:
            self.draw_text_pil("⚠️ 손을 놓쳤습니다! 양손을 다시 올려주세요.", 
                               (center_x, center_y), font_size=22, color=COLOR_WHITE, bold=True, anchor="mm", is_emoji=False)

        if game_state.state == GameStateEnum.GAME_OVER:
            champion = "왼손 (LEFT)" if game_state.left_score >= 5 else "오른손 (RIGHT)"
            champion_color = COLOR_NEON_BLUE if game_state.left_score >= 5 else COLOR_NEON_GREEN
            
            self.draw_text_pil("👑 CHAMPION DECLARED 👑", (center_x, center_y - 120), font_size=26, color=COLOR_GOLD, bold=True, anchor="mm", is_emoji=False)
            
            title_txt = f"최종 승리: {champion}"
            self.draw_text_pil(title_txt, (center_x, center_y - 25), font_size=38, color=champion_color, bold=True, anchor="mm")

            # 깜빡이는 재시작 액션 가이드 (수직 정렬 보정 y+102)
            pulse_alpha = 0.6 + 0.4 * math.sin(time.time() * 5)
            text_color = (int(255 * pulse_alpha), int(255 * pulse_alpha), int(255 * pulse_alpha))
            self.draw_text_pil("[ R ] 키를 누르면 게임을 다시 시작합니다 (점수 초기화)", 
                               (center_x, center_y + 102), font_size=20, color=text_color, bold=True, anchor="mm")
            
            score_info = f"최종 스코어  {game_state.left_score} : {game_state.right_score}"
            self.draw_text_pil(score_info, (center_x, center_y + 152), font_size=18, color=COLOR_GRAY, anchor="mm")

        # ──────────────────────────────────────────────
        # 3. PIL 렌더링 최종 완료 (OpenCV 프레임 변환 후 컨텍스트 파괴)
        # ──────────────────────────────────────────────
        self.end_pil_draw(frame)

    def draw_hand_landmarks(self, frame, results, game_state) -> None:
        """OpenCV를 이용한 초고속 손 관절선 및 점 렌더링."""
        h, w = frame.shape[:2]
        hand_count = len(results.hand_landmarks)

        for i, (lms, handedness_list) in enumerate(
            zip(results.hand_landmarks, results.handedness)
        ):
            hand_label = handedness_list[0].category_name
            is_right_hand = (hand_label == "Left")
            
            # 색상 및 두께 결정 (승자 강조 / 패자 디밍)
            base_color = COLOR_NEON_GREEN if is_right_hand else COLOR_NEON_BLUE
            line_thickness = 2
            draw_joints = True

            if game_state.state == GameStateEnum.RESULT:
                winner = game_state.round_winner
                if winner == "left":
                    if is_right_hand:  # 패자
                        base_color = (80, 80, 80)
                        line_thickness = 1
                        draw_joints = False
                    else:  # 승자
                        line_thickness = 4
                elif winner == "right":
                    if not is_right_hand:  # 패자
                        base_color = (80, 80, 80)
                        line_thickness = 1
                        draw_joints = False
                    else:  # 승자
                        line_thickness = 4

            # 관절 연결선 그리기
            for a, b in HAND_CONNECTIONS:
                pa = int(lms[a].x * w), int(lms[a].y * h)
                pb = int(lms[b].x * w), int(lms[b].y * h)
                cv2.line(frame, pa, pb, base_color, line_thickness, cv2.LINE_AA)

            # 관절 구체 점 그리기
            if draw_joints:
                TIP_IDS = {4, 8, 12, 16, 20}
                for idx, lm in enumerate(lms):
                    px = int(lm.x * w), int(lm.y * h)
                    if idx in TIP_IDS:
                        cv2.circle(frame, px, 7, COLOR_WHITE, -1, cv2.LINE_AA)
                        cv2.circle(frame, px, 7, base_color, 2, cv2.LINE_AA)
                    elif idx == 0:
                        cv2.circle(frame, px, 9, base_color, -1, cv2.LINE_AA)
                    else:
                        cv2.circle(frame, px, 4, COLOR_GRAY, -1, cv2.LINE_AA)

    def update_and_draw_particles(self, frame, center_x, center_y) -> None:
        """파티클 업데이트 및 OpenCV 고속 렌더링."""
        if len(self.particles) < 80 and random.random() < 0.3:
            for _ in range(10):
                self.particles.append(Particle(center_x + random.randint(-120, 120), center_y - 120))

        for p in self.particles[:]:
            p.update()
            if p.life <= 0:
                self.particles.remove(p)
                continue
            color_with_alpha = (
                int(p.color[0] * p.life),
                int(p.color[1] * p.life),
                int(p.color[2] * p.life)
            )
            cv2.circle(frame, (int(p.x), int(p.y)), int(p.size * p.life + 1), color_with_alpha, -1, cv2.LINE_AA)

    def draw_reset_flash(self, frame, alpha: float) -> None:
        """재시작 백색 플래시 연출."""
        if alpha <= 0:
            return
        h, w = frame.shape[:2]
        self.draw_transparent_rect(frame, (0, 0), (w, h), COLOR_WHITE, alpha)
