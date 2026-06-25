# Google MediaPipe 기술 문서

> 작성 기준: MediaPipe v0.10.x / Python API (Tasks API)  
> 대상 독자: 컴퓨터 비전 / 머신러닝 전공자

---

## 1. 개요

**MediaPipe**는 Google이 개발한 오픈소스 크로스플랫폼 ML 파이프라인 프레임워크로, 실시간 미디어 스트림(영상, 이미지, 오디오)에 대한 인식 추론을 수행한다.

### 1.1 아키텍처 특징

- **Graph 기반 파이프라인**: 각 처리 단계를 Calculator 노드로 추상화하고, CalculatorGraph로 DAG(Directed Acyclic Graph)를 구성
- **패킷 스트림 모델**: 데이터는 타임스탬프가 부여된 Packet 단위로 흐르며, 비동기 병렬 처리 지원
- **Hardware Acceleration**: GPU(OpenGL ES, Metal, CUDA), DSP, NPU 등 하드웨어 가속 지원
- **TFLite 기반 추론**: 내부 모델은 TensorFlow Lite로 최적화되어 엣지 디바이스에서도 동작

### 1.2 버전 구분

| API | 특징 | 상태 |
|---|---|---|
| Legacy Solutions API (`mp.solutions`) | 구 방식, 간단한 파이프라인 | Deprecated 예정 |
| Tasks API (`mediapipe.tasks`) | 새 방식, 모듈화된 Task 구조 | 현재 권장 |

---

## 2. 설치 및 환경 설정

```bash
pip install mediapipe          # CPU 버전
pip install mediapipe-silicon  # Apple Silicon (M1/M2)
```

```python
# Tasks API 기본 임포트 구조
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
from mediapipe.tasks.python import text
from mediapipe.tasks.python import audio
```

---

## 3. 솔루션별 상세 기술 설명

### 3.1 Face Detection

#### 개요
BlazeFace 모델 기반의 경량 얼굴 감지기. 단일 이미지 또는 실시간 스트림에서 복수의 얼굴을 감지한다.

#### 모델 구조
- **BlazeFace**: MobileNet 계열의 경량 CNN. 입력 해상도 128×128 또는 256×256
- **Single-Shot Detector(SSD)** 방식 + 앵커 기반 bounding box 회귀
- Short-range 모델(2m 이내)과 Full-range 모델(5m 이내) 두 가지 제공

#### 출력값
```
Detection:
  ├── bounding_box: NormalizedRect (xmin, ymin, width, height)
  └── keypoints: 6개 랜드마크
        ├── 0: 오른쪽 눈
        ├── 1: 왼쪽 눈
        ├── 2: 코 끝
        ├── 3: 입 중앙
        ├── 4: 오른쪽 귀 이주
        └── 5: 왼쪽 귀 이주
```

#### 코드 예시 (Tasks API)
```python
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

BaseOptions = mp.tasks.BaseOptions
FaceDetector = vision.FaceDetector
FaceDetectorOptions = vision.FaceDetectorOptions
VisionRunningMode = vision.RunningMode

options = FaceDetectorOptions(
    base_options=BaseOptions(model_asset_path='blaze_face_short_range.tflite'),
    running_mode=VisionRunningMode.IMAGE,
    min_detection_confidence=0.5,
    min_suppression_threshold=0.3  # NMS IoU 임계값
)

with FaceDetector.create_from_options(options) as detector:
    mp_image = mp.Image.create_from_file('image.jpg')
    result = detector.detect(mp_image)
    for det in result.detections:
        bbox = det.bounding_box
        print(f"얼굴 위치: ({bbox.origin_x}, {bbox.origin_y}), 크기: {bbox.width}x{bbox.height}")
```

#### 주요 파라미터
| 파라미터 | 설명 | 권장값 |
|---|---|---|
| `min_detection_confidence` | 감지 신뢰도 최소 임계값 | 0.5 |
| `min_suppression_threshold` | NMS IoU 임계값 | 0.3 |
| `model_selection` | 0=short-range, 1=full-range | 용도에 따라 |

---

### 3.2 Face Landmark Detection (Face Mesh)

