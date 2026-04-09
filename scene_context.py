#!/usr/bin/env python3
"""
Scene Context - 场景上下文管理器

功能:
    - 维护当前场景信息（地点、时间、在场人物、环境描写）
    - 检测场景变化，决定是否输出新的背景描述
    - 短时间连续性：场景相似时不重复输出
    - 长时间跳跃性：场景变化/新人物/时间跳跃时输出
    - 始终注入到 agent 的 system prompt 中
"""

import json
from datetime import datetime

try:
    from openai import OpenAI
except ImportError:
    print("错误: 请先安装 openai 库: pip install openai --user")


class SceneContext:
    """场景上下文管理器"""

    def __init__(
        self,
        initial_scene: str = None,
        initial_time: str = None,
        initial_description: str = None,
        characters_present: list = None,
    ):
        # 当前场景信息
        self.location = initial_scene or "图书馆"
        self.time = initial_time or "新学期开学的下午"
        self.description = initial_description or "阳光透过落地窗洒在书架间，空气中弥漫着淡淡的书香味。"
        self.characters_present = characters_present or []  # 当前在场的人物

        # 历史场景记录（用于判断变化）
        self.scene_history = []  # [(location, description), ...]
        self.consecutive_same = 0  # 连续相同场景的轮次计数

        # 当前活跃的背景描述（用于输出到日志和注入 prompt）
        self.active_background = self.description

        # 记录初始场景
        self._record_scene()

    def _record_scene(self):
        """记录当前场景到历史"""
        key = (self.location, self.description[:50])
        if not self.scene_history or self.scene_history[-1][0] != key[0]:
            self.scene_history.append(key)
            self.consecutive_same = 0
        else:
            self.consecutive_same += 1

    def should_output(self) -> bool:
        """判断是否应该输出新的背景描述"""
        # 第一次总是输出
        if not self.scene_history or len(self.scene_history) == 1:
            return True

        # 场景变化时输出
        if self.consecutive_same == 0:
            return True

        # 连续相同超过阈值，不输出
        return False

    def get_context_for_prompt(self) -> str:
        """生成注入到 agent prompt 的场景上下文"""
        lines = []
        lines.append(f"\n## 当前场景")
        lines.append(f"- 地点: {self.location}")
        lines.append(f"- 时间: {self.time}")
        lines.append(f"- 环境: {self.description}")
        if self.characters_present:
            lines.append(f"- 在场: {', '.join(self.characters_present)}")
        return "\n".join(lines)

    def get_active_background(self) -> str:
        """获取当前活跃的背景描述（用于日志输出）"""
        return self.active_background

    def update_from_llm(
        self,
        interaction_log: list,
        story_state: dict,
        client: OpenAI = None,
        model_name: str = None,
        user_intervention: str = None,
    ) -> str:
        """
        使用 LLM 更新场景上下文

        Returns:
            新的背景描述（如果有变化），否则返回空字符串
        """
        if not client or not model_name:
            return ""

        # 检查是否有明显的场景变化信号
        has_scene_change = self._check_interaction_for_scene_change(interaction_log)

        if not has_scene_change and self.consecutive_same > 0:
            # 场景没有变化，不需要更新
            return ""

        # 构建 LLM 请求
        recent_logs = interaction_log[-12:] if len(interaction_log) > 12 else interaction_log
        log_summary = "\n".join(f"[{s}] {c}" for s, c in recent_logs)

        system_prompt = """你是场景描述生成器。根据当前的交互内容，判断场景是否发生了变化。

## 要求
1. 如果场景没有明显变化（如地点、时间、在场人物都没有变化），返回 {"changed": false}
2. 如果场景有明显变化（如地点变化、时间跳跃、新人物出现），返回完整的场景更新:
   - changed: true
   - location: 新的地点
   - time: 新的时间描述（如有跳跃）
   - description: 环境描写（50-100字）
   - characters_present: 在场人物列表（包括边缘角色）
   - output_text: 用于输出的背景描述文本（放在{}中的内容，1-2句话）

## 连续性原则
- 短时间内场景相似时，不要重复输出相同的环境描写
- 只有当出现以下变化时才输出:
  * 地点转换（如从图书馆到食堂）
  * 时间跳跃（如"三天后"）
  * 新的边缘人物出现并参与互动
  * 环境氛围有明显变化

## 跳跃性原则
- 场景变化时，描写要有连贯性和细节
- 时间跳跃要有明确描述
- 新人物出现要描写其外貌和出场动作

输出 JSON 格式。"""

        user_prompt = f"""当前场景:
- 地点: {self.location}
- 时间: {self.time}
- 环境: {self.description}
- 在场: {', '.join(self.characters_present) if self.characters_present else '无'}

## 最近交互记录
{log_summary}

{f'旁白干预: {user_intervention}' if user_intervention else ''}

请判断场景是否发生变化，如有则返回新的场景描述。"""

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

            content = response.choices[0].message.content
            result = json.loads(content)

            if result.get("changed", False):
                old_location = self.location
                self.location = result.get("location", self.location)
                self.time = result.get("time", self.time)
                self.description = result.get("description", self.description)
                self.characters_present = result.get("characters_present", self.characters_present)
                self.active_background = result.get("output_text", "")

                self._record_scene()

                if old_location != self.location:
                    print(f"  📍 场景变化: {old_location} → {self.location}")
                if result.get("time", "") != self.time:
                    print(f"  ⏳ 时间更新: {result.get('time', '')}")

                return self.active_background

            return ""

        except Exception as e:
            return ""

    def _check_interaction_for_scene_change(self, interaction_log: list) -> bool:
        """启发式检测场景变化：基于对话内容和关键词"""
        recent = interaction_log[-8:] if len(interaction_log) > 8 else interaction_log
        conversation = "\n".join(f"[{s}] {c}" for s, c in recent)

        # 地点转换信号
        location_signals = [
            "去吃饭", "去食堂", "去教室", "去图书馆", "回宿舍",
            "一起去", "一起走", "走吧", "那我们", "等你", "找你",
            "校门口", "操场", "实验室", "咖啡厅", "餐厅",
            "第二天", "三天后", "一周后", "下周", "周末", "晚上", "早上"
        ]

        for signal in location_signals:
            if signal in conversation:
                return True

        return False
