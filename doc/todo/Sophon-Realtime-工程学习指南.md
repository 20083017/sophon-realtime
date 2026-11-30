# Sophon-Realtime 工程学习指南（中文）

> **定位**：面向「学习 sophon-realtime 工程」重排的代码阅读路线。已剔除原审计文档（Sophon_Realtime_Engineering_Study_v2）中的 Mario Harness 集成内容。
> **代码基线**：GitHub `adventists-ai/sophon-realtime` main 分支 2026-11-24 快照。文中行号均以该快照为准；main 持续更新，行号会漂移，找代码时以「类名/函数名/常量名」搜索为准。
> **配套资料**：原审计文档的 §02（调度机制）、§03（数据流）、§08（风险发现）、§12（分支登记表）可作为每个阶段的查阅资料；`README_CN.md` 与各子目录 `README_CN.md`、`CHANGELOG.md` 是理解设计意图的最佳材料。

---

## 0. 怎么用这份指南

**前置知识**：会 Python；了解大语言模型（Large Language Model，LLM）推理的基本概念（token、KV cache、采样参数即可）。不需要会 CUDA，阶段 4 遇到不懂的图形编程术语跳过即可，不影响主线。

**建议节奏**：按 P0 → P1 → P2 顺序，每阶段 1–3 小时。每阶段结尾有习题，做完再进下一阶段。

**一个建议**：不要从第一行读到第一千行。`duplex.py` 有 1193 行，但真正的逻辑主干只有约 400 行，其余是边界处理。本指南的行号导航会带你只读主干。

---

## 1. 术语表（先扫一遍，后面不重复解释）

### 语音交互类
| 术语 | 缩写（全称，中文含义） | 一句话解释 |
|---|---|---|
| 全双工 | full-duplex | 双方可以同时说；它边听你说边起草回复，而不是等你按"说完了" |
| 话轮 | turn | 一次"一个人说"的回合；判断你说完没有叫话轮判断（turn-taking） |
| 插话打断 | barge-in | 它正在说时你开口，它立即停播，历史只保留你真正听到的部分 |
| 语音活动检测 | VAD（Voice Activity Detection） | 从音频能量/模型概率判断"这一帧有没有说话" |
| 附和 | backchannel | 对话中"嗯嗯""对"这类短声音；它听到附和会继续说完被打断的内容 |
| 回声消除 | AEC（Acoustic Echo Cancellation） | 从麦克风信号里减掉扬声器播出的声音，防止它"听见自己"而误打断 |
| 首包延迟 | first audio latency | 从你问完到听到第一个声音的时间 |

### 模型角色类
| 术语 | 说明 |
|---|---|
| 大脑 / 思考者 | thinker：本仓的 DuplexJev 模型（32B/4B 两种规模），负责听、判断话轮、写回复 |
| 说话器 | talker：把大脑写的文字变成声音的模型，三个版本各不相同 |
| 解码器 / 声码器 | decoder / vocoder：把模型内部表示还原成 24 kHz 波形 |
| 声音标签 | sound tag：`[laughter]`、`[sigh]`、`<strong>重读</strong>` 等标记，演出来但不念出来 |
| 低秩适配 | LoRA（Low-Rank Adaptation）：只训练一小部分参数的高效微调方法 |
| 流匹配 / 扩散 Transformer | flow matching / DiT（Diffusion Transformer）：E2E 说话器用的生成式音频解码路线 |
| CosyVoice3 | 阿里开源语音模型，Tag 版的说话器基于它 |

### 系统与框架类
| 术语 | 说明 |
|---|---|
| vLLM-Omni | 本仓推理底座：vLLM 的多模态/全双工扩展，提供 duplex 插件体系 |
| duplex 插件 | 本仓核心：向 vLLM-Omni 注册"全双工模型"的接口（`DuplexModelPlugin`） |
| 阶段 | stage：vLLM-Omni 流水线的一环，Tag 版是三阶段（thinker → talker → code2wav） |
| 投机起草 | speculative drafting：停顿 0.05 秒就开始写回复但憋着不出声，判定轮到它才播 |
| MLX | Apple 的机器学习框架，Mac 版用它本地推理 |
| ms-swift | 魔搭的微调框架，`finetune/` 通过它注册自定义模型 |
| 零样本声音克隆 | zero-shot voice cloning：给 3–10 秒录音就能用这个声音说话，无需训练 |

