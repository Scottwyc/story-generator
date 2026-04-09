#!/usr/bin/env python3
"""
情节生成器 - 主入口

使用示例:
    # 交互模式
    python3 main.py

    # 自动模式 20 轮
    python3 main.py --auto --turns 20

    # 自定义配置
    python3 main.py --config config/my_style.json --male-temp 0.7 --female-temp 0.9

    # 查看帮助
    python3 main.py --help
"""

import argparse
import json
import os
import sys
import time

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(__file__))

from agents.male_agent import MaleAgent
from agents.female_agent import FemaleAgent
from background_generator import BackgroundGenerator
from interaction_log import InteractionLog
from scene_context import SceneContext


class StoryOrchestrator:
    """情节生成器编排引擎"""

    def __init__(
        self,
        style_config: dict,
        base_url: str = "http://localhost:8000/v1",
        model: str = None,
        male_temperature: float = None,
        female_temperature: float = None,
        max_tokens: int = 2048,
        max_turns: int = 50,
        verbose: bool = True,
        resume: bool = False,
    ):
        self.style_config = style_config
        self.story_cfg = style_config.get("story", {})
        self.max_turns = max_turns
        self.verbose = verbose

        # 初始化故事状态
        self.story_state = {
            "chapter": 1,
            "phase": self.story_cfg.get("relationship_progress", {}).get("initial", "不熟"),
            "relationship": self.story_cfg.get("relationship_progress", {}).get("initial", "不熟"),
            "background": self.story_cfg.get("initial_background", ""),
            "turn_count": 0,
            "edge_characters": self.story_cfg.get("edge_characters", []),
            "flags": {},
            "phase_stages": self.story_cfg.get("relationship_progress", {}).get("stages", []),
        }

        # 初始化组件
        male_temp = male_temperature if male_temperature is not None else 0.8
        female_temp = female_temperature if female_temperature is not None else 0.85

        self.male_agent = MaleAgent(
            style_config=style_config,
            base_url=base_url,
            model=model,
            temperature=male_temp,
            max_tokens=max_tokens,
            verbose=verbose,
        )

        self.female_agent = FemaleAgent(
            style_config=style_config,
            base_url=base_url,
            model=model,
            temperature=female_temp,
            max_tokens=max_tokens,
            verbose=verbose,
        )

        self.bg_generator = BackgroundGenerator(
            style_config=style_config,
            base_url=base_url,
            model=model,
            verbose=verbose,
        )

        self.log = InteractionLog(resume=resume)

        # 如果是恢复模式，加载旧状态
        if resume and self.log.entries:
            self._load_story_state()

        # 初始化场景上下文
        self.scene = SceneContext(
            initial_scene=self.story_cfg.get("initial_location", "图书馆"),
            initial_time=self.story_cfg.get("initial_time", "新学期开学的下午"),
            initial_description=self.story_cfg.get("initial_background", ""),
        )

        if resume:
            # 恢复模式：不生成新场景，加载已有的
            self._load_scene_from_log()
        else:
            # 新开始：生成初始同框场景描述
            self._generate_initial_scene()

        # 开场白
        self._print_banner()

    def _load_story_state(self):
        """从日志恢复故事状态"""
        for entry in reversed(self.log.entries):
            if entry.get("phase"):
                self.story_state["phase"] = entry["phase"]
                self.story_state["relationship"] = entry["phase"]
            if entry.get("background"):
                self.story_state["background"] = entry["background"]
            if entry.get("extra", {}).get("chapter"):
                self.story_state["chapter"] = entry["extra"]["chapter"]
            turn = entry.get("turn", 0)
            if turn > self.story_state.get("turn_count", 0):
                self.story_state["turn_count"] = turn
        print(f"📖 恢复故事状态: 第{self.story_state['chapter']}章, 阶段{self.story_state['phase']}, 轮次{self.story_state['turn_count']}")

    def _load_scene_from_log(self):
        """从日志恢复场景"""
        for entry in reversed(self.log.entries):
            if entry.get("speaker") == "SCENE":
                extra = entry.get("extra", {})
                if extra.get("location"):
                    self.scene.location = extra["location"]
                if extra.get("time"):
                    self.scene.time = extra["time"]
                if entry.get("background"):
                    self.scene.description = entry["background"]
                    self.scene.active_background = entry["background"]
                break

    def _generate_initial_scene(self):
        """生成初始同框场景描述（两人如何出现在同一场景并产生交集）"""
        initial_scene_desc = self.bg_generator.generate_initial_scene()
        
        # 更新场景描述
        self.scene.description = initial_scene_desc
        
        # 打印初始场景
        print(f"\n🎬 初始场景:")
        print(f"  {initial_scene_desc}")
        
        # 记录到日志
        self.log.add(
            turn=0,
            speaker="SCENE",
            content=f"地点：{self.scene.location}，时间：{self.scene.time}。{initial_scene_desc}",
            background=initial_scene_desc,
            phase=self.story_state["phase"],
            extra={"chapter": 1, "location": self.scene.location, "time": self.scene.time},
        )

    def _print_banner(self):
        """打印开场"""
        male_name = self.style_config.get("male", {}).get("name", "男主")
        female_name = self.style_config.get("female", {}).get("name", "女主")
        title = self.story_cfg.get("title", "故事")

        print(f"\n{'='*60}")
        print(f"📖 情节生成器 - {title}")
        print(f"👤 男主: {male_name}  |  👩 女主: {female_name}")
        print(f"📍 初始场景: {self.scene.location} - {self.scene.time}")
        print(f"📝 场景描述: {self.scene.description[:80]}...")
        print(f"💕 关系阶段: {self.story_state['phase']}")
        print(f"🔄 最大轮数: {self.max_turns}")
        print(f"{'='*60}")
        print(f"命令: ")
        print(f"  输入文字 → 旁白干预剧情")
        print(f"  直接回车 → 自动推进剧情")
        print(f"  'export' → 导出故事文件")
        print(f"  'status' → 查看当前状态")
        print(f"  'quit' → 退出")
        print(f"{'='*60}\n")

        # 记录开场背景（SYSTEM）
        self.log.add(
            turn=0,
            speaker="SYSTEM",
            content=f"故事开始。{self.scene.description}",
            background=self.scene.description,
            phase=self.story_state["phase"],
            extra={"chapter": 1},
        )

    def _update_story_state(self, new_state: dict):
        """更新故事状态"""
        old_phase = self.story_state.get("phase", "")
        old_turn_count = self.story_state.get("turn_count", 0)

        for key, value in new_state.items():
            if key == "phase_changed":
                continue
            self.story_state[key] = value

        # 检测阶段变化 - 用代码逻辑验证，不完全信任 LLM
        new_phase = self.story_state.get("phase", "")
        if new_phase != old_phase and old_phase:
            # 验证关系推进是否合理
            phase_stages = self.story_state.get("phase_stages", [])
            old_idx = phase_stages.index(old_phase) if old_phase in phase_stages else 0
            new_idx = phase_stages.index(new_phase) if new_phase in phase_stages else 0
            
            # 不允许跳级
            if new_idx > old_idx + 1:
                if self.verbose:
                    print(f"\n⚠️ 关系推进跳过阶段，已修正: {old_phase} → {phase_stages[old_idx + 1]}")
                new_phase = phase_stages[old_idx + 1]
                self.story_state["phase"] = new_phase
            
            # 不熟→认识需要至少 3 轮交互
            if old_phase == "不熟" and new_phase == "认识":
                if old_turn_count < 3:
                    if self.verbose:
                        print(f"\n⚠️ 关系推进过早，保持不熟状态（仅 {old_turn_count} 轮）")
                    self.story_state["phase"] = old_phase
                    new_phase = old_phase
            
            self.story_state["phase_changed"] = True
            if self.verbose and new_phase != old_phase:
                print(f"\n💕 关系阶段变化: {old_phase} → {new_phase}")
        else:
            self.story_state["phase_changed"] = False

    def _run_turn(self, user_input: str = None):
        """运行一轮交互"""
        turn = self.story_state["turn_count"] + 1
        male_name = self.male_agent.name
        female_name = self.female_agent.name

        if self.verbose:
            print(f"\n{'─'*40}")
            print(f"轮次 {turn}")
            print(f"{'─'*40}")

        # 检查场景是否有变化，更新场景上下文
        scene_background = self._check_and_update_scene(turn, user_input)
        if scene_background:
            print(f"\n{scene_background}")

        # 获取最近的对话历史
        conversation_history = self.log.get_recent(10)

        # 获取场景上下文（注入到 agent prompt）
        scene_context_str = self.scene.get_context_for_prompt()

        # 1. 男主发言（注入场景上下文）
        male_response = self.male_agent.generate(
            story_state=self.story_state,
            conversation_history=conversation_history,
            user_input=user_input,
            scene_context=scene_context_str,
        )
        
        # 清理回复（去除首尾空白和空行）
        if male_response:
            male_response = '\n'.join(line for line in male_response.split('\n') if line.strip()).strip()

        if male_response and male_response != f"[{male_name} 生成失败]":
            self.log.add(
                turn=turn,
                speaker=male_name,
                content=male_response,
                background=self.story_state.get("background", ""),
                phase=self.story_state.get("phase", ""),
            )
            print(f"\n{male_name}: {male_response}")

            # 更新男主记忆
            self.male_agent.memory.update_after_interaction(
                conversation_snippet=f"[{male_name}] {male_response}\n[{female_name}] (等待回复)",
                model_client=self.male_agent.client,
                model_name=self.male_agent._resolve_model(),
            )

        # 更新历史用于女主
        conversation_history = self.log.get_recent(10)

        # 2. 女主发言（注入场景上下文）
        female_response = self.female_agent.generate(
            story_state=self.story_state,
            conversation_history=conversation_history,
            user_input=None,
            scene_context=scene_context_str,
        )

        # 清理回复
        if female_response:
            female_response = '\n'.join(line for line in female_response.split('\n') if line.strip()).strip()

        if female_response and female_response != f"[{female_name} 生成失败]":
            self.log.add(
                turn=turn,
                speaker=female_name,
                content=female_response,
                background=self.story_state.get("background", ""),
                phase=self.story_state.get("phase", ""),
            )
            print(f"\n{female_name}: {female_response}")

            # 更新女主记忆
            self.female_agent.memory.update_after_interaction(
                conversation_snippet=f"[{female_name}] {female_response}\n[{male_name}] {male_response}",
                model_client=self.female_agent.client,
                model_name=self.female_agent._resolve_model(),
            )

        # 3. 检查是否触发背景更新
        if self.bg_generator.should_trigger(turn, self.story_state, self.log.get_all_conversations()):
            if self.verbose:
                print(f"\n🎬 触发背景更新...")
            
            new_bg = self.bg_generator.generate(
                story_state=self.story_state,
                interaction_log=self.log.get_all_conversations(),
                user_intervention=user_input,
            )
            self._update_story_state(new_bg)

            # 记录背景变化
            bg_text = new_bg.get("background", "")
            if bg_text:
                extra_info = {
                    "chapter": new_bg.get("chapter", self.story_state.get("chapter", 1)),
                    "time_skip": new_bg.get("time_skip", ""),
                }
                self.log.add(
                    turn=turn,
                    speaker="SYSTEM",
                    content=bg_text,
                    background=bg_text,
                    phase=self.story_state.get("phase", ""),
                    extra=extra_info,
                )

        # 4. 更新轮次计数
        self.story_state["turn_count"] = turn

        # 5. 检查章节推进
        chapter = self.story_state.get("chapter", 1)
        max_chapters = self.story_cfg.get("max_chapters", 5)
        if chapter > max_chapters:
            if self.verbose:
                print(f"\n📖 已达到最大章节数 ({max_chapters})，故事结束")
            return False

        return True

    def _check_and_update_scene(self, turn: int, user_input: str = None) -> str:
        """检查场景变化并更新，返回新的背景描述（如有）"""
        model_name = self.male_agent._resolve_model()
        
        # 获取最近的交互记录
        conversation_history = self.log.get_all_conversations()
        
        # 让 LLM 判断场景是否有变化
        new_background = self.scene.update_from_llm(
            interaction_log=[(s, c) for s, c in conversation_history],
            story_state=self.story_state,
            client=self.male_agent.client,
            model_name=model_name,
            user_intervention=user_input,
        )

        if new_background:
            # 记录场景变化到日志
            self.log.add(
                turn=turn,
                speaker="SCENE",
                content=new_background,
                background=new_background,
                phase=self.story_state.get("phase", ""),
                extra={"location": self.scene.location, "time": self.scene.time},
            )

        return new_background

    def run_auto(self, turns: int = None):
        """自动运行模式"""
        target_turns = turns or self.max_turns
        print(f"\n🚀 自动模式: 将运行 {target_turns} 轮\n")
        
        for i in range(target_turns):
            if self.story_state["turn_count"] >= self.max_turns:
                break
            success = self._run_turn()
            if not success:
                break
            time.sleep(0.5)

        self._print_summary()

    def run_interactive(self):
        """交互模式 - 用户可旁白"""
        print(f"\n💬 交互模式: 输入旁白内容或直接回车自动推进\n")

        while True:
            try:
                user_input = input("\n旁白 > ").strip()
            except (EOFError, KeyboardInterrupt):
                break

            if user_input.lower() in ("quit", "exit", "q"):
                break
            
            if user_input.lower() == "export":
                self.export_story()
                continue
            
            if user_input.lower() == "status":
                self._print_status()
                continue

            # 运行一轮
            success = self._run_turn(user_input=user_input if user_input else None)
            if not success:
                break

        self._print_summary()

    def _print_status(self):
        """打印当前状态"""
        print(f"\n📊 当前状态:")
        print(f"  轮次: {self.story_state['turn_count']}")
        print(f"  章节: {self.story_state.get('chapter', 1)}")
        print(f"  阶段: {self.story_state.get('phase', '')}")
        print(f"  关系: {self.story_state.get('relationship', '')}")
        print(f"  背景: {self.story_state.get('background', '')[:80]}...")
        flags = self.story_state.get("flags", {})
        if flags:
            print(f"  标记: {flags}")
        print(f"  日志数: {len(self.log.entries)}")

    def _print_summary(self):
        """打印故事摘要"""
        print(f"\n{'='*60}")
        print(f"📖 故事结束")
        print(f"  总轮次: {self.story_state['turn_count']}")
        print(f"  最终章节: {self.story_state.get('chapter', 1)}")
        print(f"  最终阶段: {self.story_state.get('phase', '')}")
        print(f"  总交互: {len(self.log.entries)} 条")
        print(f"{'='*60}")

    def export_story(self):
        """导出故事"""
        self.log.export_novel()
        self.log.export_json()


