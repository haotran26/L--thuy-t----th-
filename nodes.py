# ==== CÀI THƯ VIỆN (chạy 1 lần nếu chưa có) ====
# pip install pandas networkx python-louvain unidecode

import re
import ast
import math
import unicodedata
from itertools import combinations
from collections import Counter, defaultdict

import pandas as pd
import networkx as nx

# Louvain (tự động fallback nếu chưa cài)
try:
    import community as community_louvain
    HAS_LOUVAIN = True
except Exception:
    HAS_LOUVAIN = False
    from networkx.algorithms.community import greedy_modularity_communities

# ====== CÁC THAM SỐ ĐẦU VÀO / TÊN CỘT ======
CSV_PATH = r"C:\Users\pc\OneDrive\Desktop\data cuối.csv"          # <== đường dẫn file của bạn
HASHTAGS_COL = "hashtags"                        # cột chứa hashtag (chuỗi "['a','b']" hoặc "a,b" hoặc "#a #b")
LIKES_COL = "likes"
COMMENTS_COL = "comments"
SHARES_COL = "shares"
VIDEO_ID_COL = None                              # nếu không có ID video riêng, để None sẽ tạo từ index

# Công thức engagement mỗi video (có thể chỉnh)
def engagement_formula(row):
    likes = row.get(LIKES_COL, 0) or 0
    comments = row.get(COMMENTS_COL, 0) or 0
    shares = row.get(SHARES_COL, 0) or 0
    return likes + 2*comments + 3*shares

# ====== HÀM LÀM SẠCH HASHTAG ======
# Yêu cầu: lowercase, bỏ dấu #, chuẩn Unicode NFC, loại emoji/ký tự thừa.
# Mặc định giữ chữ cái (kể cả có dấu), số, gạch dưới. Loại khoảng trắng.
HASHTAG_KEEP_PATTERN = re.compile(r"[^\w]", flags=re.UNICODE)

def normalize_unicode(s: str) -> str:
    return unicodedata.normalize("NFC", s)

