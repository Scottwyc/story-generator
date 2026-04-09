#!/usr/bin/env python3
"""
Base Agent for Story Generator

功能:
    - 基于 girlfriend_agent.py 的核心逻辑
    - 支持自定义 system prompt 和 dummy tools
    - 上下文压缩、历史管理
"""

import json
import os
import sys
import threading
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agent_memory import AgentMemory

try:
    from openai import OpenAI
except ImportError:
    print("错误: 请先安装 openai 库: pip install openai --user")
    sys.exit(1)


# ============================================================
# Dummy 工具 - 让模型走 function calling 路径，避免 thinking
# ============================================================

def create_dummy_tool(name: str = "story_reply", description: str = None) -> list:
    """创建 dummy tool"""
    if description is None:
        description = "回复对方的话。保持简短自然，不要输出思考过程。"
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "reply": {
                            "type": "string",
                            "description": "回复内容，保持简短自然"
                        }
                    },
                    "required": ["reply"]
                }
            }
        }
    ]


# ============================================================
# Base Agent 核心
# ============================================================

class BaseAgent:
    """故事生成器基础 Agent"""

    def __init__(
        self,
        name: str,
        system_prompt: str,
        other_name: str = None,
        base_url: str = "http://localhost:8000/v1",
        model: str = None,
        temperature: float = 0.8,
        max_tokens: int = 2048,
        dummy_tool_name: str = "story_reply",
        verbose: bool = True,
        stage_behaviors: dict = None,
    ):
        self.name = name
        self.other_name = other_name
        self.base_system_prompt = system_prompt
        self.interaction_traits = stage_behaviors or {}
        self.client = OpenAI(base_url=base_url, api_key="EMPTY")
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.verbose = verbose
        self.dummy_tools = create_dummy_tool(name=dummy_tool_name)
        self.compression_threshold = 0.8
        self.compression_summary = None
        self.messages = []

        # 初始化记忆
        self.memory = AgentMemory(
            agent_name=name,
            other_name=other_name or "对方",
            verbose=verbose,
        )

    def _resolve_model(self) -> str:
        if self.model:
            return self.model
        try:
            models = self.client.models.list()
            if models.data:
                return models.data[0].id
            raise RuntimeError("未找到可用模型")
        except Exception as e:
            raise RuntimeError(f"获取模型失败: {e}")

    def _estimate_tokens(self, messages: list) -> int:
        """粗略估算消息 token 数"""
        total = 0
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total += len(content) / 4
            elif isinstance(content, list):
                for item in content:
                    if isinstance(item, dict):
                        total += len(str(item.get("text", ""))) / 4
            tool_calls = msg.get("tool_calls", [])
            for tc in tool_calls:
                total += len(json.dumps(tc)) / 4
            total += 4
        return int(total)

    def _compress_messages(self, messages: list, model_name: str) -> list:
        """压缩消息历史，保留 system + 最近几条"""
        system_msg = messages[0]
        recent_messages = messages[-3:] if len(messages) > 3 else messages[1:]
        messages_to_compress = messages[1:-3] if len(messages) > 4 else messages[1:]

        if not messages_to_compress:
            return messages

        if self.verbose:
            print(f"  📦 [{self.name}] 上下文压缩中... (当前 ~{self._estimate_tokens(messages)} tokens)")

        compress_prompt = "请总结以下对话的关键内容，包括主要事件、情感变化和当前氛围。简洁输出。"
        history_text = "\n---\n".join(
            f"[{m['role']}] {m.get('content', '')}" for m in messages_to_compress
        )

        try:
            response = self.client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": compress_prompt},
                    {"role": "user", "content": history_text}
                ],
                temperature=0.3,
                max_tokens=512,
            )
            summary = response.choices[0].message.content
            self.compression_summary = summary

            if self.verbose:
                print(f"  ✅ [{self.name}] 压缩完成")

            # 将摘要合并到 system message 中，保持 system 在最前
            new_system_content = system_msg["content"] + f"\n\n## 之前情节总结\n\n{summary}\n\n请基于此继续生成内容。"
            new_messages = [
                {"role": "system", "content": new_system_content}
            ] + recent_messages
            return new_messages

        except Exception as e:
            if self.verbose:
                print(f"  ⚠️ [{self.name}] 压缩失败: {e}")
            return messages

    def _build_system_prompt(self, story_state: dict, scene_context: str = None) -> str:
        """构建 system prompt，注入角色记忆和场景上下文"""
        background = story_state.get('background', '')
        chapter = story_state.get('chapter', 1)
        phase_stages = story_state.get('phase_stages', [])
        edge_chars = story_state.get('edge_characters', [])

        # 获取当前关系认知（来自记忆）
        current_rel = self.memory.get_relationship()

        # 构建状态信息
        stage_info = f"## 当前故事状态\n"
        stage_info += f"- 背景: {background}\n"
        stage_info += f"- 章节: 第 {chapter} 章\n"

        # 注入记忆（核心：agent 自己对对方的认知）
        stage_info += "\n" + self.memory.to_prompt() + "\n"

        # 互动属性（来自配置，描述面对当前关系的人会怎样）
        interaction_trait = self.interaction_traits.get(current_rel, "")
        if interaction_trait:
            stage_info += f"\n## 你面对「{current_rel}」的互动方式\n"
            stage_info += f"{interaction_trait}\n"
            # 根据互动特征，动态调整输出格式指导
            # 表示"沉默/距离感"的关键词，提示少说话
            silent_keywords = ["话很少", "话极少", "不予理会", "不会主动", "有距离感", "直接离开", "抽身", "甚至只有语气词", "保持礼貌距离", "客气有距离"]
            # 避免误判：如果同时有"拉近距离/活泼/找话题"等正面关键词，说明不应该沉默
            chatty_keywords = ["拉近距离", "活泼起来", "找话题", "主动找话", "话变多"]
            is_silent = any(kw in interaction_trait for kw in silent_keywords)
            is_chatty = any(kw in interaction_trait for kw in chatty_keywords)
            if is_silent and not is_chatty:
                stage_info += f"\n## ⚠️ 输出提示\n"
                stage_info += f"因为你们的关系是「{current_rel}」，你此刻的行为是「话很少/有距离感」。\n"
                stage_info += f"你的对话应该很少，以【】动作和神态描写为主。如果对方没有直接和你说话，你【】外可以留空或只输出简短语气词。\n"
                stage_info += f"不要觉得必须说完整的话，这才是真实的不熟状态。\n"

        # 注入场景上下文
        if scene_context:
            stage_info += f"\n{scene_context}\n"

        # 关系进程参考
        if phase_stages and len(phase_stages) > 1:
            stage_info += f"\n## 关系进程参考\n"
            stage_info += f"{' → '.join(phase_stages)}\n"

        # 其他在场角色
        if edge_chars:
            stage_info += "\n## 其他在场角色\n"
            for ec in edge_chars:
                stage_info += f"- {ec.get('name', '')}: {ec.get('role', '')}\n"

        # 通用规则
        stage_info += f"\n## 通用规则\n"
        stage_info += f"- 禁止输出任何 Thinking/思考/推理过程\n"
        stage_info += f"- 像真实人物在生活中反应一样自然\n"
        stage_info += f"- **空间交集判断**：只有当你和{self.other_name}在空间上或线上有真实交集时（如面对面、走到身边、发消息），才会产生对话。如果各做各的、距离较远，不要强行搭话，用行动或目光描写代替对话\n"
        stage_info += f"- **允许不回复/只动作不对话**：如果你觉得不应该和{self.other_name}说话（如对方在做自己的事、距离远、或你不想理TA），可以**只输出【】动作描写，不输出任何对话内容**。这是完全正常的，不要觉得必须说话\n"
        stage_info += f"- **严格遵守互动特征**：上面'你面对「{current_rel}」的互动方式'是你此刻的行为准则，必须严格遵守。如果配置说'话很少/有距离感/不予理会'，你就应该**真正这样做**——用动作描写表达，而不是用对话\n"

        return self.base_system_prompt + "\n\n" + stage_info

    def generate(
        self,
        story_state: dict,
        conversation_history: list,
        user_input: str = None,
        scene_context: str = None,
    ) -> str:
        """
        生成一轮回复

        Args:
            story_state: 当前故事状态
            conversation_history: 对话历史 [(speaker, content), ...]
            user_input: 用户可选输入（用于干预）
            scene_context: 当前场景上下文

        Returns:
            生成的回复内容
        """
        model_name = self._resolve_model()

        # 构建消息，system prompt 中已注入记忆和场景
        system_prompt = self._build_system_prompt(story_state, scene_context=scene_context)
        self.messages = [{"role": "system", "content": system_prompt}]

        # 添加最近的对话历史（最多保留 10 条）
        recent_history = conversation_history[-10:] if len(conversation_history) > 10 else conversation_history
        for speaker, content in recent_history:
            role = "user" if speaker != self.name else "assistant"
            # 如果是对方说的话，作为 user 输入
            if speaker != self.name:
                self.messages.append({"role": "user", "content": f"[{speaker}] {content}"})
            else:
                self.messages.append({"role": "assistant", "content": content})

        # 如果有用户输入，追加
        if user_input:
            self.messages.append({"role": "user", "content": f"[旁白] {user_input}"})

        # 上下文压缩检查
        current_tokens = self._estimate_tokens(self.messages)
        max_tokens_limit = self.max_tokens
        if current_tokens > max_tokens_limit * self.compression_threshold:
            self.messages = self._compress_messages(self.messages, model_name)

        # 调用模型
        try:
            response = self.client.chat.completions.create(
                model=model_name,
                messages=self.messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                tools=self.dummy_tools,
                timeout=60,
            )
        except Exception as e:
            error_msg = f"❌ [{self.name}] 请求失败: {e}"
            if self.verbose:
                print(error_msg)
            return f"[{self.name} 生成失败]"

        # 提取回复
        choice = response.choices[0]
        msg = choice.message
        content = ""

        if msg.tool_calls:
            for tc in msg.tool_calls:
                if tc.function.name in ["story_reply", "chat_reply"]:
                    try:
                        args = json.loads(tc.function.arguments)
                        content = args.get("reply", "")
                    except json.JSONDecodeError:
                        content = msg.content or ""
                    break
        else:
            content = msg.content or ""

        # 清理 thinking 标签和推理内容
        # 移除 </think> 及其之前的所有内容
        if '</think>' in content:
            content = content.split('</think>', 1)[-1]
        # 移除 <thought> 标签及其内容
        if '<thought>' in content and '</thought>' in content:
            content = content.split('</thought>', 1)[-1]
        # 移除 "Thinking Process:" 及其后的大段推理
        lines = content.split('\n')
        cleaned_lines = []
        in_thinking = False
        for line in lines:
            stripped = line.strip()
            if 'thinking process' in stripped.lower() or stripped.startswith('*') and len(cleaned_lines) == 0:
                in_thinking = True
                continue
            if in_thinking and (stripped.startswith('*') or stripped.startswith('-') or not stripped):
                continue
            if in_thinking and stripped and not stripped.startswith('*'):
                in_thinking = False
            cleaned_lines.append(line)
        content = '\n'.join(cleaned_lines)

        # 移除空行
        content = '\n'.join(line for line in content.split('\n') if line.strip())
        content = content.strip()

        return content
