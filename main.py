import cv2
import numpy as np
from process import *
from config import *

cap = cv2.VideoCapture(VIDEO_PATH)
if not cap.isOpened():
    raise RuntimeError("영상 불러오기 X")

fps = cap.get(cv2.CAP_PROP_FPS) or 60
delay = max(1, int(1000/fps))

#--------------전처리--------------
_, frame = cap.read()
gray = to_gray(frame)
top = gray[:TOP,:]
RATIO_MM = find_marker(top, MARKER_MM)    #픽셀 mm 비율
if not RATIO_MM :
    raise RuntimeError("missing marker")
MIN_PX = MIN_AREA / RATIO_MM ** 2         #픽셀값으로 변경
MAX_PX = MAX_AREA / RATIO_MM ** 2
cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

tracks = []     # 아직 안 넘은 부품
count = 0       # 누적 개수
ng_count, ok_count = 0, 0
frame_no = 0
type_count = {"DISC": 0, "WASHER": 0, "BLOCK": 0, "ROD": 0}
create_csv()    #csv설정

while True:
    ok, frame = cap.read()
    if not ok : break

    gray = to_gray(frame)
    belt = gray[BELT_Y1:BELT_Y2, :]
    b, th = binarize(belt)
    b = opening(b)
    b = remove_small(b, MIN_PX)
    obj = find_object(b, MAX_PX, RATIO_MM)
    passed, tracks = count_objects(obj, tracks, LINE_X)

    for _, _, _, info in passed:
        kind, length, width, result, defect = info
        if result == "NG":
            ng_count += 1
        else:
            ok_count += 1

        type_count[kind] += 1

        count+= 1
        save_csv(info, count, frame_no)
        
    cv2.imshow("original | binary", viewer(belt, b, th, LINE_X, obj, count, ok_count, ng_count, type_count))

    frame_no += 1
    key = cv2.waitKey(delay) & 0xFF             # 이 줄이 있어야 창이 갱신됨
    if key in (ord("q"), 27):                   # q, ESC: 종료
        break

cap.release()
cv2.destroyAllWindows()