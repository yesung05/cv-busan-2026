import math

# 손가락별 랜드마크 인덱스: [MCP, PIP, DIP, TIP]
FINGER_INDICES = {
    "Thumb":  [2,  3,  4],      # 엄지는 2(MCP), 3(IP), 4(TIP) 사용
    "Index":  [5,  6,  7,  8],
    "Middle": [9,  10, 11, 12],
    "Ring":   [13, 14, 15, 16],
    "Pinky":  [17, 18, 19, 20],
}

def distance_2d(p1, p2) -> float:
    """두 랜드마크 객체 간의 2D 유클리드 거리 계산."""
    return math.hypot(p1.x - p2.x, p1.y - p2.y)

def calculate_finger_extension(lms, handedness: str) -> dict[str, float]:
    """각 손가락의 펴짐 비율을 0.0(완전히 접힘) ~ 1.0(완전히 펴짐) 사이로 계산.

    Args:
        lms: Hand Landmarker 랜드마크 리스트 (21개)
        handedness: MediaPipe HandLandmarker 기준 방향 ("Left" 또는 "Right")
                    (cv2.flip 후: "Right" = 사용자 왼손, "Left" = 사용자 오른손)
    """
    extensions = {}

    # 1. 네 손가락 (검지, 중지, 약지, 새끼)
    for name in ["Index", "Middle", "Ring", "Pinky"]:
        idx = FINGER_INDICES[name]
        mcp, pip, dip, tip = idx[0], idx[1], idx[2], idx[3]

        # 마디들의 누적 길이 (정규화)
        total_len = (distance_2d(lms[mcp], lms[pip]) +
                     distance_2d(lms[pip], lms[dip]) +
                     distance_2d(lms[dip], lms[tip]))
        
        # MCP에서 TIP까지의 직선 거리
        direct_dist = distance_2d(lms[mcp], lms[tip])
        
        if total_len < 1e-5:
            extensions[name] = 0.0
            continue
            
        ratio = direct_dist / total_len
        # 일반적으로 다 폈을 때 ratio ~ 0.9, 다 접었을 때 ratio ~ 0.25
        val = (ratio - 0.25) / 0.65
        extensions[name] = max(0.0, min(1.0, val))

    # 2. 엄지 손가락
    # 엄지는 관절이 2(MCP), 3(IP), 4(TIP)
    mcp_thumb, ip_thumb, tip_thumb = FINGER_INDICES["Thumb"][0], FINGER_INDICES["Thumb"][1], FINGER_INDICES["Thumb"][2]
    total_len_thumb = (distance_2d(lms[mcp_thumb], lms[ip_thumb]) +
                       distance_2d(lms[ip_thumb], lms[tip_thumb]))
    
    if total_len_thumb < 1e-5:
        extensions["Thumb"] = 0.0
    else:
        # 미러 이미지 기준:
        # - "Right" (사용자의 왼손): 엄지가 오른쪽으로 뻗어야 펴짐 -> TIP.x > MCP.x
        # - "Left" (사용자의 오른손): 엄지가 왼쪽으로 뻗어야 펴짐 -> TIP.x < MCP.x
        tip_x = lms[tip_thumb].x
        mcp_x = lms[mcp_thumb].x

        if handedness == "Right":
            diff_x = tip_x - mcp_x
        else:
            diff_x = mcp_x - tip_x

        ratio = diff_x / total_len_thumb
        # 엄지는 가로 방향 벌어짐 비율에 의해 정밀 조정 (-0.1 ~ 0.7 범위)
        val = (ratio + 0.1) / 0.8
        extensions["Thumb"] = max(0.0, min(1.0, val))

    return extensions

def predict_gesture_probabilities(finger_states: dict[str, float]) -> dict[str, float]:
    """손가락 펴짐도(0.0~1.0)를 바탕으로 가위, 바위, 보의 실시간 정규화 확률 반환."""
    f_thumb = finger_states.get("Thumb", 0.0)
    f_index = finger_states.get("Index", 0.0)
    f_middle = finger_states.get("Middle", 0.0)
    f_ring = finger_states.get("Ring", 0.0)
    f_pinky = finger_states.get("Pinky", 0.0)

    # 1) 바위: 모든 손가락이 닫혀야 함
    s_rock = ((1.0 - f_thumb) + (1.0 - f_index) + (1.0 - f_middle) + 
              (1.0 - f_ring) + (1.0 - f_pinky)) / 5.0

    # 2) 보: 모든 손가락이 열려야 함
    s_paper = (f_thumb + f_index + f_middle + f_ring + f_pinky) / 5.0

    # 3) 가위: 검지, 중지는 열리고 엄지, 약지, 새끼는 닫혀야 함
    s_scissors = ((1.0 - f_thumb) + f_index + f_middle + 
                 (1.0 - f_ring) + (1.0 - f_pinky)) / 5.0

    total = s_rock + s_paper + s_scissors
    if total < 1e-5:
        return {"바위": 0.333, "가위": 0.333, "보": 0.333}

    # 백분율로 정규화
    p_rock = (s_rock / total)
    p_scissors = (s_scissors / total)
    p_paper = (s_paper / total)

    return {
        "바위": p_rock,
        "가위": p_scissors,
        "보": p_paper
    }

def get_final_gesture(probs: dict[str, float], threshold: float = 0.45) -> str:
    """가장 높은 확률의 제스처를 반환하되, 임계값보다 낮으면 '???' 반환."""
    best_gesture = max(probs, key=probs.get)
    if probs[best_gesture] >= threshold:
        return best_gesture
    return "???"

def determine_winner(left_gesture: str, right_gesture: str) -> str:
    """왼손과 오른손의 제스처 결과를 받아 승자 판정.

    Returns:
        "left" (왼손 승), "right" (오른손 승), "tie" (무승부)
    """
    if left_gesture == "???" or right_gesture == "???":
        return "tie"  # 판정 불가 무효 역시 무승부 처리

    if left_gesture == right_gesture:
        return "tie"

    # 승리 규칙 테이블 정의
    wins = {
        "바위": "가위", # 바위는 가위를 이김
        "가위": "보",   # 가위는 보를 이김
        "보": "바위"    # 보는 바위를 이김
    }

    if wins[left_gesture] == right_gesture:
        return "left"
    else:
        return "right"