### 评测类（看 README 时会遇到）
FDB（Full-Duplex-Bench，全双工基准）、NVV（非语言声音基准）、VoiceBench / BBA（Big Bench Audio，语音智能基准）。

---

## 2. 五分钟全景

**一句话**：三个构建版本（Tag / Flash / E2E）共用同一个 32B 大脑（DuplexJev），区别只在"回复怎么变成声音"。

| | Tag（推荐） | Flash | E2E |
|---|---|---|---|
| 发声链路 | 大脑写带标签回复 → CosyVoice3 演出 → 声码器 | 同样带标签 → 更轻更快的语音模型 | 350M 说话头直接生成声音向量 → 2 步解码 |
| 单路首包 | ~0.6 s | 0.31 s | ~0.25 s |
| 每张 80GB 卡并发 | 16 | 40 | 16 |
| 零样本克隆 | 3–10 s 参考音 | 3–10 s | 5–12 s |
| 部署 | vLLM-Omni 一条命令 | vLLM-Omni | 自研引擎（`scripts/`）或 vLLM-Omni（`e2e/`） |

**目录地图**（共 94 个 Python 文件 / 19,270 行）：

| 目录 | 规模 | 一句话职责 |
|---|---|---|
| `tag/` `flash/` `e2e/` | 各 ~2,700 行 | 三个版本的 vLLM-Omni duplex 插件（结构同构，接口相同可切换） |
| `sophon_expressive/` | 6,001 行 | E2E 自研引擎：CUDA Graph 流式推理 + 说话器模型 + 声码器 |
| `live/` | 2,152 行 | GPT-Live / OpenAI Realtime 双协议网关 |
| `mac/` | 1,362 行 | Apple 芯片 MLX 本地版（含回声消除） |
| `finetune/` | 1,036 行 | ms-swift LoRA 微调适配 |
| `scripts/` `docs/` | — | E2E 引擎一键启停 / 部署文档 |

---

## 3. 学习路线

### 阶段 1（P0）：duplex.py 一条主线 —— 全双工的心脏

**目标**：理解"它怎么在听你说话的同时准备好回答"。这是全仓最值得精读的文件。

**读法**：按下面的行号顺序跳读，不要顺序通读。所有行号指 `tag/plugin/sophon_realtime/duplex.py`。

| 顺序 | 行号 | 读什么 | 为什么重要 |
|---|---|---|---|
| 1 | L1–9 | 文件顶部的文档字符串 | 作者亲自写的全双工流程总纲，比任何文档都准确 |
| 2 | L36–45 | 参数区：`CHECKS`/`THRS`/`SPEC_AT`/`RES_TIMEOUT`/`MERGE_WINDOW`/`FALLBACK_S`/`RETRY_MAX` | 话轮检查点 0.2→2.0s、阈值 0.95→0.25、投机起草 0.05s——后面所有机制都在这几行配置 |
| 3 | L82–101 | `FRAME_TTL`/`IMG_MAX`/`SYS_CAM`/`BC_RESUME`/`BC_WINDOW`/`HIST_TURNS`/`HIST_SEC` | 视觉帧 3 秒过期、附和恢复窗口 4 秒、历史上限 8 条/120 秒 |
| 4 | L162–194 | `_warm_realtime()` | 一个最小的 realtime WebSocket 客户端示例——理解 `/v1/realtime` 协议的最短路径 |
| 5 | L197–220 | `turn_prob_http()` | **精华**：怎么"问大脑你说完没有"——HTTP 问 stage-0、只要 1 个 token、对 4 个选项的字母做 softmax，返回 P(说完) 和 P(附和) |
| 6 | L362–400 | `prepare_append()` | 缓冲区核心：PCM 格式校验（16kHz float32）、`video_frames` 首帧缓存（L365–367）、20ms 能量 VAD（自适应噪声地板）、barge-in 时历史只保留已播部分（L388–395） |
| 7 | L518–542 | `_start_check()` 及其内部 `run()` | 后台守护线程发起话轮判断；`gen` 世代计数器作废过期判断（L527–528）；附和恢复逻辑（L532–535） |
| 8 | L552 | `_payload()` 里图像附加条件 | `VISION and kind=="reply" and 帧未过期`——图像只在回复时附带，检查请求不带 |
| 9 | L600–660 | `project()` 主体 | 输出投影：`LEAD_TRIM` 丢开头 0.5s 数字静音（L611–618）、`cut_tool` 决定什么能播（L626–628）、`REP_GUARD` 防退化重复（L631–633）、`_announce` 工具发布（L639–640）、held 分支起点（L654） |
| 10 | L1078 | 历史裁剪一行 | `HIST_TURNS`/`HIST_SEC` 的落地实现，注意"至少保留 1 条"的细节 |
| 11 | L1082–1140 | `_run_tools()` / `_announce()` / `_bridge_say()` / `_bridge_result()` | 工具四件套；重点看 `_bridge_result` 的 `history[-1]`（L1136）——结果永远绑最新一轮，注释写明了这是刻意行为 |

