#!/usr/bin/env python3
"""
Background Generator for Story Generator

功能:
    - 生成初始同框场景描述（两人如何出现在同一场景并产生交集）
    - 根据交互记录和故事状态生成新背景
    - 引入边缘角色、场景转换、时间跳跃
    - 触发条件: turn_count % interval == 0 或关系阶段变化或对话出现转换信号
"""

import json
import time

try:
    from openai import OpenAI
except ImportError:
    print("错误: 请先安装 openai 库: pip install openai --user")
    sys.exit(1)


class BackgroundGenerator:
    """背景生成器"""

    def __init__(
        self,
        style_config: dict,
        base_url: str = "http://localhost:8000/v1",
        model: str = None,
        verbose: bool = True,
    ):
        self.style_config = style_config
        self.story_cfg = style_config.get("story", {})
        self.client = OpenAI(base_url=base_url, api_key="EMPTY")
        self.model = model
        self.verbose = verbose
        self.bg_trigger_interval = self.story_cfg.get("bg_trigger_interval", 8)
        self.edge_characters = self.story_cfg.get("edge_characters", [])

    def generate_initial_scene(self) -> str:
        """
        生成初始同框场景描述

        描述两个人如何出现在同一场景并产生交集的起点。
        以环境和氛围开头，不以任何角色名字起头。

        Returns:
            初始场景描述字符串
        """
        male_name = self.style_config.get("male", {}).get("name", "男主")
        female_name = self.style_config.get("female", {}).get("name", "女主")
        initial_location = self.story_cfg.get("initial_location", "图书馆")
        initial_time = self.story_cfg.get("initial_time", "新学期开学的下午")

        # 基于地点生成合适的同框描述，以环境/氛围开头
        if "图书馆" in initial_location:
            return f"{initial_time}，{initial_location}里阳光透过落地窗在书架间投下暖金色的光影，空气中弥漫着淡淡的纸墨香。靠窗的位置上，{male_name}摊开笔记和几本参考书，低头写着什么。不远处的书架前，{female_name}正踮脚去够顶层的一本书，发丝随着动作轻轻晃动，目光偶尔扫过自习区。"
        elif "教室" in initial_location:
            return f"{initial_time}，{initial_location}里人不多，阳光斜照进窗，在课桌上画出明暗交错的条纹。后排靠窗的位置，{male_name}独自坐着看书。门被轻轻推开，{female_name}抱着书包走进来，环顾一圈后坐在了他斜前方的位置，放下东西时笔袋发出轻微的声响。"
        elif "食堂" in initial_location:
            return f"{initial_time}，{initial_location}里正热闹，打饭窗口前排起了小队，空气里飘着饭菜的香气。{male_name}端着餐盘找了个靠窗的角落坐下，低头翻着手机。{female_name}端着盘子从窗口走下来，四处找空位，目光扫过大厅时在他隔壁桌的空座停了一下，便端着盘子坐了过去。"
        elif "操场" in initial_location:
            return f"{initial_time}，{initial_location}上微风正好，阳光洒在跑道上。{male_name}沿着跑道慢跑，额头上微微出汗。看台的台阶上，{female_name}戴着耳机听歌，手里捧着一杯奶茶，目光偶尔扫过跑道上的人影，又低头看向手机屏幕。"
        else:
            return f"{initial_time}，{initial_location}里安静而舒适，光线柔和地铺在地面上。{male_name}在一旁安静地做着事情。{female_name}走进来，目光扫了一圈，最终在不远处找了个位置，两人各自忙着自己的事，偶尔目光扫过又迅速移开。"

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

    def should_trigger(self, turn_count: int, story_state: dict, interaction_log: list = None) -> bool:
        """判断是否应该触发背景更新"""
        # 1. 按轮次触发
        if turn_count > 0 and turn_count % self.bg_trigger_interval == 0:
            return True
        # 2. 关系阶段变化触发
        if story_state.get("phase_changed", False):
            return True
        # 3. 对话中出现场景转换信号时触发
        if interaction_log and self._has_scene_transition_signal(interaction_log):
            return True
        return False

    def _has_scene_transition_signal(self, interaction_log: list) -> bool:
        """检测交互中是否有场景转换信号（如约定去某地、提到时间变化等）"""
        recent = interaction_log[-8:] if len(interaction_log) > 8 else interaction_log
        conversation = "\n".join(f"[{s}] {c}" for s, c in recent)

        # 地点转换信号
        location_signals = [
            "去吃饭", "去吃饭", "去食堂", "去教室", "去图书馆", "回宿舍",
            "一起去", "一起走", "走吧", "那我们", "明天见", "下次",
            "下午", "晚上", "明天", "后天", "周末",
            "约好", "约了", "一起去", "等你", "找你"
        ]

        for signal in location_signals:
            if signal in conversation:
                return True

        return False

    def generate(
        self,
        story_state: dict,
        interaction_log: list,
        user_intervention: str = None,
    ) -> dict:
        """
        生成新背景
        
        Args:
            story_state: 当前故事状态
            interaction_log: 交互记录 [(speaker, content), ...]
            user_intervention: 用户干预（如"让剧情进入暧昧阶段"）
            
        Returns:
            更新的背景信息 dict
        """
        model_name = self._resolve_model()

        # 构建最近的交互摘要
        recent_logs = interaction_log[-12:] if len(interaction_log) > 12 else interaction_log
        log_summary = "\n".join(f"[{s}] {c}" for s, c in recent_logs)

        # 当前阶段
        current_phase = story_state.get("phase", "初识")
        current_bg = story_state.get("background", "")
        relationship = story_state.get("relationship", "陌生人")
        chapter = story_state.get("chapter", 1)

        male_name = self.style_config.get("male", {}).get("name", "男主")
        female_name = self.style_config.get("female", {}).get("name", "女主")
        phase_stages = self.story_cfg.get("relationship_progress", {}).get("stages", [])

        edge_char_info = ""
        if self.edge_characters:
            edge_char_info = "\n## 可用边缘角色\n"
            for ec in self.edge_characters:
                edge_char_info += f"- {ec['name']}: {ec['role']}\n"

        stage_progress_info = ""
        if phase_stages:
            try:
                current_idx = phase_stages.index(current_phase) if current_phase in phase_stages else 0
            except ValueError:
                current_idx = 0
            stage_progress_info = f"- 阶段进程: {' → '.join(phase_stages)}\n"
            stage_progress_info += f"- 当前阶段: {current_phase} (第 {current_idx + 1}/{len(phase_stages)} 阶段)\n"
            if current_idx < len(phase_stages) - 1:
                stage_progress_info += f"- 下一阶段候选: {phase_stages[current_idx + 1]}\n"
                stage_progress_info += f"- ⚠️ 如果交互显示出更亲密的迹象，请推进到下一阶段。否则保持当前阶段。\n"

        system_prompt = f"""你是故事背景生成器。根据主角们的交互记录，生成新的故事背景。

## 核心原则：短期连续 + 阶段跳跃
1. **短期连续性**：如果对话还在同一场景继续，保持背景不变或轻微推进时间
2. **阶段跳跃**：如果对话中出现明确的场景转换信号（如"一起去吃饭"、"明天见"），大胆跳转到新场景
3. **时间连贯**：时间推进要自然，不要跳跃除非有明确信号

## 要求
1. 根据交互内容推断关系发展和情感变化
2. 可能引入新的场景（时间/地点转换）
3. 可适当引入边缘角色参与互动
4. 输出 JSON 格式，包含以下字段:
   - background: 新的背景描述（100-200字）
   - chapter: 当前章节号
   - phase: 关系阶段（必须从阶段列表中选择）
   - relationship: 具体关系状态描述
   - new_edge_character: 新出现的边缘角色（如有，否则为空字符串）
   - flags: 重要事件标记（如 first_meeting_done, first_touch 等）
   - time_skip: 是否有时间跳跃（如"三天后"），没有则为空

## ⚠️ 阶段推进规则：极其谨慎！
- **不熟 → 认识**：必须有至少 3 轮以上直接对话 + 互相知道名字 + 了解基本信息。仅仅搭话不算！
- **认识 → 熟悉**：必须有多次深入交流 + 分享过个人想法 + 互动氛围轻松自然
- **熟悉 → 暧昧**：必须有明确的暧昧信号（肢体接触、吃醋、特殊关注等）
- **暧昧 → 恋人**：必须有明确表白或确认关系的行为
- **默认规则**：只要不确定，就保持当前阶段不变！宁可慢，不可快！
- phase 字段必须是阶段列表中的值

## 场景转换优先级
- 如果对话中出现"去吃饭"、"一起去"、"走吧"等 → 大概率转换场景
- 如果对话中出现"明天"、"下周"等 → 时间跳跃
- 如果对话仍在当前场景继续 → 保持背景，微调环境描写
"""

        user_prompt = f"""当前状态:
- 章节: {chapter}
- 阶段: {current_phase}
- 关系: {relationship}
- 当前背景: {current_bg}
{stage_progress_info}
{edge_char_info}

## 最近的交互记录
{log_summary}

请根据以上交互，生成新的背景。输出 JSON 格式。"""

        if user_intervention:
            user_prompt += f"\n\n## 旁白干预\n{user_intervention}\n请根据旁白调整背景。"

        try:
            response = self.client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.5,
                max_tokens=1024,
                response_format={"type": "json_object"},
                timeout=60,
            )

            content = response.choices[0].message.content
            new_state = json.loads(content)

            if self.verbose:
                print(f"\n🎬 背景更新:")
                print(f"  背景: {new_state.get('background', '')[:100]}...")
                print(f"  阶段: {current_phase} → {new_state.get('phase', '')}")
                if new_state.get('time_skip'):
                    print(f"  时间跳跃: {new_state.get('time_skip')}")
                if new_state.get('new_edge_character'):
                    print(f"  新角色: {new_state.get('new_edge_character')}")

            # 清理 phase_changed 标记
            new_state.pop("phase_changed", None)
            return new_state

        except Exception as e:
            if self.verbose:
                print(f"  ⚠️ 背景生成失败: {e}，使用默认更新")
            # 默认：章节 +1
            return {
                "chapter": chapter + 1,
                "background": current_bg,
                "phase": current_phase,
                "relationship": relationship,
                "new_edge_character": "",
                "flags": {},
                "time_skip": "",
            }
