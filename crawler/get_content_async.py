import asyncio
import aiohttp
import csv
import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
CSV_PATH = os.path.join(DATA_DIR, "guimi.csv")
API_URL = 'https://apibi.cc/api/chapter'
BOOK_ID = "583"
CONCURRENCY = 5  # 并发数，降低避免被限流


async def get_chapter_content(session, chapter_id, semaphore, retry=2):
    """异步请求章节内容"""
    params = {
        'id': BOOK_ID,
        'chapterid': str(chapter_id)
    }
    async with semaphore:
        for attempt in range(retry + 1):
            try:
                async with session.get(API_URL, params=params, timeout=10) as response:
                    if response.status == 200:
                        # 不管Content-Type，直接读取文本然后解析JSON
                        text = await response.text()
                        try:
                            data = json.loads(text)
                            content = data.get('txt', '')
                            return chapter_id, content.replace('\n', '') if content else None
                        except json.JSONDecodeError:
                            print(f"章节 {chapter_id} JSON解析失败")
                            return chapter_id, None
                    else:
                        print(f"章节 {chapter_id} 请求失败: {response.status}")
                        return chapter_id, None
            except Exception as e:
                print(f"章节 {chapter_id} 请求异常: {e}")
                if attempt < retry:
                    await asyncio.sleep(1)
                    continue
                return chapter_id, None
        return chapter_id, None


async def main():
    # 读取CSV
    with open(CSV_PATH, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)

    print(f"共 {len(rows)} 章")

    # 筛选需要爬取的章节
    to_fetch = [(i, row) for i, row in enumerate(rows) 
                if row.get('chapterid', '').strip() and not row.get('content', '').strip()]
    
    print(f"需要爬取 {len(to_fetch)} 章")

    if not to_fetch:
        print("没有需要爬取的章节")
        return

    # 创建信号量控制并发
    semaphore = asyncio.Semaphore(CONCURRENCY)
    
    async with aiohttp.ClientSession() as session:
        # 创建所有任务
        tasks = [
            get_chapter_content(session, row['chapterid'], semaphore)
            for _, row in to_fetch
        ]
        
        # 执行并收集结果
        results = await asyncio.gather(*tasks)
    
    # 将结果写回rows
    result_map = {str(cid): content for cid, content in results if content}
    
    success_count = 0
    for row in rows:
        cid = row.get('chapterid', '').strip()
        if cid in result_map:
            row['content'] = result_map[cid]
            success_count += 1

    print(f"成功获取 {success_count} 章")

    # 写回CSV
    with open(CSV_PATH, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print("处理完成！")


if __name__ == '__main__':
    asyncio.run(main())
