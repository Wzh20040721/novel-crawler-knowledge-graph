"""
使用 kg-gen + 本地 Ollama 构建知识图谱
修复：直接打印 relation 对象的类型和内容
"""

import os

from kg_gen import KGGen
import networkx as nx
from pyvis.network import Network
import json

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")


class LocalKnowledgeGraph:
    def __init__(self, model_name="qwen2.5:7b-instruct-q4_0"):
        """初始化知识图谱生成器"""
        print(f"正在初始化 kg-gen，使用模型: {model_name}")

        self.kg_gen = KGGen(
            model=f"ollama/{model_name}",
            api_base="http://localhost:11434",
            temperature=0.3
        )

        self.kg = None

    def build_from_text(self, text: str, chunk_size: int = 2000):
        """从文本构建知识图谱"""
        print(f"\n开始构建知识图谱...")
        print(f"文本长度: {len(text)} 字符")

        print("\n[步骤 1/1] 提取实体和关系...")
        self.kg = self.kg_gen.generate(
            input_data=text,
            chunk_size=chunk_size,
            cluster=False
        )

        print(f"\n✓ 提取完成")
        print(f"  - 实体数量: {len(self.kg.entities)}")
        print(f"  - 关系数量: {len(self.kg.relations)}")

        # 转换为列表
        entities_list = list(self.kg.entities)
        relations_list = list(self.kg.relations)

        # 调试：打印第一个实体
        if len(entities_list) > 0:
            entity = entities_list[0]
            print(f"\n[调试] 第一个实体:")
            print(f"  类型: {type(entity)}")
            print(f"  内容: {entity}")
            print(f"  repr: {repr(entity)}")
            if hasattr(entity, '__dict__'):
                print(f"  __dict__: {entity.__dict__}")

        # 调试：打印第一个关系
        if len(relations_list) > 0:
            relation = relations_list[0]
            print(f"\n[调试] 第一个关系:")
            print(f"  类型: {type(relation)}")
            print(f"  内容: {relation}")
            print(f"  repr: {repr(relation)}")

            # 如果是元组
            if isinstance(relation, tuple):
                print(f"  是元组，长度: {len(relation)}")
                for i, item in enumerate(relation):
                    print(f"  [{i}]: {item}")

            # 如果是对象
            if hasattr(relation, '__dict__'):
                print(f"  __dict__: {relation.__dict__}")

            # 尝试各种属性
            attrs_to_try = ['source', 'target', 'head', 'tail', 'subject', 'object',
                            'type', 'relation', 'predicate', 'label']
            print(f"  尝试访问属性:")
            for attr in attrs_to_try:
                if hasattr(relation, attr):
                    print(f"    {attr}: {getattr(relation, attr)}")

        print(f"\n✓ 知识图谱构建完成！")
        return self.kg

    def _get_entity_name(self, entity):
        """获取实体名称"""
        # 如果是字符串，直接返回
        if isinstance(entity, str):
            return entity

        if hasattr(entity, 'name'):
            return str(entity.name)
        elif hasattr(entity, '__dict__') and 'name' in entity.__dict__:
            return str(entity.__dict__['name'])
        else:
            return str(entity)

    def _get_entity_type(self, entity):
        """获取实体类型"""
        # 如果是字符串，推断类型
        if isinstance(entity, str):
            name = entity
            if any(word in name for word in ['市', '区', '国', '省', '城', '政府']):
                return "LOCATION"
            elif any(word in name for word in ['公司', '学院', '大学', '组织', '小队', '会']):
                return "ORGANIZATION"
            elif len(name) <= 4 and not any(char.isdigit() for char in name):
                return "PERSON"
            return "DEFAULT"

        type_attrs = ['type', 'entity_type', 'label', 'category', 'kind']

        for attr in type_attrs:
            if hasattr(entity, attr):
                val = getattr(entity, attr)
                if val and str(val) != "DEFAULT":
                    return str(val)

        if hasattr(entity, '__dict__'):
            for attr in type_attrs:
                if attr in entity.__dict__:
                    val = entity.__dict__[attr]
                    if val and str(val) != "DEFAULT":
                        return str(val)

        # 推断
        name = self._get_entity_name(entity)
        if any(word in name for word in ['市', '区', '国', '省', '城', '政府']):
            return "LOCATION"
        elif any(word in name for word in ['公司', '学院', '大学', '组织', '小队', '会']):
            return "ORGANIZATION"
        elif len(name) <= 4 and not any(char.isdigit() for char in name):
            return "PERSON"

        return "DEFAULT"

    def _get_relation_info(self, relation):
        """获取关系的 source, target, type"""
        source = None
        target = None
        rel_type = "相关"

        # 如果是元组 (source, relation, target)
        if isinstance(relation, tuple):
            if len(relation) >= 3:
                source = str(relation[0])
                rel_type = str(relation[1])
                target = str(relation[2])
                return source, target, rel_type
            elif len(relation) == 2:
                source = str(relation[0])
                target = str(relation[1])
                return source, target, rel_type

        # 如果是列表
        if isinstance(relation, list):
            if len(relation) >= 3:
                source = str(relation[0])
                rel_type = str(relation[1])
                target = str(relation[2])
                return source, target, rel_type

        # 如果是对象，尝试属性
        if hasattr(relation, 'source'):
            source = str(relation.source)
        elif hasattr(relation, 'head'):
            source = str(relation.head)
        elif hasattr(relation, 'subject'):
            source = str(relation.subject)
        elif hasattr(relation, '__dict__'):
            for key in ['source', 'head', 'subject']:
                if key in relation.__dict__:
                    source = str(relation.__dict__[key])
                    break

        if hasattr(relation, 'target'):
            target = str(relation.target)
        elif hasattr(relation, 'tail'):
            target = str(relation.tail)
        elif hasattr(relation, 'object'):
            target = str(relation.object)
        elif hasattr(relation, '__dict__'):
            for key in ['target', 'tail', 'object']:
                if key in relation.__dict__:
                    target = str(relation.__dict__[key])
                    break

        rel_attrs = ['type', 'relation', 'predicate', 'label', 'relation_type']
        for attr in rel_attrs:
            if hasattr(relation, attr):
                val = getattr(relation, attr)
                if val:
                    rel_type = str(val)
                    break

        if rel_type == "相关" and hasattr(relation, '__dict__'):
            for attr in rel_attrs:
                if attr in relation.__dict__:
                    val = relation.__dict__[attr]
                    if val:
                        rel_type = str(val)
                        break

        return source, target, rel_type

    def build_from_file(self, file_path: str, chunk_size: int = 2000):
        """从文件读取并构建知识图谱"""
        print(f"正在读取文件: {file_path}")
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                text = f.read()
        except UnicodeDecodeError:
            with open(file_path, 'r', encoding='gbk') as f:
                text = f.read()
        return self.build_from_text(text, chunk_size)

    def visualize(self, output_file: str = "knowledge_graph.html"):
        """生成交互式可视化"""
        if self.kg is None:
            print("错误：请先构建知识图谱")
            return

        print(f"\n正在生成可视化...")

        if len(self.kg.entities) == 0:
            print("错误：没有提取到实体")
            return

        G = nx.DiGraph()

        # 添加节点
        entity_map = {}
        for entity in self.kg.entities:
            name = self._get_entity_name(entity)
            entity_type = self._get_entity_type(entity)
            if name:
                G.add_node(name, type=entity_type)
                entity_map[name] = entity_type

        # 添加边
        for relation in self.kg.relations:
            source, target, rel_type = self._get_relation_info(relation)

            if source and target and source in entity_map and target in entity_map:
                G.add_edge(source, target, relation=rel_type)

        print(f"图结构: {G.number_of_nodes()} 个节点, {G.number_of_edges()} 条边")

        if G.number_of_nodes() == 0:
            print("错误：图中没有有效节点")
            return

        net = Network(
            height="900px",
            width="100%",
            bgcolor="#222222",
            font_color="white",
            directed=True,
            notebook=False,
            cdn_resources='in_line'
        )

        net.from_nx(G)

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
            if G.has_node(node_id):
                node_type = G.nodes[node_id].get('type', 'DEFAULT')
                node['color'] = type_colors.get(node_type, type_colors['DEFAULT'])
                node['title'] = f"{node_id} ({node_type})"
                node['size'] = 30

        for edge in net.edges:
            source = edge['from']
            target = edge['to']
            if G.has_edge(source, target):
                rel = G.edges[source, target].get('relation', '相关')
                edge['label'] = rel
                edge['title'] = rel
                edge['color'] = '#888888'

        try:
            html_content = net.generate_html()
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(html_content)
            print(f"✓ 可视化已保存到: {output_file}")
        except Exception as e:
            print(f"保存失败: {e}")

    def export_json(self, output_file: str = "knowledge_graph.json"):
        """导出为 JSON"""
        if self.kg is None:
            print("错误：请先构建知识图谱")
            return

        entities_list = []
        entity_names = set()

        for entity in self.kg.entities:
            name = self._get_entity_name(entity)
            entity_type = self._get_entity_type(entity)

            if name and name not in entity_names:
                entity_names.add(name)
                entities_list.append({
                    "name": name,
                    "type": entity_type
                })

        relations_list = []
        for relation in self.kg.relations:
            source, target, rel_type = self._get_relation_info(relation)

            if source and target and source in entity_names and target in entity_names:
                relations_list.append({
                    "source": source,
                    "target": target,
                    "type": rel_type
                })

        data = {
            "metadata": {
                "entities_count": len(entities_list),
                "relations_count": len(relations_list)
            },
            "entities": entities_list,
            "relations": relations_list
        }

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        print(f"\n✓ JSON 已保存: {output_file}")
        print(f"  - 实体: {len(entities_list)} 个")
        print(f"  - 关系: {len(relations_list)} 条")


