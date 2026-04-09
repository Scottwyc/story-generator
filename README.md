# 情节生成器 - Story Generator

基于本地 Qwen3.5-35B-A3B 大模型的双 Agent 交互故事生成系统。通过记忆驱动的关系推进、场景上下文管理和智能背景生成，实现自然的情节发展。

## 📋 核心特性

- 👤 **双 Agent 对话**: 男主和女主基于自定义风格配置交替生成对话，各有独立记忆
- 🧠 **个体记忆系统**: 每个 Agent 维护独立的心理模型（关系认知、印象、感受、关键时刻），LLM 辅助更新
- 🎬 **场景上下文管理**: LLM 判断场景变化，连续性原则（相似场景不重复输出）+ 跳跃性原则（变化时详细描写）
- 🌊 **关系阶段推进**: 不熟 → 认识 → 熟悉 → 暧昧 → 恋人，由记忆中的关系认知驱动行为，谨慎推进
- 📖 **智能背景生成**: 短期连续 + 阶段跳跃，根据对话信号（约定、邀请等）自动转换场景
- 📝 **交互日志**: JSONL 格式实时记录，支持导出为小说/JSON 格式
- 💬 **旁白干预**: 用户可随时输入旁白引导剧情走向
- ⚙️ **JSON 配置**: 通过 JSON 文件灵活定义角色性格、交互属性（按关系阶段）、故事背景

## 🏗️ 架构设计

### 核心流程

```
用户旁白/自动
    ↓
StoryOrchestrator._run_turn()
    ├── 检查场景变化 (SceneContext.update_from_llm)
    ├── 男主生成回复 (MaleAgent.generate)
    │   ├── 构建 system prompt（记忆 + 交互属性 + 场景 + 状态）
    │   ├── 调用 vLLM 生成
    │   └── 更新记忆 (memory.update_after_interaction)
    ├── 女主生成回复 (FemaleAgent.generate)
    │   ├── 构建 system prompt（同上）
    │   ├── 调用 vLLM 生成
    │   └── 更新记忆 (memory.update_after_interaction)
    └── 检查背景更新 (BackgroundGenerator)
        ├── 触发条件：轮次间隔 / 阶段变化 / 对话转换信号
        └── 生成新背景（章节、阶段、场景、时间跳跃等）
```

### 模块说明

| 模块 | 文件 | 职责 |
|------|------|------|
| StoryOrchestrator | `main.py` | 主编排引擎，控制轮次、调用各模块、管理状态 |
| BaseAgent | `agents/base_agent.py` | Agent 基类：system prompt 构建、vLLM 调用、消息压缩 |
| MaleAgent | `agents/male_agent.py` | 男主 Agent，加载男主配置和交互属性 |
| FemaleAgent | `agents/female_agent.py` | 女主 Agent，加载女主配置和交互属性 |
| AgentMemory | `agent_memory.py` | 个体记忆管理：关系认知、印象、关键时刻、LLM 辅助更新 |
| SceneContext | `scene_context.py` | 场景上下文：地点/时间/人物管理、LLM 判断变化、连续性输出 |
| BackgroundGenerator | `background_generator.py` | 背景生成器：关系推进、章节推进、时间跳跃、边缘角色引入 |
| InteractionLog | `interaction_log.py` | 日志管理：JSONL 记录、查询、导出小说/JSON |

### System Prompt 结构

每个 Agent 的 system prompt 由以下部分动态构建：

```
## 角色基础设定
- 名字、性格、说话风格、额外提示

## 当前故事状态
- 背景、章节

## 你的记忆（核心）
- 关系认知、交互次数、印象、内心感受、关键时刻

## 你面对「{关系阶段}」的互动方式
- 从配置读取对应阶段的 interaction_traits

## 当前场景
- 地点、时间、环境描写、在场人物

## 关系进程参考
- 不熟 → 认识 → 熟悉 → 暧昧 → 恋人

## 其他在场角色
- 边缘角色信息

## 通用规则
- 禁止输出思考过程、像真实人物一样反应
```

关键设计：**行为完全由配置 + 记忆决定，代码不做特殊阶段判断**。例如"不熟"阶段话少，是因为配置中写了"话很少，主要通过动作和神态表达"，Agent 读取后自然少说话。

## 🧠 记忆系统设计

### 记忆结构

