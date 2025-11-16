# ==== CÀI THƯ VIỆN (nếu thiếu) ====
# pip install pandas unidecode

import re
import ast
import math
import unicodedata
from itertools import combinations
from collections import Counter, defaultdict

import pandas as pd

# ====== THIẾT LẬP ======
CSV_PATH = r"C:\Users\pc\OneDrive\Desktop\python\sử lý dữ liệu tiktok\data cuối.csv"  # <== sửa cho đúng
HASHTAGS_COL = "hashtags"
LIKES_COL = "likes"
COMMENTS_COL = "comments"
SHARES_COL = "shares"
VIDEO_ID_COL = None  # nếu không có cột id video -> sẽ tạo từ index

# Danh sách cột thời gian có thể có trong dataset (tự dò)
CANDIDATE_TIME_COLS = ["create_time", "timestamp", "datetime", "date", "time", "published_at"]

# Công thức engagement mỗi video (chỉnh nếu muốn)
def engagement_formula(row):
    likes = row.get(LIKES_COL, 0) or 0
    comments = row.get(COMMENTS_COL, 0) or 0
    shares = row.get(SHARES_COL, 0) or 0
    return likes + 2*comments + 3*shares

# ====== HÀM LÀM SẠCH / TÁCH HASHTAG ======
HASHTAG_KEEP_PATTERN = re.compile(r"[^\w]", flags=re.UNICODE)

def normalize_unicode(s: str) -> str:
    return unicodedata.normalize("NFC", s)

def strip_emoji_and_symbols(s: str) -> str:
    return HASHTAG_KEEP_PATTERN.sub("", s)

def clean_one_hashtag(ht: str) -> str:
    if not isinstance(ht, str):
        return ""
    ht = normalize_unicode(ht.strip().lower())
    if ht.startswith("#"):
        ht = ht[1:]
    ht = strip_emoji_and_symbols(ht)
    return ht

def parse_hashtag_cell(cell):
    """
    Hỗ trợ:
    - "['a','b']"
    - "#a, #b" / "#a #b" / "a;b"
    - list thật
    """
    if pd.isna(cell):
        return []
    if isinstance(cell, list):
        raw_list = cell
    elif isinstance(cell, str):
        s = cell.strip()
        # thử list Python
        try:
            parsed = ast.literal_eval(s)
            if isinstance(parsed, list):
                raw_list = parsed
            else:
                raw_list = re.split(r"[,\s;]+", s)
        except Exception:
            raw_list = re.split(r"[,\s;]+", s)
    else:
        raw_list = [str(cell)]

    cleaned = [clean_one_hashtag(x) for x in raw_list if str(x).strip()]
    cleaned = [x for x in cleaned if x]
    # unique trong một ô (giữ thứ tự)
    return list(dict.fromkeys(cleaned))

# ====== ĐỌC DỮ LIỆU ======
df = pd.read_csv(CSV_PATH)

# Tạo video_id nếu chưa có
if VIDEO_ID_COL is None or VIDEO_ID_COL not in df.columns:
    df = df.reset_index(drop=True)
    df["__video_id__"] = df.index.astype(str)
    VIDEO_ID_COL = "__video_id__"

# Engagement mỗi video
df["engagement"] = df.apply(engagement_formula, axis=1)

# Parse hashtags
df["hashtags_clean"] = df[HASHTAGS_COL].apply(parse_hashtag_cell)

# Dò cột thời gian (nếu có)
time_col = None
for c in CANDIDATE_TIME_COLS:
    if c in df.columns:
        cand = pd.to_datetime(df[c], errors="coerce", utc=False)
        if cand.notna().any():
            df["__video_time__"] = cand
            time_col = "__video_time__"
            break

# ====== CHUẨN HOÁ DỮ LIỆU CHO EDGES ======
# Bảng (video -> list hashtag unique)
vid_tags = (
    df[[VIDEO_ID_COL, "hashtags_clean"]]
    .rename(columns={VIDEO_ID_COL: "video_id"})
)

# Loại video không có hashtag
vid_tags = vid_tags[vid_tags["hashtags_clean"].map(len) > 0].reset_index(drop=True)