**阶段 1 习题**：
1. 用户停顿 0.4 秒时，代码在哪一步决定"不回复"？（提示：检查点阈值表）
2. `_start_check` 里用户突然又开始说话，正在飞行中的 HTTP 判断结果会怎样？
3. 插话发生时，历史里那条回复的文本被改成了什么？（找 L394 附近的字符串操作）

---

### 阶段 2（P0）：插件五件套 —— 流水线与工具链

**目标**：理解 duplex 插件之外，一个 vLLM-Omni 模型是怎么被组装起来的。

| 文件（行数） | 读什么 | 要点 |
|---|---|---|
| `pipeline.py`（43 行，全文读） | `SOPHON_REALTIME_PIPELINE` 定义 | **三阶段流水线的唯一权威定义**：stage-0 thinker（LLM_AR）/ stage-1 talker（LLM_AR）/ stage-2 code2wav（LLM_GENERATION）；阶段间用 `async_chunk_process_next_stage_input_func` 分块衔接 |
| `proc.py`（264 行） | `thinker2talker_async_chunk` / `talker2code2wav_async_chunk` / `tag_clean` / `strip_tags` | 大脑文本怎么一段段喂给说话器；声音标签怎么清洗 |
| `talker_tag.py`（537 行） | `SophonTagTalker(CosyVoice3Model)` 的 `preprocess`/`forward`/`sample` | 双流（bistream）文本输入是什么；`_St` 每请求状态；`_plan_segment_end` |
| `tools.py`（143 行，全文读） | `MAX_STEPS=3`、`cut_tool`、`parse_tool_calls`、`run_mock`、`flatten` | **纯 Python 无 vLLM 依赖，可单测**——工具调用全格式在这；`run_mock` 的"未知工具返回通用成功"是测试闭环的关键 |
| `bridge.py`（85 行，全文读） | `Bridge` 类 + HTTP 路由 | **进程外网关与引擎协作的唯一通道**：长轮询 GET 拿工具调用、POST 回传结果/`say`；per-key 列表 + `threading.Condition` |
| `voices.py`（134 行） | `from_clone` / `load` / `candidates` | 音色加载与零样本克隆入口 |
| `segreg.py`（155 行） | `find_cut` / `_Clock` | 长回复按 CJK 字符时钟切段，每段新 LM 上下文 |
| `env.py`（46 行，全文读） | `model_dir`/`port`/`vision` | 不靠配置 Plumbing，直接从命令行参数探测模型目录/端口/有无视觉塔 |

**阶段 2 习题**：
1. 话轮检查请求（"你说完没有"）会不会到达 talker？（提示：看 duplex.py L9 文档字符串最后一句 + proc.py 对 `sophon_kind=check` 的处理）
2. `tools.py` 的 `MAX_STEPS` 和 `_run_tools` 的关系：超过 3 轮会怎样？
3. 用自己的话画出 bridge 的一次完整往返：模型想调工具 → ？→ ？→ 模型说出结果。

---

### 阶段 3（P1）：Live 网关 —— 双协议面容

**目标**：理解"引擎之外怎么包一层协议网关"，这是复用 sophon 能力最常见的姿势。

| 文件（行数） | 读什么 | 要点 |
|---|---|---|
| `adapters.py`（152 行，全文读） | 文件头 L4–8 的事件契约 + `VllmOmniAdapter` | **先读这个**：它把引擎会话归一化成 6 种事件（audio/text/done/cancel/tool_call/error），是理解两个面容的共同底层 |
| `gateway.py`（703 行） | `LiveSession` 的事件处理（L244–272）、`_pump`（L529–536）、`_idle_feed`（L581–586） | GPT-Live 协议：100ms 帧泵、0.3s 无音频后空闲馈送、0.6s 静音窗聚合委派更新（`DELEG_QUIET_S`）、7s 空闲更新（`IDLE_UPDATE_S`）；**L254–258 的 ack 先于 ID 校验是个真实的行为怪点** |
| `realtime.py`（706 行） | `RealtimeSession`、`_guard`（L541–578）、`conversation.item.create` 分支（L306–337） | OpenAI Realtime 面容：Silero VAD、工具参数守门（grounding）、**守门 2 次后放行**（L572–573）、`response.cancel` 是 no-op（L339–340）、文本 item 确认后忽略（L321）、usage 字段是零值占位（L532） |
| `backend.py`（196 行） | `BackOffice.run()`（L144–195） | 迷你 agent 循环：8 步上限、60 条对话 + 30 条动作上下文、120s/600s 超时、查询类工具失败 2 次止猜、**工具串行执行无并行 DAG**。只学机制，不用管它的"复用"叙事 |

