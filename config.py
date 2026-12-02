import os
import json
import sys
#----------------경로 설정-----------------
PATH = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(PATH, "settings.json"), encoding="utf-8") as f:
    settings = json.load(f)                 # JSON → 딕셔너리

VIDEO_PATH = os.path.join(PATH, settings["video_path"])
CSV_PATH = os.path.join(PATH, settings["csv_path"])

if len(sys.argv) > 1:                               # 영상 주소를 입력했으면
    VIDEO_PATH = os.path.abspath(sys.argv[1])
    name = os.path.splitext(os.path.basename(VIDEO_PATH))[0]
    CSV_PATH = os.path.join(os.path.dirname(CSV_PATH), name + "_log.csv")
    
os.makedirs(os.path.dirname(CSV_PATH), exist_ok=True)  

#----------------상수 설정-----------------
BELT_Y1, BELT_Y2 = 93, 327
LINE_X = 320
TOP = 90                        #체커보드를 찾기위한 상단 분리
MARKER_MM = 20                  #마커 기준 mm
MIN_AREA = 130                  #물체 최소 크기mm
MAX_AREA = 600                  #물체 최대 크기mm
DIST_RATIO = 0.5                #거리변환 비율
MAX_DIST = 40                   #같은 물체 구분
NEW_MARGIN = 30                 #선보다 이만큼 왼쪽에서만 새 부품 등록 (px)
MAX_MISS = 10                   #안보이는 물체 기억


#-----------------------------------------
#type 구분용
ROD_ASPECT = 2                  #BLOCK, ROD 판정
WASHER_D = 27.5                 #WASHER판정
BLOCK_SIDE = 22.5               #BLOCK,DISK 판정
HOLE_AREA = 50                  #구멍판정
SOLIDITY = 0.93                 #깨짐판정
ROD_MAX = 42                    #ROD 길이판정

#------------------------------------------