def _clean_old_files():
    """将旧的记忆和导出文件重命名备份，不删除"""
    import glob
    from datetime import datetime
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # 重命名记忆文件
    memory_dir = os.path.join(base_dir, "memory")
    if os.path.exists(memory_dir):
        files = glob.glob(os.path.join(memory_dir, "*.json"))
        if files:
            backup_dir = os.path.join(memory_dir, f"backup_{timestamp}")
            os.makedirs(backup_dir, exist_ok=True)
            for f in files:
                fname = os.path.basename(f)
                os.rename(f, os.path.join(backup_dir, fname))
            print(f"  📦 旧记忆文件已备份到: memory/backup_{timestamp}/")
    
    # 重命名导出文件
    export_dir = os.path.join(base_dir, "exports")
    if os.path.exists(export_dir):
        files = glob.glob(os.path.join(export_dir, "*"))
        if files:
            backup_dir = os.path.join(export_dir, f"backup_{timestamp}")
            os.makedirs(backup_dir, exist_ok=True)
            for f in files:
                fname = os.path.basename(f)
                os.rename(f, os.path.join(backup_dir, fname))
            print(f"  📦 旧导出文件已备份到: exports/backup_{timestamp}/")


def load_style_config(config_path: str) -> dict:
    """加载风格配置"""
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    parser = argparse.ArgumentParser(
        description="情节生成器 - 男女主交互故事生成",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
            使用示例:
            python3 main.py                           # 新开始（默认）
            python3 main.py --resume                  # 继续上次运行
            python3 main.py --auto --turns 20         # 自动 20 轮（新开始）
            python3 main.py --resume --auto --turns 20 # 继续并自动 20 轮
                    """,
    )
    parser.add_argument("--config", type=str, 
                        default=os.path.join(os.path.dirname(__file__), "config", "style_template.json"),
                        help="风格配置文件路径")
    parser.add_argument("--base-url", type=str, default="http://localhost:8000/v1")
    parser.add_argument("--model", type=str, default=None, help="模型名称")
    parser.add_argument("--male-temp", type=float, default=0.8, help="男主温度")
    parser.add_argument("--female-temp", type=float, default=0.85, help="女主温度")
    parser.add_argument("--max-tokens", type=int, default=131072, help="最大输出 token")
    parser.add_argument("--max-turns", type=int, default=50, help="最大轮次")
    parser.add_argument("--auto", action="store_true", help="自动模式（无需交互）")
    parser.add_argument("--turns", type=int, default=None, help="自动模式轮次")
    parser.add_argument("--verbose", action="store_true", default=False, help="详细输出")
    parser.add_argument("--resume", action="store_true", default=False,
                        help="继续上次运行：加载最新的日志和记忆，从上次状态继续")

    args = parser.parse_args()

    # 加载配置
    if not os.path.exists(args.config):
        print(f"❌ 配置文件不存在: {args.config}")
        sys.exit(1)

    style_config = load_style_config(args.config)

    # 全新开始：清除旧文件
    if not args.resume:
        _clean_old_files()

    # 创建编排器
    orchestrator = StoryOrchestrator(
        style_config=style_config,
        base_url=args.base_url,
        model=args.model,
        male_temperature=args.male_temp,
        female_temperature=args.female_temp,
        max_tokens=args.max_tokens,
        max_turns=args.max_turns,
        verbose=args.verbose,
        resume=args.resume,
    )

    # 运行
    if args.auto:
        orchestrator.run_auto(turns=args.turns)
    else:
        orchestrator.run_interactive()


if __name__ == "__main__":
    main()