**阶段 3 习题**（对应原文档 §08，建议自己复现）：
1. `_guard` 在什么情况下会放行一个它认为"参数没依据"的工具调用？
2. `response.cancel` 之后，正在播放的音频会怎样？（读代码回答，然后想：这意味着客户端要自己负责什么？）
3. `commentary.append` 一个不存在的 `delegation_id`，客户端会收到什么？

---

### 阶段 4（P1）：E2E 自研引擎 —— CUDA Graph 流式推理

**目标**：理解不用 vLLM 时，一个生产级流式语音引擎长什么样。本模块占全仓 31% 代码量，选读深度自己掌握。

**先读 `docs/deploy.md`**（10 分钟）：一张 80GB 卡上三个本地服务——thinker（8300 端口）/ speaking engine（8120）/ gateway（8000），CUDA MPS 共享 GPU，实测首包 0.25s、16 路并发。

| 文件（行数） | 读什么 | 要点 |
|---|---|---|
| `gateway.py`（677 行） | `Session`（L433 起）、`run_turn`、`/ws` 事件 | 自研引擎的 WebSocket 协议：`turn_commit`/`text.delta`/二进制音频/`barge_in`/`metrics`/`done` |
| `engine.py`（1256 行） | 类清单即可：`GStep`/`GStepF`/`E2Batch`/`BatchSlots`/`SlotView`/`Engine`/`Session` | CUDA Graph 捕获与多会话批量（`BatchSlots.submit`）；看不懂图形捕获细节不影响理解 Session 状态机 |
| `talker_model.py`（226 行） | `TalkerLT`、`LoRA`、`FMHead`、`SpkEnc` | 说话器模型定义：共享 32B trunk + LoRA、流匹配头、说话人编码 |
| `e2_model.py`（112 行） | `Adapter`/`S2`/`build_decoder`/`build_hift` | 向量帧 → CosyVoice3 语音 token 空间 → DiT 流匹配 → HiFT 的解码链 |
| `talker_server.py`（122 行） | `MultiSession`、`ws_tts` | 说话引擎服务化：所有对话在一个循环里批量 |

`scripts/start.sh` 顺带看：两个 venv + MPS 守护进程怎么被拉起来。

---

### 阶段 5（P2）：Mac MLX 移植 —— 同一逻辑换框架

**目标**：看一个"把 CUDA/vLLM 上的全双工逻辑移植到 Apple MLX"的完整案例，体会哪些设计是框架无关的。

| 文件（行数） | 读什么 | 要点 |
|---|---|---|
| `engine.py`（538 行） | `Brain` / `Session` | **与阶段 1 对照读**：`turn_check`/`turn_p`/`reply` 对应 duplex.py 的哪几段；`_is_bc`（附和判断）、`_commit`（打断历史裁剪）在 MLX 下怎么实现 |
| `mlx_ear.py`（91 行） | `Ear.encode`/`project` | 大脑的"耳朵"（音频塔 + 投影）从服务器推理代码移植到 MLX |
| `aec.py`（41 行，全文读） | `Echo.process` | WebRTC AEC3 回声消除，40 行看清接口 |
| `serve.py`（217 行） | `handle()` | 网络设备当麦克风/扬声器：二进制 PCM16 24kHz、`{"type":"interrupt"}` 帧、`--state` 状态帧 |
| `live.py`（95 行） | `in_cb`/`out_cb` | 本机麦克风扬声器的实时循环 |

---

### 阶段 6（P2）：微调与声码器内部（按需）

