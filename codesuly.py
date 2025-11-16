import pandas as pd

# 1️⃣ Đọc dữ liệu
df = pd.read_csv("data cuối.csv")

# 2️⃣ Làm sạch và tách hashtag
df['hashtags'] = df['hashtags'].astype(str).str.lower().str.strip()
df = df.assign(Hashtag=df['hashtags'].str.split())
df = df.explode('Hashtag')
df['Hashtag'] = df['Hashtag'].str.strip()
df = df[df['Hashtag'].notna() & (df['Hashtag'] != '')]

# 3️⃣ Loại bỏ ký tự lạ (nếu có)
df['Hashtag'] = df['Hashtag'].str.replace(r'[^a-zA-Z0-9_#áàảãạăâđéèẻẽẹêíìỉĩịóòỏõọôơúùủũụưýỳỷỹỵ]', '', regex=True)

# 4️⃣ Tính toán thống kê
summary = (
    df.groupby('Hashtag')
    .agg(
        Freq=('Hashtag', 'count'),
        Total_Likes=('likes', 'sum'),
        Avg_Likes=('likes', 'mean')
    )
    .reset_index()
)

# 5️⃣ Thêm cột phần trăm video
total_videos = df['video_url'].nunique()
summary['% Video'] = (summary['Freq'] / total_videos * 100).round(2)

# 6️⃣ Sắp xếp và định dạng
summary = summary.sort_values(by='Freq', ascending=False).reset_index(drop=True)
summary.index += 1
summary.insert(0, 'Rank', summary.index)

# ⚠️ Xử lý NaN trước khi chuyển kiểu số
summary['Total_Likes'] = summary['Total_Likes'].fillna(0).astype(int)
summary['Avg_Likes'] = summary['Avg_Likes'].fillna(0).round(0).astype(int)
summary['% Video'] = summary['% Video'].astype(str) + '%'

# 7️⃣ Xuất kết quả
summary.to_csv("hashtag_summary.csv", index=False, encoding='utf-8-sig')

print(summary.head(10))
print("\n✅ File 'hashtag_summary.csv' đã được tạo thành công!")