#### 개요
얼굴에서 **468개** (with attention: **478개**) 3D 랜드마크를 추출한다. Face Detection → Mesh 추론의 2단계 파이프라인 구조.

#### 모델 파이프라인
```
입력 이미지
    │
    ▼
BlazeFace (얼굴 ROI 추출)
    │
    ▼
FaceMesh CNN (ROI crop → 192×192 입력)
    │
    ▼
468개 (x, y, z) 좌표 출력
    z축: 얼굴 깊이 정보 (상대적 값, 카메라 기준 아님)
```

#### 좌표 구조
- 모든 좌표는 **정규화(0~1)** 된 값
- `x`, `y`: 이미지 너비/높이에 대한 비율
- `z`: 얼굴 중심 깊이 기준 상대값 (단위: 이미지 너비)

#### 주요 랜드마크 인덱스 (선별)
```python
# 얼굴 주요 부위 인덱스 (FaceMesh 기준)
LANDMARKS = {
    "nose_tip":       4,
    "chin":           152,
    "left_eye":       [33, 7, 163, 144, 145, 153, 154, 155, 133],
    "right_eye":      [362, 382, 381, 380, 374, 373, 390, 249, 263],
    "left_eyebrow":   [70, 63, 105, 66, 107],
    "right_eyebrow":  [336, 296, 334, 293, 300],
    "lips_outer":     [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409],
}
```

#### 활용: 눈 깜빡임(EAR) 계산
```python
import numpy as np

def eye_aspect_ratio(landmarks, eye_indices):
    """Eye Aspect Ratio (EAR) - 졸음 감지 등에 활용"""
    pts = np.array([(landmarks[i].x, landmarks[i].y) for i in eye_indices])
    # 수직 거리 평균
    A = np.linalg.norm(pts[1] - pts[5])
    B = np.linalg.norm(pts[2] - pts[4])
    # 수평 거리
    C = np.linalg.norm(pts[0] - pts[3])
    return (A + B) / (2.0 * C)
```

#### Attention Mesh (478 랜드마크)
- 기존 468개에 눈 주위 10개 랜드마크 추가
- 아이리스(홍채) 트래킹 가능 → 시선 추정(Gaze Estimation)에 활용
- `refine_landmarks=True` 옵션으로 활성화

---

### 3.3 Hand Landmark Detection

#### 개요
손 1개당 **21개** 3D 랜드마크를 추출. Palm Detection → Hand Landmark의 2단계 구조.

#### 랜드마크 구조
```
WRIST (0)
│
├── THUMB_CMC(1) → MCP(2) → IP(3) → TIP(4)
├── INDEX:  MCP(5) → PIP(6) → DIP(7) → TIP(8)
├── MIDDLE: MCP(9) → PIP(10) → DIP(11) → TIP(12)
├── RING:   MCP(13) → PIP(14) → DIP(15) → TIP(16)
└── PINKY:  MCP(17) → PIP(18) → DIP(19) → TIP(20)

MCP: Metacarpophalangeal joint (손허리손가락관절)
PIP: Proximal Interphalangeal joint (근위지절간관절)
DIP: Distal Interphalangeal joint (원위지절간관절)
```

#### 손가락 굽힘 판별 로직
```python
def is_finger_extended(landmarks, finger_mcp, finger_pip, finger_tip):
    """손가락 펴짐 여부 판별 - y좌표 기반 (이미지 좌표계)"""
    tip_y = landmarks[finger_tip].y
    pip_y = landmarks[finger_pip].y
    mcp_y = landmarks[finger_mcp].y
    # y값이 작을수록 화면 위쪽 → tip이 pip보다 위에 있으면 펴진 상태
    return tip_y < pip_y < mcp_y

# 손가락별 인덱스 [MCP, PIP, TIP]
FINGER_INDICES = {
    "index":  [5, 6, 8],
    "middle": [9, 10, 12],
    "ring":   [13, 14, 16],
    "pinky":  [17, 18, 20],
}
```

#### 손 좌우 판별
```python
# HandLandmarkerResult에서 handedness 활용
for idx, handedness in enumerate(result.handedness):
    hand_label = handedness[0].category_name  # "Left" or "Right"
    # 주의: 이미지 미러링 여부에 따라 Left/Right가 반전될 수 있음
```

