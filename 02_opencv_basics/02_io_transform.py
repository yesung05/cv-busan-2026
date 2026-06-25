import os
import cv2
import numpy as np

# 저장소 루트의 data/ 폴더를 참조 (이 스크립트는 02_opencv_basics 안에서 실행)
IMG_PATH = "../data/images/sample.jpg"
OUT_DIR = "../output"


def main():
    if not os.path.exists(IMG_PATH):
        print(f"[오류] 이미지가 없습니다: {IMG_PATH}")
        print("       저장소 루트에서 'uv run 00_asset_downloader.py' 를 먼저 실행하세요.")
        return

    os.makedirs(OUT_DIR, exist_ok=True)

    # 1) 읽기
    img = cv2.imread(IMG_PATH)
    h, w = img.shape[:2]
    print(f"원본 크기: 가로 {w} x 세로 {h}")

    # 2) 그레이스케일 변환
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # 3) 크기 조절 (기존: 가로 절반)
    resized = cv2.resize(img, (w // 2, h // 2))

    # 4) 회전 (기존: 중심 기준 45도)
    center = (w // 2, h // 2)
    matrix = cv2.getRotationMatrix2D(center, 45, 1.0)
    rotated = cv2.warpAffine(img, matrix, (w, h))

    # ---------------------------------------------------------
    # [추가 기능 1] BGR 채널을 RGB로 오인하여 디스플레이할 때의 현상 재현
    # OpenCV는 BGR 레이아웃을 사용하므로, 이를 의도적으로 RGB 채널 순서로 해석되게 만들면
    # R과 B 채널이 뒤바뀌어 피부 톤이 파랗게 변합니다.
    # ---------------------------------------------------------
    wrong_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    # ---------------------------------------------------------
    # [추가 기능 2] 왼쪽 하단(Left-Bottom) 중심점 기준 반시계 방향 90도 회전
    # 이미지 좌표계에서 왼쪽 하단은 (0, h)입니다.
    # ---------------------------------------------------------

    theta = np.radians(90) # 회전 각도 (라디안)
    c, s = np.cos(theta), np.sin(theta)
    
    left_bottom = (0, h)
    matrix_lb90 = cv2.getRotationMatrix2D(left_bottom, 90, 1.0)
    # 회전 후 이미지가 잘리지 않도록 캔버스 크기를 넉넉하게 설정할 수 있으나,
    # 기본 규칙에 따라 원본 크기 변환 후 결과 확인을 위해 가시 영역을 지정합니다.
    rotated_lb90 = cv2.warpAffine(img, matrix_lb90, (w, h))

    new_w = int(abs(h * s) + abs(w * c))
    new_h = int(abs(h * c) + abs(w * s))
    
    # 3. 이동 변환 추가 (이미지가 음수 영역으로 나가지 않게)
    # 90도 회전 시 좌하단 기준점은 새 캔버스의 (0, new_h - h) 혹은 
    # 회전 로직에 따라 (h, 0) 등으로 이동해야 함.
    # getRotationMatrix2D의 세 번째 열이 이동(Translation)을 담당.
    matrix_lb90[0, 2] += h  # x축 이동
    matrix_lb90[1, 2] += 0  # y축 이동 (90도에선 필요 없음)

    # 4. 새로운 크기로 워핑
    rotated_lb90_visible = cv2.warpAffine(img, matrix_lb90, (new_w, new_h))
    
    # 기존 코드의 변수명을 유지하기 위해 교체
    rotated_lb90 = rotated_lb90_visible
    # ---------------------------------------------------------
    # [추가 기능 3] 세로 길이(h) 변수만 활용하여 정방형(Square) 기준 2배 확장
    # h 변수만을 수식에 활용하여 가로와 세로 모두 (h * 2, h * 2) 크기로 스케일링합니다.
    # ---------------------------------------------------------
    new_dim = (h * 2, h * 2)
    resized_h_only = cv2.resize(img, new_dim, interpolation=cv2.INTER_LINEAR)

    # 5) 저장
    cv2.imwrite(f"{OUT_DIR}/gray.jpg", gray)
    cv2.imwrite(f"{OUT_DIR}/resized.jpg", resized)
    cv2.imwrite(f"{OUT_DIR}/rotated.jpg", rotated)
    cv2.imwrite(f"{OUT_DIR}/wrong_rgb.jpg", wrong_rgb)
    cv2.imwrite(f"{OUT_DIR}/rotated_lb90.jpg", rotated_lb90)
    cv2.imwrite(f"{OUT_DIR}/resized_h_only.jpg", resized_h_only)
    print(f"결과 저장 완료: {OUT_DIR}/")
    print(" -> 생성 파일: gray, resized, rotated, wrong_rgb, rotated_lb90, resized_h_only")

    # 6) 화면 표시 (창을 닫으려면 아무 키나 누르세요)
    try:
        cv2.imshow("Original (BGR)", img)
        cv2.imshow("Wrong RGB (Blueish Skin)", wrong_rgb)
        cv2.imshow("Rotated 90pt from Left-Bottom", rotated_lb90)
        cv2.imshow("Resized 2x using 'h' only", resized_h_only)
        print("아무 키나 누르면 창이 닫힙니다.")
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    except cv2.error:
        print("[참고] 헤드리스 환경이라 화면 표시는 생략합니다. (output/ 결과를 확인하세요)")


if __name__ == "__main__":
    main()