#!/usr/bin/env python3
"""
Agent Memory - 角色个体记忆系统

每个 agent 有自己的记忆，根据交互经历调整对对方的认知和关系判断。
"""

import json
import os
from datetime import datetime


class AgentMemory:
    """单个 Agent 的记忆"""

    def __init__(self, agent_name: str, other_name: str, memory_dir: str = None, verbose: bool = True):
        self.agent_name = agent_name
        self.other_name = other_name
        self.verbose = verbose

        if memory_dir is None:
            memory_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory")
        os.makedirs(memory_dir, exist_ok=True)

        self.memory_file = os.path.join(memory_dir, f"{agent_name}_about_{other_name}.json")
        self.memory = self._load_or_init()

    def _load_or_init(self) -> dict:
        """加载已有记忆或初始化"""
        if os.path.exists(self.memory_file):
            try:
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                print(f"  💭 [{self.agent_name}] 已加载对 {self.other_name} 的记忆")
                return data
            except Exception:
                pass

        return {
            "agent_name": self.agent_name,
            "other_name": self.other_name,
            "relationship_perception": "不熟",
            "impression": f"不认识{self.other_name}这个人，完全没见过",
            "key_events": [],
            "interaction_count": 0,
            "feelings_notes": f"我不认识{self.other_name}，没什么感觉，就是路人",
        }

    def to_prompt(self) -> str:
        """生成 memory 的 prompt 文本"""
        lines = []
        lines.append(f"## 你对 {self.other_name} 的记忆")
        lines.append(f"- 你心里的关系认知: {self.memory.get('relationship_perception', '陌生人')}")
        lines.append(f"- 交互次数: {self.memory.get('interaction_count', 0)} 次")

        impression = self.memory.get("impression", "")
        if impression:
            lines.append(f"- 你对 TA 的印象: {impression}")

        notes = self.memory.get("feelings_notes", "")
        if notes:
            lines.append(f"- 你的内心感受: {notes}")

        key_events = self.memory.get("key_events", [])
        if key_events:
            lines.append(f"- 你记住的关键时刻:")
            for i, event in enumerate(key_events[-5:], 1):  # 只保留最近 5 个
                lines.append(f"  {i}. {event}")

        return "\n".join(lines)

    def update_after_interaction(self, conversation_snippet: str, model_client=None, model_name: str = None):
        """
        交互后更新记忆

        Args:
            conversation_snippet: 最近交互内容
            model_client: OpenAI client（可选，用于 LLM 辅助更新）
            model_name: 模型名称
        """
        self.memory["interaction_count"] = self.memory.get("interaction_count", 0) + 1

        # 如果有 LLM，用它来辅助更新记忆
        if model_client and model_name and conversation_snippet:
            self._update_with_llm(conversation_snippet, model_client, model_name)
        self._save()

    def _update_with_llm(self, snippet: str, client, model_name: str):
        """用 LLM 辅助更新记忆"""
        current = json.dumps(self.memory, ensure_ascii=False, indent=2)

        system_prompt = f"""你是{self.agent_name}的内心独白处理器。根据{self.other_name}最近的交互内容，更新{self.agent_name}对 TA 的记忆。

## ⚠️ 重要：所有描述必须从 {self.agent_name} 的第一人称主视角出发！
- impression（印象）：以"我"的视角描述对 TA 的印象，例如"我觉得 TA 挺安静的，看书时很专注"
- feelings_notes（感受）：以"我"的视角描述内心变化，例如"我有点好奇 TA 在看什么书"
- 不要用第三人称描述对方的内心，只能写"我"观察到的和"我"的感受

## ⚠️ 重要规则：关系推进必须极其谨慎！
- **不熟 → 认识**：需要满足以下**全部**条件才能推进：
  1. 至少有 3 轮以上的直接对话互动
  2. 互相知道了对方的名字
  3. 有过关于彼此基本信息的交流（如专业、年级等）
  4. 双方都有继续交流的意愿表示
  5. **不是**仅仅搭了一句话或帮了一个忙就推进
- **认识 → 熟悉**：需要满足以下**全部**条件：
  1. 至少有 5 次以上的独立互动场景
  2. 分享过个人经历、想法或感受
  3. 有主动找对方的行为
  4. 互动氛围轻松自然，不再拘谨
- **熟悉 → 暧昧**：需要明确的暧昧信号：
  - 肢体接触（牵手、拥抱、摸头等）
  - 特殊关注（吃醋、在意对方和其他异性互动）
  - 超越朋友关系的关心
- **暧昧 → 恋人**：需要明确的表白或确认关系的行为
- **默认规则**：只要不确定，就**保持当前关系认知不变**！宁可慢，不可快！

## 关键事件记录原则
- **只记录新的重要事件**，不是每次交互都记录
- 如果这次交互没有值得记录的新事件，key_event 留空字符串
- 避免重复记录相似的事件（如已经记录了"一起吃饭"，后面类似的吃饭互动不要再记）
- 优先记录：第一次互动、关系推进信号、特殊时刻（触碰、表白、冲突等）

输出 JSON 格式，包含:
- relationship_perception: 当前关系认知（不熟/认识/熟悉/暧昧/恋人），严格判断
- impression: 对对方的最新印象（**第一人称主视角**，如"我觉得 TA 挺专注的"）
- feelings_notes: 内心感受的变化（**第一人称**，如"我有点好奇 TA 在做什么"）
- key_event: 这次交互中值得记住的**新的重要事件**（**以我的视角描述**，如"我主动和 TA 搭了话"，如果没有新的就留空字符串）"""

        user_prompt = f"""当前记忆:
{current}

## 已记录的关键事件（避免重复）
{chr(10).join(f'{i+1}. {e}' for i, e in enumerate(self.memory.get('key_events', []))) if self.memory.get('key_events') else '（暂无）'}

最近交互:
{snippet}

请更新记忆，输出 JSON。"""

        try:
            response = client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.3,
                max_tokens=512,
                response_format={"type": "json_object"},
                timeout=30,
            )

            update = json.loads(response.choices[0].message.content)

            # 应用更新
            if update.get("relationship_perception"):
                old_rel = self.memory.get("relationship_perception", "陌生人")
                new_rel = update["relationship_perception"]
                self.memory["relationship_perception"] = new_rel
                if new_rel != old_rel and old_rel:
                    print(f"  💕 [{self.agent_name}] 对 {self.other_name} 的认知变化: {old_rel} → {new_rel}")

            if update.get("impression"):
                self.memory["impression"] = update["impression"]

            if update.get("feelings_notes"):
                self.memory["feelings_notes"] = update["feelings_notes"]

            if update.get("key_event"):
                new_event = update["key_event"].strip()
                if new_event:
                    events = self.memory.get("key_events", [])
                    # 检查是否与已有事件重复（简单相似度检测）
                    is_duplicate = False
                    for existing in events:
                        # 如果新事件与已有事件有超过 50% 的词重叠，视为重复
                        new_words = set(new_event)
                        existing_words = set(existing)
                        overlap = len(new_words & existing_words) / max(len(new_words), len(existing_words))
                        if overlap > 0.5:
                            is_duplicate = True
                            break
                    
                    if not is_duplicate:
                        events.append(new_event)
                        # 最多保留 8 条重要事件
                        self.memory["key_events"] = events[-8:]
                        if self.verbose:
                            print(f"  📌 [{self.agent_name}] 记录新事件: {new_event[:50]}")

        except Exception as e:
            # 降级：不记录，避免重复
            pass

    def _save(self):
        """保存记忆到文件"""
        try:
            with open(self.memory_file, "w", encoding="utf-8") as f:
                json.dump(self.memory, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"  ⚠️ [{self.agent_name}] 保存记忆失败: {e}")

    def get_relationship(self) -> str:
        """获取当前关系认知"""
        return self.memory.get("relationship_perception", "陌生人")

    def set_relationship(self, phase: str):
        """手动设置关系认知（用于旁白干预）"""
        old = self.memory.get("relationship_perception", "陌生人")
        self.memory["relationship_perception"] = phase
        self._save()
        if phase != old:
            print(f"  📝 [{self.agent_name}] 手动更新关系认知: {old} → {phase}")