---

### 3.4 Pose Estimation

#### 개요
BlazePose 모델 기반으로 전신 **33개** 랜드마크를 추출. RGB 이미지 단독으로 3D 좌표 예측.

#### 랜드마크 구성 (33개)
```
[얼굴]  0:nose, 1:left_eye_inner, 2:left_eye, 3:left_eye_outer
        4:right_eye_inner, 5:right_eye, 6:right_eye_outer
        7:left_ear, 8:right_ear, 9:mouth_left, 10:mouth_right

[상체]  11:left_shoulder, 12:right_shoulder
        13:left_elbow, 14:right_elbow
        15:left_wrist, 16:right_wrist
        17:left_pinky, 18:right_pinky, 19:left_index, 20:right_index
        21:left_thumb, 22:right_thumb

[하체]  23:left_hip, 24:right_hip
        25:left_knee, 26:right_knee
        27:left_ankle, 28:right_ankle
        29:left_heel, 30:right_heel
        31:left_foot_index, 32:right_foot_index
```

#### 좌표 표현
- `x`, `y`: 정규화 좌표 (0~1)
- `z`: 엉덩이 중심점 기준 상대 깊이 (단위: 이미지 너비), 음수 = 카메라 쪽
- `visibility`: 랜드마크 가시성 신뢰도 (0~1)
- `presence`: 랜드마크 존재 신뢰도 (0~1)

#### 관절 각도 계산
```python
import numpy as np

def calculate_angle(a, b, c):
    """
    세 점 a-b-c에서 b를 꼭짓점으로 하는 각도 계산 (degree)
    활용: 팔꿈치 각도, 무릎 각도 등
    """
    a = np.array([a.x, a.y])
    b = np.array([b.x, b.y])
    c = np.array([c.x, c.y])

    ba = a - b
    bc = c - b

    cosine = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-6)
    angle = np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0)))
    return angle

# 예: 오른쪽 팔꿈치 각도
landmarks = result.pose_landmarks[0]
angle = calculate_angle(
    landmarks[12],  # right_shoulder
    landmarks[14],  # right_elbow
    landmarks[16],  # right_wrist
)
```

#### 모델 복잡도 옵션
| `model_complexity` | 속도 | 정확도 | 용도 |
|---|---|---|---|
| 0 | 빠름 | 낮음 | 모바일, 실시간 |
| 1 | 중간 | 중간 | 기본값 |
| 2 | 느림 | 높음 | 오프라인 분석 |

---

### 3.5 Holistic (통합 솔루션)

#### 개요
Face Mesh + Pose + Hand를 **단일 파이프라인**으로 동시 처리. 각 모델이 독립 실행 시보다 효율적 (Pose ROI로 Hand 위치 추정 → Palm Detection 생략).

#### 파이프라인 구조
```
입력 프레임
    │
    ├──► Pose Detection ──► Pose Landmark (33pts)
    │         │
    │         ├──► [Hand ROI 추출] ──► Hand Landmark (21pts × 2)
    │         │
    │         └──► [Face ROI 추출] ──► Face Mesh (468pts)
    │
    └──────────────────────────────────► 통합 결과 반환
```

#### 코드 예시 (Legacy API)
```python
import mediapipe as mp
import cv2

mp_holistic = mp.solutions.holistic
mp_draw = mp.solutions.drawing_utils
mp_styles = mp.solutions.drawing_styles

with mp_holistic.Holistic(
    static_image_mode=False,
    model_complexity=1,
    smooth_landmarks=True,           # 시계열 스무딩 적용
    enable_segmentation=True,        # 인체 세그멘테이션 마스크 출력
    refine_face_landmarks=True,      # Attention Mesh (478pts)
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
) as holistic:
    cap = cv2.VideoCapture(0)
    while cap.isOpened():
        ret, frame = cap.read()
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = holistic.process(rgb)

        # 각 랜드마크 드로잉
        mp_draw.draw_landmarks(frame, result.face_landmarks,
                               mp_holistic.FACEMESH_TESSELATION)
        mp_draw.draw_landmarks(frame, result.left_hand_landmarks,
                               mp_holistic.HAND_CONNECTIONS)
        mp_draw.draw_landmarks(frame, result.right_hand_landmarks,
                               mp_holistic.HAND_CONNECTIONS)
        mp_draw.draw_landmarks(frame, result.pose_landmarks,
                               mp_holistic.POSE_CONNECTIONS)

        cv2.imshow('Holistic', frame)
        if cv2.waitKey(1) & 0xFF == 27:
            break
```

