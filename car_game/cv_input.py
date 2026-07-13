import cv2
import time
import math
import threading
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

class VirtualSteeringEngine:
    def __init__(self, model_path: str):
        self.model_path = model_path
        self.running = False
        self.thread = None
        self.lock = threading.Lock()
        
        # 스레드 안전하게 공유할 상태 데이터
        self.angle = 0.0          # 가상 핸들 조향각 (-45.0 ~ 45.0)
        self.detected = False     # 양손 주먹 감지 성공 여부
        self.left_fist = False    # 왼손 주먹 감지 여부
        self.right_fist = False   # 오른손 주먹 감지 여부
        
        self.left_palm = None     # (x, y) 정규화 좌표
        self.right_palm = None    # (x, y) 정규화 좌표
        
        self.raw_frame = None     # OpenCV BGR 프레임 (PiP 합성용)
        self.hand_results = None  # MediaPipe HandLandmarker 결과 객체

        # 손가락 관절 인덱스 [MCP, PIP, DIP, TIP]
        self.finger_indices = {
            "Index":  [5,  6,  7,  8],
            "Middle": [9,  10, 11, 12],
            "Ring":   [13, 14, 15, 16],
            "Pinky":  [17, 18, 19, 20],
        }

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._camera_loop, daemon=True)
        self.thread.start()
        print("[정보] 가상 조향 엔진 백그라운드 스레드 가동 시작")

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=2.0)
        print("[정보] 가상 조향 엔진 백그라운드 스레드 해제 완료")

    def _is_finger_extended(self, lms, mcp: int, pip: int, tip: int) -> bool:
        """손가락 펴짐 여부 판별 (y좌표 기준). y가 작을수록 펴진 것."""
        return lms[tip].y < lms[pip].y < lms[mcp].y



    def _is_fist(self, lms, handedness: str) -> bool:
        """손가락들의 펴짐도를 검사해 주먹(✊) 상태인지 판별."""
        extended_count = 0
        
        # 가상 핸들을 잡을 때 엄지손가락은 위를 향하거나 핸들에 걸치기 때문에
        # 엄지의 펴짐 여부는 검사에서 제외하여 양손 대칭 인식률을 대폭 높임.
        for name, idx in self.finger_indices.items():
            if self._is_finger_extended(lms, idx[0], idx[1], idx[3]):
                extended_count += 1
        
        # 조작 유연성을 위해 펴진 손가락 개수가 2개 이하면 주먹으로 폭넓게 판정 (안정성 강화)
        return extended_count <= 2

    def _camera_loop(self):
        # 1. MediaPipe Tasks 초기화
        base_options = mp_python.BaseOptions(model_asset_path=self.model_path)
        options = vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.30,
            min_hand_presence_confidence=0.30,
            min_tracking_confidence=0.30,
        )

        # 2. 비디오 캡처 장치 구동 (640x480으로 가볍게 처리하여 추론 오버헤드 최소화)
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("[오류] 가상 조향 백그라운드 웹캠 캡처를 열 수 없습니다.")
            self.running = False
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)

        with vision.HandLandmarker.create_from_options(options) as detector:
            while self.running:
                ret, frame = cap.read()
                if not ret:
                    time.sleep(0.01)
                    continue

                # 웹캠 미러링 (거울 효과 적용)
                frame = cv2.flip(frame, 1)

                # MediaPipe 추론용 SRGB 변환 및 이미지 래핑
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                
                timestamp_ms = int(time.time() * 1000)
                results = detector.detect_for_video(mp_image, timestamp_ms)

                # 조향 상태 변수 임시 연산
                detected = False
                left_fist = False
                right_fist = False
                left_palm = None
                right_palm = None
                angle = 0.0

                if results.hand_landmarks:
                    # 감지된 손 분류
                    for hand_lms, handedness_list in zip(results.hand_landmarks, results.handedness):
                        hand_label = handedness_list[0].category_name
                        is_right = (hand_label == "Left")  # Mirror flip 보정 기준
                        
                        fist_state = self._is_fist(hand_lms, hand_label)
                        palm_center = hand_lms[9]  # 중지 MCP(9)를 중심점으로 사용

                        if is_right:
                            right_palm = (palm_center.x, palm_center.y)
                            right_fist = fist_state
                        else:
                            left_palm = (palm_center.x, palm_center.y)
                            left_fist = fist_state

                    detected = (left_palm is not None and right_palm is not None)

                    # 양손 주먹 감지 성공 시 조향 각도 연산
                    if detected and left_fist and right_fist:
                        dx = right_palm[0] - left_palm[0]
                        dy = right_palm[1] - left_palm[1]
                        
                        # 라디안 -> 디그리 변환 (-180 ~ 180)
                        calc_angle = math.degrees(math.atan2(dy, dx))
                        # 최대 조향각 +-45도 임계점 제한
                        angle = max(-45.0, min(45.0, calc_angle))

                # 스레드 안전 락을 걸고 연산값 글로벌 복사
                with self.lock:
                    self.detected = detected
                    self.left_fist = left_fist
                    self.right_fist = right_fist
                    self.left_palm = left_palm
                    self.right_palm = right_palm
                    
                    # 관성 필터링 (조향 튐 완화)
                    if detected and left_fist and right_fist:
                        self.angle = self.angle * 0.85 + angle * 0.15
                    else:
                        self.angle = self.angle * 0.90 # 핸들 원위치 관성 복귀
                    
                    self.raw_frame = frame.copy()
                    self.hand_results = results

                # CPU 과부하 방지 가벼운 슬립
                time.sleep(0.015)

        cap.release()

    def get_steering_state(self):
        """Pygame 메인 스레드가 호출하는 안전한 데이터 조회 인터페이스."""
        with self.lock:
            return {
                "angle": self.angle,
                "detected": self.detected,
                "left_fist": self.left_fist,
                "right_fist": self.right_fist,
                "left_palm": self.left_palm,
                "right_palm": self.right_palm,
                "raw_frame": self.raw_frame.copy() if self.raw_frame is not None else None,
                "hand_results": self.hand_results
            }
