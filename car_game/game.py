# /// script
# requires-python = ">=3.13"
# dependencies = [
#   "mediapipe>=0.10.0",
#   "opencv-contrib-python>=4.10.0",
#   "numpy>=2.0.0",
#   "pillow>=10.0.0",
#   "pygame>=2.5.0",
# ]
# ///
r"""🏎️ CV 기반 가상 핸들 종스크롤 드라이빙 게임 (Desktop Pygame Version)

실행 방법:
    uv run car_game/game.py

조작 키:
    q / ESC  — 게임 종료
    r        — 게임 리셋 (HP 및 점수 초기화 후 WAITING 복귀)
    s        — 현재 화면 스크린샷 저장 (output/ 폴더)
"""

import sys
import os
import time
import math
import random
import numpy as np
import cv2
import pygame
from pathlib import Path

# Windows 한글 깨짐 강제 방지
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# 로컬 모듈 로딩
from cv_input import VirtualSteeringEngine
from sfx import SFXManager

# ──────────────────────────────────────────────
# 경로 설정
# ──────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
MODEL_PATH = ROOT / "data" / "models" / "mediapipe" / "hand_landmarker.task"
FONT_BOLD_PATH = ROOT / "rock_paper_scissors" / "fonts" / "Pretendard-Bold.ttf"
FONT_REG_PATH = ROOT / "rock_paper_scissors" / "fonts" / "Pretendard-Regular.ttf"
OUTPUT_DIR = ROOT / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

# ──────────────────────────────────────────────
# 색상 상수 (BGR 테마 오버레이 & Pygame RGB 테마)
# ──────────────────────────────────────────────
# Pygame용 RGB 컬러
COLOR_RGB_NEON_BLUE  = (0, 240, 255)
COLOR_RGB_NEON_GREEN = (80, 255, 80)
COLOR_RGB_NEON_PINK  = (255, 51, 153)
COLOR_RGB_GOLD       = (255, 215, 0)
COLOR_RGB_RED        = (255, 50, 50)
COLOR_RGB_WHITE      = (255, 255, 255)
COLOR_RGB_DARK_BG    = (13, 15, 22)
COLOR_RGB_PANEL_BG   = (22, 26, 33)
COLOR_RGB_ROAD       = (27, 29, 34)
COLOR_RGB_GRASS      = (12, 40, 16)
COLOR_RGB_DARK_GRAY  = (40, 40, 40)
COLOR_RGB_GRAY       = (180, 180, 180)

# OpenCV용 BGR 컬러 (PiP 렌더링용)
COLOR_BGR_NEON_BLUE  = (255, 240, 0)
COLOR_BGR_NEON_GREEN = (80, 255, 80)
COLOR_BGR_NEON_PINK  = (153, 51, 255)
COLOR_BGR_GOLD       = (0, 215, 255)
COLOR_BGR_RED        = (50, 50, 255)
COLOR_BGR_WHITE      = (255, 255, 255)

# 적 차량 랜덤 색상 팔레트 (네온 계열)
ENEMY_COLOR_PALETTE = [
    (255,  51, 153),  # 네온 핑크
    (255, 110,   0),  # 네온 오렌지
    (190,  50, 255),  # 네온 퍼플
    (255, 210,   0),  # 네온 옐로우
    ( 50, 230, 180),  # 네온 민트
    (255,  70,  70),  # 네온 레드
    (  0, 200, 255),  # 네온 시안
]

# ──────────────────────────────────────────────
# 게임 상태 정의
# ──────────────────────────────────────────────
class GameStateEnum:
    WAITING = 0
    COUNTDOWN = 1
    PLAYING = 2
    GAME_OVER = 3
    PAUSED = 4