```json
{
  "agent_name": "林宇",
  "other_name": "苏瑶",
  "relationship_perception": "不熟",
  "impression": "听说过苏瑶这个名字，但还没见过本人",
  "key_events": [],
  "interaction_count": 0,
  "feelings_notes": "知道苏瑶这个名字，但不知道长什么样，有点好奇"
}
```

### 更新机制

1. 每轮交互后，调用 LLM 分析对话内容
2. LLM 根据对话内容更新：
   - `impression`: 对对方的新印象
   - `feelings_notes`: 内心感受变化
   - `relationship_perception`: 关系认知（谨慎判断）
   - `key_events`: 记录关键时刻（最多保留 5 条）

### 关系推进规则

- **不熟 → 认识**: 需要多次直接接触，互相有过对话且了解了对方的一些基本信息
- **认识 → 熟悉**: 需要多次深入交流，分享过个人想法
- **熟悉 → 暧昧**: 需要明确的暧昧信号（肢体接触、特殊关注等）
- **暧昧 → 恋人**: 需要明确的表白或确认关系的行为
- 如果没有明确的推进信号，**保持当前关系认知**

## 🎬 场景上下文设计

### 连续性原则

- 短时间内场景相似时，**不重复输出**相同的环境描写
- 只有当出现以下变化时才输出：
  - 地点转换（如从图书馆到食堂）
  - 时间跳跃（如"三天后"）
  - 新的边缘人物出现并参与互动
  - 环境氛围有明显变化

### 跳跃性原则

- 场景变化时，描写要有连贯性和细节
- 时间跳跃要有明确描述
- 新人物出现要描写其外貌和出场动作

### 检测机制

启发式关键词检测 + LLM 判断双重机制：
1. 先检测最近对话中是否有场景转换信号（如"去吃饭"、"明天见"）
2. 如果有信号或连续相同场景计数重置，调用 LLM 生成新场景
3. LLM 返回 JSON 格式的场景信息（地点、时间、描写、在场人物）

## 📖 背景生成器设计

### 触发条件

1. **轮次间隔**: 每 N 轮定期触发（默认 8 轮）
2. **阶段变化**: 关系阶段变化时立即触发
3. **对话信号**（新增）: 检测到场景转换信号时立即触发
   - 地点类: "去吃饭"、"去食堂"、"去教室"、"回宿舍"
   - 约定类: "一起去"、"一起走"、"走吧"、"等你"
   - 时间类: "明天"、"下周"、"周末"、"晚上"

### 生成原则

- **短期连续**: 对话还在同一场景继续，保持背景不变或轻微推进时间
- **阶段跳跃**: 对话中出现明确的场景转换信号，大胆跳转到新场景
- **时间连贯**: 时间推进要自然，不要跳跃除非有明确信号

## 🚀 使用

### 前置条件

确保本地 vLLM 服务已启动（端口 8000）:
```bash
# 使用最优配置
bash /home/wuyangcheng/qwen3_deploy/start_best.sh
```

### 基本使用

```bash
cd /home/wuyangcheng/code/story_generator

# 交互模式（可旁白）
python3 main.py

# 自动模式 20 轮
python3 main.py --auto --turns 20

# 自定义配置
python3 main.py --config config/my_style.json --auto --turns 30
```

### 命令说明

| 命令 | 说明 |
|------|------|
| 直接回车 | 自动推进一轮剧情 |
| 输入文字 | 旁白干预，引导剧情 |
| `export` | 导出故事文件 |
| `status` | 查看当前故事状态 |
| `quit` | 退出 |

### 参数说明

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--config` | `config/style_template.json` | 风格配置文件 |
| `--base-url` | `http://localhost:8000/v1` | vLLM 服务地址 |
| `--model` | 自动检测 | 模型名称 |
| `--male-temp` | 0.8 | 男主温度 |
| `--female-temp` | 0.85 | 女主温度 |
| `--max-tokens` | 2048 | 最大输出 token |
| `--max-turns` | 50 | 最大轮次 |
| `--auto` | False | 自动模式 |
| `--turns` | None | 自动模式轮数 |

## 📁 项目结构

