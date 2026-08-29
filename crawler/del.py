import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
TXT_PATH = os.path.join(DATA_DIR, "诡秘之主.txt")

# 读取文件
with open(TXT_PATH, 'r', encoding='utf-8') as f:
    lines = f.readlines()

# 删除空行（只包含空白字符的行也会被删除）
non_empty_lines = [line for line in lines if line.strip()]

# 写入新文件
with open(TXT_PATH, 'w', encoding='utf-8') as f:
    f.writelines(non_empty_lines)

print(f"原始文件行数: {len(lines)}")
print(f"删除空行后行数: {len(non_empty_lines)}")
print(f"删除了 {len(lines) - len(non_empty_lines)} 个空行")