class NeonDriverGame:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("🏎️ CV Neon Virtual Driver (Desktop)")
        self.screen_width = 1000
        self.screen_height = 800
        self.screen = pygame.display.set_mode((self.screen_width, self.screen_height))
        self.clock = pygame.time.Clock()

        # 폰트 로드 (Pretendard 최우선)
        self.font_title = self._load_font(FONT_BOLD_PATH, 55, sys_font="Arial")
        self.font_subtitle = self._load_font(FONT_REG_PATH, 16, sys_font="Arial")
        self.font_hud_title = self._load_font(FONT_BOLD_PATH, 20, sys_font="Arial")
        self.font_hud_val = self._load_font(FONT_BOLD_PATH, 28, sys_font="Arial")
        self.font_hud_unit = self._load_font(FONT_REG_PATH, 12, sys_font="Arial")
        self.font_badge = self._load_font(FONT_BOLD_PATH, 11, sys_font="Arial")

        # 비전 입력 엔진 및 SFX 로딩
        self.steering_engine = VirtualSteeringEngine(str(MODEL_PATH))
        self.sfx_mgr = SFXManager()

        # 게임 상태 변수
        self.state = GameStateEnum.WAITING
        self.score = 0
        self.hp = 100.0
        self.speed = 0.0
        self.target_speed = 120.0
        self.level = 1
        self.state_timer = 0.0
        self.countdown_num = "3"

        # 입력 모드 변수
        self.input_mode = "CAMERA"
        self.kb_active = False

        # 플레이어 차량
        self.player_x = 500.0
        self.player_y = 640
        self.car_width = 40
        self.car_height = 70

        # 도로 및 장애물 컬렉션
        self.road_curve_offset = 0.0
        self.road_points = []
        self.enemies = []
        self.items = []       # 회복 아이템 콜렉션
        self.decor = []
        self.grass_particles = []

        # 시각적 이펙트 제어
        self.camera_shake = 0.0
        self.flash_red_alpha = 0.0
        self.flash_green_alpha = 0.0  # 아이템 회복 연듉 초록 플래시
        self.last_collision_time = 0.0
        self.off_road_warning_cooldown = 0
        self.restart_flash_alpha = 0.0

        # 백그라운드 스레드 가동
        self.steering_engine.start()

    def _load_font(self, path: Path, size: int, sys_font: str = "Arial") -> pygame.font.Font:
        if path.exists():
            try:
                return pygame.font.Font(str(path), size)
            except Exception:
                pass
        # 한글 지원 Windows 시스템 폰트 우선 탐색
        for korean_font in ["malgungothic", "gulim", "dotum", "batang", "nanumgothic"]:
            try:
                f = pygame.font.SysFont(korean_font, size)
                if f is not None:
                    return f
            except Exception:
                pass
        return pygame.font.SysFont(sys_font, size)

    def get_theme_colors(self):
        theme_idx = ((self.level - 1) // 2) % 3
        if theme_idx == 0:
            return {"bg": COLOR_RGB_GRASS, "road": COLOR_RGB_ROAD, "name": "countryside"}
        elif theme_idx == 1:
            return {"bg": (15, 15, 25), "road": (35, 35, 45), "name": "city"}
        else:
            return {"bg": (35, 40, 50), "road": (50, 55, 60), "name": "mountain"}

    def reset_game(self):
        self.state = GameStateEnum.WAITING
        self.hp = 100.0
        self.score = 0
        self.speed = 0.0
        self.target_speed = 120.0
        self.level = 1
        self.road_curve_offset = 0.0
        self.road_points = []
        self.enemies.clear()
        self.items.clear()
        self.decor.clear()
        self.grass_particles.clear()
        self.restart_flash_alpha = 255.0
        self.kb_active = False
        self.grass_particles.clear()
        self.state_timer = 0.0
        self.sfx_mgr.play_reset()
        self.sfx_mgr.stop_engine()
        self.restart_flash_alpha = 1.0  # 리셋 시 백색 번쩍임
        self.initialize_road()

    def initialize_road(self):
        self.road_points = []
        initial_width = 320
        # 화면 맨 아래부터 위쪽 여유분까지
        for y in range(900, -110, -10):
            self.road_points.append({
                "y": y,
                "center": 500.0,
                "width": initial_width
            })

    def run(self):
        self.initialize_road()
        running = True
        
        while running:
            dt = self.clock.tick(60) / 1000.0 # 60 FPS 제어 및 경과시간(dt) 획득
            
            # 피격 효과 감쇠
            if self.camera_shake > 0: self.camera_shake -= 0.6
            if self.flash_red_alpha > 0:   self.flash_red_alpha   -= 0.04
            if self.flash_green_alpha > 0: self.flash_green_alpha -= 0.04
            if self.off_road_warning_cooldown > 0: self.off_road_warning_cooldown -= 1
            if self.restart_flash_alpha > 0: self.restart_flash_alpha -= 0.08

            # 1. 키보드 이벤트 핸들링
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_q):
                        running = False
                    elif event.key == pygame.K_r:
                        self.reset_game()
                    elif event.key == pygame.K_s:
                        self.save_screenshot()
                    elif event.key == pygame.K_m:
                        self.input_mode = "KEYBOARD" if self.input_mode == "CAMERA" else "CAMERA"
                    elif event.key == pygame.K_SPACE and self.input_mode == "KEYBOARD":
                        if self.state in (GameStateEnum.WAITING, GameStateEnum.PAUSED):
                            self.kb_active = True
                        elif self.state == GameStateEnum.PLAYING:
                            self.kb_active = False

            # 2. 게임 상태 업데이트 연산
            self.update_game_physics(dt)

            # 3. 그래픽 렌더링
            self.draw_scene()

            pygame.display.flip()

        # 해제
        self.steering_engine.stop()
        self.sfx_mgr.stop_engine()
        pygame.quit()

    def update_game_physics(self, dt: float):
        # 1) 백그라운드 웹캠 조향 데이터 수급
        sd = self.steering_engine.get_steering_state()
        
        if self.input_mode == "KEYBOARD":
            keys = pygame.key.get_pressed()
            tgt_angle = 0.0
            if keys[pygame.K_LEFT]: tgt_angle = -45.0
            elif keys[pygame.K_RIGHT]: tgt_angle = 45.0
            
            if not hasattr(self, 'kb_angle'): self.kb_angle = 0.0
            self.kb_angle = self.kb_angle * 0.85 + tgt_angle * 0.15
            angle = self.kb_angle
            
            detected = self.kb_active
            left_fist = detected
            right_fist = detected
        else:
            detected = sd["detected"]
            angle = sd["angle"]
            left_fist = sd["left_fist"]
            right_fist = sd["right_fist"]

        # 2) 상태 머신 관리
        if self.state == GameStateEnum.WAITING:
            self.speed = 0.0
            self.sfx_mgr.stop_engine()
            # 양손이 모두 주먹 ✊ 상태로 감지되면 카운트다운 진입
            if detected and left_fist and right_fist:
                self.state = GameStateEnum.COUNTDOWN
                self.state_timer = 0.0
                self.countdown_num = "3"
                self.sfx_mgr.play_tick()

        elif self.state == GameStateEnum.COUNTDOWN:
            # 카운트다운 도중 손이 유실되면 다시 대기
            if not (detected and left_fist and right_fist):
                self.state = GameStateEnum.WAITING
                self.sfx_mgr.play_warning()
                return

            self.state_timer += dt
            if self.state_timer < 1.0:
                if self.countdown_num != "3":
                    self.countdown_num = "3"
                    self.sfx_mgr.play_tick()
            elif self.state_timer < 2.0:
                if self.countdown_num != "2":
                    self.countdown_num = "2"
                    self.sfx_mgr.play_tick()
            elif self.state_timer < 3.0:
                if self.countdown_num != "1":
                    self.countdown_num = "1"
                    self.sfx_mgr.play_tick()
            elif self.state_timer < 3.3:
                if self.countdown_num != "GO!":
                    self.countdown_num = "GO!"
                    self.sfx_mgr.play_go()
            else:
                # 카운트다운 완료 주행 시작
                self.state = GameStateEnum.PLAYING
                self.state_timer = 0.0

        elif self.state == GameStateEnum.PAUSED:
            if detected:
                self.state = GameStateEnum.COUNTDOWN
                self.state_timer = 0.0
                self.countdown_num = "3"
                self.sfx_mgr.play_tick()
            return

        elif self.state == GameStateEnum.PLAYING:
            if not detected: # 핸들이 인식되지 않으면 일시정지
                self.state = GameStateEnum.PAUSED
                self.sfx_mgr.stop_engine()
                return

            # 스코어 기반 레벨업 제어
            prev_level = self.level
            self.level = min(5, int(self.score / 800) + 1)
            if self.level > prev_level:
                self.sfx_mgr.play_win()

            # 플레이어 아래 도로 숄더 이탈 오프로드 체크
            closest_pt = self.get_road_point_at_y(self.player_y)
            half_w = closest_pt["width"] / 2.0
            is_off_road = abs(self.player_x - closest_pt["center"]) > half_w

            if is_off_road:
                self.target_speed = 60.0 # 잔디밭 60km 제한 감속
                self.hp = max(0.0, self.hp - 0.08) # 잔디밭 초당 미세 감점
                
                # 경고음
                if self.off_road_warning_cooldown == 0:
                    self.sfx_mgr.play_warning()
                    self.off_road_warning_cooldown = 20

                # 잔디 입자 튀김 생성
                if random.random() < 0.6:
                    self.grass_particles.append({
                        "x": self.player_x + random.uniform(-10.0, 10.0),
                        "y": float(self.player_y + 30),
                        "vx": random.uniform(-2.5, 2.5),
                        "vy": random.uniform(2.0, 5.0),
                        "life": 1.0,
                        "decay": 0.05
                    })
            else:
                # 일반 도로 크루즈 속도 보정 (최고 속도 하향 조정)
                self.target_speed = 80.0 + self.level * 15.0

            # 엔진 스위프 가속음 반영
            self.speed = self.speed * 0.95 + self.target_speed * 0.05
            self.sfx_mgr.set_engine_sound(self.speed / 250.0)

            # 주행 거리 증가
            self.score += round(self.speed * 0.015)

            # 가상 핸들 각도로 플레이어 이동
            if angle != 0:
                steer_factor = 0.15 + (self.speed / 250.0) * 0.15
                self.player_x += angle * steer_factor
            
            # 도로 밖 가두기 바운더리
            self.player_x = max(100.0, min(900.0, self.player_x))

            # 도로 아래로 스크롤
            scroll_step = int(self.speed * 0.06)
            self.road_curve_offset += self.speed * 0.00015

            for pt in self.road_points:
                pt["y"] += scroll_step

            # 화면 밖 숄더 정리
            self.road_points = [pt for pt in self.road_points if pt["y"] <= 900]

            # 화면 위쪽 무한 도로 굴곡 스폰
            curve_amp = 75.0 + self.level * 10.0
            curve_freq = 0.003 + self.level * 0.0007
            current_road_width = max(220, 330 - self.level * 16)

            while self.road_points and self.road_points[-1]["y"] > -100:
                last_pt = self.road_points[-1]
                new_y = last_pt["y"] - 10
                
                center = 500.0 + \
                    math.sin(self.road_curve_offset + new_y * curve_freq) * curve_amp + \
                    math.sin(self.road_curve_offset * 0.5 + new_y * 0.01) * (curve_amp * 0.3)
                
                self.road_points.append({
                    "y": new_y,
                    "center": center,
                    "width": current_road_width
                })

            # 오프로드 나무 데코레이션 스펙
            for d in self.decor:
                d["y"] += scroll_step
            self.decor = [d for d in self.decor if d["y"] <= 900]

            if len(self.decor) < 15 and random.random() < 0.12:
                top_road = self.road_points[-1]
                l_bound = top_road["center"] - top_road["width"]/2.0
                r_bound = top_road["center"] + top_road["width"]/2.0
                side = "left" if random.random() < 0.5 else "right"

                if side == "left":
                    spawn_x = random.uniform(20.0, l_bound - 50.0)
                else:
                    spawn_x = random.uniform(r_bound + 50.0, 980.0)

                theme = self.get_theme_colors()["name"]
                if theme == "city":
                    d_type = "building"
                    sz = random.uniform(60.0, 120.0)
                elif theme == "mountain":
                    d_type = "mountain_rock" if random.random() < 0.5 else "pine"
                    sz = random.uniform(30.0, 60.0)
                else:
                    d_type = "tree" if random.random() < 0.75 else "rock"
                    sz = random.uniform(25.0, 50.0)

                self.decor.append({
                    "x": spawn_x,
                    "y": -60.0,
                    "type": d_type,
                    "size": sz
                })

            # 회복 아이템 이동 (도로 커브 추종)
            for item in self.items:
                item["y"] += scroll_step
                road_pt = self.get_road_point_at_y(int(item["y"]))
                item["x"] = road_pt["center"] + item["road_offset"]
            self.items = [item for item in self.items if item["y"] <= 900]

            # 회복 아이템 스폰
            if len(self.items) < 3 and random.random() < 0.006:
                top_road = self.road_points[-1]
                half_w = top_road["width"] / 2.0
                offset = random.uniform(-0.7, 0.7) * (half_w - 22)
                self.items.append({
                    "x": top_road["center"] + offset,
                    "y": -60.0,
                    "road_offset": offset,
                    "heal_amount": 25,
                })

            # 회복 아이템 충돌 수집
            collected = []
            for item in self.items:
                dist = math.hypot(self.player_x - item["x"], self.player_y - item["y"])
                if dist < (self.car_width / 2 + 18):
                    self.hp = min(100.0, self.hp + item["heal_amount"])
                    self.sfx_mgr.play_heal()
                    self.flash_green_alpha = 0.55  # 회복 초록 플래시
                    collected.append(item)
            for item in collected:
                self.items.remove(item)

            # 장애물 차량 이동 및 스폰 (도로 커브 추종)
            for e in self.enemies:
                relative_speed = scroll_step - (e["speed"] * 0.05)
                e["y"] += relative_speed
                # 도로 커브에 맞춰 x 좌표 갱신
                road_pt = self.get_road_point_at_y(int(e["y"]))
                e["x"] = road_pt["center"] + e.get("road_offset", 0.0)
            self.enemies = [e for e in self.enemies if e["y"] <= 900]

            spawn_threshold = 0.01 + self.level * 0.006
            if len(self.enemies) < self.level and random.random() < spawn_threshold:
                top_road = self.road_points[-1]
                offset = random.uniform(-0.5, 0.5) * (top_road["width"] - 60)
                self.enemies.append({
                    "x": top_road["center"] + offset,
                    "y": -100.0,
                    "width": 38,
                    "height": 65,
                    "speed": 80.0 + random.uniform(0.0, 60.0),
                    "color": random.choice(ENEMY_COLOR_PALETTE),
                    "road_offset": offset,  # 도로 중심 기준 상대 오프셋
                })

            # 충돌 검사
            now = time.time()
            if now - self.last_collision_time > 1.0: # 1초 충돌 무적 프레임
                for e in self.enemies:
                    is_collide = \
                        self.player_x - self.car_width/2 < e["x"] + e["width"]/2 and \
                        self.player_x + self.car_width/2 > e["x"] - e["width"]/2 and \
                        self.player_y - self.car_height/2 < e["y"] + e["height"]/2 and \
                        self.player_y + self.car_height/2 > e["y"] - e["height"]/2

                    if is_collide:
                        self.hp = max(0.0, self.hp - 25.0)
                        self.last_collision_time = now
                        self.camera_shake = 15.0
                        self.flash_red_alpha = 0.7
                        self.sfx_mgr.play_crash()
                        e["y"] -= 120
                        e["speed"] = 0.0

            # 잔디 입자 업데이트
            for p in self.grass_particles:
                p["x"] += p["vx"]
                p["y"] += p["vy"]
                p["life"] -= p["decay"]
            self.grass_particles = [p for p in self.grass_particles if p["life"] > 0]

            # 게임 오버
            if self.hp <= 0.0:
                self.state = GameStateEnum.GAME_OVER
                self.sfx_mgr.play_game_over()
                self.sfx_mgr.stop_engine()

    def get_road_point_at_y(self, y_coord: int):
        closest = min(self.road_points, key=lambda pt: abs(pt["y"] - y_coord))
        return closest

    # ──────────────────────────────────────────────
    # 3. 렌더링 엔진 (Pygame 60FPS)
    # ──────────────────────────────────────────────
    def draw_scene(self):
        # 1) 카메라 쉐이크 변위
        shake_x = 0
        shake_y = 0
        if self.camera_shake > 0:
            shake_x = int(random.uniform(-0.5, 0.5) * self.camera_shake)
            shake_y = int(random.uniform(-0.5, 0.5) * self.camera_shake)

        # 쉐이크 전용 표면 렌더링
        theme_colors = self.get_theme_colors()
        game_surf = pygame.Surface((self.screen_width, self.screen_height))
        game_surf.fill(theme_colors["bg"])

        # A. 도로 그리기
        road_pts_left = []
        road_pts_right = []
        for pt in self.road_points:
            road_pts_left.append((pt["center"] - pt["width"]/2, pt["y"]))
            road_pts_right.append((pt["center"] + pt["width"]/2, pt["y"]))

        # 폴리곤 조립
        poly_points = road_pts_left + list(reversed(road_pts_right))
        if len(poly_points) >= 3:
            pygame.draw.polygon(game_surf, theme_colors["road"], poly_points)

        # 도로 사이드 숄더 네온 그리기
        if len(road_pts_left) >= 2:
            pygame.draw.lines(game_surf, COLOR_RGB_NEON_BLUE, False, road_pts_left, 4)
            pygame.draw.lines(game_surf, COLOR_RGB_NEON_GREEN, False, road_pts_right, 4)

        # 도로 중앙선 점선 드로잉
        if len(self.road_points) >= 2:
            center_pts = [(pt["center"], pt["y"]) for pt in self.road_points]
            # speed 비례 차선 스크롤 연동
            dash_offset = int(pygame.time.get_ticks() * (self.speed * 0.005)) % 10000
            self.draw_dashed_lines(game_surf, (150, 150, 150), center_pts, 3, dash_len=20, offset=dash_offset)

        # B. 테마별 오프로드 장식 (나무, 바위, 빌딩, 산 등)
        for d in self.decor:
            if d["type"] == "tree":
                # 삼각형 나무
                size = d["size"]
                pts = [
                    (d["x"], d["y"] - size),
                    (d["x"] - size/2, d["y"]),
                    (d["x"] + size/2, d["y"])
                ]
                pygame.draw.polygon(game_surf, (30, 94, 46), pts)
                pygame.draw.polygon(game_surf, COLOR_RGB_NEON_GREEN, pts, 2)
                # 나무 줄기
                pygame.draw.rect(game_surf, (74, 44, 17), (d["x"] - 3, d["y"], 6, int(size * 0.3)))
            elif d["type"] == "rock":
                # 돌
                pygame.draw.circle(game_surf, (51, 62, 72), (int(d["x"]), int(d["y"])), int(d["size"] * 0.45))
                pygame.draw.circle(game_surf, (128, 144, 160), (int(d["x"]), int(d["y"])), int(d["size"] * 0.45), 2)
            elif d["type"] == "building":
                # 도시 빌딩
                bw, bh = int(d["size"]), int(d["size"] * 2.5)
                bx, by = int(d["x"] - bw/2), int(d["y"] - bh)
                pygame.draw.rect(game_surf, (25, 25, 35), (bx, by, bw, bh))
                pygame.draw.rect(game_surf, COLOR_RGB_NEON_BLUE, (bx, by, bw, bh), 2)
                for wy in range(by + 10, by + bh - 10, 25):
                    for wx in range(bx + 10, bx + bw - 10, 20):
                        if (wx + wy) % 3 == 0:  # 랜더링 패턴 최적화
                            pygame.draw.rect(game_surf, (255, 255, 100), (wx, wy, 10, 15))
            elif d["type"] == "mountain_rock":
                # 산악 바위
                size = d["size"]
                pts = [(d["x"], d["y"] - size*1.5), (d["x"] - size, d["y"]), (d["x"] + size, d["y"])]
                pygame.draw.polygon(game_surf, (60, 50, 45), pts)
                pygame.draw.polygon(game_surf, (100, 90, 85), pts, 2)
                snow_pts = [(d["x"], d["y"] - size*1.5), (d["x"] - size*0.4, d["y"] - size*0.9), (d["x"], d["y"] - size*0.7), (d["x"] + size*0.4, d["y"] - size*0.9)]
                pygame.draw.polygon(game_surf, (240, 240, 250), snow_pts)
            elif d["type"] == "pine":
                # 산악 소나무
                size = d["size"]
                pts = [(d["x"], d["y"] - size*1.8), (d["x"] - size*0.6, d["y"]), (d["x"] + size*0.6, d["y"])]
                pygame.draw.polygon(game_surf, (20, 50, 30), pts)
                pygame.draw.polygon(game_surf, (15, 40, 25), pts, 2)

        # C. 잔디 입자
        for p in self.grass_particles:
            alpha_color = (120, 255, 120)
            pygame.draw.rect(game_surf, alpha_color, (int(p["x"]), int(p["y"]), 5, 5))

        # C-2. 회복 아이템 렌더링 (애니메이션 폀싱)
        now_t = time.time()
        for item in self.items:
            ix, iy = int(item["x"]), int(item["y"])
            pulse = 0.5 + 0.5 * math.sin(now_t * 5.5)
            base_r = 16

            # 외부 훤는 발광 원 (GlowSurface 대신 다중 원 레이어)
            glow_r = int(base_r + 7 * pulse)
            for gr, ga in [(glow_r + 4, (0, 100, 50)), (glow_r, (20, 200, 90))]:
                pygame.draw.circle(game_surf, ga, (ix, iy), gr)

            # 안쪽 진한 에메랄드 원
            pygame.draw.circle(game_surf, (30, 180, 80), (ix, iy), base_r)
            # 밝은 림 테두리
            rim_g = int(180 + 75 * pulse)
            pygame.draw.circle(game_surf, (150, rim_g, 160), (ix, iy), base_r, 2)

            # 하트(십자) 아이콘
            cross = 9
            pygame.draw.rect(game_surf, (255, 255, 255), (ix - 2, iy - cross, 5, cross * 2), border_radius=2)
            pygame.draw.rect(game_surf, (255, 255, 255), (ix - cross, iy - 2, cross * 2, 5), border_radius=2)

            # 회전 스파크 (4개)
            for i in range(4):
                sa = math.radians(now_t * 130 + i * 90)
                sx = ix + int((base_r + 9) * math.cos(sa))
                sy = iy + int((base_r + 9) * math.sin(sa))
                sp_r = max(1, int(3 * pulse))
                pygame.draw.circle(game_surf, (180, 255, 160), (sx, sy), sp_r)

        # D. 적 차량 그리기 (세련된 네온 스타일)
        for e in self.enemies:
            rx = int(e["x"] - e["width"]/2)
            ry = int(e["y"] - e["height"]/2)
            ew, eh = e["width"], e["height"]
            ec = e["color"]
            # 차체 본체
            pygame.draw.rect(game_surf, ec, (rx, ry, ew, eh), border_radius=4)
            # 차체 상단 하이라이트 (광택 느낌)
            hi_c = tuple(min(255, c + 70) for c in ec)
            pygame.draw.rect(game_surf, hi_c, (rx + 4, ry + 3, ew - 8, eh // 3), border_radius=3)
            # 차체 아웃라인 (밝은 네온)
            out_c = tuple(min(255, c + 110) for c in ec)
            pygame.draw.rect(game_surf, out_c, (rx, ry, ew, eh), 2, border_radius=4)
            # 전면 유리 (하단 — 플레이어를 향하는 방향)
            glass_c = tuple(max(0, c - 140) for c in ec)
            pygame.draw.rect(game_surf, glass_c, (rx + 5, ry + eh - 22, ew - 10, 14), border_radius=2)
            # 헤드라이트 (하단 양쪽 — 플레이어 방향)
            pygame.draw.rect(game_surf, (255, 245, 190), (rx + 3, ry + eh - 6, 8, 4), border_radius=1)
            pygame.draw.rect(game_surf, (255, 245, 190), (rx + ew - 11, ry + eh - 6, 8, 4), border_radius=1)
            # 후미등 (상단 양쪽)
            pygame.draw.rect(game_surf, (220, 20, 20), (rx + 3, ry + 2, 8, 4), border_radius=1)
            pygame.draw.rect(game_surf, (220, 20, 20), (rx + ew - 11, ry + 2, 8, 4), border_radius=1)
            # 루프 라인
            pygame.draw.rect(game_surf, out_c, (rx + 7, ry + 8, ew - 14, eh - 30), border_radius=2)

        # E. 플레이어 차량
        is_invincible = time.time() - self.last_collision_time < 1.0
        draw_player = not is_invincible or int(time.time() * 10) % 2 == 0

        if draw_player and self.state != GameStateEnum.GAME_OVER:
            # 틸팅 각도 연산
            roll_angle = -(self.steering_engine.get_steering_state()["angle"] / 45.0) * 8.0 # 각도 변환
            
            # 차량 각도 회전 서피스 생성 (세련된 디테일)
            cw, ch = self.car_width, self.car_height
            car_surf = pygame.Surface((cw + 10, ch + 10), pygame.SRCALPHA)
            # 차체 하단부 (짙은 청색)
            pygame.draw.rect(car_surf, (0, 155, 200), (5, 5, cw, ch), border_radius=5)
            # 차체 상단부 (밝은 네온 블루, 그라디언트 연출)
            pygame.draw.rect(car_surf, (0, 220, 255), (6, 5, cw - 2, ch // 2), border_radius=4)
            # 차체 아웃라인
            pygame.draw.rect(car_surf, (180, 245, 255), (5, 5, cw, ch), 2, border_radius=5)
            # 앞 유리창 (상단 — 주행 방향)
            pygame.draw.rect(car_surf, (0, 50, 85), (5 + 5, 5 + 8, cw - 10, 16), border_radius=3)
            # 루프 광택 하이라이트
            pygame.draw.rect(car_surf, (210, 248, 255), (5 + 9, 5 + 5, cw - 18, 4), border_radius=2)
            # 사이드 스트라이프
            pygame.draw.rect(car_surf, (0, 255, 220), (5 + 2, 5 + 12, 3, ch - 24))
            pygame.draw.rect(car_surf, (0, 255, 220), (5 + cw - 5, 5 + 12, 3, ch - 24))
            # 헤드라이트 (상단 — 주행 방향, 황금색)
            pygame.draw.rect(car_surf, COLOR_RGB_GOLD, (5 + 3, 5 + 3, 9, 4))
            pygame.draw.rect(car_surf, COLOR_RGB_GOLD, (5 + cw - 12, 5 + 3, 9, 4))
            # 후미등 (하단 — 후면, 빨간색)
            pygame.draw.rect(car_surf, (255, 30, 30), (5 + 3, 5 + ch - 6, 10, 5), border_radius=1)
            pygame.draw.rect(car_surf, (255, 30, 30), (5 + cw - 13, 5 + ch - 6, 10, 5), border_radius=1)
            # 번호판 (하단 중앙)
            pygame.draw.rect(car_surf, (220, 230, 240), (5 + cw//2 - 8, 5 + ch - 8, 16, 5), border_radius=1)
            
            # 회전
            rot_car = pygame.transform.rotate(car_surf, roll_angle)
            rot_rect = rot_car.get_rect(center=(int(self.player_x), self.player_y))
            game_surf.blit(rot_car, rot_rect)

        # F. 피격 / 회복 플래시 오버레이
        if self.flash_red_alpha > 0:
            red_surf = pygame.Surface((self.screen_width, self.screen_height), pygame.SRCALPHA)
            red_surf.fill((255, 0, 0, int(self.flash_red_alpha * 255)))
            game_surf.blit(red_surf, (0, 0))
        if self.flash_green_alpha > 0:
            grn_surf = pygame.Surface((self.screen_width, self.screen_height), pygame.SRCALPHA)
            grn_surf.fill((0, 230, 80, int(self.flash_green_alpha * 200)))
            game_surf.blit(grn_surf, (0, 0))

        # G. 메인 스크린에 쉐이크 블릿
        self.screen.blit(game_surf, (shake_x, shake_y))

        # H. 웹캠 PiP 렌더링 및 합성 (OpenCV 랜드마크 직접 합성)
        self.draw_webcam_pip()

        # H-2. 핸들 회전 위젯 (카메라 하단)
        self.draw_steering_wheel_widget()

        # I. Frosted Glass 상단 대시보드 HUD
        self.draw_hud()

        # J. 가속 및 카운트다운 배너 렌더링
        self.draw_overlay_banners()

    def draw_dashed_lines(self, surf, color, points, width, dash_len=20, offset=0):
        """절차적 연결선 사이에 점선 차선 그리기."""
        if len(points) < 2:
            return
        
        # 선 점들을 누적해 그리면서 점선 효과 모사
        for i in range(len(points) - 1):
            p1 = points[i]
            p2 = points[i+1]
            
            # y좌표에 스크롤 오프셋을 더하여 점선 시작점 변동
            y_start = p1[1]
            y_end = p2[1]
            
            # offset 비례해서 대시 나누기
            y_step = 40
            for y_curr in range(int(y_start) + (offset % y_step), int(y_end), y_step):
                # 도로 중심점 매치 검색
                center_pt = self.get_road_point_at_y(y_curr)
                pygame.draw.line(surf, color, (center_pt["center"], y_curr), (center_pt["center"], y_curr + dash_len), width)

    def draw_webcam_pip(self):
        pip_x = self.screen_width - 252
        pip_y = self.screen_height - 180 - 155  # 하단 우측 배치

        # ── 배경 패널 (카메라 + 핸들 위젯 통합 영역) ──
        panel_surf = pygame.Surface((264, 345), pygame.SRCALPHA)
        panel_surf.fill((12, 18, 28, 215))
        pygame.draw.rect(panel_surf, (50, 80, 120, 160), (0, 0, 264, 345), 1)
        self.screen.blit(panel_surf, (pip_x - 12, pip_y - 28))

        # "LIVE CAMERA" 타이틀 라벨
        cam_label = self.font_badge.render("LIVE CAMERA", True, COLOR_RGB_NEON_BLUE)
        self.screen.blit(cam_label, (pip_x, pip_y - 16))

        sd = self.steering_engine.get_steering_state()
        frame = sd["raw_frame"]
        if frame is None:
            # 카메라 미사용 플레이스홀더
            no_cam = pygame.Surface((240, 180))
            no_cam.fill((20, 25, 35))
            nc_txt = self.font_hud_title.render("NO CAMERA", True, COLOR_RGB_GRAY)
            no_cam.blit(nc_txt, nc_txt.get_rect(center=(120, 90)))
            pygame.draw.rect(self.screen, COLOR_RGB_DARK_GRAY, (pip_x - 2, pip_y - 2, 244, 184), 2)
            self.screen.blit(no_cam, (pip_x, pip_y))
            return

        h, w = frame.shape[:2]

        # 1) 손 랜드마크 그리기 (OpenCV 프레임 버퍼 위에 네온 블루/그린 드로잉)
        results = sd["hand_results"]
        if results and results.hand_landmarks:
            # 랜드마크 마디 연결선
            hand_connections = [
                (0, 1), (1, 2), (2, 3), (3, 4),
                (0, 5), (5, 6), (6, 7), (7, 8),
                (0, 9), (9, 10), (10, 11), (11, 12),
                (0, 13), (13, 14), (14, 15), (15, 16),
                (0, 17), (17, 18), (18, 19), (19, 20),
                (5, 9), (9, 13), (13, 17)
            ]
            for hand_lms, handedness_list in zip(results.hand_landmarks, results.handedness):
                hand_label = handedness_list[0].category_name
                is_right = (hand_label == "Left")  # 거울 모드 대응
                
                is_fist = sd["right_fist"] if is_right else sd["left_fist"]
                color = COLOR_BGR_NEON_PINK if is_fist else COLOR_BGR_NEON_BLUE

                # 연결선 그리기
                for a, b in hand_connections:
                    p1 = (int(hand_lms[a].x * w), int(hand_lms[a].y * h))
                    p2 = (int(hand_lms[b].x * w), int(hand_lms[b].y * h))
                    cv2.line(frame, p1, p2, color, 2, cv2.LINE_AA)

                # 관절 점 그리기
                for idx, lm in enumerate(hand_lms):
                    px = (int(lm.x * w), int(lm.y * h))
                    cv2.circle(frame, px, 3, COLOR_BGR_WHITE, -1, cv2.LINE_AA)

        # 2) 가상 핸들 각도선 연결선 그리기
        if sd["detected"] and sd["left_palm"] and sd["right_palm"] and sd["left_fist"] and sd["right_fist"]:
            lx = int(sd["left_palm"][0] * w)
            ly = int(sd["left_palm"][1] * h)
            rx = int(sd["right_palm"][0] * w)
            ry = int(sd["right_palm"][1] * h)
            cx = (lx + rx) // 2
            cy = (ly + ry) // 2

            # 연결선
            cv2.line(frame, (lx, ly), (rx, ry), COLOR_BGR_NEON_PINK, 4, cv2.LINE_AA)
            # 파지 링
            cv2.circle(frame, (lx, ly), 14, COLOR_BGR_NEON_PINK, 2, cv2.LINE_AA)
            cv2.circle(frame, (rx, ry), 14, COLOR_BGR_NEON_PINK, 2, cv2.LINE_AA)
            
            # 수평 가이드 점선 (여기선 은은한 실선으로 묘사)
            cv2.line(frame, (cx - 60, cy), (cx + 60, cy), (120, 120, 120), 1, cv2.LINE_AA)

            # 각도 텍스트 노출
            deg_txt = f"{round(sd['angle'])} deg"
            cv2.putText(frame, deg_txt, (cx - 35, cy - 15),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, COLOR_BGR_GOLD, 1, cv2.LINE_AA)
        else:
            # 경고 안내
            cv2.putText(frame, "WAITING FOR 2 FISTS", (w // 2 - 80, h - 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLOR_BGR_RED, 2, cv2.LINE_AA)

        # 3) Pygame Surface 변환 합성
        # OpenCV 프레임 640x480 -> 240x180으로 리사이징
        frame_resized = cv2.resize(frame, (240, 180))
        # BGR -> RGB 변환
        rgb_frame = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
        
        # Pygame Surface로 로드 (전치 롤링)
        # pygame.image.frombuffer의 픽셀 전치를 위해 reshape 필요
        pip_surf = pygame.image.frombuffer(rgb_frame.tobytes(), (240, 180), "RGB")
        
        # 테두리
        pygame.draw.rect(self.screen, COLOR_RGB_NEON_BLUE, (pip_x - 2, pip_y - 2, 244, 184), 2)
        self.screen.blit(pip_surf, (pip_x, pip_y))

    def draw_steering_wheel_widget(self):
        """카메라 하단에 핸들 회전 위젯을 렌더링한다."""
        pip_x = self.screen_width - 252
        pip_y = self.screen_height - 180 - 155

        wheel_cx = pip_x + 120          # 카메라 중앙 x
        wheel_cy = pip_y + 180 + 30 + 52  # 카메라 하단 + 여백 + 반지름
        wheel_r = 52

        angle_deg = self.steering_engine.get_steering_state()["angle"]

        # 배경 원 (어두운 원형 베이스)
        pygame.draw.circle(self.screen, (18, 22, 32), (wheel_cx, wheel_cy), wheel_r + 7)
        pygame.draw.circle(self.screen, (40, 55, 80), (wheel_cx, wheel_cy), wheel_r + 7, 2)

        # 스포크 3개 (120도 간격 — 12시 / 4시 / 8시 위치)
        for spoke_a in [270, 30, 150]:
            rad = math.radians(angle_deg + spoke_a)
            x1 = wheel_cx + int(wheel_r * 0.20 * math.cos(rad))
            y1 = wheel_cy + int(wheel_r * 0.20 * math.sin(rad))
            x2 = wheel_cx + int(wheel_r * 0.82 * math.cos(rad))
            y2 = wheel_cy + int(wheel_r * 0.82 * math.sin(rad))
            pygame.draw.line(self.screen, COLOR_RGB_NEON_BLUE, (x1, y1), (x2, y2), 4)

        # 아우터 림
        pygame.draw.circle(self.screen, COLOR_RGB_NEON_BLUE, (wheel_cx, wheel_cy), wheel_r, 5)

        # 그립 포인트 (12시, 3시, 9시)
        for grip_a in [270, 0, 180]:
            rad = math.radians(angle_deg + grip_a)
            gx = wheel_cx + int(wheel_r * math.cos(rad))
            gy = wheel_cy + int(wheel_r * math.sin(rad))
            pygame.draw.circle(self.screen, COLOR_RGB_NEON_GREEN, (gx, gy), 6, 0)

        # 허브 (중심)
        pygame.draw.circle(self.screen, COLOR_RGB_NEON_BLUE, (wheel_cx, wheel_cy), int(wheel_r * 0.18), 0)
        pygame.draw.circle(self.screen, (200, 230, 255), (wheel_cx, wheel_cy), int(wheel_r * 0.08), 0)

        # "STEERING ANGLE" 상단 라벨
        steer_lbl = self.font_badge.render("STEERING ANGLE", True, COLOR_RGB_GRAY)
        self.screen.blit(steer_lbl, steer_lbl.get_rect(center=(wheel_cx, wheel_cy - wheel_r - 13)))

        # 각도 수치 하단 텍스트
        sign = "+" if angle_deg >= 0 else ""
        angle_txt = self.font_hud_title.render(f"{sign}{round(angle_deg)} deg", True, COLOR_RGB_WHITE)
        self.screen.blit(angle_txt, angle_txt.get_rect(center=(wheel_cx, wheel_cy + wheel_r + 17)))

    def draw_hud(self):
        if self.state == GameStateEnum.GAME_OVER:
            return

        # 상단 네온 대시보드 배경
        hud_surf = pygame.Surface((self.screen_width - 80, 80), pygame.SRCALPHA)
        # 반투명 어두운 검은색 패널 채우기
        hud_surf.fill((22, 26, 33, 180))
        
        # 테두리 그리기
        pygame.draw.rect(hud_surf, (100, 100, 100, 100), (0, 0, self.screen_width - 80, 80), 1)
        self.screen.blit(hud_surf, (40, 15))

        # 1) HP 체력 바 렌더링
        # HP 타이틀
        txt_hp_title = self.font_hud_title.render("HP STATUS", True, COLOR_RGB_GRAY)
        self.screen.blit(txt_hp_title, (70, 25))
        
        # HP 게이지
        pygame.draw.rect(self.screen, COLOR_RGB_DARK_GRAY, (70, 55, 200, 14))
        hp_color = COLOR_RGB_NEON_GREEN if self.hp > 50 else (COLOR_RGB_GOLD if self.hp > 20 else COLOR_RGB_RED)
        fill_w = int((self.hp / 100.0) * 200)
        if fill_w > 0:
            pygame.draw.rect(self.screen, hp_color, (70, 55, fill_w, 14))
        pygame.draw.rect(self.screen, COLOR_RGB_GRAY, (70, 55, 200, 14), 1)
        
        # HP 수치
        txt_hp_val = self.font_hud_val.render(f"{round(self.hp)}%", True, COLOR_RGB_WHITE)
        self.screen.blit(txt_hp_val, (285, 42))

        # 2) 계기판 속도 (Speed)
        txt_speed_title = self.font_hud_title.render("SPEED", True, COLOR_RGB_GRAY)
        self.screen.blit(txt_speed_title, (380, 25))
        txt_speed_val = self.font_hud_val.render(f"{round(self.speed)}", True, COLOR_RGB_WHITE)
        self.screen.blit(txt_speed_val, (380, 48))
        txt_speed_unit = self.font_hud_unit.render("km/h", True, COLOR_RGB_GRAY)
        self.screen.blit(txt_speed_unit, (435, 60))

        # 3) 주행 거리 점수 (Score)
        txt_score_title = self.font_hud_title.render("DISTANCE", True, COLOR_RGB_GRAY)
        self.screen.blit(txt_score_title, (510, 25))
        txt_score_val = self.font_hud_val.render(f"{self.score:,}", True, COLOR_RGB_GOLD)
        self.screen.blit(txt_score_val, (510, 48))
        txt_score_unit = self.font_hud_unit.render("meters", True, COLOR_RGB_GRAY)
        self.screen.blit(txt_score_unit, (635, 60))

        # 4) STAGE 배지
        pygame.draw.rect(self.screen, COLOR_RGB_NEON_BLUE, (40 + 645, 25, 65, 20), border_radius=4)
        txt_stage = self.font_badge.render(f"STAGE {self.level}", True, (0, 0, 0))
        self.screen.blit(txt_stage, (40 + 655, 28))

    def draw_overlay_banners(self):
        center_x = self.screen_width // 2
        center_y = self.screen_height // 2

        # 1) WAITING 대기 상태 오버레이
        if self.state == GameStateEnum.WAITING:
            # 반투명 딤 오버레이
            dim_surf = pygame.Surface((self.screen_width, self.screen_height), pygame.SRCALPHA)
            dim_surf.fill((10, 10, 15, 200))
            self.screen.blit(dim_surf, (0, 0))

            # 타이틀
            txt_title = self.font_title.render("NEON VECTOR", True, COLOR_RGB_NEON_BLUE)
            title_rect = txt_title.get_rect(center=(center_x, center_y - 60))
            self.screen.blit(txt_title, title_rect)

            # 설명 가이드
            if self.input_mode == "CAMERA":
                txt_guide = self.font_subtitle.render("카메라 앞에 양손 주먹(✊)을 쥐어 가상 핸들을 만드세요.", True, COLOR_RGB_GRAY)
            else:
                txt_guide = self.font_subtitle.render("스페이스바를 눌러 시작하세요. (좌우 방향키 이동)", True, COLOR_RGB_GRAY)
            guide_rect = txt_guide.get_rect(center=(center_x, center_y + 10))
            self.screen.blit(txt_guide, guide_rect)

            # 리셋 플래시 효과
            if self.restart_flash_alpha > 0:
                flash_surf = pygame.Surface((self.screen_width, self.screen_height), pygame.SRCALPHA)
                flash_surf.fill((255, 255, 255, int(self.restart_flash_alpha * 255)))
                self.screen.blit(flash_surf, (0, 0))

        # 2) COUNTDOWN 카운트다운 펄스 텍스트
        elif self.state == GameStateEnum.COUNTDOWN:
            num = self.countdown_num
            # 1초 주기로 작아지는 효과 모사
            fraction = self.state_timer % 1.0
            if num == "GO!":
                fraction = min(1.0, self.state_timer / 0.3)
            
            scale = 1.6 - (0.6 * fraction)
            font_size = int(60 * scale)
            font_pulse = self._load_font(FONT_BOLD_PATH, font_size)
            
            color = COLOR_RGB_GOLD if num == "GO!" else COLOR_RGB_WHITE
            txt_num = font_pulse.render(num, True, color)
            num_rect = txt_num.get_rect(center=(center_x, center_y))
            self.screen.blit(txt_num, num_rect)

        # 3) PAUSED 일시정지 오버레이
        elif self.state == GameStateEnum.PAUSED:
            dim_surf = pygame.Surface((self.screen_width, self.screen_height), pygame.SRCALPHA)
            dim_surf.fill((10, 10, 15, 200))
            self.screen.blit(dim_surf, (0, 0))

            txt_paused = self.font_title.render("PAUSED", True, COLOR_RGB_GOLD)
            p_rect = txt_paused.get_rect(center=(center_x, center_y - 30))
            self.screen.blit(txt_paused, p_rect)

            if self.input_mode == "CAMERA":
                txt_guide = self.font_subtitle.render("핸들(양손)을 카메라에 보여주면 재개됩니다.", True, COLOR_RGB_WHITE)
            else:
                txt_guide = self.font_subtitle.render("스페이스바를 눌러 재개하세요.", True, COLOR_RGB_WHITE)
            g_rect = txt_guide.get_rect(center=(center_x, center_y + 20))
            self.screen.blit(txt_guide, g_rect)

        # 4) GAME_OVER 최종 오버레이
        elif self.state == GameStateEnum.GAME_OVER:
            # 묵직한 다크 스크린
            dim_surf = pygame.Surface((self.screen_width, self.screen_height), pygame.SRCALPHA)
            dim_surf.fill((10, 10, 15, 225))
            self.screen.blit(dim_surf, (0, 0))

            # 게임오버 엠블럼
            txt_gameover = self.font_title.render("GAME OVER", True, COLOR_RGB_RED)
            go_rect = txt_gameover.get_rect(center=(center_x, center_y - 120))
            self.screen.blit(txt_gameover, go_rect)

            # 최종 스코어
            txt_score_lbl = self.font_hud_title.render("최종 주행 거리 및 점수", True, COLOR_RGB_GRAY)
            lbl_rect = txt_score_lbl.get_rect(center=(center_x, center_y - 30))
            self.screen.blit(txt_score_lbl, lbl_rect)

            txt_score_val = self.font_title.render(f"{self.score:,} m", True, COLOR_RGB_GOLD)
            val_rect = txt_score_val.get_rect(center=(center_x, center_y + 30))
            self.screen.blit(txt_score_val, val_rect)

            # 재시작 블링킹 안내
            pulse_alpha = 0.5 + 0.5 * math.sin(time.time() * 5.0)
            txt_color = (int(255 * pulse_alpha), int(255 * pulse_alpha), int(255 * pulse_alpha))
            txt_restart = self.font_hud_title.render("[ R ] 키를 누르면 게임을 다시 시작합니다", True, txt_color)
            rest_rect = txt_restart.get_rect(center=(center_x, center_y + 130))
            self.screen.blit(txt_restart, rest_rect)

    def save_screenshot(self):
        ts = time.strftime("%Y%m%d_%H%M%S")
        save_path = OUTPUT_DIR / f"car_{ts}.png"
        pygame.image.save(self.screen, str(save_path))
        print(f"[저장] 스크린샷 저장 완료: {save_path}")

if __name__ == "__main__":
    game = NeonDriverGame()
    game.run()