| 文件 | 读什么 |
|---|---|
| `finetune/sophon_swift/swift_register.py`（166 行） | 怎么把 sophon 注册进 ms-swift：`SophonRealtimeLoader` / `SophonRealtimeTemplate` |
| `finetune/sophon_swift/modeling_duplexjev.py`（220 行） | 大脑的 Transformers 参考实现：`DuplexJevForConditionalGeneration`，音频嵌入怎么合进 input_ids |
| `sophon_expressive/cosyvoice_lite/`（14 个文件） | 内嵌声码器组件：`dit.py`/`flow_matching.py`/`generator.py`/`hift_abs.py`——只在你想深入音频生成时读 |

---

## 4. 习题集（学完自测）

1. 画出一次完整对话的数据流：麦克风 PCM → ？（阶段 1）→ ？（阶段 2 三阶段）→ 扬声器。标出每一步的线程/进程边界。
2. 投机起草省的时间具体省在哪？如果用户继续说，已写的草稿在哪一行被丢弃？
3. 三个版本的插件目录为什么几乎一样？如果要加第四个版本，最小改动集是什么？
4. `_bridge_result` 用 `history[-1]` 而不是按 call_id 找条目，什么场景下会出错？（原文档 §08 第 2 条，自己复现）
5. Live 网关的 `_guard` 和 `BackOffice` 的 `MAX_FAILS` 都在防同一类问题——什么问题？两处防御的代价分别是什么？
6. Mac 版没有 vLLM-Omni，duplex 插件机制被什么替代了？（对照 `mac/engine.py` 的 `Session`）
7. 声音标签从产生到发聩的完整旅程：谁写、谁解析、谁演、在哪一步保证不被念出来？
8. 首包 0.25s（E2E）拆开来大概花在哪？（对照 `docs/deploy.md` 的实测表和阶段 4 的渲染循环）

---

## 5. 查阅索引：想学 X → 读 Y

| 想了解 | 代码位置（快照行号） | 原审计文档章节 |
|---|---|---|
| 话轮判断全机制 | `tag/plugin/sophon_realtime/duplex.py` L197–220, L518–542 | §02 |
| 投机起草 | 同文件 L39–41, L511, L654+ | §02 |
| 打断与历史裁剪 | 同文件 L388–395, L833–834 | §02/§03 |
| 摄像头数据平面 | 同文件 L365–367, L552, L914–926 | §12（I06–I08）/§13 |
| 工具调用 | `tools.py` 全文 + `duplex.py` L1082–1140 | §04 |
| 工具桥 | `bridge.py` 全文 | §04 |
| 委派/前后台 | `live/sophon_live/gateway.py` L251–272, L276–403 | §05 |
| Realtime 协议细节 | `live/sophon_live/realtime.py` L300–345, L541–578 | §12（I10–I17）/§15 |
| BackOffice agent 循环 | `live/sophon_live/backend.py` L144–195 | §06 |
| E2E 三服务部署 | `docs/deploy.md` + `scripts/start.sh` | §14 |
| E2E 引擎内部 | `sophon_expressive/engine.py` 类清单 | §14 |
| Mac 移植 | `mac/engine.py` + `mac/serve.py` L49 | §14.1 |
| 风险与怪点（5 条） | duplex.py L639–640/L1136、realtime.py L572–573/L339–340、gateway.py L254–258 | §08 |

---

## 6. 明确跳过清单（Mario 集成内容）

以下内容只在"真的要集成 Sophon 到业务系统"时才需要，学习阶段直接跳过：

- 原文档 §09（Harness Engineering 对比：Sophon 拥有什么 vs 外部系统应保留什么）
- 原文档 §17（Mario 集成方案：Path A/B/C/D 分流）
- 原文档 §16 中偏联调验证的条目（V01–V16 里标注 Mario 客户端行为的部分）
- 原文档 §06 中"作为可复用组件"的叙事角度——机制要学，叙事跳过

真到集成那天，这些章节的结论仍然有效，回头再看即可。

---

## 7. 中文资料清单

| 资料 | 用途 |
|---|---|
| `README_CN.md` | 三版本对比、快速上手、工作方式（"怎么选"一节必读） |
| `tag/README_CN.md` `flash/README_CN.md` `e2e/README_CN.md` | 各版本部署细节、音色克隆用法 |
| `mac/README_CN.md` | Mac 版完整说明（含 24kHz 协议、状态帧） |
| `docs/deploy_CN.md` | E2E 自研引擎中文部署文档 |
| `CHANGELOG.md` | **设计意图宝库**：每个版本为什么这么改，两周 20+ 条，每条带验证方法 |
| `finetune/README_CN.md` | LoRA 微调指南 |
