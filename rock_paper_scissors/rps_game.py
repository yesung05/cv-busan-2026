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
r"""🖐 왼손 vs 오른손 가위바위보 대전 게임 - 메인 실행 파일

실행 방법:
    uv run rock_paper_scissors/rps_game.py

조작 키:
    q / ESC  — 게임 종료
    r        — 게임 리셋 (점수 초기화 및 WAITING 복귀)
    s        — 현재 화면 스크린샷 저장 (output/ 폴더)
"""

import sys
import os
import time
from collections import Counter
from pathlib import Path

# Windows 콘솔 한글 깨짐 방지 강제 변환
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

# 사용자 모듈 로드
from gesture import (
    calculate_finger_extension,
    predict_gesture_probabilities,
    get_final_gesture
)
from state import GameState, GameStateEnum
from renderer import StudioRenderer
from sfx import SFXManager

# ──────────────────────────────────────────────
# 경로 및 세팅
# ──────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
MODEL_PATH = ROOT / "data" / "models" / "mediapipe" / "hand_landmarker.task"
OUTPUT_DIR = ROOT / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

def main() -> None:
    # 1. 모델 탑재 상태 확인
    if not MODEL_PATH.exists():
        print(f"[오류] 모델 파일을 찾을 수 없습니다: {MODEL_PATH}")
        print("  먼저 프로젝트 루트에서 모델 다운로더를 실행하세요:")
        print("  python 01_mediapipe_model_downloader.py")
        return

    # 2. MediaPipe Hand Landmarker 구성 설정
    base_options = mp_python.BaseOptions(model_asset_path=str(MODEL_PATH))
    options = vision.HandLandmarkerOptions(
        base_options=base_options,
        running_mode=vision.RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=0.55,
        min_hand_presence_confidence=0.55,
        min_tracking_confidence=0.55,
    )

    # 3. 비디오 캡처 장치 구동 (기본 1280x720 해상도)
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[오류] 카메라(웹캠)를 감지하거나 열 수 없습니다.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS, 30)

    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"[정보] 카메라 작동 완료 - 해상도: {w}x{h}")
    print("[정보] 가위바위보 대전 게임 로딩 완료!")

    # 4. 게임 엔진, 렌더러 및 오디오 믹서(SFX) 로딩
    game_state = GameState()
    renderer = StudioRenderer()
    sfx_mgr = SFXManager()

    # 프레임 타이머 관련 변수
    prev_time = time.time()
    
    # 상태 천이 사운드 트리거링을 위한 이전 상태 캐시
    prev_state = game_state.state
    prev_countdown_num = game_state.countdown_num
    prev_show_warning = game_state.show_lost_warning

    # ──────────────────────────────────────────────
    # [안정화 변수 초기화]
    # ──────────────────────────────────────────────
    # 1) 확률 이동 평균 필터 (EMA)
    left_probs_ema = {"바위": 0.0, "가위": 0.0, "보": 0.0}
    right_probs_ema = {"바위": 0.0, "가위": 0.0, "보": 0.0}

    # 2) 실시간 제스처 디바운스 버퍼 (최근 5프레임)
    left_gesture_history = []
    right_gesture_history = []
    max_history_len = 5
    
    with vision.HandLandmarker.create_from_options(options) as detector:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("[경고] 프레임을 읽지 못했습니다. 카메라 연결을 확인하세요.")
                break

            # 실시간 거울 효과 미러 플립
            frame = cv2.flip(frame, 1)

            # 프레임 경과 시간(dt) 및 FPS 계산
            curr_time = time.time()
            dt = max(curr_time - prev_time, 1e-6)
            prev_time = curr_time
            fps = 1.0 / dt

            # 5. MediaPipe 추론용 이미지 가공
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(
                image_format=mp.ImageFormat.SRGB,
                data=rgb_frame
            )
            timestamp_ms = int(time.time() * 1000)
            inference_result = detector.detect_for_video(mp_image, timestamp_ms)

            # 6. 추론 결과 파싱 및 양손 분류
            left_hand_detected = False
            right_hand_detected = False

            left_probs = {"바위": 0.0, "가위": 0.0, "보": 0.0}
            right_probs = {"바위": 0.0, "가위": 0.0, "보": 0.0}
            
            raw_left_gesture = "???"
            raw_right_gesture = "???"

            for hand_lms, handedness_list in zip(
                inference_result.hand_landmarks, inference_result.handedness
            ):
                hand_label = handedness_list[0].category_name
                is_right_hand = (hand_label == "Left")  # 미러 플립 변환 기준

                # 손가락 개별 펴짐도 및 제스처 확률 추출
                ext_states = calculate_finger_extension(hand_lms, hand_label)
                probs = predict_gesture_probabilities(ext_states)
                gesture_name = get_final_gesture(probs, threshold=0.45)

                if is_right_hand:
                    right_hand_detected = True
                    right_probs = probs
                    raw_right_gesture = gesture_name
                else:
                    left_hand_detected = True
                    left_probs = probs
                    raw_left_gesture = gesture_name

            # ──────────────────────────────────────────────
            # [안정화 로직 2] 실시간 제스처 5프레임 디바운싱 필터
            # ──────────────────────────────────────────────
            if left_hand_detected:
                left_gesture_history.append(raw_left_gesture)
                if len(left_gesture_history) > max_history_len:
                    left_gesture_history.pop(0)
                # 버퍼 최빈값으로 실시간 확정
                current_left_gesture = Counter(left_gesture_history).most_common(1)[0][0]
            else:
                left_gesture_history.clear()
                current_left_gesture = "???"

            if right_hand_detected:
                right_gesture_history.append(raw_right_gesture)
                if len(right_gesture_history) > max_history_len:
                    right_gesture_history.pop(0)
                current_right_gesture = Counter(right_gesture_history).most_common(1)[0][0]
            else:
                right_gesture_history.clear()
                current_right_gesture = "???"

            # ──────────────────────────────────────────────
            # [안정화 로직 3] 가위바위보 확률 지수 이동 평균(EMA) 필터
            # ──────────────────────────────────────────────
            # alpha: 낮을수록 부드럽고 묵직해지며, 높을수록 실시간 값에 빠르게 밀착 (0.22 권장)
            alpha = 0.22
            
            if left_hand_detected:
                for key in left_probs:
                    left_probs_ema[key] = alpha * left_probs[key] + (1.0 - alpha) * left_probs_ema[key]
            else:
                # 감지 상실 시 서서히 감쇠
                for key in left_probs_ema:
                    left_probs_ema[key] = (1.0 - alpha) * left_probs_ema[key]

            if right_hand_detected:
                for key in right_probs:
                    right_probs_ema[key] = alpha * right_probs[key] + (1.0 - alpha) * right_probs_ema[key]
            else:
                for key in right_probs_ema:
                    right_probs_ema[key] = (1.0 - alpha) * right_probs_ema[key]

            # 7. 승패 결정/게임 종료 상태에서는 UI 고정 연출
            if game_state.state in (GameStateEnum.RESULT, GameStateEnum.GAME_OVER):
                left_g = game_state.final_left_gesture
                left_render_probs = {"바위": 0.0, "가위": 0.0, "보": 0.0}
                if left_g in left_render_probs:
                    left_render_probs[left_g] = 1.0
                
                right_g = game_state.final_right_gesture
                right_render_probs = {"바위": 0.0, "가위": 0.0, "보": 0.0}
                if right_g in right_render_probs:
                    right_render_probs[right_g] = 1.0
            else:
                # 평상시에는 EMA 보간이 적용된 묵직하고 부드러운 게이지바 노출
                left_render_probs = left_probs_ema
                right_render_probs = right_probs_ema

            # 8. 게임 상태 업데이트 연계
            game_state.update(
                left_detected=left_hand_detected,
                right_detected=right_hand_detected,
                current_left_gesture=current_left_gesture,
                current_right_gesture=current_right_gesture,
                dt=dt
            )

            # ──────────────────────────────────────────────
            # [오디오 효과음 트리거링 (상태 변화 이벤트 감지)]
            # ──────────────────────────────────────────────
            # 1) 카운트다운의 3, 2, 1 틱 및 GO!
            if game_state.state == GameStateEnum.COUNTDOWN:
                if game_state.countdown_num != prev_countdown_num:
                    if game_state.countdown_num in ("3", "2", "1"):
                        sfx_mgr.play_tick()
                    elif game_state.countdown_num == "GO!":
                        sfx_mgr.play_go()

            # 2) 라운드 판정 완료 시점 (FREEZE -> RESULT)
            if prev_state == GameStateEnum.FREEZE and game_state.state == GameStateEnum.RESULT:
                if game_state.round_winner in ("left", "right"):
                    sfx_mgr.play_win()
                elif game_state.round_winner == "tie":
                    sfx_mgr.play_tie()

            # 3) 최종 챔피언 우승 판정 시점 (RESULT -> GAME_OVER)
            if prev_state == GameStateEnum.RESULT and game_state.state == GameStateEnum.GAME_OVER:
                sfx_mgr.play_game_over()

            # 4) 손 유실 경고음 (show_lost_warning 이 False에서 True로 전환 시)
            if game_state.show_lost_warning and not prev_show_warning:
                sfx_mgr.play_warning()

            # 상태 이전 프레임 값 갱신
            prev_state = game_state.state
            prev_countdown_num = game_state.countdown_num
            prev_show_warning = game_state.show_lost_warning

            # 9. 통합 UI 렌더링
            display_left_ges = game_state.final_left_gesture if game_state.state in (GameStateEnum.RESULT, GameStateEnum.GAME_OVER) else current_left_gesture
            display_right_ges = game_state.final_right_gesture if game_state.state in (GameStateEnum.RESULT, GameStateEnum.GAME_OVER) else current_right_gesture

            renderer.draw_game_scene(
                frame=frame,
                game_state=game_state,
                inference_result=inference_result,
                left_probs=left_render_probs,
                right_probs=right_render_probs,
                display_left_ges=display_left_ges,
                display_right_ges=display_right_ges,
                current_left_gesture=current_left_gesture,
                current_right_gesture=current_right_gesture
            )

            # 10. 리셋 플래시 오버레이 적용 (r 키 입력 시)
            if game_state.restart_flash_timer > 0:
                renderer.draw_reset_flash(frame, game_state.restart_flash_timer / 0.1)

            # FPS 디버그 텍스트 노출 (우하단 구석)
            fps_txt = f"FPS: {fps:5.1f}"
            cv2.putText(frame, fps_txt, (w - 110, h - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.4, (120, 120, 120), 1, cv2.LINE_AA)

            # 11. 화면 표시
            cv2.imshow("왼손 vs 오른손 가위바위보 대전", frame)

            # 12. 키 이벤트 핸들링
            key = cv2.waitKey(1) & 0xFF
            
            if key in (ord("q"), 27):
                print("[정보] 사용자가 프로그램을 종료했습니다.")
                break
                
            elif key == ord("r"):
                game_state.reset_game()
                sfx_mgr.play_reset()  # 리셋 사운드 재생
                # 필터 상태 초기화
                left_probs_ema = {"바위": 0.0, "가위": 0.0, "보": 0.0}
                right_probs_ema = {"바위": 0.0, "가위": 0.0, "보": 0.0}
                left_gesture_history.clear()
                right_gesture_history.clear()
                
                # 이전 상태 리셋 캐시 초기화
                prev_state = game_state.state
                prev_countdown_num = game_state.countdown_num
                prev_show_warning = game_state.show_lost_warning
                print("[정보] 게임 점수 및 필터를 초기화하고 대기 상태로 전환합니다.")
                
            elif key == ord("s"):
                ts = time.strftime("%Y%m%d_%H%M%S")
                save_path = OUTPUT_DIR / f"rps_{ts}.png"
                cv2.imwrite(str(save_path), frame)
                print(f"[저장] 스크린샷 저장 완료: {save_path}")

    cap.release()
    cv2.destroyAllWindows()
    print("[종료] 가위바위보 프로그램이 안전하게 종료되었습니다.")

if __name__ == "__main__":
    main()