def strip_emoji_and_symbols(s: str) -> str:
    # bỏ các ký tự không phải chữ/số/_ (emoji & symbol)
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
    Chấp nhận nhiều format:
    - Danh sách Python dạng chuỗi: "['a','b']"
    - Chuỗi phân tách bởi dấu phẩy/khoảng trắng: "#a, #b" hoặc "#a #b"
    - Trường hợp None/NaN -> []
    """
    if pd.isna(cell):
        return []
    if isinstance(cell, list):
        raw_list = cell
    elif isinstance(cell, str):
        s = cell.strip()
        # thử parse kiểu list Python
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
    # loại rỗng và trùng
    cleaned = [x for x in cleaned if x]
    return list(dict.fromkeys(cleaned))  # giữ thứ tự, loại trùng

# ====== ĐỌC DỮ LIỆU ======
df = pd.read_csv(CSV_PATH)

# Tạo VIDEO_ID nếu cần
if VIDEO_ID_COL is None or VIDEO_ID_COL not in df.columns:
    df = df.reset_index(drop=True)
    df["__video_id__"] = df.index.astype(str)
    VIDEO_ID_COL = "__video_id__"

# Engagement từng video
df["engagement"] = df.apply(engagement_formula, axis=1)

# Chuẩn hoá hashtags -> danh sách
df["hashtags_clean"] = df[HASHTAGS_COL].apply(parse_hashtag_cell)

# ====== BẢNG LONG: MỖI (video, hashtag) ======
long_rows = []
for _, r in df.iterrows():
    vid = r[VIDEO_ID_COL]
    E = r["engagement"]
    tags = list(dict.fromkeys(r["hashtags_clean"]))  # unique trong mỗi video
    for t in tags:
        long_rows.append((t, vid, E))
long_df = pd.DataFrame(long_rows, columns=["hashtag", "video_id", "video_engagement"])

# Nếu hoàn toàn không có hashtag sau khi làm sạch
if long_df.empty:
    raise ValueError("Không có hashtag hợp lệ sau khi làm sạch. Kiểm tra cột và format dữ liệu.")

# ====== TỔNG HỢP CHỈ SỐ CƠ BẢN THEO HASHTAG ======
agg = (long_df
       .groupby("hashtag")
       .agg(
            n_videos=("video_id", "nunique"),
            total_engagement=("video_engagement", "sum"),
            avg_engagement=("video_engagement", "mean")
       )
       .reset_index()
      )

# ====== XÂY DỰNG ĐỒ THỊ ĐỒNG XUẤT HIỆN (CO-OCCURRENCE) ======
# Đỉnh: hashtag
# Cạnh (u, v): số lần cùng xuất hiện trong 1 video (weight = count)
G = nx.Graph()
G.add_nodes_from(agg["hashtag"])

# Gom hashtag theo video để tạo cạnh
by_video = (long_df.groupby("video_id")["hashtag"].apply(lambda s: list(dict.fromkeys(s))).reset_index())

edge_weights = Counter()
for _, row in by_video.iterrows():
    tags = row["hashtag"]
    if len(tags) > 1:
        for u, v in combinations(sorted(tags), 2):
            edge_weights[(u, v)] += 1

# Thêm cạnh với trọng số
for (u, v), w in edge_weights.items():
    G.add_edge(u, v, weight=int(w))

# ====== CÁC THƯỚC ĐO TỪ ĐỒ THỊ ======
# degree: số hàng xóm phân biệt (unweighted degree)
degree_dict = dict(G.degree())

# strength: tổng trọng số cạnh kề
strength_dict = {n: 0 for n in G.nodes()}
for u, v, d in G.edges(data=True):
    w = d.get("weight", 1)
    strength_dict[u] += w
    strength_dict[v] += w

# betweenness: dùng khoảng cách = 1/weight (trọng số càng lớn, khoảng cách càng ngắn)
# Nếu cạnh không có weight (hiếm), coi weight=1
if G.number_of_edges() > 0:
    inv_len = {}
    for u, v, d in G.edges(data=True):
        w = d.get("weight", 1)
        inv_len[(u, v)] = 1.0 / w if w > 0 else 1.0

    # gán thuộc tính 'distance' = 1/weight
    for (u, v), dist in inv_len.items():
        G[u][v]["distance"] = dist

    betweenness = nx.betweenness_centrality(G, weight="distance", normalized=True)
    clustering = nx.clustering(G, weight="weight")
else:
    betweenness = {n: 0.0 for n in G.nodes()}
    clustering = {n: 0.0 for n in G.nodes()}

# Community: Louvain nếu có, không thì greedy modularity
if G.number_of_edges() > 0:
    if HAS_LOUVAIN:
        # Louvain dùng trọng số
        partition = community_louvain.best_partition(G, weight="weight", random_state=42)
        community_series = pd.Series(partition, name="community")
    else:
        comms = list(greedy_modularity_communities(G, weight="weight"))
        node2comm = {}
        for cid, nodes in enumerate(comms):
            for n in nodes:
                node2comm[n] = cid
        community_series = pd.Series(node2comm, name="community")
else:
    community_series = pd.Series({n: -1 for n in G.nodes()}, name="community")

# Tuỳ chọn: PageRank / Eigenvector
try:
    pagerank = nx.pagerank(G, weight="weight") if G.number_of_edges() > 0 else {n: 0.0 for n in G.nodes()}
except Exception:
    pagerank = {n: math.nan for n in G.nodes()}

try:
    if G.number_of_edges() > 0:
        eig = nx.eigenvector_centrality_numpy(G, weight="weight")
    else:
        eig = {n: 0.0 for n in G.nodes()}
except Exception:
    eig = {n: math.nan for n in G.nodes()}

# ====== GHÉP THÀNH BẢNG NODES ======
nodes = agg.copy()
nodes["degree"] = nodes["hashtag"].map(degree_dict).fillna(0).astype(int)
nodes["strength"] = nodes["hashtag"].map(strength_dict).fillna(0).astype(int)
nodes["betweenness"] = nodes["hashtag"].map(betweenness).fillna(0.0)
nodes["clustering_coef"] = nodes["hashtag"].map(clustering).fillna(0.0)
nodes["community"] = nodes["hashtag"].map(community_series).fillna(-1).astype(int)
nodes["pagerank"] = nodes["hashtag"].map(pagerank)
nodes["eigenvector"] = nodes["hashtag"].map(eig)

# Sắp xếp mặc định theo độ quan trọng (tuỳ chọn: strength rồi total_engagement)
nodes = nodes.sort_values(["strength", "total_engagement", "n_videos"], ascending=False).reset_index(drop=True)

# ====== LƯU RA CSV ======
OUT_PATH = "nodes.csv"
nodes.to_csv(OUT_PATH, index=False, encoding="utf-8-sig")
print(f"Đã tạo bảng NODES: {OUT_PATH}")
print(nodes.head(10))
 