import os
import re
import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")


def clean_watermarks_final(text):
    """清理以字母或数字开头，cc/com/net/org结尾的水印（中间任意字符）"""
    if not text:
        return text

    # 1. 去除换行符
    text = text.replace('\n', '').replace('\r', '')

    # 2. 替换水印：以字母或数字开头，中间任意字符（非贪婪），cc/com/net/org结尾
    text = re.sub(r'[a-zA-Z0-9].{0,20}?(?:cc|com|net|org|de)', '。', text)

    # 3. 清理连续的句号
    text = re.sub(r'。{2,}', '。', text)

    return text


# ===== 处理CSV文件 =====
df = pd.read_csv(os.path.join(DATA_DIR, 'guimi.csv'))
df['content'] = df['content'].apply(clean_watermarks_final)
df.to_csv(os.path.join(DATA_DIR, 'guimi_cleaned.csv'), index=False, encoding='utf-8-sig')

print("清理完成！")
