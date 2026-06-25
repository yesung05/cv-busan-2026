export class SFXEngine {
  constructor() {
    this.ctx = null;
    this.enabled = false;
    this.engineOsc = null;
    this.engineGain = null;
    this.engineFilter = null;
  }

  init() {
    if (this.enabled) return;
    try {
      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioContextClass();
      this.enabled = true;
      this.startEngineSound();
      console.log("[정보] Web Audio API 가동 성공 - 엔진음 및 효과음 노드 합성 완료");
    } catch (e) {
      console.warn("[경고] 브라우저 오디오 디바이스를 초기화할 수 없습니다:", e);
    }
  }

  // 1. 자동차 엔진 가속 주행음 (Sawtooth LFO & Sweep)
  startEngineSound() {
    if (!this.enabled || this.engineOsc) return;

    // 로우패스 바이콰드 필터 연결 (기계음처럼 거친 고주파 깎아내기)
    this.engineFilter = this.ctx.createBiquadFilter();
    this.engineFilter.type = "lowpass";
    this.engineFilter.frequency.setValueAtTime(320, this.ctx.currentTime);

    // 가속 볼륨 조절
    this.engineGain = this.ctx.createGain();
    this.engineGain.gain.setValueAtTime(0.06, this.ctx.currentTime); // 잔잔하게 베이스 볼륨

    // 오실레이터: Sawtooth(톱니파)는 디젤/가속 엔진 소리에 최적
    this.engineOsc = this.ctx.createOscillator();
    this.engineOsc.type = "sawtooth";
    this.engineOsc.frequency.setValueAtTime(75, this.ctx.currentTime); // 기본 시동 RPM 공회전 주파수

    // 연결: Osc -> Filter -> Gain -> Destination
    this.engineOsc.connect(this.engineFilter);
    this.engineFilter.connect(this.engineGain);
    this.engineGain.connect(this.ctx.destination);

    this.engineOsc.start(0);
  }

  setEngineSpeed(normalizedSpeed) {
    if (!this.enabled || !this.engineOsc) return;
    
    // 속도 비율에 연계해 주파수를 70Hz에서 260Hz 사이로 피치 스위프
    const freq = 70 + normalizedSpeed * 190;
    this.engineOsc.frequency.setTargetAtTime(freq, this.ctx.currentTime, 0.08);

    // 속도가 빠를수록 엔진 필터 주파수도 열려서 웅장해짐
    const filterFreq = 300 + normalizedSpeed * 450;
    this.engineFilter.frequency.setTargetAtTime(filterFreq, this.ctx.currentTime, 0.08);

    // 속도가 빠를수록 미세하게 데시벨 증가
    const volume = 0.04 + normalizedSpeed * 0.08;
    this.engineGain.gain.setTargetAtTime(volume, this.ctx.currentTime, 0.1);
  }

  stopEngine() {
    if (this.engineOsc) {
      try {
        this.engineOsc.stop();
        this.engineOsc.disconnect();
      } catch (e) {}
      this.engineOsc = null;
    }
  }

  // 2. 카운트다운 단음 틱
  playTick() {
    if (!this.enabled) return;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    
    osc.type = "sine";
    osc.frequency.setValueAtTime(800, this.ctx.currentTime);
    
    gain.gain.setValueAtTime(0.18, this.ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.08);
    
    osc.start();
    osc.stop(this.ctx.currentTime + 0.08);
  }

  // 3. 레이싱 고! 상승 레이저음
  playGo() {
    if (!this.enabled) return;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    
    osc.type = "sine";
    osc.frequency.setValueAtTime(1000, this.ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(2000, this.ctx.currentTime + 0.35);
    
    gain.gain.setValueAtTime(0.25, this.ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.35);
    
    osc.start();
    osc.stop(this.ctx.currentTime + 0.35);
  }

  // 4. 차량 벽/장애물 박살 충돌음 (화이트 노이즈 기반 버스트)
  playCrash() {
    if (!this.enabled) return;
    const bufferSize = this.ctx.sampleRate * 0.45; // 0.45초 폭발 버퍼
    const buffer = this.ctx.createBuffer(1, bufferSize, this.ctx.sampleRate);
    const data = buffer.getChannelData(0);
    
    // 화이트 노이즈 난수 채우기
    for (let i = 0; i < bufferSize; i++) {
      data[i] = Math.random() * 2 - 1;
    }
    
    const noiseNode = this.ctx.createBufferSource();
    noiseNode.buffer = buffer;
    
    // 폭발음처럼 들리도록 저주파 필터 통과
    const filter = this.ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.setValueAtTime(180, this.ctx.currentTime);
    filter.frequency.exponentialRampToValueAtTime(10, this.ctx.currentTime + 0.45);
    
    const gain = this.ctx.createGain();
    gain.gain.setValueAtTime(0.5, this.ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.45);
    
    noiseNode.connect(filter);
    filter.connect(gain);
    gain.connect(this.ctx.destination);
    
    noiseNode.start();
    noiseNode.stop(this.ctx.currentTime + 0.45);
  }

  // 5. 오프로드 잔디밭 이탈 마찰음
  playWarning() {
    if (!this.enabled) return;
    // 웅웅거리는 낮은 톱니파 비프음 1회
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    
    osc.type = "triangle";
    osc.frequency.setValueAtTime(160, this.ctx.currentTime);
    
    gain.gain.setValueAtTime(0.2, this.ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.15);
    
    osc.start();
    osc.stop(this.ctx.currentTime + 0.15);
  }

  // 6. 스코어 클리어 및 최종 승리음
  playWin() {
    if (!this.enabled) return;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    
    osc.type = "sine";
    const notes = [523.25, 659.25, 783.99, 1046.50]; // 도 미 솔 도 아르페지오
    notes.forEach((freq, idx) => {
      osc.frequency.setValueAtTime(freq, this.ctx.currentTime + idx * 0.08);
    });
    
    gain.gain.setValueAtTime(0.25, this.ctx.currentTime);
    gain.gain.setValueAtTime(0.25, this.ctx.currentTime + 0.24);
    gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.45);
    
    osc.start();
    osc.stop(this.ctx.currentTime + 0.45);
  }

  // 7. 게임 오버 팡파르음
  playGameOver() {
    if (!this.enabled) return;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    
    osc.type = "sawtooth";
    osc.frequency.setValueAtTime(260, this.ctx.currentTime);
    osc.frequency.linearRampToValueAtTime(130, this.ctx.currentTime + 0.5);
    
    gain.gain.setValueAtTime(0.3, this.ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.6);
    
    osc.start();
    osc.stop(this.ctx.currentTime + 0.6);
  }

  // 8. 수동 리셋 스윕음
  playReset() {
    if (!this.enabled) return;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    
    osc.type = "sine";
    osc.frequency.setValueAtTime(100, this.ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(800, this.ctx.currentTime + 0.35);
    
    gain.gain.setValueAtTime(0.25, this.ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.35);
    
    osc.start();
    osc.stop(this.ctx.currentTime + 0.35);
  }
}
export const sfx = new SFXEngine();
