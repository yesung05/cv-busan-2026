# MediaPipe 개발 환경 구축 가이드 (uv 기반)

> 작성 기준: MediaPipe v0.10.x / Python 3.12 / Windows  
> 패키지 매니저: [uv](https://docs.astral.sh/uv/)

---

## ⚠️ 사전 주의 — Python 버전 호환성

> **현재 프로젝트는 Python 3.13을 사용하지만, MediaPipe 0.10.x는 Python 3.13을 지원하지 않습니다.**
>
> MediaPipe는 사전 컴파일된 바이너리 휠(wheel)만 제공하며, Python 3.13의 ABI 변경으로 인해
> 설치 자체가 불가능합니다. **MediaPipe 전용 환경은 Python 3.12 이하로 별도 구성해야 합니다.**

| Python 버전 | MediaPipe 0.10.x 지원 |
|---|---|
| 3.10 | ✅ 지원 |
| 3.11 | ✅ 지원 |
| **3.12** | ✅ 지원 (권장) |
| 3.13 | ❌ 미지원 |

---

## 1. 프로젝트 구조 개요

```
cv-busan-2026/
├── .python-version        # 기본 Python 버전 (현재: 3.13)
├── .venv/                 # 기본 가상 환경 (Python 3.13)
├── .venv-mediapipe/       # MediaPipe 전용 환경 (Python 3.12) ← 새로 생성
├── pyproject.toml         # uv 프로젝트 설정
├── uv.lock                # 잠금 파일 (재현 가능한 빌드)
├── requirements.txt       # pip 호환 의존성 목록
└── SETUP_MEDIAPIPE.md     # 이 문서
```

현재 `.python-version`이 `3.13`으로 설정되어 있으므로, MediaPipe 실습을 위해서는
**Python 3.12 기반의 별도 가상 환경**을 구성합니다.

---

## 2. uv 설치 확인

```powershell
# uv 버전 확인
uv --version

# 설치가 안 되어 있다면 (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

---

## 3. Python 3.12 설치 (uv로 관리)

`uv`는 Python 인터프리터 자체도 자동으로 설치·관리할 수 있습니다.

```powershell
# Python 3.12 최신 패치 버전 설치
uv python install 3.12

# 설치된 Python 목록 확인
uv python list
```

---

## 4. MediaPipe 전용 가상 환경 생성

프로젝트 루트에서 MediaPipe 전용 `.venv-mediapipe` 환경을 생성합니다.

```powershell
# 프로젝트 루트로 이동
cd D:\DMU\Contest\cv-busan-2026

# Python 3.12 기반 가상 환경 생성
uv venv .venv-mediapipe --python 3.12

# Python 버전 확인
.\.venv-mediapipe\Scripts\python.exe --version
# 출력: Python 3.12.x
```

> `.venv-mediapipe` 폴더명은 기본 `.venv`(Python 3.13)와 충돌하지 않도록 구분합니다.
> `.gitignore`에 `.venv-mediapipe/`를 추가하는 것을 권장합니다.

---

## 5. MediaPipe 및 의존 패키지 설치

### 5.1 가상 환경 활성화

```powershell
# Windows PowerShell
.\.venv-mediapipe\Scripts\Activate.ps1

# 활성화 확인 (프롬프트 앞에 (.venv-mediapipe) 표시)
python --version   # Python 3.12.x
```

### 5.2 핵심 패키지 설치

가상 환경이 활성화된 상태에서 `uv pip`으로 설치합니다.

```powershell
# MediaPipe (CPU 버전)
uv pip install mediapipe

# 함께 필요한 패키지
uv pip install opencv-contrib-python numpy requests

# 설치 결과 확인
uv pip list | Select-String "mediapipe|opencv|numpy"
```

### 5.3 설치 검증

```powershell
python -c "import mediapipe as mp; print(f'MediaPipe version: {mp.__version__}')"
# 출력: MediaPipe version: 0.10.x
```

---

## 6. pyproject.toml 의존성 등록 방법

> 현재 `pyproject.toml`은 `requires-python = ">=3.13"`으로 설정되어 있어
> MediaPipe를 직접 등록하면 충돌이 발생합니다.
> 용도에 맞게 아래 두 가지 방법 중 하나를 선택합니다.

### 방법 A — MediaPipe 전용 `requirements-mediapipe.txt` 별도 관리 (권장)

기존 `requirements.txt`와 별도로 MediaPipe 전용 파일을 유지합니다.

```powershell
# requirements-mediapipe.txt 생성
@"
mediapipe>=0.10.0
opencv-contrib-python>=4.10.0
numpy>=2.0.0
requests>=2.34.0
"@ | Out-File -Encoding utf8 requirements-mediapipe.txt

# .venv-mediapipe 환경에 일괄 설치
uv pip install -r requirements-mediapipe.txt
```

### 방법 B — `pyproject.toml` 버전 요건 변경 (프로젝트 전체를 Python 3.12로 통일하는 경우)

```toml
[project]
name = "cv-busan-2026"
version = "0.1.0"
requires-python = ">=3.12,<3.13"    # 3.12로 제한
dependencies = [
    "numpy>=2.0.0",
    "opencv-contrib-python>=4.10.0",
    "mediapipe>=0.10.0",
    "requests>=2.34.0",
]
```

```powershell
# .python-version도 변경
"3.12" | Out-File .python-version -Encoding utf8 -NoNewline

# 기본 venv 재생성 후 동기화
uv sync
```

---

## 7. VS Code 인터프리터 연동

MediaPipe 코드를 편집할 때 `.venv-mediapipe` 환경을 선택해야 인텔리센스가 정상 동작합니다.

1. `Ctrl + Shift + P` → **"Python: Select Interpreter"** 입력
2. 목록에서 `.venv-mediapipe\Scripts\python.exe` 선택
3. 없으면 **"Enter interpreter path..."** → 직접 입력:
   ```
   D:\DMU\Contest\cv-busan-2026\.venv-mediapipe\Scripts\python.exe
   ```

`.vscode/settings.json`에 아래 설정을 추가하면 폴더 열 때 자동 선택됩니다.

```json
{
  "python.defaultInterpreterPath": "${workspaceFolder}/.venv-mediapipe/Scripts/python.exe"
}
```

---

## 8. MediaPipe 모델 파일 다운로드

Tasks API는 `.task` 또는 `.tflite` 확장자의 모델 파일이 필요합니다.

### 8.1 제공 모델 목록

| 솔루션 | 파일명 | 용도 |
|---|---|---|
| Face Detection | `blaze_face_short_range.tflite` | 얼굴 감지 |
| Face Landmark | `face_landmarker.task` | 468개 얼굴 랜드마크 |
| Hand Landmark | `hand_landmarker.task` | 21개 손 랜드마크 |
| Pose (lite) | `pose_landmarker_lite.task` | 33개 포즈, 경량 |
| Pose (full) | `pose_landmarker_full.task` | 33개 포즈, 고정밀 |
| Object Detection | `efficientdet_lite0.tflite` | 80클래스 객체 감지 |
| Gesture Recognition | `gesture_recognizer.task` | 7종 제스처 인식 |
| Image Segmentation | `selfie_segmenter.tflite` | 인물/배경 분리 |

### 8.2 PowerShell 일괄 다운로드

```powershell
# 저장 폴더 생성
New-Item -ItemType Directory -Force data\models\mediapipe

$base = "https://storage.googleapis.com/mediapipe-models"
$dest = "data\models\mediapipe"

$models = @{
    "face_detector/blaze_face_short_range/float16/latest/blaze_face_short_range.tflite" = "blaze_face_short_range.tflite"
    "face_landmarker/face_landmarker/float16/latest/face_landmarker.task"               = "face_landmarker.task"
    "hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"               = "hand_landmarker.task"
    "pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"     = "pose_landmarker_lite.task"
    "pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task"     = "pose_landmarker_full.task"
    "object_detector/efficientdet_lite0/float32/latest/efficientdet_lite0.tflite"       = "efficientdet_lite0.tflite"
    "gesture_recognizer/gesture_recognizer/float16/latest/gesture_recognizer.task"      = "gesture_recognizer.task"
    "image_segmenter/selfie_segmenter/float16/latest/selfie_segmenter.tflite"          = "selfie_segmenter.tflite"
}

foreach ($path in $models.Keys) {
    $filename = $models[$path]
    $outPath = "$dest\$filename"
    if (Test-Path $outPath) {
        Write-Host "건너뜀: $filename"
    } else {
        Write-Host "다운로드: $filename ..."
        Invoke-WebRequest "$base/$path" -OutFile $outPath
    }
}
Write-Host "완료!"
```

---

## 9. MediaPipe 모델 다운로더 스크립트

`01_mediapipe_model_downloader.py` 파일을 생성하면 Python으로도 실행 가능합니다.

```python
"""MediaPipe 모델 다운로더

실행 방법:
    .\.venv-mediapipe\Scripts\Activate.ps1
    python 01_mediapipe_model_downloader.py
"""

import os
import requests

BASE_URL = "https://storage.googleapis.com/mediapipe-models"
SAVE_DIR = "data/models/mediapipe"

MODELS = {
    "face_detector/blaze_face_short_range/float16/latest/blaze_face_short_range.tflite": "blaze_face_short_range.tflite",
    "face_landmarker/face_landmarker/float16/latest/face_landmarker.task":               "face_landmarker.task",
    "hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task":               "hand_landmarker.task",
    "pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task":     "pose_landmarker_lite.task",
    "pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task":     "pose_landmarker_full.task",
    "object_detector/efficientdet_lite0/float32/latest/efficientdet_lite0.tflite":       "efficientdet_lite0.tflite",
    "gesture_recognizer/gesture_recognizer/float16/latest/gesture_recognizer.task":      "gesture_recognizer.task",
    "image_segmenter/selfie_segmenter/float16/latest/selfie_segmenter.tflite":          "selfie_segmenter.tflite",
}


def download(url: str, dest: str) -> None:
    if os.path.exists(dest):
        print(f"  건너뜀: {os.path.basename(dest)} (이미 존재)")
        return
    print(f"  다운로드 중: {os.path.basename(dest)} ...")
    try:
        r = requests.get(url, stream=True, timeout=120)
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(8192):
                f.write(chunk)
        size_mb = os.path.getsize(dest) / 1024 / 1024
        print(f"  완료: {os.path.basename(dest)} ({size_mb:.1f} MB)")
    except Exception as e:
        if os.path.exists(dest):
            os.remove(dest)
        print(f"  [오류] {e}")


if __name__ == "__main__":
    os.makedirs(SAVE_DIR, exist_ok=True)
    print(f"=== MediaPipe 모델 다운로드 → {SAVE_DIR} ===\n")
    for path, filename in MODELS.items():
        download(f"{BASE_URL}/{path}", f"{SAVE_DIR}/{filename}")
    print("\n완료!")
```

---

## 10. 동작 확인 — 환경 점검 스크립트

```powershell
# 가상 환경 활성화
.\.venv-mediapipe\Scripts\Activate.ps1

# 통합 점검
python -c "
import mediapipe as mp
import cv2
import numpy as np

print('=== MediaPipe 환경 점검 ===')
print(f'mediapipe : {mp.__version__}')
print(f'opencv    : {cv2.__version__}')
print(f'numpy     : {np.__version__}')

from mediapipe.tasks import python as mp_tasks
from mediapipe.tasks.python import vision
print('Tasks API : OK')
print('=== 모든 점검 통과 ===')
"
```

**정상 출력 예시:**
```
=== MediaPipe 환경 점검 ===
mediapipe : 0.10.35
opencv    : 4.13.0
numpy     : 2.4.6
Tasks API : OK
=== 모든 점검 통과 ===
```

---

## 11. 환경 전환 워크플로

| 작업 | 활성화할 환경 | 명령 |
|---|---|---|
| OpenCV 일반 실습 | `.venv` (Python 3.13) | `.\.venv\Scripts\Activate.ps1` |
| MediaPipe 실습 | `.venv-mediapipe` (Python 3.12) | `.\.venv-mediapipe\Scripts\Activate.ps1` |
| 환경 비활성화 | — | `deactivate` |

```powershell
# 현재 활성 인터프리터 확인
python --version
where python
```

---

## 12. .gitignore 추가 설정

```gitignore
# MediaPipe 전용 가상 환경 및 모델 파일
.venv-mediapipe/
data/models/mediapipe/
```

---

## 참고 링크

| 항목 | URL |
|---|---|
| MediaPipe 공식 문서 | https://ai.google.dev/edge/mediapipe/solutions/guide |
| 모델 저장소 (Google Storage) | https://storage.googleapis.com/mediapipe-assets/ |
| GitHub | https://github.com/google-ai-edge/mediapipe |
| uv 공식 문서 | https://docs.astral.sh/uv/ |
| Model Maker (커스텀 학습) | https://ai.google.dev/edge/mediapipe/solutions/model_maker |
