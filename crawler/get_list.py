import os
import requests
import csv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

url = 'https://apibi.cc/api/booklist'
params = {
    'id': "583",
}
response = requests.get(url,params=params)
# Print response
list = response.json()['list']
print(len(list))

with open(os.path.join(DATA_DIR, 'guimi.csv'), 'w', newline='', encoding='utf-8') as f:
    # 首先写表头【目录，chapterid，小说内容】
    header = ['list','chapterid','content']
    # 创建CSV写入对象
    writer = csv.writer(f)
    # 写入表头（单行写入）
    writer.writerow(header)
    for index,item in enumerate(list):
        serial_number = index + 1
          # 索引+1作为序号
        writer.writerow([item,serial_number,'']) 
       
print("写入目录完成！")