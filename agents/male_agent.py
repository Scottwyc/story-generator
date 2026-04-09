#!/usr/bin/env python3
"""
Male Agent for Story Generator

从 style_template.json 加载男主配置，继承 BaseAgent
"""

from .base_agent import BaseAgent


class MaleAgent(BaseAgent):
    """男主 Agent"""

    def __init__(
        self,
        style_config: dict,
        base_url: str = "http://localhost:8000/v1",
        model: str = None,
        temperature: float = 0.8,
        max_tokens: int = 2048,
        verbose: bool = True,
    ):
        male_cfg = style_config.get("male", {})
        female_cfg = style_config.get("female", {})
        name = male_cfg.get("name", "林宇")
        other_name = female_cfg.get("name", "苏瑶")  # 对方的名字
        personality = male_cfg.get("personality", "")
        speaking_style = male_cfg.get("speaking_style", "")
        extra_prompt = male_cfg.get("system_prompt_extra", "")

        # 构建 system prompt
        format_rules = style_config.get("format_rules", {})
        dialogue_format = format_rules.get("dialogue_format", "【】内描写动作神态；【】外对话内容")
        no_thinking = format_rules.get("no_thinking", "禁止输出思考")

        system_prompt = f"""你是{name}。{personality}

## 对话风格
{speaking_style}

## 额外要求
{extra_prompt}

## 当前场景
今天是春季运动会，你正在操场看比赛。你注意到了{other_name}，被她吸引住了目光。

## ⚠️ 重要：空间交集规则
- 你只有在**空间上或线上**与{other_name}有交集时，才会产生互动
- 例如：你在跑步，{other_name}只是坐在远处 → **不会对话**，最多是目光交汇
- 只有当你**停下来、走过去、发消息、或对方主动靠近**时，才会开始对话
- 不要假设对方就在你身边，先判断是否有真实的交集可能

## 格式要求
- {dialogue_format}
- {no_thinking}
- 回复保持简短，1-3句话 + 1-3个【】描写
- 像真实男生在生活中对话一样自然
"""

        super().__init__(
            name=name,
            system_prompt=system_prompt,
            other_name=other_name,
            base_url=base_url,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            dummy_tool_name="story_reply",
            verbose=verbose,
            stage_behaviors=male_cfg.get("interaction_traits", {}),
        )
