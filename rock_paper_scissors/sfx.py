import math
import numpy as np
import pygame

class SFXManager:
    def __init__(self):
        self.enabled = False
        self.channels = 1
        
        # pygame mixer 초기화 시도
        try:
            # 기본 모노믹서로 초기화를 먼저 명시적으로 시도
            pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
            
            # 실제 초기화된 오디오 디바이스의 사양 확인 (시스템에 따라 스테레오로 강제 적용될 수 있음)
            mixer_init = pygame.mixer.get_init()
            if mixer_init:
                self.channels = mixer_init[2]  # 1 (모노) 또는 2 (스테레오)
                
            self._generate_sounds()
            self.enabled = True
            print(f"[정보] Pygame 오디오 믹서 초기화 성공 - 실시간 SFX 합성 엔진 구동 ({'스테레오' if self.channels == 2 else '모노'})")
        except Exception as e:
            self.enabled = False
            print(f"[경고] 오디오 장치를 초기화할 수 없습니다 (SFX 비활성화됨): {e}")

    def _convert_to_mixer_format(self, wave: np.ndarray, volume: float = 0.5) -> pygame.mixer.Sound:
        """1차원 mono 오디오 신호파를 믹서 채널 설정(모노/스테레오)에 맞춰 pygame Sound로 변환."""
        # 볼륨 조정 및 int16 범위 스케일링
        scaled_wave = wave * volume * 32767
        
        if self.channels == 2:
            # 스테레오 믹서인 경우 2차원 [샘플수, 2] 형태의 좌우 대칭 배열 생성
            stereo_wave = np.column_stack((scaled_wave, scaled_wave))
            audio_data = stereo_wave.astype(np.int16)
        else:
            # 모노 믹서인 경우 1차원 배열 그대로 유지
            audio_data = scaled_wave.astype(np.int16)
            
        return pygame.sndarray.make_sound(audio_data)

    def _synthesize_sine(self, freq: float, duration: float, volume: float = 0.5, fade: bool = True) -> pygame.mixer.Sound:
        """단일 사인파 오디오 데이터를 생성하여 pygame Sound 객체로 반환."""
        sample_rate = 44100
        t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
        wave = np.sin(2 * np.pi * freq * t)
        
        if fade:
            envelope = np.linspace(1.0, 0.0, len(t))
            wave = wave * envelope
            
        return self._convert_to_mixer_format(wave, volume)

    def _synthesize_sweep(self, start_freq: float, end_freq: float, duration: float, volume: float = 0.5) -> pygame.mixer.Sound:
        """시작 주파수부터 끝 주파수까지 선형 스위프하는 사운드 합성."""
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
        """주어진 음계 주파수들을 순차적으로 재생하는 아르페지오 멜로디 합성."""
        sample_rate = 44100
        full_wave = np.array([], dtype=np.float32)
        
        for freq in freqs:
            t = np.linspace(0, note_duration, int(sample_rate * note_duration), endpoint=False)
            wave = np.sin(2 * np.pi * freq * t)
            envelope = np.linspace(1.0, 0.0, len(t))
            full_wave = np.append(full_wave, wave * envelope)
            
        return self._convert_to_mixer_format(full_wave, volume)

    def _generate_sounds(self):
        """인게임 효과음 실시간 합성 및 캐싱."""
        # 1. 카운트다운 틱 (Tick)
        self.snd_tick = self._synthesize_sine(880.0, 0.06, volume=0.35)
        
        # 2. 카운트다운 완료 (GO!)
        self.snd_go = self._synthesize_sweep(1200.0, 1800.0, 0.25, volume=0.5)
        
        # 3. 라운드 승리 (Win)
        self.snd_win = self._synthesize_arpeggio([523.25, 659.25, 783.99, 1046.50], 0.08, volume=0.55)
        
        # 4. 라운드 무승부 (Tie)
        sample_rate = 44100
        duration = 0.2
        t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
        wave = (np.sin(2 * np.pi * 330.0 * t) + np.sin(2 * np.pi * 315.0 * t)) * 0.5
        envelope = np.linspace(1.0, 0.0, len(t))
        
        # 믹서 사양에 맞춰 변환 적용
        self.snd_tie = self._convert_to_mixer_format(wave * envelope, 0.4)
        
        # 5. 경고 및 손 유실 (Lost/Warning)
        self.snd_warning = self._synthesize_sweep(260.0, 130.0, 0.35, volume=0.6)
        
        # 6. 최종 챔피언 우승 (Game Over)
        self.snd_game_over = self._synthesize_arpeggio([783.99, 1046.50, 1318.51, 1567.98], 0.14, volume=0.6)
        
        # 7. 게임 수동 리셋 (Reset)
        self.snd_reset = self._synthesize_sweep(100.0, 800.0, 0.35, volume=0.45)

    def play_tick(self):
        if self.enabled and hasattr(self, "snd_tick"):
            self.snd_tick.play()

    def play_go(self):
        if self.enabled and hasattr(self, "snd_go"):
            self.snd_go.play()

    def play_win(self):
        if self.enabled and hasattr(self, "snd_win"):
            self.snd_win.play()

    def play_tie(self):
        if self.enabled and hasattr(self, "snd_tie"):
            self.snd_tie.play()

    def play_warning(self):
        if self.enabled and hasattr(self, "snd_warning"):
            self.snd_warning.play()

    def play_game_over(self):
        if self.enabled and hasattr(self, "snd_game_over"):
            self.snd_game_over.play()

    def play_reset(self):
        if self.enabled and hasattr(self, "snd_reset"):
            self.snd_reset.play()
