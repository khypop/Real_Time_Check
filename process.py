import cv2
import numpy as np
from config import *
import csv
#to_gray 밝기만
#find_marker mm비율
#

#객체정보
#object id
#frame
#time_s
#type
#length_mm
#width_mm
#result
#defect
# + 판정용
#c, cx, cy

#RGB -> 밝기로 전환
def to_gray(frame):
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

def blur(frame):
    return cv2.GaussianBlur(frame, (5,5), 0)

def binarize(frame):
    frame = blur(frame)
    th, b = cv2.threshold(frame, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    bright, dark = frame[b>0], frame[b==0]
    if bright.size == 0 or dark.size == 0:
        return np.zeros_like(b), th
    if bright.mean()/max(dark.mean(),1) < 2:
        return np.zeros_like(b), th

    return b, th

def opening(b):
    return cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5,5)))

def remove_small(b, min_area):
    n, labels, stats, _ = cv2.connectedComponentsWithStats(b)
    keep = stats[:, cv2.CC_STAT_AREA] >= min_area
    keep[0] = False

    return np.where(keep[labels], 255, 0).astype(np.uint8)

def find_marker(area, mm):
    _, b = cv2.threshold(area,0,255,cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(b, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    best_area = 0
    for c in contours:
        area, peri = cv2.contourArea(c), cv2.arcLength(c, True)
        if area < 1000 or 4 * np.pi * area / peri ** 2 < 0.8:   # 작거나 원이 아니면 제외
            continue
        best_area = max(best_area, area)
    if best_area == 0:
        return None

    diameter_px = 2 * np.sqrt(best_area / np.pi) + 1    # 면적 → 지름
    return mm / diameter_px

def split_obj(c):
    x, y, w, h = cv2.boundingRect(c)
    m = np.zeros((h +2, w+2), np.uint8)
    cv2.drawContours(m, [c], -1, 255, -1, offset=(1-x, 1-y))

    dist = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    core = (dist > DIST_RATIO * dist.max()).astype(np.uint8)
    n, labels = cv2.connectedComponents(core)
    if n-1 < 2:
        return [c]
        # 3. 픽셀마다 가장 가까운 조각의 번호
    _, near = cv2.distanceTransformWithLabels(1 - core, cv2.DIST_L2, 5,
                                              labelType=cv2.DIST_LABEL_CCOMP)
    # 4. 조각마다 윤곽 만들기
    parts = []
    for i in range(1, n):
        num = near[labels == i][0]
        part = np.where((near == num) & (m > 0), 255, 0).astype(np.uint8)
        cs, _ = cv2.findContours(part, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE,
                                 offset=(x - 1, y - 1))     # 원래 위치로
        parts.append(max(cs, key=cv2.contourArea))
    return parts
    
def find_object(b, max_area, ratio):
    contours, _ = cv2.findContours(b, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    objects = []
    for c in contours:
        if cv2.contourArea(c) > max_area:
            parts = split_obj(c)
        else:
            parts = [c]
        for p in parts:
            x, y, w, h = cv2.boundingRect(p)
            if x <= 0 or x + w >= b.shape[1]:
                continue
            M = cv2.moments(p)
            cx = M["m10"] / M["m00"]
            cy = M["m01"] / M["m00"]
            objects.append((p,cx,cy, judge(p, b, ratio)))

    return objects

def judge(p,b, ratio):
    area = cv2.contourArea(p) * ratio ** 2
    _, (w, h), _ = cv2.minAreaRect(p) 
    length, width = max(w, h) * ratio, min(w, h) * ratio
    diameter = 2 * np.sqrt(area / np.pi) 

        # 2. 종류
    if length / width > ROD_ASPECT:
        kind = "ROD"
        width = area / length
    elif diameter > WASHER_D:
        kind = "WASHER"
        length = width = diameter
    elif (length + width) / 2 > BLOCK_SIDE:
        kind = "DISC"
        length = width = diameter
    else:
        kind = "BLOCK"
        length = width = np.sqrt(area)              # 정사각형: 면적 → 한 변

    # 3. 불량
    defect = "NONE"
    if kind == "ROD":
        if length > ROD_MAX:
            defect = "OVERSIZE"
    elif kind == "WASHER":
        x, y, w, h = cv2.boundingRect(p)
        m = np.zeros((h, w), np.uint8)
        cv2.drawContours(m, [p], -1, 255, -1, offset=(-x, -y))   # 속을 채운 모양
        roi = b[y:y + h, x:x + w]
        hole = np.count_nonzero((m > 0) & (roi == 0)) * ratio ** 2
        if hole < HOLE_AREA:
            defect = "NO_HOLE"
    else:
        hull = cv2.contourArea(cv2.convexHull(p)) * ratio ** 2
        if area / hull < SOLIDITY:
            defect = "BROKEN"

    result = "OK" if defect == "NONE" else "NG"
    return kind, length, width, result, defect

def count_objects(objects, tracks, line_x):
    passed, new_tracks = [], []
    for p, cx, cy, info in objects:
        # 1. 앞 프레임에서 가장 가까운 부품 찾기
        best, best_d = None, MAX_DIST
        for i, (tx, ty, miss) in enumerate(tracks):
            d = np.hypot(cx - tx, cy - ty)
            if d < best_d:
                best, best_d = i, d

        # 2. 짝이 있으면 목록에서 빼고, 없으면 새 부품인지 확인
        if best is not None:
            tracks.pop(best)
        elif cx >= line_x - NEW_MARGIN:     # 이미 세고 폐기한 부품 → 무시
            continue

        # 3. 넘었으면 저장(폐기), 아니면 위치 기억
        if cx >= line_x:
            passed.append((p, cx, cy, info))
        else:
            new_tracks.append((cx, cy, 0))

    for tx, ty, miss in tracks:
        if miss < MAX_MISS:
            new_tracks.append((tx, ty, miss + 1))
    return passed, new_tracks

def create_csv():                           # 시작할 때 한 번: 머리글
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(["object_id", "frame", "time_s", "type",
                                "length_mm", "width_mm", "result", "defect"])

def save_csv(info, count, frame_no):        # 부품이 넘을 때마다: 한 줄
    kind, length, width, result, defect = info
    with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([count, frame_no, f"{frame_no / 60:.2f}", kind,
                                f"{length:.1f}", f"{width:.1f}", result, defect])

def viewer(belt, b, th, line_x, obj, count, ok_count, ng_count, type_count):
    h = belt.shape[0]
    view = np.vstack([belt, b])                     # 위: 벨트, 아래: 이진화
    view = cv2.cvtColor(view, cv2.COLOR_GRAY2BGR)   # 색 글자를 쓰려고 3채널로
    cv2.putText(view, "belt", (10, 25),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
    cv2.putText(view, f"binary th={th:.0f}", (10, belt.shape[0] + 25),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
    cv2.line(view, (line_x, 0), (line_x, 2 * h - 1), (0, 255, 255), 2) 
    
    for p, cx, cy, info in obj:
        kind, length, width, result, defect = info
        color = (0, 255, 0) if result == "OK" else (0, 0, 255)
        cv2.drawContours(view, [p], -1, color, 2, offset=(0, h))
        cv2.circle(view, (int(cx), int(cy) + h), 4, (0, 0, 255), -1)

        x, y, _, _ = cv2.boundingRect(p)
        text = f"{kind} {length:.1f}x{width:.1f} {result}"
        if defect != "NONE":
            text += f" {defect}"
        cv2.putText(view, text, (x, max(y - 6, 12) + h),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)

    cv2.putText(view, f"count: {count}", (500, 25), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    cv2.putText(view, f"OK: {ok_count}", (500, 50),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    cv2.putText(view, f"NG: {ng_count}", (500, 75),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    text = "  ".join(f"{k}: {n}" for k, n in type_count.items())
    cv2.putText(view, text, (10, 2 * h - 10),               
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    return view