---

### 3.6 Object Detection

#### 개요
EfficientDet 계열 모델 기반 범용 객체 감지. COCO 데이터셋 기준 80개 클래스 지원.

#### 모델 옵션
| 모델 | mAP | 추론속도(CPU) | 용도 |
|---|---|---|---|
| `efficientdet_lite0` | 25.6% | ~37ms | 모바일/실시간 |
| `efficientdet_lite2` | 33.4% | ~82ms | 균형 |
| `efficientdet_lite4` | 41.4% | ~276ms | 고정밀 |

#### 코드 예시 (Tasks API)
```python
from mediapipe.tasks.python.vision import ObjectDetector, ObjectDetectorOptions

options = ObjectDetectorOptions(
    base_options=BaseOptions(model_asset_path='efficientdet_lite0.tflite'),
    running_mode=VisionRunningMode.IMAGE,
    max_results=10,
    score_threshold=0.5,
    category_allowlist=['person', 'car', 'bicycle']  # 특정 클래스만 필터링
)

with ObjectDetector.create_from_options(options) as detector:
    mp_image = mp.Image.create_from_file('image.jpg')
    result = detector.detect(mp_image)
    for det in result.detections:
        cat = det.categories[0]
        print(f"{cat.category_name}: {cat.score:.2f} @ {det.bounding_box}")
```

---

### 3.7 Image Segmentation

#### 개요
DeepLab 계열 또는 Self-Supervised 모델 기반 픽셀 단위 분류. 배경 제거, 인물 분리 등에 활용.

#### 제공 모델
| 모델 | 클래스 | 특징 |
|---|---|---|
| `selfie_segmenter` | 인물/배경 (2) | 실시간 셀피 최적화 |
| `selfie_multiclass_256x256` | 머리/몸/옷/배경 (6) | 부위별 세분화 |
| `deeplab_v3` | PASCAL VOC 21클래스 | 범용 세그멘테이션 |

#### 출력: Confidence Mask
```python
# result.confidence_masks: 클래스별 확률 맵 (float32, 0~1)
# result.category_mask: argmax 결과 (uint8)

mask = result.confidence_masks[0].numpy_view()  # shape: (H, W)
binary_mask = (mask > 0.5).astype(np.uint8) * 255

# 배경 제거 합성
bg = np.zeros_like(frame)
result_img = np.where(
    binary_mask[:, :, np.newaxis] == 255,
    frame,
    bg
)
```

---

### 3.8 Gesture Recognition

#### 개요
Hand Landmark 위에 분류기를 추가하여 제스처를 인식한다.

#### 기본 제공 제스처 (7종)
```
None, Closed_Fist, Open_Palm, Pointing_Up,
Thumb_Down, Thumb_Up, Victory, ILoveYou
```

#### 커스텀 제스처 추가 (MediaPipe Model Maker)
```python
# 커스텀 제스처 학습 파이프라인
from mediapipe_model_maker import gesture_recognizer

# 1. 데이터셋 로드 (디렉터리 구조: dataset/{gesture_name}/*.jpg)
data = gesture_recognizer.Dataset.from_folder(
    dirname='custom_gesture_dataset',
    hparams=gesture_recognizer.HandDataPreprocessingParams()
)
train_data, test_data = data.split(0.8)

# 2. 모델 학습
options = gesture_recognizer.GestureRecognizerOptions(
    hparams=gesture_recognizer.HParams(epochs=50)
)
model = gesture_recognizer.GestureRecognizer.create(
    train_data=train_data,
    validation_data=test_data,
    options=options
)
model.export_model('custom_gesture.task')
```

---

### 3.9 Interactive Image Segmentation

