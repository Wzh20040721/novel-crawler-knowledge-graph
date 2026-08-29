import csv

CSV_PATH = r'd:\IntrestingProgrem\biquge\guimizhizhu\guimi_cleaned.csv'
TXT_PATH = r'd:\IntrestingProgrem\biquge\guimizhizhu\诡秘之主2.txt'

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
