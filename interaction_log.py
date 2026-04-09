#!/usr/bin/env python3
"""
Interaction Log for Story Generator

功能:
    - 记录每次交互（JSONL 格式）
    - 支持回放和导出为小说/剧本格式
"""

import json
import os
from datetime import datetime


class InteractionLog:
    """交互日志管理器"""

    def __init__(self, log_dir: str = None, session_id: str = None, resume: bool = False):
        if log_dir is None:
            log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
        os.makedirs(log_dir, exist_ok=True)

        self.log_dir = log_dir
        self.entries = []

        if resume and session_id is None:
            # 恢复模式：加载最新日志
            self._load_latest(log_dir)
        elif session_id:
            # 指定 session_id：加载对应文件
            self.session_id = session_id
            self.log_file = os.path.join(log_dir, f"story_{session_id}.jsonl")
            self._load_existing()
        else:
            # 默认：新会话，生成新时间戳
            self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.log_file = os.path.join(log_dir, f"story_{self.session_id}.jsonl")
            # 新会话，无历史记录

    def _load_existing(self):
        """加载已有的日志文件"""
        if not os.path.exists(self.log_file):
            return
        try:
            with open(self.log_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        entry = json.loads(line)
                        self.entries.append(entry)
            print(f"📖 已加载 {len(self.entries)} 条日志记录")
        except Exception as e:
            print(f"⚠️ 加载日志失败: {e}")

    def _load_latest(self, log_dir: str):
        """加载最新的日志文件"""
        try:
            files = [f for f in os.listdir(log_dir) if f.endswith('.jsonl')]
            if not files:
                return
            files.sort(reverse=True)
            latest_file = os.path.join(log_dir, files[0])
            with open(latest_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        entry = json.loads(line)
                        self.entries.append(entry)
            self.log_file = latest_file
            self.session_id = files[0].replace('story_', '').replace('.jsonl', '')
            print(f"📖 已加载最新日志: {len(self.entries)} 条 ({files[0]})")
        except Exception as e:
            print(f"⚠️ 加载最新日志失败: {e}")

    def add(
        self,
        turn: int,
        speaker: str,
        content: str,
        background: str = "",
        phase: str = "",
        extra: dict = None,
    ):
        """添加一条交互记录"""
        entry = {
            "turn": turn,
            "speaker": speaker,
            "content": content,
            "background": background,
            "phase": phase,
            "timestamp": datetime.now().isoformat(),
        }
        if extra:
            entry["extra"] = extra

        self.entries.append(entry)
        self._save_entry(entry)

    def _save_entry(self, entry: dict):
        """追加写入单条记录"""
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception as e:
            print(f"⚠️ 保存日志失败: {e}")

    def get_recent(self, n: int = 10) -> list:
        """获取最近 n 条记录，返回 [(speaker, content), ...]"""
        recent = self.entries[-n:] if len(self.entries) > n else self.entries
        return [(e["speaker"], e["content"]) for e in recent]

    def get_all_conversations(self) -> list:
        """获取所有交互，返回 [(speaker, content), ...]"""
        return [(e["speaker"], e["content"]) for e in self.entries]

    def export_novel(self, output_path: str = None) -> str:
        """导出为小说格式"""
        if output_path is None:
            export_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports")
            os.makedirs(export_dir, exist_ok=True)
            output_path = os.path.join(export_dir, f"story_{self.session_id}.txt")

        lines = []
        lines.append(f"{'='*60}")
        lines.append(f"故事记录 - Session {self.session_id}")
        lines.append(f"导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        lines.append(f"{'='*60}\n")

        current_chapter = 0
        for entry in self.entries:
            # 章节标记
            chapter = entry.get("extra", {}).get("chapter", 0) if entry.get("extra") else 0
            if chapter and chapter != current_chapter:
                current_chapter = chapter
                lines.append(f"\n{'─'*40}")
                lines.append(f"第 {current_chapter} 章")
                lines.append(f"{'─'*40}\n")

            # 场景变化（用 {} 输出）
            if entry["speaker"] == "SCENE":
                content = entry["content"]
                lines.append(f"{{{content}}}")
                lines.append("")
                continue

            # 背景变化
            bg = entry.get("background", "")
            phase = entry.get("phase", "")
            time_skip = entry.get("extra", {}).get("time_skip", "") if entry.get("extra") else ""

            if bg and entry["speaker"] == "SYSTEM":
                lines.append(f"\n📍 {bg}")
                if time_skip:
                    lines.append(f"⏳ {time_skip}")
                if phase:
                    lines.append(f"💕 关系: {phase}")
                lines.append("")
                continue

            # 对话
            speaker = entry["speaker"]
            content = entry["content"]
            lines.append(f"{speaker}: {content}")

        content = "\n".join(lines)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)

        print(f"📝 小说已导出: {output_path}")
        return output_path

    def export_json(self, output_path: str = None) -> str:
        """导出完整 JSON"""
        if output_path is None:
            export_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports")
            os.makedirs(export_dir, exist_ok=True)
            output_path = os.path.join(export_dir, f"story_{self.session_id}.json")

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(self.entries, f, ensure_ascii=False, indent=2)

        print(f"📋 JSON 已导出: {output_path}")
        return output_path