#### 개요
사용자가 지정한 **포인트 또는 사각형 ROI**를 기반으로 SAM(Segment Anything) 계열 경량 모델이 해당 객체를 자동 분할.

```python
from mediapipe.tasks.python.vision import InteractiveSegmenter
from mediapipe.tasks.python.components.containers import NormalizedKeypoint

# 포인트 기반 분할
roi = vision.InteractiveSegmenterRegionOfInterest(
    format=vision.RegionOfInterest.Format.KEYPOINT,
    keypoint=NormalizedKeypoint(x=0.5, y=0.3)  # 정규화 좌표
)
result = segmenter.segment(mp_image, roi)
```

---

## 4. 실행 모드 (RunningMode)

| 모드 | 설명 | 사용 시점 |
|---|---|---|
| `IMAGE` | 단일 이미지 처리, 동기식 | 이미지 파일 처리 |
| `VIDEO` | 비디오 프레임 처리, 타임스탬프 필수 | 오프라인 영상 처리 |
| `LIVE_STREAM` | 비동기 콜백 방식 | 실시간 카메라 스트림 |

### LIVE_STREAM 모드 사용 패턴
```python
import threading

def result_callback(result, output_image, timestamp_ms):
    # 별도 스레드에서 호출됨 — 공유 자원 접근 시 Lock 필요
    with lock:
        latest_result = result

lock = threading.Lock()
options = PoseLandmarkerOptions(
    base_options=BaseOptions(model_asset_path='pose_landmarker.task'),
    running_mode=VisionRunningMode.LIVE_STREAM,
    result_callback=result_callback
)
```

---

## 5. 성능 최적화 기법

### 5.1 GPU 델리게이트 활성화
```python
from mediapipe.tasks.python.core.base_options import BaseOptions

options = FaceLandmarkerOptions(
    base_options=BaseOptions(
        model_asset_path='face_landmarker.task',
        delegate=BaseOptions.Delegate.GPU  # CPU → GPU 전환
    ),
    ...
)
```

### 5.2 스무딩 필터 (Landmark Smoothing)
- OneEuro 필터 또는 Velocity 기반 필터 내장
- `smooth_landmarks=True` (Pose/Hand/Face 공통)
- 떨림 제거에 효과적이나 빠른 움직임 시 지연 발생

### 5.3 트래킹 재사용 (Detection → Tracking)
```
매 프레임: Detection 수행 → 느림
매 프레임: Tracking 재사용 → 빠름 (ROI를 이전 프레임에서 예측)

min_tracking_confidence 낮출수록 트래킹 지속 → 감지 빈도 감소
```

---

## 6. 좌표계 주의사항

```
이미지 좌표계 (x, y):
  ┌──────────── x (0 → 1)
  │
  │
  y (0 → 1)

- 좌상단이 원점 (0, 0)
- 픽셀 변환: px = x * width, py = y * height

3D 좌표 (z축):
- Pose: 엉덩이 중심 기준 상대 깊이
- Face Mesh: 얼굴 중심 기준 상대 깊이
- Hand: 손목 기준 상대 깊이
- 절대적인 미터 단위 깊이가 아님 (단안 카메라의 한계)
```

---

## 7. 모델 다운로드 경로

공식 모델은 Google Storage에서 제공:

| 솔루션 | 모델 파일 |
|---|---|
| Face Detection | `blaze_face_short_range.tflite` |
| Face Landmark | `face_landmarker.task` |
| Hand Landmark | `hand_landmarker.task` |
| Pose Estimation | `pose_landmarker_lite/full/heavy.task` |
| Object Detection | `efficientdet_lite0/2/4.tflite` |
| Gesture Recognition | `gesture_recognizer.task` |
| Image Segmentation | `selfie_segmenter.tflite` |

```bash
# 예시 다운로드 (wget)
wget -q https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task
```

---

## 8. 참고 자료

- 공식 문서: https://ai.google.dev/edge/mediapipe/solutions/guide
- 모델 카드: https://storage.googleapis.com/mediapipe-assets/
- GitHub: https://github.com/google-ai-edge/mediapipe
- Model Maker(커스텀 학습): https://ai.google.dev/edge/mediapipe/solutions/model_maker
