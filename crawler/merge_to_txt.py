import os
import csv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
CSV_PATH = os.path.join(DATA_DIR, "guimi_cleaned.csv")
TXT_PATH = os.path.join(DATA_DIR, "诡秘之主.txt")

def main():
    with open(CSV_PATH, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    
    with open(TXT_PATH, 'w', encoding='utf-8') as f:
        for row in rows:
            print(row)
            title = row.get('list', '').strip()
            print(title)
            content = row.get('content', '').strip()
            
            if title:
                f.write(f"{title}\n")
            if content:
                f.write(f"{content}\n")
    
    print(f"完成！已保存到 {TXT_PATH}")

if __name__ == '__main__':
    main()
