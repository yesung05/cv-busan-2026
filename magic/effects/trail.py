"""손가락 궤적 글로우 렌더링."""

import pygame

# 기본 궤적 색상: 주황 불꽃 계열
_DEFAULT_COLOR = (255, 120, 40)


def draw_glow_trail(
    surface: pygame.Surface,
    points: list[tuple[int, int]],
    color: tuple[int, int, int] = _DEFAULT_COLOR,
) -> None:
    """포인트 목록을 글로우 라인으로 surface에 그린다.

    오래된 포인트일수록 투명하고 얇게, 최신 포인트일수록 밝고 굵게 표시.
    """
    if len(points) < 2:
        return

    trail_surf = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    n = len(points)
    r, g, b = color

    for i in range(1, n):
        t = i / n  # 0 = 가장 오래됨, 1 = 가장 최신

        # 외곽 글로우: 두껍고 반투명
        glow_alpha = int(60 * t)
        glow_width = max(1, int(16 * t))
        pygame.draw.line(
            trail_surf, (r, g, b, glow_alpha),
            points[i - 1], points[i], glow_width,
        )

        # 중간 글로우
        mid_alpha = int(140 * t)
        mid_width = max(1, int(7 * t))
        pygame.draw.line(
            trail_surf, (r, g, b, mid_alpha),
            points[i - 1], points[i], mid_width,
        )

        # 코어 라인: 얇고 밝음
        core_alpha = int(230 * t)
        core_width = max(1, int(3 * t))
        pygame.draw.line(
            trail_surf, (r, g, b, core_alpha),
            points[i - 1], points[i], core_width,
        )

    # 최신 끝점에 밝은 점 강조
    tip = points[-1]
    pygame.draw.circle(trail_surf, (255, 255, 220, 255), tip, 5)
    pygame.draw.circle(trail_surf, (r, g, b, 100), tip, 14)

    surface.blit(trail_surf, (0, 0))
