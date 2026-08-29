"""
增量式知识图谱 + 回溯修正
"""

import os
import json
import networkx as nx
from pyvis.network import Network
from kg_gen import KGGen
from typing import List, Dict, Set, Tuple
from collections import defaultdict

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")


class IncrementalKnowledgeGraphWithCorrection:
    def __init__(self, model_name="qwen2.5:7b-instruct-q4_0"):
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

        # ===== 新增：错误检测和修正 =====
        self.entity_contexts = defaultdict(list)  # 记录每个实体出现的上下文
        self.relation_evidence = defaultdict(int)  # 记录每条关系的证据强度
        self.conflicting_relations = []  # 记录矛盾关系
        self.correction_history = []  # 修正历史

    def parse_novel_by_chapters(self, file_path: str) -> List[Dict]:
        """解析小说文件，按章节分割"""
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
        return chapters

    def build_chapter_graph(self, chapter_num: int, chapter_content: str,
                            chunk_size: int = 2000):
        """
        为单个章节构建知识图谱（带证据收集）
        """
        print(f"  [KG] 提取实体和关系...")

        kg = self.kg_gen.generate(
            input_data=chapter_content,
            chunk_size=chunk_size,
            cluster=False
        )

        new_entities = []
        new_relations = []

        # 收集实体及其上下文
        for entity in kg.entities:
            entity_name = self._get_entity_name(entity)
            entity_type = self._get_entity_type(entity)

            if entity_name:
                # 记录上下文（用于后续验证）
                self.entity_contexts[entity_name].append({
                    "chapter": chapter_num,
                    "type": entity_type,
                    "context": chapter_content[:200]  # 保存前200字作为上下文
                })

                if entity_name not in self.cumulative_entities:
                    new_entities.append({
                        "name": entity_name,
                        "type": entity_type,
                        "first_appearance": chapter_num
                    })
                    self.cumulative_entities.add(entity_name)
                    self.cumulative_graph.add_node(
                        entity_name,
                        type=entity_type,
                        first_chapter=chapter_num,
                        confidence=1.0  # 初始信心值
                    )

        # 收集关系及其证据
        for relation in kg.relations:
            source, target, rel_type = self._parse_relation(relation)

            if source and target:
                # 确保实体存在
                for entity in [source, target]:
                    if entity not in self.cumulative_graph:
                        self.cumulative_graph.add_node(
                            entity,
                            type="DEFAULT",
                            first_chapter=chapter_num,
                            confidence=0.5  # 推断出的实体信心较低
                        )
                        self.cumulative_entities.add(entity)

                # 关系键
                rel_key = (source, target, rel_type)

                # 增加证据强度
                self.relation_evidence[rel_key] += 1

                # 检测矛盾关系
                self._detect_conflicts(source, target, rel_type, chapter_num)

                # 添加或更新关系
                if not self.cumulative_graph.has_edge(source, target):
                    self.cumulative_graph.add_edge(
                        source, target,
                        relation=rel_type,
                        evidence_count=1,
                        first_chapter=chapter_num,
                        confidence=1.0
                    )
                    new_relations.append({
                        "source": source,
                        "target": target,
                        "type": rel_type,
                        "chapter": chapter_num
                    })
                else:
                    # 更新证据计数
                    edge_data = self.cumulative_graph.edges[source, target]
                    edge_data['evidence_count'] = edge_data.get('evidence_count', 1) + 1
                    edge_data['confidence'] = min(1.0, edge_data['evidence_count'] * 0.2)

        print(f"  [KG] 本章新增: {len(new_entities)} 个实体, {len(new_relations)} 条关系")

        return new_entities, new_relations

    def _detect_conflicts(self, source: str, target: str, rel_type: str, chapter: int):
        """检测矛盾关系"""
        # 互斥关系对
        conflicting_pairs = [
            {"父亲", "母亲"},
            {"兄弟", "姐妹"},
            {"敌人", "朋友"},
            {"老师", "学生"},
        ]

        # 检查是否存在矛盾
        if self.cumulative_graph.has_edge(source, target):
            existing_rel = self.cumulative_graph.edges[source, target]['relation']

            for pair in conflicting_pairs:
                if rel_type in pair and existing_rel in pair and rel_type != existing_rel:
                    self.conflicting_relations.append({
                        "source": source,
                        "target": target,
                        "old_relation": existing_rel,
                        "new_relation": rel_type,
                        "chapter": chapter
                    })
                    print(f"  [警告] 发现矛盾: {source} --[{existing_rel}]--> {target} vs --[{rel_type}]-->")

    def correct_graph_retrospectively(self, current_chapter: int):
        """
        回溯修正：基于累积证据修正图谱

        修正策略：
        1. 删除低信心的节点和边
        2. 合并重复实体
        3. 解决矛盾关系
        """
        print(f"\n  [修正] 开始回溯修正（基于前 {current_chapter} 章）...")

        corrections_made = 0

        # 策略1：删除低证据的关系
        edges_to_remove = []
        for u, v, data in self.cumulative_graph.edges(data=True):
            evidence = data.get('evidence_count', 1)
            confidence = data.get('confidence', 1.0)

            # 如果关系只出现过1次且是很早的章节（可能是误提取）
            first_chapter = data.get('first_chapter', 1)
            if evidence == 1 and (current_chapter - first_chapter) > 10:
                edges_to_remove.append((u, v))

        for u, v in edges_to_remove:
            self.cumulative_graph.remove_edge(u, v)
            corrections_made += 1
            self.correction_history.append({
                "type": "remove_edge",
                "edge": (u, v),
                "chapter": current_chapter,
                "reason": "low_evidence"
            })

        # 策略2：合并相似实体（简单的字符串相似度）
        entities_to_merge = self._find_duplicate_entities()
        for canonical, duplicates in entities_to_merge.items():
            for dup in duplicates:
                self._merge_entities(canonical, dup, current_chapter)
                corrections_made += 1

        # 策略3：解决矛盾关系（保留证据更强的）
        for conflict in self.conflicting_relations:
            resolved = self._resolve_conflict(conflict, current_chapter)
            if resolved:
                corrections_made += 1

        self.conflicting_relations = []  # 清空已处理的矛盾

        print(f"  [修正] 完成，共修正 {corrections_made} 处")

        return corrections_made

    def _find_duplicate_entities(self) -> Dict[str, List[str]]:
        """查找重复实体（简单的字符串包含关系）"""
        duplicates = defaultdict(list)
        entities = list(self.cumulative_entities)

        for i, e1 in enumerate(entities):
            for e2 in entities[i + 1:]:
                # 如果一个是另一个的子串，视为重复
                if e1 in e2 or e2 in e1:
                    canonical = e2 if len(e2) > len(e1) else e1
                    duplicate = e1 if canonical == e2 else e2
                    duplicates[canonical].append(duplicate)

        return duplicates

    def _merge_entities(self, canonical: str, duplicate: str, chapter: int):
        """合并重复实体"""
        if duplicate not in self.cumulative_graph:
            return

        # 转移所有边到 canonical
        for pred in list(self.cumulative_graph.predecessors(duplicate)):
            if pred != canonical:
                rel = self.cumulative_graph.edges[pred, duplicate].get('relation', '相关')
                if not self.cumulative_graph.has_edge(pred, canonical):
                    self.cumulative_graph.add_edge(pred, canonical, relation=rel)

        for succ in list(self.cumulative_graph.successors(duplicate)):
            if succ != canonical:
                rel = self.cumulative_graph.edges[duplicate, succ].get('relation', '相关')
                if not self.cumulative_graph.has_edge(canonical, succ):
                    self.cumulative_graph.add_edge(canonical, succ, relation=rel)

        # 删除重复节点
        self.cumulative_graph.remove_node(duplicate)
        self.cumulative_entities.discard(duplicate)

        self.correction_history.append({
            "type": "merge_entity",
            "canonical": canonical,
            "duplicate": duplicate,
            "chapter": chapter
        })

        print(f"    合并: {duplicate} → {canonical}")

    def _resolve_conflict(self, conflict: Dict, chapter: int) -> bool:
        """解决矛盾关系（保留证据更强的）"""
        source = conflict['source']
        target = conflict['target']
        old_rel = conflict['old_relation']
        new_rel = conflict['new_relation']

        if not self.cumulative_graph.has_edge(source, target):
            return False

        # 比较证据强度
        old_evidence = self.relation_evidence.get((source, target, old_rel), 1)
        new_evidence = self.relation_evidence.get((source, target, new_rel), 1)

        if new_evidence > old_evidence:
            # 更新为新关系
            self.cumulative_graph.edges[source, target]['relation'] = new_rel
            self.correction_history.append({
                "type": "resolve_conflict",
                "edge": (source, target),
                "old_relation": old_rel,
                "new_relation": new_rel,
                "chapter": chapter,
                "reason": f"evidence: {new_evidence} > {old_evidence}"
            })
            print(f"    解决矛盾: {source} --[{old_rel}]--> {target} 改为 --[{new_rel}]-->")
            return True

        return False

    def process_novel_incremental(self,
                                  file_path: str,
                                  output_dir: str = "chapters_graphs",
                                  start_chapter: int = 1,
                                  end_chapter: int = None,
                                  chunk_size: int = 2000,
                                  correction_interval: int = 5):  # 每5章修正一次
        """
        增量式处理整本小说（带回溯修正）

        Args:
            correction_interval: 每N章进行一次回溯修正
        """
        os.makedirs(output_dir, exist_ok=True)

        chapters = self.parse_novel_by_chapters(file_path)

        if not chapters:
            print("错误：未找到任何章节")
            return

        end_chapter = end_chapter or len(chapters)
        chapters_to_process = chapters[start_chapter - 1:end_chapter]

        print(f"\n{'=' * 60}")
        print(f"开始增量构建知识图谱（带回溯修正）")
        print(f"处理范围: 第 {start_chapter} 章 → 第 {end_chapter} 章")
        print(f"修正策略: 每 {correction_interval} 章回溯修正一次")
        print(f"{'=' * 60}\n")

        for idx, chapter in enumerate(chapters_to_process, start=start_chapter):
            print(f"\n[章节 {idx}/{end_chapter}] {chapter['title']}")
            print(f"  字数: {chapter['length']} 字")

            try:
                # 构建本章知识图谱
                new_entities, new_relations = self.build_chapter_graph(
                    chapter_num=idx,
                    chapter_content=chapter['content'],
                    chunk_size=chunk_size
                )

                # 每 N 章进行回溯修正
                if idx % correction_interval == 0:
                    corrections = self.correct_graph_retrospectively(idx)
                    if corrections > 0:
                        print(f"  [修正] 已修正 {corrections} 处错误")

                # 保存本章的图谱状态
                self._save_chapter_graph(
                    chapter_num=idx,
                    chapter_title=chapter['title'],
                    new_entities=new_entities,
                    new_relations=new_relations,
                    output_dir=output_dir
                )

                print(f"  [累计] 实体: {len(self.cumulative_entities)} 个")
                print(f"  [累计] 关系: {self.cumulative_graph.number_of_edges()} 条")
                print(f"  ✓ 第 {idx} 章处理完成")

            except Exception as e:
                print(f"  ✗ 第 {idx} 章处理失败: {e}")
                continue

        # 最终全局修正
        print(f"\n[最终修正] 进行全局回溯修正...")
        final_corrections = self.correct_graph_retrospectively(end_chapter)

        # 保存修正历史
        correction_log_path = os.path.join(output_dir, "correction_history.json")
        with open(correction_log_path, 'w', encoding='utf-8') as f:
            json.dump(self.correction_history, f, ensure_ascii=False, indent=2)

        print(f"\n{'=' * 60}")
        print(f"全部完成！")
        print(f"  - 累计实体: {len(self.cumulative_entities)} 个")
        print(f"  - 累计关系: {self.cumulative_graph.number_of_edges()} 条")
        print(f"  - 总修正次数: {len(self.correction_history)} 次")
        print(f"  - 输出目录: {output_dir}")
        print(f"  - 修正日志: {correction_log_path}")
        print(f"{'=' * 60}\n")

    def _save_chapter_graph(self, chapter_num: int, chapter_title: str,
                            new_entities: List[Dict], new_relations: List[Dict],
                            output_dir: str):
        """保存单章的图谱文件"""
        base_name = f"chapter_{chapter_num:03d}"

        json_path = os.path.join(output_dir, f"{base_name}.json")

        json_data = {
            "chapter_num": chapter_num,
            "chapter_title": chapter_title,
            "new_entities_count": len(new_entities),
            "new_relations_count": len(new_relations),
            "cumulative_entities_count": len(self.cumulative_entities),
            "cumulative_relations_count": self.cumulative_graph.number_of_edges(),
            "corrections_made": len([c for c in self.correction_history if c.get('chapter') == chapter_num]),
            "new_entities": new_entities,
            "new_relations": new_relations,
            "all_entities": [
                {
                    "name": node,
                    "type": self.cumulative_graph.nodes[node].get('type', 'DEFAULT'),
                    "confidence": self.cumulative_graph.nodes[node].get('confidence', 1.0),
                    "first_chapter": self.cumulative_graph.nodes[node].get('first_chapter', 1)
                }
                for node in self.cumulative_graph.nodes()
            ],
            "all_relations": [
                {
                    "source": u,
                    "target": v,
                    "type": self.cumulative_graph.edges[u, v].get('relation', '相关'),
                    "evidence_count": self.cumulative_graph.edges[u, v].get('evidence_count', 1),
                    "confidence": self.cumulative_graph.edges[u, v].get('confidence', 1.0)
                }
                for u, v in self.cumulative_graph.edges()
            ]
        }

        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)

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
                confidence = self.cumulative_graph.nodes[node_id].get('confidence', 1.0)

                node['color'] = type_colors.get(node_type, type_colors['DEFAULT'])
                node['title'] = f"{node_id} ({node_type})\n信心值: {confidence:.2f}"
                node['size'] = 20 + confidence * 10  # 信心越高节点越大

        for edge in net.edges:
            source = edge['from']
            target = edge['to']
            if self.cumulative_graph.has_edge(source, target):
                rel = self.cumulative_graph.edges[source, target].get('relation', '相关')
                evidence = self.cumulative_graph.edges[source, target].get('evidence_count', 1)
                edge['label'] = rel
                edge['title'] = f"{rel}\n证据: {evidence}"
                edge['width'] = min(5, evidence)  # 证据越多边越粗
                edge['color'] = '#888888'

        try:
            html_content = net.generate_html()
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(html_content)
        except Exception as e:
            print(f"    可视化保存失败: {e}")

    # ===== 辅助方法 =====

    def _get_entity_name(self, entity):
        if isinstance(entity, str):
            return entity
        if hasattr(entity, 'name'):
            return str(entity.name)
        if hasattr(entity, '__dict__') and 'name' in entity.__dict__:
            return str(entity.__dict__['name'])
        return str(entity)

    def _get_entity_type(self, entity):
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
        if any(w in name for w in ['市', '区', '国', '省', '城', '政府']):
            return "LOCATION"
        elif any(w in name for w in ['公司', '学院', '大学', '组织', '小队', '会']):
            return "ORGANIZATION"
        elif len(name) <= 4:
            return "PERSON"
        return "CONCEPT"

    def _parse_relation(self, relation):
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


def main():
    print("\n" + "=" * 60)
    print("增量式知识图谱构建系统（带回溯修正）")
    print("=" * 60)

    builder = IncrementalKnowledgeGraphWithCorrection(
        model_name="qwen2.5:7b-instruct-q4_0"
    )

    builder.process_novel_incremental(
        file_path=os.path.join(DATA_DIR, "诡秘之主.txt"),
        output_dir=os.path.join(BASE_DIR, "chapters_graphs_corrected"),
        start_chapter=1,
        end_chapter=269,  # 测试前20章
        chunk_size=5000,
        correction_interval=5  # 每5章修正一次
    )


if __name__ == "__main__":
    main()
