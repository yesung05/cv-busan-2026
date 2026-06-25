from enum import Enum, auto
from collections import Counter
from gesture import determine_winner

class GameStateEnum(Enum):
    WAITING = auto()       # 양손 감지 대기
    COUNTDOWN = auto()     # 3, 2, 1, GO! 카운트다운
    FREEZE = auto()        # 0.5초간 제스처 버퍼링 수집
    RESULT = auto()        # 승패 판정 결과 연출 (1.5초)
    GAME_OVER = auto()     # 최종 우승자 발표 (5점 선점 시)

class GameState:
    def __init__(self):
        self.state = GameStateEnum.WAITING
        self.left_score = 0
        self.right_score = 0
        self.round_count = 1
        self.round_history = []  # 최근 5게임 결과 이력
        
        self.state_timer = 0.0
        self.countdown_num = ""
        
        # FREEZE 상태 전용 15프레임 제스처 안정성 버퍼
        self.left_gesture_buffer = []
        self.right_gesture_buffer = []
        
        # 라운드 최종 확정 정보
        self.final_left_gesture = "???"
        self.final_right_gesture = "???"
        self.round_winner = "tie"
        
        # 손 유실 경고 처리
        self.show_lost_warning = False
        self.lost_warning_timer = 0.0
        
        # 재시작 플래시 효과 처리
        self.restart_flash_timer = 0.0

        # [안정화 로직 1] 손 인식 유실 유예 프레임 버퍼 (Grace Period)
        # 최대 6프레임(약 0.2초) 동안 감지가 스킵되어도 이전 감지 상태 유지
        self.max_grace_frames = 6
        self.left_lost_counter = 0
        self.right_lost_counter = 0

    def reset_game(self):
        """게임 전체 점수 및 이력 완전 리셋."""
        self.state = GameStateEnum.WAITING
        self.left_score = 0
        self.right_score = 0
        self.round_count = 1
        self.round_history = []
        self.state_timer = 0.0
        self.countdown_num = ""
        self.left_gesture_buffer.clear()
        self.right_gesture_buffer.clear()
        self.final_left_gesture = "???"
        self.final_right_gesture = "???"
        self.round_winner = "tie"
        self.show_lost_warning = False
        self.lost_warning_timer = 0.0
        self.restart_flash_timer = 0.1
        self.left_lost_counter = 0
        self.right_lost_counter = 0

    def _get_most_common_gesture(self, buffer) -> str:
        """버퍼링 리스트에서 최빈값 제스처 검출."""
        if not buffer:
            return "???"
        counter = Counter(buffer)
        most_common = counter.most_common(1)[0][0]
        return most_common

    def update(self, left_detected: bool, right_detected: bool, 
               current_left_gesture: str, current_right_gesture: str, dt: float):
        """매 프레임 게임 루프에서 호출되어 상태 오토마톤 전이 및 타이머 업데이트."""
        
        # ──────────────────────────────────────────────
        # [안정화 로직 1] 손 유실 감지 유예 처리 (Grace Period)
        # ──────────────────────────────────────────────
        # 왼손 유실 유예 필터링
        if left_detected:
            self.left_lost_counter = 0
        else:
            if self.state in (GameStateEnum.COUNTDOWN, GameStateEnum.FREEZE):
                self.left_lost_counter += 1
                if self.left_lost_counter < self.max_grace_frames:
                    left_detected = True  # 유예 기간 동안은 감지된 것으로 보정
            else:
                self.left_lost_counter = 0

        # 오른손 유실 유예 필터링
        if right_detected:
            self.right_lost_counter = 0
        else:
            if self.state in (GameStateEnum.COUNTDOWN, GameStateEnum.FREEZE):
                self.right_lost_counter += 1
                if self.right_lost_counter < self.max_grace_frames:
                    right_detected = True  # 유예 기간 동안은 감지된 것으로 보정
            else:
                self.right_lost_counter = 0

        # 경고 타이머 업데이트
        if self.show_lost_warning:
            self.lost_warning_timer -= dt
            if self.lost_warning_timer <= 0:
                self.show_lost_warning = False

        # 리셋 플래시 타이머 업데이트
        if self.restart_flash_timer > 0:
            self.restart_flash_timer -= dt

        self.state_timer += dt

        # 3. 상태 머신 흐름 제어
        if self.state == GameStateEnum.WAITING:
            # 유예 카운터 초기화
            self.left_lost_counter = 0
            self.right_lost_counter = 0
            
            # 양손이 모두 안정적으로 감지되면 즉시 카운트다운 시작
            if left_detected and right_detected:
                self.state = GameStateEnum.COUNTDOWN
                self.state_timer = 0.0
                self.countdown_num = "3"
                self.show_lost_warning = False
                
        elif self.state == GameStateEnum.COUNTDOWN:
            # 유예 기간 초과로 진짜 손이 사라지면 대기로 복귀 및 경고창 발동
            if not (left_detected and right_detected):
                self.state = GameStateEnum.WAITING
                self.state_timer = 0.0
                self.show_lost_warning = True
                self.lost_warning_timer = 0.8
                return

            # 카운트다운 시간 매칭
            if self.state_timer < 1.0:
                self.countdown_num = "3"
            elif self.state_timer < 2.0:
                self.countdown_num = "2"
            elif self.state_timer < 3.0:
                self.countdown_num = "1"
            elif self.state_timer < 3.3:
                self.countdown_num = "GO!"
            else:
                # 카운트다운이 완료되면 FREEZE(제스처 수집) 진입
                self.state = GameStateEnum.FREEZE
                self.state_timer = 0.0
                self.left_gesture_buffer.clear()
                self.right_gesture_buffer.clear()

        elif self.state == GameStateEnum.FREEZE:
            # FREEZE 제스처 캡처 단계 중 손 유실 처리
            if not (left_detected and right_detected):
                self.state = GameStateEnum.WAITING
                self.state_timer = 0.0
                self.show_lost_warning = True
                self.lost_warning_timer = 0.8
                return

            # 매 프레임마다 들어오는 가속 분류 제스처를 누적
            self.left_gesture_buffer.append(current_left_gesture)
            self.right_gesture_buffer.append(current_right_gesture)

            # 0.5초 경과 시 판정 진행
            if self.state_timer >= 0.5:
                self.final_left_gesture = self._get_most_common_gesture(self.left_gesture_buffer)
                self.final_right_gesture = self._get_most_common_gesture(self.right_gesture_buffer)
                
                # 가위바위보 판정
                self.round_winner = determine_winner(self.final_left_gesture, self.final_right_gesture)
                
                # RESULT 상태로 전이
                self.state = GameStateEnum.RESULT
                self.state_timer = 0.0

        elif self.state == GameStateEnum.RESULT:
            # 결과 연출 1.5초 진행 완료 시 점수 누적 처리
            if self.state_timer >= 1.5:
                # 점수 반영 (SCORING)
                if self.round_winner == "left":
                    self.left_score += 1
                elif self.round_winner == "right":
                    self.right_score += 1
                
                # 라운드 이력 누적
                self.round_history.append({
                    "round": self.round_count,
                    "winner": self.round_winner,
                    "left": self.final_left_gesture,
                    "right": self.final_right_gesture
                })
                # 최근 5게임 이력만 보관
                if len(self.round_history) > 5:
                    self.round_history.pop(0)

                # 최종 게임 종료 체크 (5점 선점 시)
                if self.left_score >= 5 or self.right_score >= 5:
                    self.state = GameStateEnum.GAME_OVER
                    self.state_timer = 0.0
                else:
                    # 미달 시 새로운 라운드 준비 (WAITING으로 회귀)
                    self.state = GameStateEnum.WAITING
                    self.state_timer = 0.0
                    self.round_count += 1
                    
        elif self.state == GameStateEnum.GAME_OVER:
            pass
