import math
import numpy as np
import pygame

class SFXManager:
    def __init__(self):
        self.enabled = False
        self.channels = 1
        self.engine_channel = None
        self.engine_sound = None

        # pygame mixer 초기화
        try:
            pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
            mixer_init = pygame.mixer.get_init()
            if mixer_init:
                self.channels = mixer_init[2]  # 1(모노) 또는 2(스테레오)
            
            self._generate_static_sounds()
            self.enabled = True
            print(f"[정보] Pygame 오디오 믹서 초기화 성공 - 실시간 SFX 엔진 가동 ({'스테레오' if self.channels == 2 else '모노'})")
        except Exception as e:
            self.enabled = False
            print(f"[경고] 오디오 장치를 초기화할 수 없습니다 (SFX 비활성화됨): {e}")

    def _convert_to_mixer_format(self, wave: np.ndarray, volume: float = 0.5) -> pygame.mixer.Sound:
        """1차원 mono 오디오 신호파를 믹서 채널 설정에 맞춰 pygame Sound로 변환."""
        scaled_wave = wave * volume * 32767
        if self.channels == 2:
            stereo_wave = np.column_stack((scaled_wave, scaled_wave))
            audio_data = stereo_wave.astype(np.int16)
        else:
            audio_data = scaled_wave.astype(np.int16)
        return pygame.sndarray.make_sound(audio_data)

    def _synthesize_sine(self, freq: float, duration: float, volume: float = 0.5, fade: bool = True) -> pygame.mixer.Sound:
        sample_rate = 44100
        t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
        wave = np.sin(2 * np.pi * freq * t)
        if fade:
            envelope = np.linspace(1.0, 0.0, len(t))
            wave = wave * envelope
        return self._convert_to_mixer_format(wave, volume)

    def _synthesize_sweep(self, start_freq: float, end_freq: float, duration: float, volume: float = 0.5) -> pygame.mixer.Sound:
        sample_rate = 44100
        num_samples = int(sample_rate * duration)
        t = np.linspace(0, duration, num_samples, endpoint=False)
        freq = np.linspace(start_freq, end_freq, num_samples)
        phase = 2 * np.pi * freq * t
        wave = np.sin(phase)
        envelope = np.linspace(1.0, 0.0, num_samples)
        wave = wave * envelope
        return self._convert_to_mixer_format(wave, volume)

    def _synthesize_arpeggio(self, freqs: list[float], note_duration: float, volume: float = 0.5) -> pygame.mixer.Sound:
        sample_rate = 44100
        full_wave = np.array([], dtype=np.float32)
        for freq in freqs:
            t = np.linspace(0, note_duration, int(sample_rate * note_duration), endpoint=False)
            wave = np.sin(2 * np.pi * freq * t)
            envelope = np.linspace(1.0, 0.0, len(t))
            full_wave = np.append(full_wave, wave * envelope)
        return self._convert_to_mixer_format(full_wave, volume)

    def _generate_static_sounds(self):
        # 1. 카운트다운 틱
        self.snd_tick = self._synthesize_sine(800.0, 0.06, volume=0.3)
        # 2. 고! 레이저음
        self.snd_go = self._synthesize_sweep(1000.0, 2000.0, 0.3, volume=0.4)
        # 3. 라운드/레벨 승리음
        self.snd_win = self._synthesize_arpeggio([523.25, 659.25, 783.99, 1046.50], 0.08, volume=0.45)
        # 4. 장애물 파편 충돌음 (화이트 노이즈 느낌의 난수 스위프)
        sample_rate = 44100
        duration = 0.4
        t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
        noise = np.random.uniform(-1.0, 1.0, len(t))
        # 붉은 폭발처럼 저음 필터링 형태
        envelope = np.linspace(1.0, 0.0, len(t))
        self.snd_crash = self._convert_to_mixer_format(noise * envelope, volume=0.55)
        # 5. 오프로드 잔디 진동 알림음
        self.snd_warning = self._synthesize_sine(160.0, 0.12, volume=0.4, fade=True)
        # 6. 최종 게임 오버
        self.snd_game_over = self._synthesize_sweep(260.0, 130.0, 0.6, volume=0.5)
        # 7. 리셋 플래시
        self.snd_reset = self._synthesize_sweep(100.0, 800.0, 0.35, volume=0.4)
        # 8. 체력 회복 픽업음 (상승 아르페지오)
        self.snd_heal = self._synthesize_arpeggio([523.25, 659.25, 783.99, 1046.50], 0.06, volume=0.5)

    # 자동차 가속 엔진음 실시간 구동 및 주파수 변조 재생
    def set_engine_sound(self, normalized_speed: float):
        if not self.enabled:
            return
        
        # 톱니파(Sawtooth) 파형을 0.3초 크기로 루프 재생하여 속도 연계 주파수 조절
        sample_rate = 44100
        duration = 0.3
        t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
        
        # normalized_speed에 비례해 엔진 피치를 75Hz에서 240Hz로 변조
        freq = 75.0 + normalized_speed * 165.0
        wave = (t * freq % 1.0) * 2.0 - 1.0  # 톱니파 합성 공식 (0~1 범위 후 -1~1 스케일)
        
        envelope = np.ones_like(t)
        # 루프 경계선 틱 노이즈 방지용 앞뒤 5% 스무딩 페이드
        fade_len = int(len(t) * 0.05)
        envelope[:fade_len] = np.linspace(0.0, 1.0, fade_len)
        envelope[-fade_len:] = np.linspace(1.0, 0.0, fade_len)
        
        # 볼륨 스케일 조절 (속도가 높을수록 웅장)
        vol = 0.06 + normalized_speed * 0.09
        
        # 이전 활성화된 루프음이 있으면 정지
        if self.engine_channel:
            try:
                self.engine_channel.stop()
            except Exception:
                pass
                
        # 새 파형 로딩 후 무한 루프 구동
        self.engine_sound = self._convert_to_mixer_format(wave * envelope, vol)
        self.engine_channel = self.engine_sound.play(loops=-1)

    def stop_engine(self):
        if self.engine_channel:
            try:
                self.engine_channel.stop()
            except Exception:
                pass
            self.engine_channel = None

    def play_tick(self):
        if self.enabled and hasattr(self, "snd_tick"):
            self.snd_tick.play()

    def play_go(self):
        if self.enabled and hasattr(self, "snd_go"):
            self.snd_go.play()

    def play_win(self):
        if self.enabled and hasattr(self, "snd_win"):
            self.snd_win.play()

    def play_crash(self):
        if self.enabled and hasattr(self, "snd_crash"):
            self.snd_crash.play()

    def play_warning(self):
        if self.enabled and hasattr(self, "snd_warning"):
            self.snd_warning.play()

    def play_game_over(self):
        if self.enabled and hasattr(self, "snd_game_over"):
            self.snd_game_over.play()

    def play_heal(self):
        if self.enabled and hasattr(self, "snd_heal"):
            self.snd_heal.play()

    def play_reset(self):
        if self.enabled and hasattr(self, "snd_reset"):
            self.snd_reset.play()
