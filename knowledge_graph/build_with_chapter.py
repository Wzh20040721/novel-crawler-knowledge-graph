"""
按章节增量构建知识图谱
- 逐章处理，避免超时
- 每章在上一章的基础上新增
- 保存每章的独立图谱文件
"""

import os
import json
import networkx as nx
from pyvis.network import Network
from kg_gen import KGGen
from typing import List, Dict
import re

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")


class IncrementalKnowledgeGraph:
    def __init__(self, model_name="qwen2.5:7b-instruct-q4_0"):
        """初始化增量知识图谱构建器"""
        # 延长超时时间
        os.environ["LITELLM_HTTP_TIMEOUT"] = "3600"

        print(f"正在初始化 kg-gen，使用模型: {model_name}")

        self.kg_gen = KGGen(
            model=f"ollama/{model_name}",
            api_base="http://localhost:11434",
            temperature=0.3
        )

        # 累积的知识图谱
        self.cumulative_graph = nx.DiGraph()
        self.cumulative_entities = set()
        self.cumulative_relations = []

    def parse_novel_by_chapters(self, file_path: str) -> List[Dict]:
        """
        解析小说文件，按章节分割

        Returns:
            [{"chapter_num": 1, "title": "序章", "content": "..."}, ...]
        """
        print(f"\n正在解析小说文件: {file_path}")

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
        except UnicodeDecodeError:
            with open(file_path, 'r', encoding='gbk') as f:
                lines = f.readlines()

        chapters = []
        chapter_num = 0

        i = 0
        while i < len(lines):
            # 奇数行是标题
            if i % 2 == 0 and i < len(lines) - 1:
                chapter_num += 1
                title = lines[i].strip()
                content = lines[i + 1].strip()

                if title and content:
                    chapters.append({
                        "chapter_num": chapter_num,
                        "title": title,
                        "content": content,
                        "length": len(content)
                    })
            i += 2

        print(f"✓ 解析完成，共 {len(chapters)} 章")
        print(f"  - 第一章: {chapters[0]['title'] if chapters else 'N/A'}")
        print(f"  - 最后一章: {chapters[-1]['title'] if chapters else 'N/A'}")

        return chapters

    def build_chapter_graph(self, chapter_content: str, chunk_size: int = 2000):
        """
        为单个章节构建知识图谱

        Returns:
            新增的实体和关系
        """
        print(f"  [KG] 提取实体和关系...")

        kg = self.kg_gen.generate(
            input_data=chapter_content,
            chunk_size=chunk_size,
            cluster=False
        )

        new_entities = []
        new_relations = []

        # 收集实体
        for entity in kg.entities:
            entity_name = self._get_entity_name(entity)
            entity_type = self._get_entity_type(entity)

            if entity_name and entity_name not in self.cumulative_entities:
                new_entities.append({
                    "name": entity_name,
                    "type": entity_type
                })
                self.cumulative_entities.add(entity_name)
                self.cumulative_graph.add_node(entity_name, type=entity_type)

        # 收集关系
        for relation in kg.relations:
            source, target, rel_type = self._parse_relation(relation)

            if source and target:
                # 确保实体存在
                if source not in self.cumulative_graph:
                    self.cumulative_graph.add_node(source, type="DEFAULT")
                    self.cumulative_entities.add(source)

                if target not in self.cumulative_graph:
                    self.cumulative_graph.add_node(target, type="DEFAULT")
                    self.cumulative_entities.add(target)

                # 添加关系
                if not self.cumulative_graph.has_edge(source, target):
                    self.cumulative_graph.add_edge(source, target, relation=rel_type)
                    new_relations.append({
                        "source": source,
                        "target": target,
                        "type": rel_type
                    })

        print(f"  [KG] 本章新增: {len(new_entities)} 个实体, {len(new_relations)} 条关系")

        return new_entities, new_relations

    def process_novel_incremental(self,
                                  file_path: str,
                                  output_dir: str = "chapters_graphs",
                                  start_chapter: int = 1,
                                  end_chapter: int = None,
                                  chunk_size: int = 2000):
        """
        增量式处理整本小说

        Args:
            file_path: 小说文件路径
            output_dir: 输出目录
            start_chapter: 起始章节（默认从第1章开始）
            end_chapter: 结束章节（默认处理到最后）
            chunk_size: 文本分块大小
        """
        # 创建输出目录
        os.makedirs(output_dir, exist_ok=True)

        # 解析章节
        chapters = self.parse_novel_by_chapters(file_path)

        if not chapters:
            print("错误：未找到任何章节")
            return

        # 确定处理范围
        end_chapter = end_chapter or len(chapters)
        chapters_to_process = chapters[start_chapter - 1:end_chapter]

        print(f"\n{'=' * 60}")
        print(f"开始增量构建知识图谱")
        print(f"处理范围: 第 {start_chapter} 章 → 第 {end_chapter} 章")
        print(f"{'=' * 60}\n")

        # 逐章处理
        for idx, chapter in enumerate(chapters_to_process, start=start_chapter):
            print(f"\n[章节 {idx}/{end_chapter}] {chapter['title']}")
            print(f"  字数: {chapter['length']} 字")

            try:
                # 构建本章知识图谱
                new_entities, new_relations = self.build_chapter_graph(
                    chapter['content'],
                    chunk_size=chunk_size
                )

                # 保存本章的图谱状态
                self._save_chapter_graph(
                    chapter_num=idx,
                    chapter_title=chapter['title'],
                    new_entities=new_entities,
                    new_relations=new_relations,
                    output_dir=output_dir
                )

                # 统计信息
                print(f"  [累计] 实体: {len(self.cumulative_entities)} 个")
                print(f"  [累计] 关系: {self.cumulative_graph.number_of_edges()} 条")
                print(f"  ✓ 第 {idx} 章处理完成")

            except Exception as e:
                print(f"  ✗ 第 {idx} 章处理失败: {e}")
                print(f"  继续处理下一章...")
                continue

        print(f"\n{'=' * 60}")
        print(f"全部完成！")
        print(f"  - 累计实体: {len(self.cumulative_entities)} 个")
        print(f"  - 累计关系: {self.cumulative_graph.number_of_edges()} 条")
        print(f"  - 输出目录: {output_dir}")
        print(f"{'=' * 60}\n")

    def _save_chapter_graph(self, chapter_num: int, chapter_title: str,
                            new_entities: List[Dict], new_relations: List[Dict],
                            output_dir: str):
        """保存单章的图谱文件"""

        # 文件名：chapter_001.json / chapter_001.html
        base_name = f"chapter_{chapter_num:03d}"

        # 1. 保存 JSON（完整的累积图谱）
        json_path = os.path.join(output_dir, f"{base_name}.json")

        json_data = {
            "chapter_num": chapter_num,
            "chapter_title": chapter_title,
            "new_entities_count": len(new_entities),
            "new_relations_count": len(new_relations),
            "cumulative_entities_count": len(self.cumulative_entities),
            "cumulative_relations_count": self.cumulative_graph.number_of_edges(),
            "new_entities": new_entities,
            "new_relations": new_relations,
            "all_entities": [
                {
                    "name": node,
                    "type": self.cumulative_graph.nodes[node].get('type', 'DEFAULT')
                }
                for node in self.cumulative_graph.nodes()
            ],
            "all_relations": [
                {
                    "source": u,
                    "target": v,
                    "type": self.cumulative_graph.edges[u, v].get('relation', '相关')
                }
                for u, v in self.cumulative_graph.edges()
            ]
        }

        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)

        # 2. 保存可视化 HTML
        html_path = os.path.join(output_dir, f"{base_name}.html")
        self._visualize_graph(html_path)

        print(f"  [保存] {base_name}.json / {base_name}.html")

    def _visualize_graph(self, output_file: str):
        """生成可视化 HTML"""
        net = Network(
            height="900px",
            width="100%",
            bgcolor="#222222",
            font_color="white",
            directed=True,
            notebook=False,
            cdn_resources='in_line'
        )

        net.from_nx(self.cumulative_graph)

        # 节点颜色
        type_colors = {
            "PERSON": "#FF6B6B",
            "LOCATION": "#4ECDC4",
            "ORGANIZATION": "#45B7D1",
            "EVENT": "#FFA07A",
            "CONCEPT": "#98D8C8",
            "DEFAULT": "#95E1D3"
        }

        for node in net.nodes:
            node_id = node['id']
            if self.cumulative_graph.has_node(node_id):
                node_type = self.cumulative_graph.nodes[node_id].get('type', 'DEFAULT')
                node['color'] = type_colors.get(node_type, type_colors['DEFAULT'])
                node['title'] = f"{node_id} ({node_type})"
                node['size'] = 25

        # 边标签
        for edge in net.edges:
            source = edge['from']
            target = edge['to']
            if self.cumulative_graph.has_edge(source, target):
                rel = self.cumulative_graph.edges[source, target].get('relation', '相关')
                edge['label'] = rel
                edge['title'] = rel
                edge['color'] = '#888888'

        try:
            html_content = net.generate_html()
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(html_content)
        except Exception as e:
            print(f"    可视化保存失败: {e}")

    # ===== 辅助方法 =====

    def _get_entity_name(self, entity):
        """获取实体名称"""
        if isinstance(entity, str):
            return entity
        if hasattr(entity, 'name'):
            return str(entity.name)
        if hasattr(entity, '__dict__') and 'name' in entity.__dict__:
            return str(entity.__dict__['name'])
        return str(entity)

    def _get_entity_type(self, entity):
        """获取实体类型"""
        if isinstance(entity, str):
            return self._infer_type(entity)

        type_attrs = ['type', 'entity_type', 'label']
        for attr in type_attrs:
            if hasattr(entity, attr):
                val = getattr(entity, attr)
                if val and str(val) != "DEFAULT":
                    return str(val)

        return self._infer_type(self._get_entity_name(entity))

    def _infer_type(self, name: str) -> str:
        """推断实体类型"""
        if any(w in name for w in ['市', '区', '国', '省', '城', '政府']):
            return "LOCATION"
        elif any(w in name for w in ['公司', '学院', '大学', '组织', '小队', '会']):
            return "ORGANIZATION"
        elif len(name) <= 4:
            return "PERSON"
        return "CONCEPT"

    def _parse_relation(self, relation):
        """解析关系"""
        if isinstance(relation, (tuple, list)):
            if len(relation) >= 3:
                return str(relation[0]), str(relation[2]), str(relation[1])
            elif len(relation) == 2:
                return str(relation[0]), str(relation[1]), "相关"

        source = None
        target = None
        rel_type = "相关"

        if hasattr(relation, 'source'):
            source = str(relation.source)
        if hasattr(relation, 'target'):
            target = str(relation.target)
        if hasattr(relation, 'type'):
            rel_type = str(relation.type)
        elif hasattr(relation, 'relation'):
            rel_type = str(relation.relation)

        return source, target, rel_type


# ===== 使用示例 =====

def main():
    """主函数"""
    print("\n" + "=" * 60)
    print("增量式知识图谱构建系统 - 《诡秘之主》")
    print("=" * 60)

    # 初始化
    builder = IncrementalKnowledgeGraph(
        model_name="qwen2.5:7b-instruct-q4_0"
    )


    # 处理小说
    builder.process_novel_incremental(
        file_path=os.path.join(DATA_DIR, "诡秘之主.txt"),
        output_dir=os.path.join(BASE_DIR, "chapters_graphs"),
        start_chapter=1,  # 从第1章开始
        end_chapter=10,  # 只处理前10章（测试用）
        chunk_size=2000
    )

    print("\n使用说明：")
    print("1. 每章生成两个文件：")
    print("   - chapter_001.json  (结构化数据)")
    print("   - chapter_001.html  (可视化网页)")
    print("2. 打开 HTML 文件即可看到该章的累积知识图谱")
    print("3. JSON 文件包含本章新增和全部累积的实体/关系")


if __name__ == "__main__":
    main()