# Map video -> engagement (+ time nếu có)
vid_meta = df.set_index(VIDEO_ID_COL)[["engagement"] + ([time_col] if time_col else [])].to_dict(orient="index")

# Số video tổng để tính PMI/Jaccard
N_videos = vid_tags["video_id"].nunique()

# ====== XÂY DỰNG CHỈ SỐ CẦN THIẾT ======
# 1) Tập video chứa từng hashtag (để tính Jaccard & PMI)
hashtag2videos = defaultdict(set)

# 2) Đếm đồng xuất hiện (cooccurrence_count) & cộng E theo cặp (weight_engagement)
cooc_counter = Counter()
weight_engagement = defaultdict(float)

# 3) (tuỳ chọn) first_seen/last_seen theo cặp, nếu có thời gian
first_seen = {}
last_seen = {}

for _, row in vid_tags.iterrows():
    vid = row["video_id"]
    tags = list(dict.fromkeys(row["hashtags_clean"]))  # unique trong video
    if len(tags) == 0:
        continue

    # ghi nhận tập video theo hashtag
    for t in tags:
        hashtag2videos[t].add(vid)

    # tạo combinations 2-chiều
    if len(tags) > 1:
        E = vid_meta[vid]["engagement"] if vid in vid_meta else 0.0
        tstamp = vid_meta[vid].get(time_col) if (time_col and (vid in vid_meta)) else None

        for u, v in combinations(sorted(tags), 2):
            key = (u, v)
            cooc_counter[key] += 1
            weight_engagement[key] += float(E or 0.0)
            # thời gian
            if time_col:
                if key not in first_seen or (pd.notna(tstamp) and tstamp < first_seen[key]):
                    first_seen[key] = tstamp
                if key not in last_seen or (pd.notna(tstamp) and tstamp > last_seen[key]):
                    last_seen[key] = tstamp

# Nếu không có cạnh nào
if not cooc_counter:
    raise ValueError("Không có cặp hashtag đồng xuất hiện nào. Kiểm tra cột hashtags sau khi làm sạch.")

# ====== TÍNH JACCARD & PMI ======
# Chuẩn bị tần suất đơn (n_videos chứa hashtag) cho PMI
hashtag_counts = {h: len(vs) for h, vs in hashtag2videos.items()}

edge_rows = []
for (u, v), cooc in cooc_counter.items():
    # Jaccard trên tập video
    vids_u = hashtag2videos.get(u, set())
    vids_v = hashtag2videos.get(v, set())
    inter = len(vids_u & vids_v)
    union = len(vids_u | vids_v)
    jaccard = (inter / union) if union > 0 else 0.0

    # PMI: log2( P(u,v) / (P(u)P(v)) )
    # P(u) = count(u)/N, P(v) = count(v)/N, P(u,v) = cooc/N
    # Thêm epsilon nhỏ để tránh log(0)
    eps = 1e-12
    Pu = max(hashtag_counts.get(u, 0) / max(N_videos, 1), eps)
    Pv = max(hashtag_counts.get(v, 0) / max(N_videos, 1), eps)
    Puv = max(cooc / max(N_videos, 1), eps)
    PMI = math.log2(Puv / (Pu * Pv))

    row = {
        "u": u,
        "v": v,
        "cooccurrence_count": int(cooc),
        "weight_engagement": float(weight_engagement[(u, v)]),
        "jaccard": float(jaccard),
        "PMI": float(PMI),
    }
    if time_col:
        row["first_seen"] = first_seen.get((u, v))
        row["last_seen"] = last_seen.get((u, v))

    edge_rows.append(row)

edges = pd.DataFrame(edge_rows)

# ====== SẮP XẾP & LƯU ======
# Sắp xếp theo độ mạnh (có thể đổi ưu tiên tuỳ mục đích vẽ)
sort_cols = ["cooccurrence_count", "weight_engagement", "jaccard"]
edges = edges.sort_values(sort_cols, ascending=False).reset_index(drop=True)

OUT_EDGE = "edges.csv"
edges.to_csv(OUT_EDGE, index=False, encoding="utf-8-sig")
print(f"Đã tạo bảng EDGES: {OUT_EDGE}")
print(edges.head(10))
