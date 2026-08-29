# 读取文件
with open('诡秘之主.txt', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# 删除空行（只包含空白字符的行也会被删除）
non_empty_lines = [line for line in lines if line.strip()]

# 写入新文件
with open('诡秘之主.txt', 'w', encoding='utf-8') as f:
    f.writelines(non_empty_lines)

print(f"原始文件行数: {len(lines)}")
print(f"删除空行后行数: {len(non_empty_lines)}")
print(f"删除了 {len(lines) - len(non_empty_lines)} 个空行")