def test_short_text():
    print("=" * 60)
    print("短文本测试模式")
    print("=" * 60)

    test_text = """
    克莱恩·莫雷蒂是一名历史系学生，生活在廷根市。他的弟弟班森在廷根市政府工作，
    妹妹梅丽莎是技术学院的学生。克莱恩意外获得了愚者的身份，加入了塔罗会。
    在塔罗会中，他认识了正义小姐奥黛丽、倒吊人阿尔杰等成员。
    克莱恩后来加入了值夜者小队，与伦纳德、邓恩队长一起对抗邪恶势力。
    因斯·赞格威尔是值夜者的敌人，策划了廷根市的灾难。
    克莱恩为了复仇，开始追查因斯·赞格威尔的下落。
    """

    kg_builder = LocalKnowledgeGraph(model_name="qwen2.5:7b-instruct-q4_0")
    kg_builder.build_from_text(test_text, chunk_size=1000)
    kg_builder.visualize("test_knowledge_graph.html")
    kg_builder.export_json("test_knowledge_graph.json")

    print("\n✓ 测试完成！")


def process_long_text():
    print("=" * 60)
    print("长文本处理模式")
    print("=" * 60)

    text_file = os.path.join(DATA_DIR, "诡秘之主.txt")
    kg_builder = LocalKnowledgeGraph(model_name="qwen2.5:7b-instruct-q4_0")
    kg_builder.build_from_file(text_file, chunk_size=2000)
    kg_builder.visualize(os.path.join(DATA_DIR, "诡秘之主.html"))
    kg_builder.export_json(os.path.join(DATA_DIR, "诡秘之主.json"))

    print("\n✓ 完成！")


def main():
    # print("\n请选择运行模式：")
    # print("1. 短文本测试（快速验证功能）")
    # print("2. 长文本处理（处理完整小说）")
    #
    # choice = input("\n请输入选项 (1 或 2，默认1): ").strip()
    # test_short_text()
    # if choice == "2":
    process_long_text()
    # else:
    #     test_short_text()


if __name__ == "__main__":
    main()
