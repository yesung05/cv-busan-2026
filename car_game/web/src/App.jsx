import React, { useState } from "react";
import GameCanvas from "./components/GameCanvas";
import { sfx } from "./components/SFXEngine";
import { 
  Flame, 
  Trophy, 
  Gauge, 
  Activity, 
  Play, 
  RotateCcw, 
  HelpCircle,
  Sparkles,
  Zap
} from "lucide-react";

export default function App() {
  const [isPlaying, setIsPlaying] = useState(false);
  const [isGameOver, setIsGameOver] = useState(false);
  const [requestReset, setRequestReset] = useState(false);
  
  // 실시간 게임 지표 스탯
  const [stats, setStats] = useState({
    hp: 100,
    score: 0,
    speed: 0,
    level: 1
  });

  const handleStartGame = () => {
    // 브라우저 Autoplay Policy 대응을 위해 사용자 상호작용(클릭) 시점에 오디오 컨텍스트 기동
    sfx.init();
    setIsPlaying(true);
    setIsGameOver(false);
    setRequestReset(false);
  };

  const handleGameOver = () => {
    setIsGameOver(true);
  };

  const handleRestart = () => {
    setRequestReset(true);
    setIsGameOver(false);
    setIsPlaying(true);
    // 리셋 시그널 클리어용 타임아웃
    setTimeout(() => {
      setRequestReset(false);
    }, 100);
  };

  const handleStop = () => {
    setIsPlaying(false);
    setIsGameOver(false);
    sfx.stopEngine();
  };

  // HP 게이지 색상 동적 반환
  const getHpBarColor = (hp) => {
    if (hp > 50) return "bg-gradient-to-r from-emerald-500 to-green-400 shadow-[0_0_12px_rgba(16,185,129,0.4)]";
    if (hp > 20) return "bg-gradient-to-r from-amber-500 to-yellow-400 shadow-[0_0_12px_rgba(245,158,11,0.4)]";
    return "bg-gradient-to-r from-rose-500 to-red-500 shadow-[0_0_15px_rgba(239,68,68,0.7)] animate-pulse";
  };

  return (
    <div className="flex flex-row items-center justify-center gap-8 w-screen min-h-screen px-12 py-6 select-none text-white select-none">
      
      {/* ──────────────────────────────────────────────
          좌측 영역: 메인 게임 Canvas 컴포넌트
          ────────────────────────────────────────────── */}
      <div className="relative">
        <GameCanvas
          isPlaying={isPlaying}
          isGameOver={isGameOver}
          onStatsUpdate={setStats}
          onGameOver={handleGameOver}
          requestReset={requestReset}
        />

        {/* 1. 게임 오버 오버레이 패널 */}
        {isGameOver && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/85 backdrop-blur-md rounded-2xl border border-rose-500/20 z-20">
            <Flame className="w-16 h-16 text-rose-500 drop-shadow-[0_0_12px_#ef4444] animate-bounce" />
            <h1 className="text-5xl font-black font-['Outfit'] mt-4 bg-gradient-to-r from-rose-500 via-red-400 to-amber-500 bg-clip-text text-transparent drop-shadow">
              GAME OVER
            </h1>
            
            <p className="text-slate-400 mt-2 font-medium">최종 주행 거리 및 점수</p>
            <div className="text-4xl font-extrabold text-amber-400 mt-1 font-['Outfit'] drop-shadow-[0_0_8px_rgba(245,158,11,0.4)]">
              {stats.score.toLocaleString()} m
            </div>

            <div className="flex gap-4 mt-8">
              <button
                onClick={handleRestart}
                className="flex items-center gap-2 px-6 py-3 bg-gradient-to-r from-amber-500 to-yellow-400 hover:from-amber-600 hover:to-yellow-500 text-black font-bold rounded-xl shadow-lg hover:scale-105 active:scale-95 transition-all duration-150"
              >
                <RotateCcw className="w-5 h-5" /> 다시 시작
              </button>
              <button
                onClick={handleStop}
                className="px-6 py-3 bg-slate-800 hover:bg-slate-700 font-bold rounded-xl border border-white/10 hover:scale-105 active:scale-95 transition-all"
              >
                메인 화면으로
              </button>
            </div>
          </div>
        )}

        {/* 2. 게임 시작 대기용 타이틀 오버레이 */}
        {!isPlaying && !isGameOver && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/80 backdrop-blur-md rounded-2xl z-20">
            <div className="flex items-center gap-2 px-4 py-1.5 rounded-full bg-cyan-500/10 border border-cyan-400/20 text-cyan-400 text-xs font-bold uppercase tracking-widest animate-pulse">
              <Sparkles className="w-3.5 h-3.5" /> Computer Vision Racing
            </div>
            
            <h1 className="text-6xl font-black font-['Outfit'] mt-4 tracking-tight leading-none bg-gradient-to-r from-cyan-400 via-indigo-400 to-purple-500 bg-clip-text text-transparent drop-shadow-lg">
              NEON VECTOR
            </h1>
            <p className="text-slate-400 text-sm mt-3 tracking-wide text-center max-w-md">
              웹캠 카메라 앞에 양손 주먹(✊)을 쥐어 핸들을 만드세요.<br />
              기울이는 각도에 맞춰 자동차가 실시간 반응합니다!
            </p>

            <button
              onClick={handleStartGame}
              className="flex items-center gap-3 mt-8 px-8 py-4 bg-gradient-to-r from-cyan-400 to-blue-500 hover:from-cyan-500 hover:to-blue-600 text-black font-black text-lg rounded-2xl shadow-[0_0_20px_rgba(6,182,212,0.4)] hover:scale-105 active:scale-95 transition-all duration-200"
            >
              <Play className="w-5 h-5 fill-current" /> 주행 시작
            </button>
          </div>
        )}
      </div>

      {/* ──────────────────────────────────────────────
          우측 영역: 네온 스탯 대시보드 & 가이드 (Frosted Glass)
          ────────────────────────────────────────────── */}
      <div className="flex flex-col gap-6 w-[340px] shrink-0">
        
        {/* A. 메인 스탯 대시보드 */}
        <div className="frosted-glass p-6 flex flex-col gap-6 border-cyan-500/10 shadow-[0_0_30px_rgba(6,182,212,0.05)]">
          <div className="flex justify-between items-center border-b border-white/5 pb-3">
            <h2 className="text-xl font-bold font-['Outfit'] flex items-center gap-2 text-cyan-400">
              <Zap className="w-5 h-5 fill-current" /> DASHBOARD
            </h2>
            <span className="text-xs px-2.5 py-0.5 rounded-md bg-white/5 font-semibold text-slate-400 border border-white/5">
              STAGE {stats.level}
            </span>
          </div>

          {/* 1) HP 상태 바 */}
          <div className="flex flex-col gap-2">
            <div className="flex justify-between text-xs font-semibold text-slate-400">
              <span className="flex items-center gap-1"><Activity className="w-3.5 h-3.5" /> VEHICLE STATUS</span>
              <span className="font-bold text-white">{stats.hp}%</span>
            </div>
            <div className="w-full h-2.5 bg-black/45 rounded-full overflow-hidden border border-white/5">
              <div 
                className={`h-full transition-all duration-300 ${getHpBarColor(stats.hp)}`}
                style={{ width: `${stats.hp}%` }}
              />
            </div>
          </div>

          {/* 2) 속도 계기판 */}
          <div className="flex items-center justify-between bg-black/25 p-4 rounded-xl border border-white/5">
            <div className="flex flex-col">
              <span className="text-xs text-slate-400 font-semibold flex items-center gap-1">
                <Gauge className="w-3.5 h-3.5" /> SPEED
              </span>
              <span className="text-3xl font-extrabold font-['Outfit'] text-white mt-1">
                {stats.speed}
              </span>
            </div>
            <span className="text-xs font-bold text-slate-500 mt-4">km/h</span>
          </div>

          {/* 3) 주행 거리 점수 */}
          <div className="flex items-center justify-between bg-black/25 p-4 rounded-xl border border-white/5">
            <div className="flex flex-col">
              <span className="text-xs text-slate-400 font-semibold flex items-center gap-1">
                <Trophy className="w-3.5 h-3.5" /> DISTANCE
              </span>
              <span className="text-3xl font-extrabold font-['Outfit'] text-amber-400 drop-shadow-[0_0_8px_rgba(245,158,11,0.2)] mt-1">
                {stats.score.toLocaleString()}
              </span>
            </div>
            <span className="text-xs font-bold text-slate-500 mt-4">meters</span>
          </div>

          {/* 인게임 수동 컨트롤 버튼 (주행 도중 중단 가능) */}
          {isPlaying && (
            <button
              onClick={handleStop}
              className="w-full py-3 bg-red-500/10 hover:bg-red-500/20 text-red-400 font-bold border border-red-500/20 rounded-xl hover:scale-[1.02] active:scale-[0.98] transition-all"
            >
              주행 강제 중단
            </button>
          )}
        </div>

        {/* B. 가상 조작 방법 안내 가이드 패널 */}
        <div className="frosted-glass p-5 border-white/5">
          <h3 className="text-sm font-bold flex items-center gap-1.5 text-slate-300 border-b border-white/5 pb-2 mb-3">
            <HelpCircle className="w-4 h-4" /> 가상 핸들 주행 팁
          </h3>
          <ul className="text-xs text-slate-400 flex flex-col gap-2.5 list-none p-0 m-0">
            <li className="flex gap-2">
              <span className="text-cyan-400 font-bold">1.</span>
              양손 모두 주먹(✊)을 온전히 쥐어 카메라가 인식할 수 있도록 하세요.
            </li>
            <li className="flex gap-2">
              <span className="text-cyan-400 font-bold">2.</span>
              왼손과 오른손을 잇는 가상의 각도를 핸들 휠처럼 꺾어 조향합니다.
            </li>
            <li className="flex gap-2">
              <span className="text-cyan-400 font-bold">3.</span>
              도로 바깥(오프로드)으로 탈출하면 속도가 급격히 감속되며 HP가 줄어듭니다.
            </li>
            <li className="flex gap-2">
              <span className="text-cyan-400 font-bold">4.</span>
              레벨이 올라갈수록 길을 가로막는 장애물 차량이 나타나므로 재빨리 회피하세요.
            </li>
          </ul>
        </div>

      </div>
    </div>
  );
}
