// ──────────────────────────────────────────────
// MediaPipe JS SDK 래퍼 및 가상 스티어링 연산 모듈
// ──────────────────────────────────────────────

export class HandTracker {
  constructor() {
    this.handLandmarker = null;
    this.video = null;
    this.running = false;
    this.loading = false;
    
    // 글로벌 통신 데이터 초기화
    window.steeringData = {
      angle: 0,
      detected: false,
      leftHand: null,  // {x, y}
      rightHand: null, // {x, y}
      leftFist: false,
      rightFist: false,
      rawLandmarks: [] // 시각화용 랜드마크 데이터
    };

    // 손가락 MCP, PIP, TIP 인덱스 정의
    this.fingerIndices = {
      index: [5, 6, 8],
      middle: [9, 10, 12],
      ring: [13, 14, 16],
      pinky: [17, 18, 20]
    };
  }

  async loadModel() {
    if (this.handLandmarker) return;
    this.loading = true;
    console.log("[정보] MediaPipe HandLandmarker 모델 로드 시작...");

    try {
      // index.html에 CDN으로 불러온 글로벌 객체 참조
      const { FilesetResolver, HandLandmarker } = window;
      if (!FilesetResolver || !HandLandmarker) {
        throw new Error("MediaPipe SDK가 index.html에 정상 로드되지 않았습니다.");
      }

      const vision = await FilesetResolver.forVisionTasks(
        "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.8/wasm"
      );

      this.handLandmarker = await HandLandmarker.createFromOptions(vision, {
        baseOptions: {
          modelAssetPath: "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
          delegate: "GPU"
        },
        runningMode: "VIDEO",
        numHands: 2
      });

      this.loading = false;
      console.log("[정보] MediaPipe HandLandmarker 모델 로딩 성공!");
    } catch (error) {
      this.loading = false;
      console.error("[오류] MediaPipe 모델 로드 실패:", error);
      throw error;
    }
  }

  start(videoElement) {
    if (this.running) return;
    this.video = videoElement;
    this.running = true;
    this.detectLoop();
  }

  stop() {
    this.running = false;
  }

  // 각 손가락 펴짐 상태 확인 (y 좌표 기반)
  isFingerExtended(lms, mcp, pip, tip) {
    // 캔버스 좌표계 기준 y값이 작을수록 화면 위쪽(펴짐)
    return lms[tip].y < lms[pip].y && lms[pip].y < lms[mcp].y;
  }

  // 엄지손가락 펴짐 확인 (x 좌표 가로 거리 기반)
  isThumbExtended(lms, handedness) {
    const mcp_x = lms[2].x;
    const tip_x = lms[4].x;
    // Mirror 플립 상태: Right(왼손)은 엄지가 오른쪽(x증가), Left(오른손)은 엄지가 왼쪽(x감소)
    if (handedness === "Right") {
      return tip_x > mcp_x;
    } else {
      return tip_x < mcp_x;
    }
  }

  isFist(lms, handedness) {
    // 엄지를 제외한 검지/중지/약지/새끼 중 펴진 손가락 개수 세기
    let extendedCount = 0;

    // 네 손가락 검사
    for (const key in this.fingerIndices) {
      const [mcp, pip, tip] = this.fingerIndices[key];
      if (this.isFingerExtended(lms, mcp, pip, tip)) {
        extendedCount++;
      }
    }

    // 엄지 검사
    if (this.isThumbExtended(lms, handedness)) {
      extendedCount++;
    }

    // 완전히 다 쥐지 않아도 (1개 이하 펴진 경우) 주먹으로 유연하게 인정하여 조작 편의성 보장
    return extendedCount <= 1;
  }

  detectLoop() {
    if (!this.running || !this.handLandmarker || !this.video) return;

    if (this.video.readyState === 4) { // HAVE_ENOUGH_DATA
      try {
        const startTimeMs = performance.now();
        const results = this.handLandmarker.detectForVideo(this.video, startTimeMs);

        this.processResults(results);
      } catch (e) {
        console.error("[에러] 실시간 손 인식 루프 실패:", e);
      }
    }

    // 60FPS 브라우저 주기 매칭 비동기 반복
    requestAnimationFrame(() => this.detectLoop());
  }

  processResults(results) {
    const sd = window.steeringData;
    
    // 감지 없음 기본값 세팅
    sd.detected = false;
    sd.leftHand = null;
    sd.rightHand = null;
    sd.leftFist = false;
    sd.rightFist = false;
    sd.rawLandmarks = results.multiHandLandmarks || [];

    if (!results.landmarks || results.landmarks.length === 0) {
      // 손 감지 유실 상태
      return;
    }

    let leftPalm = null;
    let rightPalm = null;
    let leftFistState = false;
    let rightFistState = false;

    // 감지된 손 데이터 파싱
    for (let i = 0; i < results.landmarks.length; i++) {
      const lms = results.landmarks[i];
      const handedness = results.handedness[i][0].categoryName; // "Left" or "Right"
      
      // Mirror 플립 기준: Left가 오른손, Right가 왼손
      const isRight = handedness === "Left";
      const palmCenter = lms[9]; // 중지 MCP(9)를 손바닥 중심 기준으로 삼아 안정성 향상
      const fist = this.isFist(lms, handedness);

      if (isRight) {
        rightPalm = { x: palmCenter.x, y: palmCenter.y };
        rightFistState = fist;
      } else {
        leftPalm = { x: palmCenter.x, y: palmCenter.y };
        leftFistState = fist;
      }
    }

    sd.leftHand = leftPalm;
    sd.rightHand = rightPalm;
    sd.leftFist = leftFistState;
    sd.rightFist = rightFistState;
    sd.detected = (leftPalm !== null && rightPalm !== null);

    // 양손이 모두 주먹 ✊ 상태로 감지되었을 때만 핸들 조향각 연산
    if (sd.detected && leftFistState && rightFistState) {
      const dx = rightPalm.x - leftPalm.x;
      const dy = rightPalm.y - leftPalm.y;
      
      // 수평선 대비 두 점의 각도 계산 (라디안 -> 디그리)
      let angle = Math.atan2(dy, dx) * (180 / Math.PI);
      
      // 최대 좌우 45도 범위로 조향 제한
      angle = Math.max(-45, Math.min(45, angle));
      
      // 급격한 핸들 튐 방지 필터링 (0.35 계수 이동 보간)
      sd.angle = sd.angle * 0.65 + angle * 0.35;
    } else {
      // 손이 유실되거나 주먹을 쥐지 않으면 직진(0) 방향으로 서서히 복귀하는 관성 적용
      sd.angle = sd.angle * 0.90;
    }
  }
}

export const tracker = new HandTracker();
