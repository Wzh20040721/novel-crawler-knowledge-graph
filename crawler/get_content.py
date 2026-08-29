import os
import requests
import csv
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
CSV_PATH = os.path.join(DATA_DIR, "guimi.csv")
API_URL = 'https://apibi.cc/api/chapter'
BOOK_ID = "583"

def get_chapter_content(chapter_id):
    """请求章节内容"""
    params = {
        'id': BOOK_ID,
        'chapterid': str(chapter_id)
    }
    try:
        response = requests.get(API_URL, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()['txt']
            return data.replace('\n', '')
            # 根据API返回结构提取content，可能需要调整
            
        else:
            print(f"章节 {chapter_id} 请求失败: {response.status_code}")
            return None
    except Exception as e:
        print(f"章节 {chapter_id} 请求异常: {e}")
        return None

def main():
    # 读取CSV
    rows = []
    with open(CSV_PATH, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)
    
    print(f"共 {len(rows)} 章需要处理")
    
    # 遍历并请求内容
    for i, row in enumerate(rows):
        chapter_id = row.get('chapterid', '').strip()
        existing_content = row.get('content', '').strip()
        
        # 跳过已有内容的章节
        if existing_content:
            print(f"[{i+1}/{len(rows)}] 章节 {chapter_id} 已有内容，跳过")
            continue
        
        if not chapter_id:
            continue
            
        print(f"[{i+1}/{len(rows)}] 正在获取章节 {chapter_id}...")
        content = get_chapter_content(chapter_id)
        
        if content:
            row['content'] = content
            print(f"  -> 获取成功，长度: {len(content)}")
        else:
            print(f"  -> 获取失败")
        
        # 避免请求过快
        time.sleep(0.5)
        
        # 每50章保存一次，防止中途出错丢失数据
        if (i + 1) % 50 == 0:
            with open(CSV_PATH, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)
            print(f"  -> 已保存进度 ({i+1}/{len(rows)})")
    
    # 最终写回CSV
    with open(CSV_PATH, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    
    print("处理完成！")

if __name__ == '__main__':
    main()
