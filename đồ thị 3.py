# ==============================================
# MẠNG HASHTAG TIKTOK - TÔ MÀU 10 NHÓM LỚN, NHÓM NHỎ = HỒNG
# ==============================================

import pandas as pd
import networkx as nx
import matplotlib.pyplot as plt
from collections import Counter
from matplotlib import cm

# ====== 1. ĐỌC DỮ LIỆU ======
nodes = pd.read_csv("nodes.csv")
edges = pd.read_csv("edges.csv")

# ====== 2. TẠO ĐỒ THỊ ======
G = nx.Graph()
for _, r in edges.iterrows():
    u, v, w = r["u"], r["v"], r["cooccurrence_count"]
    G.add_edge(u, v, weight=float(w))

# ====== 3. THUỘC TÍNH VÀ XÁC ĐỊNH NHÓM ======
node_attr = nodes.set_index("hashtag").to_dict(orient="index")
comm_sizes = Counter(nodes["community"])
top10_comms = [c for c, _ in comm_sizes.most_common(10)]
print("🔹 Top 10 ", top10_comms)

# ====== 4. BẢNG MÀU CHO 10 NHÓM LỚN ======
# Dùng bảng màu 'tab10' của matplotlib (10 màu phân biệt rõ)
cmap = cm.get_cmap("tab10", 10)
TOP10_COLORS = [cmap(i)[:3] for i in range(10)]
SMALL_COMM_COLOR = (0.956, 0.596, 0.756)  # hồng nhạt pastel cho nhóm nhỏ

def get_community_color(cid):
    """10 nhóm lớn có màu riêng, nhóm nhỏ = hồng nhạt"""
    if cid in top10_comms:
        idx = top10_comms.index(cid)
        return TOP10_COLORS[idx]
    else:
        return SMALL_COMM_COLOR

# ====== 5. TẠO LAYOUT ======
pos = nx.spring_layout(G, k=0.4, seed=42)

node_sizes = [node_attr.get(n, {}).get("strength", 1)*5 for n in G.nodes()]
node_colors = [get_community_color(node_attr.get(n, {}).get("community", 0)) for n in G.nodes()]
edge_weights = [d["weight"]*0.1 for _, _, d in G.edges(data=True)]

# ====== 6. VẼ ĐỒ THỊ ======
plt.figure(figsize=(14, 12))
nx.draw_networkx_edges(G, pos, alpha=0.12, width=edge_weights)
nx.draw_networkx_nodes(G, pos, node_size=node_sizes, node_color=node_colors, alpha=0.9, linewidths=0)

# ====== 7. HIỂN THỊ NHÃN (TOP 10 MỖI NHÓM LỚN) ======
labels = {}
for comm_id, group_df in nodes.groupby("community"):
    if comm_id in top10_comms:
        top_in_group = group_df.sort_values("strength", ascending=False).head(10)
        for n in top_in_group["hashtag"]:
            if n in G.nodes():
                labels[n] = n

nx.draw_networkx_labels(
    G, pos, labels,
    font_size=8,
    font_weight="bold",
    font_color="black"  # chỉ chữ đen, không nền
)

# ====== 8. THÊM CHÚ GIẢI MÀU (LEGEND) ======
legend_y = 0.95
plt.text(1.03, legend_y, "🎨 Top 10 :", transform=plt.gca().transAxes, fontsize=11, weight="bold")
for i, cid in enumerate(top10_comms):
    color = TOP10_COLORS[i]
    size = comm_sizes[cid]
    plt.scatter([], [], color=color, label=f"Community {cid} – {size} hashtag")
plt.scatter([], [], color=SMALL_COMM_COLOR, label="Nhóm nhỏ khác (<top 10)")

plt.legend(
    loc="upper right", bbox_to_anchor=(1.35, 1.0),
    frameon=False, fontsize=9, title_fontsize=10
)

# ====== 9. HOÀN THIỆN ======
plt.title("Mạng hashtag TikTok – 10 nhóm lớn mỗi nhóm 1 màu, nhóm nhỏ = hồng nhạt", fontsize=15)
plt.axis("off")
plt.tight_layout()
plt.savefig("hashtag_network_10groups_pink.png", dpi=300, bbox_inches="tight")
plt.show()

print("✅ Đã tạo hình ảnh: hashtag_network_10groups_pink.png")
print("👉 10 nhóm lớn có màu riêng, nhóm nhỏ gộp hồng nhạt, mỗi nhóm hiển thị 10 hashtag nổi bật nhất.")