```
story_generator/
├── main.py                      # 主入口 & StoryOrchestrator 编排引擎
├── agents/
│   ├── __init__.py
│   ├── base_agent.py            # BaseAgent：prompt 构建、vLLM 调用、消息压缩
│   ├── male_agent.py            # MaleAgent：加载男主配置
│   └── female_agent.py          # FemaleAgent：加载女主配置
├── agent_memory.py              # AgentMemory：个体记忆管理，LLM 辅助更新
├── scene_context.py             # SceneContext：场景管理，连续性/跳跃性输出
├── background_generator.py      # BackgroundGenerator：智能背景生成，关系推进
├── interaction_log.py           # InteractionLog：JSONL 日志 + 小说/JSON 导出
├── config/
│   └── style_template.json      # 风格配置：角色属性 + 交互属性（按关系阶段）
├── memory/                      # 运行时的 Agent 记忆文件（JSON）
├── logs/                        # 运行日志 (JSONL)
└── exports/                     # 导出的故事文件 (TXT/JSON)
```

## ⚙️ 风格配置详解

### 角色配置

```json
{
  "male": {
    "name": "林宇",
    "personality": "温柔内向但有想法，喜欢观察细节",
    "speaking_style": "会根据熟悉程度调整互动方式，不熟时话少，熟悉后话多",
    "system_prompt_extra": "额外的 system prompt 提示",
    "interaction_traits": {
      "不熟": "面对不熟的人话很少，主要通过动作和神态表达...",
      "认识": "面对认识的人会稍微放松一些...",
      "熟悉": "面对熟悉的人话会变多...",
      "暧昧": "面对暧昧对象会不自觉地在意...",
      "恋人": "面对恋人时会变得温柔宠溺..."
    }
  }
}
```

### 故事配置

```json
{
  "story": {
    "title": "校园邂逅",
    "initial_background": "大学图书馆，新学期开学的下午...",
    "initial_location": "图书馆",
    "initial_time": "新学期开学的下午",
    "bg_trigger_interval": 8,
    "max_chapters": 5,
    "edge_characters": [
      {"name": "学长", "role": "林宇的学长，经常在图书馆出现"}
    ],
    "relationship_progress": {
      "initial": "不熟",
      "stages": ["不熟", "认识", "熟悉", "暧昧", "恋人"]
    }
  }
}
```

### 交互属性说明

`interaction_traits` 定义了角色在不同关系阶段面对对方时的行为模式：
- 键名必须与 `stages` 中的阶段名称完全匹配
- 值描述该角色面对当前关系阶段的人会如何互动
- Agent 根据记忆中的 `relationship_perception` 读取对应的 `interaction_traits`

## 📖 输出格式

### 对话格式约定

- `【】` 内: 动作、神态、外貌、环境描写
- `【】` 外: 对话内容
- `{}` 内: 情节跳跃或背景变化

### 导出文件

- **小说格式**: `exports/story_YYYYMMDD_HHMMSS.txt`
- **JSON 格式**: `exports/story_YYYYMMDD_HHMMSS.json`
- **运行日志**: `logs/story_YYYYMMDD_HHMMSS.jsonl`
- **Agent 记忆**: `memory/{agent_name}_memory.json`

## 🔧 性能与基准

| 配置项 | 值 |
|--------|-----|
| 模型 | Qwen3.5-35B-A3B |
| GPU | 4× NVIDIA A30 80GB |
| Tensor Parallel | 4 |
| Context Length | 256K |
| 推理速度 | ~102 tok/s |
| 单次交互耗时 | ~5-10s |

### 最优启动配置

```bash
# /home/wuyangcheng/qwen3_deploy/start_best.sh
vllm serve /home/wuyangcheng/qwen3_deploy/models/Qwen3.5-35B-A3B \
  --tensor-parallel-size 4 \
  --max-model-len 262144 \
  --gpu-memory-utilization 0.95 \
  --enforce-eager False \
  --enable-auto-tool-choice --tool-call-parser qwen3_xml \
  --host 0.0.0.0 --port 8000
```

## 📝 设计原则

1. **记忆驱动**: Agent 行为由记忆中的关系认知决定，而非代码硬编码
2. **配置优先**: 角色行为在配置中定义，代码只做注入和调度
3. **短期连续**: 场景相似时不重复输出，保持叙事流畅
4. **阶段跳跃**: 有明确信号时大胆转换场景，避免拖沓
5. **谨慎推进**: 关系阶段推进严格判断，不轻易升级
6. **格式统一**: 所有输出遵循 `【描写】+ 对话` 格式规范

---

*创建时间: 2026-04-08*
*最后更新: 2026-04-09*
