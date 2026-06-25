import React, { useEffect, useRef, useState } from "react";
import { tracker } from "./HandTracker";
import { sfx } from "./SFXEngine";

// ──────────────────────────────────────────────
// 색상 상수 (Neon Theme)
// ──────────────────────────────────────────────
const COLOR_NEON_BLUE = "#00f0ff";
const COLOR_NEON_GREEN = "#50ff50";
const COLOR_NEON_PINK = "#ff3399";
const COLOR_GOLD = "#ffd700";
const COLOR_WHITE = "#ffffff";
const COLOR_DARK_GRAY = "#222621";

export default function GameCanvas({ isPlaying, isGameOver, onStatsUpdate, onGameOver, requestReset }) {
  const canvasRef = useRef(null);
  const videoRef = useRef(null);
  const requestRef = useRef(null);

  // 로컬 게임 상태 변수 (useRef로 60FPS 물리 렌더링 누적 관리)
  const gameFrame = useRef(0);
  const score = useRef(0);
  const hp = useRef(100);
  const speed = useRef(0); // km/h
  const targetSpeed = useRef(120); // 직진 시 기본 목표 속도
  const level = useRef(1);
  const isTransitioning = useRef(false);

  // 플레이어 차량 물리 변수
  const playerX = useRef(500); // 1000px 중앙 기준
  const playerY = 640;
  const carWidth = 40;
  const carHeight = 70;
  
  // 카메라 PiP 영역 설정
  const pipWidth = 240;
  const pipHeight = 180;

  // 게임 요소 컬렉션
  const roadCurveOffset = useRef(0); // 도로가 구불거리는 위상 오프셋
  const roadPoints = useRef([]); // 스크롤되는 도로 데이터 [{y, center, width}]
  const enemies = useRef([]); // 장애물 차량 [{x, y, speed, color}]
  const decor = useRef([]); // 도로 밖 나무/바위 [{x, y, type, side}]
  const grassParticles = useRef([]); // 오프로드 시 휘날리는 잔디 입자

  // 타격 피드백 효과 변수
  const cameraShake = useRef(0);
  const flashRedAlpha = useRef(0);
  const lastCollisionTime = useRef(0);
  const offRoadWarningCooldown = useRef(0);

  // 1. 카메라 가동 및 MediaPipe 핸들러 기동
  useEffect(() => {
    async function startCamera() {
      try {
        await tracker.loadModel();
        
        const constraints = {
          video: { width: 640, height: 480, frameRate: { ideal: 30 } },
          audio: false
        };
        
        const stream = await navigator.mediaDevices.getUserMedia(constraints);
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play();
          
          // 카메라 연결 완료 시 트래커 루프 구동
          tracker.start(videoRef.current);
        }
      } catch (err) {
        console.error("카메라 장치를 활성화할 수 없습니다:", err);
        alert("카메라 사용을 승인해주세요. 가상 주먹 핸들 조향을 위해 웹캠이 필수적입니다.");
      }
    }

    startCamera();

    return () => {
      tracker.stop();
      sfx.stopEngine();
    };
  }, []);

  // 2. 게임 시작/정지 제어에 따른 시동 제어
  useEffect(() => {
    if (isPlaying && !isGameOver) {
      sfx.init();
      sfx.playGo();
      hp.current = 100;
      score.current = 0;
      speed.current = 0;
      level.current = 1;
      playerX.current = 500;
      enemies.current = [];
      decor.current = [];
      grassParticles.current = [];
      initializeRoad();
      
      // 애니메이션 루프 재기동
      requestRef.current = requestAnimationFrame(gameLoop);
    } else {
      sfx.stopEngine();
      cancelAnimationFrame(requestRef.current);
    }

    return () => cancelAnimationFrame(requestRef.current);
  }, [isPlaying, isGameOver]);

  // 3. 재시작 요청 처리
  useEffect(() => {
    if (requestReset) {
      sfx.playReset();
    }
  }, [requestReset]);

  // 도로 초기화
  const initializeRoad = () => {
    roadPoints.current = [];
    const initialWidth = 250;
    // 800픽셀 높이에 대해 아래에서부터 순차적으로 채움
    for (let y = 800; y >= -100; y -= 10) {
      roadPoints.current.push({
        y: y,
        center: 500,
        width: initialWidth
      });
    }
  };

  // ──────────────────────────────────────────────
  // 60 FPS 물리 엔진 및 메인 렌더링 루프
  // ──────────────────────────────────────────────
  const gameLoop = () => {
    if (!isPlaying || isGameOver) return;

    gameFrame.current++;
    
    // 타격 효과 감쇠
    if (cameraShake.current > 0) cameraShake.current -= 0.1;
    if (flashRedAlpha.current > 0) flashRedAlpha.current -= 0.05;
    if (offRoadWarningCooldown.current > 0) offRoadWarningCooldown.current--;

    updatePhysics();
    renderScene();

    requestRef.current = requestAnimationFrame(gameLoop);
  };

  // 4. 물리 업데이트 연산
  const updatePhysics = () => {
    // 1) 레벨에 따른 난이도 보정 (스코어 비례 레벨업)
    const prevLevel = level.current;
    level.current = Math.min(5, Math.floor(score.current / 800) + 1);
    if (level.current > prevLevel) {
      sfx.playWin(); // 레벨업 효과음
    }

    // 2) 속도 게이지 보간
    // 오프로드에 있으면 속도 감점
    const currentRoadPoint = getRoadPointAtY(playerY);
    const halfWidth = currentRoadPoint.width / 2;
    const isOffRoad = Math.abs(playerX.current - currentRoadPoint.center) > halfWidth;

    if (isOffRoad) {
      targetSpeed.current = 60; // 오프로드 최고 시속 60km 제한
      hp.current = Math.max(0, hp.current - 0.05); // 잔디밭 진입 데미지
      
      // 오프로드 이탈 경고 비프음
      if (offRoadWarningCooldown.current === 0) {
        sfx.playWarning();
        offRoadWarningCooldown.current = 20; // 0.33초 간격
      }
      
      // 잔디 튀는 스파크 입자 생성
      if (Math.random() < 0.6) {
        grassParticles.current.push({
          x: playerX.current + (Math.random() * 20 - 10),
          y: playerY + 30,
          vx: (Math.random() - 0.5) * 5,
          vy: Math.random() * 3 + 2,
          life: 1.0,
          decay: 0.04
        });
      }
    } else {
      // 일반 주행 속도 (레벨이 높을수록 기본 크루즈 속도 증가)
      targetSpeed.current = 100 + level.current * 30;
    }

    // 엔진 소리 피치 조절용 속도 반영
    speed.current = speed.current * 0.95 + targetSpeed.current * 0.05;
    const normalizedSpeed = speed.current / 250;
    sfx.setEngineSpeed(normalizedSpeed);

    // 거리/스코어 증가 (속도에 비례)
    score.current += Math.round(speed.current * 0.015);

    // 3) 주먹 조향값 기반 플레이어 차량 수평 이동
    const sd = window.steeringData;
    if (sd.angle !== 0) {
      // 속도가 높을수록 핸들 조향 반사율을 증가시켜 역동성 유도
      const steerFactor = 0.15 + normalizedSpeed * 0.15;
      playerX.current += sd.angle * steerFactor;
    }
    
    // 화면 이탈 방지 벽 바운딩 클램프
    playerX.current = Math.max(100, Math.min(900, playerX.current));

    // 4) 도로 곡선 스크롤 연산
    // speed가 빠를수록 도로의 흐름도 가속
    const scrollStep = Math.round(speed.current * 0.06);
    roadCurveOffset.current += speed.current * 0.00015;

    // 도로 포인트를 아래로 스크롤
    roadPoints.current.forEach(pt => {
      pt.y += scrollStep;
    });

    // 화면 밑으로 내려간 포인트 제거
    roadPoints.current = roadPoints.current.filter(pt => pt.y <= 900);

    // 화면 위쪽에 새로운 도로 포인트 생성 추가
    const curveAmp = 120 + level.current * 20; // 굴곡 폭
    const curveFreq = 0.003 + level.current * 0.001; // 구불거림 주기
    const currentRoadWidth = Math.max(140, 240 - level.current * 20); // 레벨이 오를수록 좁아짐

    while (roadPoints.current[roadPoints.current.length - 1].y > -100) {
      const lastPt = roadPoints.current[roadPoints.current.length - 1];
      const newY = lastPt.y - 10;
      
      // 사인파와 노이즈를 섞어 다이나믹한 도로 굴곡 생성
      const center = 500 + 
        Math.sin(roadCurveOffset.current + newY * curveFreq) * curveAmp +
        Math.sin(roadCurveOffset.current * 0.5 + newY * 0.01) * (curveAmp * 0.3);

      roadPoints.current.push({
        y: newY,
        center: center,
        width: currentRoadWidth
      });
    }

    // 5) 오프로드 나무/바위 데코 스폰 & 스크롤
    decor.current.forEach(d => {
      d.y += scrollStep;
    });
    decor.current = decor.current.filter(d => d.y <= 900);

    if (decor.current.length < 15 && Math.random() < 0.12) {
      // 현재 생성된 도로 상단(-50px) 시점
      const topRoad = roadPoints.current[roadPoints.current.length - 1];
      const leftBoundary = topRoad.center - topRoad.width / 2;
      const rightBoundary = topRoad.center + topRoad.width / 2;
      
      const side = Math.random() < 0.5 ? "left" : "right";
      let spawnX;
      
      if (side === "left") {
        spawnX = Math.random() * (leftBoundary - 50) + 20;
      } else {
        spawnX = Math.random() * (1000 - (rightBoundary + 50)) + rightBoundary + 50;
      }

      decor.current.push({
        x: spawnX,
        y: -60,
        type: Math.random() < 0.75 ? "tree" : "rock",
        size: Math.random() * 25 + 25
      });
    }

    // 6) 장애물 차량 (Enemy Car) 스폰 & 주행 및 충돌 체크
    enemies.current.forEach(e => {
      // 적 차량은 플레이어 속도 대비 상대 속도로 뒤쳐지며 다가옴
      // speed가 높을수록 적 차량이 빠르게 다가오는 레이아웃
      const relativeSpeed = scrollStep - (e.speed * 0.05);
      e.y += relativeSpeed;
    });

    // 화면 밑 탈출 시 제거
    enemies.current = enemies.current.filter(e => e.y <= 900);

    // 난이도별 적 스폰 주기 (레벨이 높을수록 빈번히 출현)
    const spawnThreshold = 0.01 + level.current * 0.006;
    if (enemies.current.length < level.current && Math.random() < spawnThreshold) {
      const topRoad = roadPoints.current[roadPoints.current.length - 1];
      // 도로 안 차선 범위 무작위 정렬
      const offset = (Math.random() - 0.5) * (topRoad.width - 60);
      const enemyX = topRoad.center + offset;
      
      enemies.current.push({
        x: enemyX,
        y: -100,
        width: 38,
        height: 65,
        speed: 80 + Math.random() * 60, // 적 속도 80~140km/h
        color: COLOR_NEON_PINK
      });
    }

    // 충돌 체크 (AABB 바운딩 박스 판정)
    const now = Date.now();
    enemies.current.forEach(e => {
      const collisionDistance = 800; // 충돌 무적 쿨다운 1초
      if (now - lastCollisionTime.current > collisionDistance) {
        const isCollide = 
          playerX.current - carWidth/2 < e.x + e.width/2 &&
          playerX.current + carWidth/2 > e.x - e.width/2 &&
          playerY - carHeight/2 < e.y + e.height/2 &&
          playerY + carHeight/2 > e.y - e.height/2;

        if (isCollide) {
          hp.current = Math.max(0, hp.current - 25); // 충돌 당 25% 라이프 차감
          lastCollisionTime.current = now;
          cameraShake.current = 15; // 화면 흔들림 개시
          flashRedAlpha.current = 0.7; // 피격 플래시
          sfx.playCrash(); // 크래시 오디오 재생

          // 적 차량 튕겨내기 모션
          e.y -= 120;
          e.speed = 0;
        }
      }
    });

    // 7) 잔디 입자 물리 업데이트
    grassParticles.current.forEach(p => {
      p.x += p.vx;
      p.y += p.vy;
      p.life -= p.decay;
    });
    grassParticles.current = grassParticles.current.filter(p => p.life > 0);

    // 8) 실시간 스탯 상위 리포팅
    onStatsUpdate({
      hp: Math.round(hp.current),
      score: score.current,
      speed: Math.round(speed.current),
      level: level.current
    });

    // 9) 게임 오버 체크
    if (hp.current <= 0) {
      sfx.playGameOver();
      onGameOver();
    }
  };

  // 지정한 y 좌표의 도로 속성 조회
  const getRoadPointAtY = (yCoord) => {
    // 가장 가까운 y값 매치 포인트 검색
    const closest = roadPoints.current.reduce((prev, curr) => {
      return Math.abs(curr.y - yCoord) < Math.abs(prev.y - yCoord) ? curr : prev;
    }, roadPoints.current[0]);
    return closest || { center: 500, width: 200 };
  };

  // ──────────────────────────────────────────────
  // 5. 캔버스 그래픽 렌더링
  // ──────────────────────────────────────────────
  const renderScene = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");

    // 카메라 흔들림 변위 계산
    let shakeX = 0;
    let shakeY = 0;
    if (cameraShake.current > 0) {
      shakeX = (Math.random() - 0.5) * cameraShake.current;
      shakeY = (Math.random() - 0.5) * cameraShake.current;
    }

    ctx.save();
    ctx.translate(shakeX, shakeY);

    // 1) 전체 화면 잔디밭 배경 드로잉 (오프로드 녹색)
    ctx.fillStyle = "#0c2810";
    ctx.fillRect(0, 0, 1000, 800);

    // 2) 구불구불한 도로 그리기
    ctx.fillStyle = "#1b1d22"; // 아스팔트 색상
    ctx.beginPath();
    // 왼쪽 경계선 트래킹
    ctx.moveTo(roadPoints.current[0].center - roadPoints.current[0].width/2, roadPoints.current[0].y);
    for (let i = 1; i < roadPoints.current.length; i++) {
      ctx.lineTo(roadPoints.current[i].center - roadPoints.current[i].width/2, roadPoints.current[i].y);
    }
    // 오른쪽 경계선 거꾸로 트래킹
    for (let i = roadPoints.current.length - 1; i >= 0; i--) {
      ctx.lineTo(roadPoints.current[i].center + roadPoints.current[i].width/2, roadPoints.current[i].y);
    }
    ctx.closePath();
    ctx.fill();

    // 3) 도로 사이드 숄더 및 붉은색/백색 네온 데코 경계선 그리기
    ctx.lineWidth = 4;
    // 왼쪽 어깨선
    ctx.strokeStyle = COLOR_NEON_BLUE;
    ctx.beginPath();
    ctx.moveTo(roadPoints.current[0].center - roadPoints.current[0].width/2, roadPoints.current[0].y);
    for (let i = 1; i < roadPoints.current.length; i++) {
      ctx.lineTo(roadPoints.current[i].center - roadPoints.current[i].width/2, roadPoints.current[i].y);
    }
    ctx.stroke();

    // 오른쪽 어깨선
    ctx.strokeStyle = COLOR_NEON_GREEN;
    ctx.beginPath();
    ctx.moveTo(roadPoints.current[0].center + roadPoints.current[0].width/2, roadPoints.current[0].y);
    for (let i = 1; i < roadPoints.current.length; i++) {
      ctx.lineTo(roadPoints.current[i].center + roadPoints.current[i].width/2, roadPoints.current[i].y);
    }
    ctx.stroke();

    // 4) 중앙 점선 애니메이션 차선
    ctx.strokeStyle = "rgba(255, 255, 255, 0.4)";
    ctx.lineWidth = 3;
    ctx.setLineDash([20, 20]);
    // speed 비례 점선 차선 스크롤 오프셋
    ctx.lineDashOffset = -gameFrame.current * (speed.current * 0.12);
    ctx.beginPath();
    ctx.moveTo(roadPoints.current[0].center, roadPoints.current[0].y);
    for (let i = 1; i < roadPoints.current.length; i++) {
      ctx.lineTo(roadPoints.current[i].center, roadPoints.current[i].y);
    }
    ctx.stroke();
    ctx.setLineDash([]); // 대시 리셋

    // 5) 오프로드 데코레이션 그리기 (나무 & 돌)
    decor.current.forEach(d => {
      if (d.type === "tree") {
        // 네온 스타일 삼각형 나무 그리기
        ctx.fillStyle = "#1e5e2e";
        ctx.strokeStyle = COLOR_NEON_GREEN;
        ctx.lineWidth = 1.5;
        
        ctx.beginPath();
        ctx.moveTo(d.x, d.y - d.size);
        ctx.lineTo(d.x - d.size/2, d.y);
        ctx.lineTo(d.x + d.size/2, d.y);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        
        // 줄기
        ctx.fillStyle = "#4a2c11";
        ctx.fillRect(d.x - 3, d.y, 6, d.size * 0.3);
      } else {
        // 돌
        ctx.fillStyle = "#333e48";
        ctx.strokeStyle = "#8090a0";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(d.x, d.y, d.size * 0.45, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }
    });

    // 6) 오프로드 잔디 입자 렌더링
    grassParticles.current.forEach(p => {
      ctx.fillStyle = `rgba(120, 255, 120, ${p.life})`;
      ctx.fillRect(p.x, p.y, 5, 5);
    });

    // 7) 장애물 차량 (Enemy Car) 렌더링
    enemies.current.forEach(e => {
      // 차체 둥근 사각형 그리기 (네온 핑크)
      ctx.fillStyle = COLOR_NEON_PINK;
      ctx.shadowColor = COLOR_NEON_PINK;
      ctx.shadowBlur = 12;
      ctx.fillRect(e.x - e.width/2, e.y - e.height/2, e.width, e.height);
      ctx.shadowBlur = 0; // 섀도우 해제
      
      // 헤드라이트 (붉은 후미등이 플레이어 쪽을 향하므로 위에 전조등, 아래에 붉은 미등)
      ctx.fillStyle = COLOR_GOLD; // 전조등
      ctx.fillRect(e.x - e.width/2 + 5, e.y - e.height/2 - 2, 6, 4);
      ctx.fillRect(e.x + e.width/2 - 11, e.y - e.height/2 - 2, 6, 4);
      
      ctx.fillStyle = COLOR_RED; // 후미등
      ctx.fillRect(e.x - e.width/2 + 5, e.y + e.height/2 - 2, 6, 4);
      ctx.fillRect(e.x + e.width/2 - 11, e.y + e.height/2 - 2, 6, 4);

      // 바퀴 데코
      ctx.fillStyle = "#111";
      ctx.fillRect(e.x - e.width/2 - 3, e.y - e.height/3, 3, 14);
      ctx.fillRect(e.x + e.width/2, e.y - e.height/3, 3, 14);
      ctx.fillRect(e.x - e.width/2 - 3, e.y + e.height/5, 3, 14);
      ctx.fillRect(e.x + e.width/2, e.y + e.height/5, 3, 14);
    });

    // 8) 플레이어 차량 (Player Car) 렌더링
    // 피격 충돌 무적 깜빡임 연출
    const now = Date.now();
    const isInvincible = now - lastCollisionTime.current < 800;
    const drawPlayer = !isInvincible || Math.floor(now / 100) % 2 === 0;

    if (drawPlayer) {
      ctx.save();
      // 가상 핸들 스티어링 회전 각도 연계 차량 미세 롤링 틸팅 회전
      ctx.translate(playerX.current, playerY);
      const rollAngle = (window.steeringData.angle / 45) * 0.08;
      ctx.rotate(rollAngle);

      // 네온 블루 플레이어 차체
      ctx.fillStyle = COLOR_NEON_BLUE;
      ctx.shadowColor = COLOR_NEON_BLUE;
      ctx.shadowBlur = 15;
      ctx.fillRect(-carWidth/2, -carHeight/2, carWidth, carHeight);
      ctx.shadowBlur = 0; // 섀도우 해제

      // 전조등 (위로 빔)
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(-carWidth/2 + 5, -carHeight/2 - 4, 6, 4);
      ctx.fillRect(carWidth/2 - 11, -carHeight/2 - 4, 6, 4);
      
      // 후미등 (붉은 미등 아래쪽)
      ctx.fillStyle = COLOR_RED;
      ctx.fillRect(-carWidth/2 + 5, carHeight/2, 6, 4);
      ctx.fillRect(carWidth/2 - 11, carHeight/2, 6, 4);

      // 휠 데코레이션
      ctx.fillStyle = "#09090b";
      ctx.fillRect(-carWidth/2 - 4, -carHeight/3, 4, 16);
      ctx.fillRect(carWidth/2, -carHeight/3, 4, 16);
      ctx.fillRect(-carWidth/2 - 4, carHeight/5, 4, 16);
      ctx.fillRect(carWidth/2, carHeight/5, 4, 16);

      ctx.restore();
    }

    // 9) 피격 붉은색 플래시 오버레이
    if (flashRedAlpha.current > 0) {
      ctx.fillStyle = `rgba(255, 0, 0, ${flashRedAlpha.current})`;
      ctx.fillRect(0, 0, 1000, 800);
    }

    ctx.restore(); // 카메라 쉐이크 복원

    // 10) 웹캠 PiP 렌더링 & 미니맵 오버레이 (화면 우상단 고정 배치)
    renderWebcamPip(ctx, w);
  };

  // 웹캠 비디오 및 손 랜드마크 PiP 오버레이 합성
  const renderWebcamPip = (ctx, canvasWidth) => {
    const video = videoRef.current;
    if (!video) return;

    const pipX = canvasWidth - pipWidth - 30; // 우상단 여백 30px
    const pipY = 30;

    ctx.save();
    
    // PiP 테두리 둥글게 클리핑 및 반투명 뒷박스
    ctx.fillStyle = "rgba(10, 15, 25, 0.9)";
    ctx.fillRect(pipX - 2, pipY - 2, pipWidth + 4, pipHeight + 4);
    ctx.strokeStyle = COLOR_NEON_BLUE;
    ctx.lineWidth = 2;
    ctx.strokeRect(pipX - 2, pipY - 2, pipWidth + 4, pipHeight + 4);

    // 웹캠 픽셀 복사 그리기
    if (video.readyState === 4) {
      ctx.drawImage(video, pipX, pipY, pipWidth, pipHeight);
    }

    // 손 랜드마크 비전 정보 오버레이 드로잉 (거울 모드로 x축 반전)
    const sd = window.steeringData;
    if (sd.rawLandmarks && sd.rawLandmarks.length > 0) {
      ctx.lineWidth = 1.5;
      
      // 관절 연결선 그리기
      const handConnections = [
        [0, 1], [1, 2], [2, 3], [3, 4],
        [0, 5], [5, 6], [6, 7], [7, 8],
        [0, 9], [9, 10], [10, 11], [11, 12],
        [0, 13], [13, 14], [14, 15], [15, 16],
        [0, 17], [17, 18], [18, 19], [19, 20],
        [5, 9], [9, 13], [13, 17]
      ];

      sd.rawLandmarks.forEach((lms, handIdx) => {
        // 손가락이 주먹 ✊ 상태인지에 따라 다른 관절 네온 컬러 적용
        const isFistHand = handIdx === 0 ? sd.leftFist : sd.rightFist;
        const color = isFistHand ? COLOR_NEON_PINK : COLOR_NEON_BLUE;
        ctx.strokeStyle = color;
        ctx.fillStyle = COLOR_WHITE;

        // 마디선
        handConnections.forEach(([a, b]) => {
          const x1 = pipX + (1 - lms[a].x) * pipWidth; // 거울 반전
          const y1 = pipY + lms[a].y * pipHeight;
          const x2 = pipX + (1 - lms[b].x) * pipWidth;
          const y2 = pipY + lms[b].y * pipHeight;
          
          ctx.beginPath();
          ctx.moveTo(x1, y1);
          ctx.lineTo(x2, y2);
          ctx.stroke();
        });

        // 랜드마크 관절 점 그리기
        lms.forEach((lm, idx) => {
          const px = pipX + (1 - lm.x) * pipWidth;
          const py = pipY + lm.y * pipHeight;
          ctx.beginPath();
          ctx.arc(px, py, idx === 9 || idx === 0 ? 4 : 2.5, 0, Math.PI * 2);
          ctx.fill();
        });
      });
    }

    // [조향 휠 가이드라인] 양손 주먹 연결선 및 각도 스위프선 렌더링
    if (sd.detected && sd.leftHand && sd.rightHand && sd.leftFist && sd.rightFist) {
      // 랜드마크의 거울 반전 보정 좌표계 계산
      const lx = pipX + (1 - sd.leftHand.x) * pipWidth;
      const ly = pipY + sd.leftHand.y * pipHeight;
      const rx = pipX + (1 - sd.rightHand.x) * pipWidth;
      const ry = pipY + sd.rightHand.y * pipHeight;

      // 두 주먹 중앙 좌표
      const cx = (lx + rx) / 2;
      const cy = (ly + ry) / 2;

      // 두 주먹 연결선 (가상 핸들 대 축)
      ctx.lineWidth = 3.5;
      ctx.strokeStyle = COLOR_NEON_PINK;
      ctx.shadowColor = COLOR_NEON_PINK;
      ctx.shadowBlur = 8;
      ctx.beginPath();
      ctx.moveTo(lx, ly);
      ctx.lineTo(rx, ry);
      ctx.stroke();
      ctx.shadowBlur = 0; // 그림자 복원

      // 각 손목 지점의 큼직한 핸들 파지 네온 링 표시
      ctx.strokeStyle = COLOR_NEON_PINK;
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.arc(lx, ly, 10, 0, Math.PI * 2);
      ctx.stroke();
      
      ctx.beginPath();
      ctx.arc(rx, ry, 10, 0, Math.PI * 2);
      ctx.stroke();

      // 수평 기준 점선 표시
      ctx.strokeStyle = "rgba(255,255,255,0.3)";
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(cx - 50, cy);
      ctx.lineTo(cx + 50, cy);
      ctx.stroke();
      ctx.setLineDash([]);

      // 스티어링 각도 텍스트 노출
      ctx.fillStyle = COLOR_GOLD;
      ctx.font = "bold 14px 'Outfit', sans-serif";
      ctx.textAlign = "center";
      const deg_txt = `${Math.round(sd.angle)}°`;
      ctx.fillText(deg_txt, cx, cy - 14);
    } else {
      // 핸들이 잡히지 않았을 때 가이드 경고
      ctx.fillStyle = "rgba(255, 60, 60, 0.9)";
      ctx.font = "bold 13px 'Inter', sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("양손 주먹 ✊ 핸들 조작 대기", pipX + pipWidth/2, pipY + pipHeight - 16);
    }

    ctx.restore();
  };

  return (
    <div className="relative overflow-hidden w-[1000px] h-[800px] rounded-2xl border border-white/10 shadow-2xl">
      {/* 백그라운드 웹캠 미러 비디오 태그 (DOM에 노출하되 화면에서 가려둠) */}
      <video
        ref={videoRef}
        className="absolute top-0 left-0 -scale-x-100 opacity-0 pointer-events-none w-[320px] h-[240px]"
        playsInline
        muted
      />
      
      {/* 실제 60 FPS 드로잉용 HTML5 캔버스 */}
      <canvas
        ref={canvasRef}
        width={1000}
        height={800}
        className="block bg-black"
      />
    </div>
  );
}
