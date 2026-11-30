# Sophon_Realtime_Engineering_Study_v2 文档审查报告

- **审查对象**：`D:\project\sophon-realtime\doc\todo\Sophon_Realtime_Engineering_Study_v2_Multimodal_Dataflow.html`（v2，2026-11-26）
- **对照代码**：GitHub `adventists-ai/sophon-realtime` main 分支快照（2026-11-24 拉取，与文档撰写相差 2 天，内容应基本一致）
- **审查方式**：静态源码逐条核对（文件:行号级），未运行部署

---

## 一、文档是什么

一份**源码驱动的静态审计报告**，不是使用手册。目标读者是把 Sophon-Realtime 集成进自家业务系统（文档中称 **Mario**  Harness）的工程团队。结构：

| 章节 | 内容 |
|---|---|
| §00–01 | 多模态总拓扑 + 审计状态声明 |
| §02 | 话轮调度：检查点、阈值、投机起草、恢复与优先级 |
| §03 | 音频/上下文数据流：什么进 Thinker、什么进文本后端 |
| §04 | 原生工具调用（mock/client 两种模式、tool bridge） |
| §05 | GPT-Live 委派（delegate 工具、commentary/thinking 回传） |
| §06 | 可选 BackOffice：迷你 agent 循环（与 Mario 最相似的可复用组件） |
| §07 | 并发/队列/时序（谁在什么线程里跑） |
| §08 | 源码级发现与风险假设（5 条，含竞态假设） |
| §09 | Harness Engineering 对比：Sophon 拥有什么 vs Mario 应保留什么 |
| §10–11 | 审计清单 + 源码索引与审查局限声明 |
| §12 | 请求/响应分支登记表（I01–I22 入站、O01–O08 出站，按 CODE/DOC/INTERNAL/GAP 分级） |
| §13–17 | 视觉数据平面、端点/构建兼容性、文本控制平面语义、运行时验证计划、Mario 集成建议 |

文档的核心方法论值得肯定：**每条论断都带 `文件:行号` 证据锚点**，并明确区分「代码实测 / 文档记载 / 内部路径 / 未验证缺口」，不把能力当已验证事实。

---

## 二、一致性核对结果（逐条 vs 代码）

以下全部在本地快照中核实通过：

### §00 关键修正（摄像头）
| 文档论断 | 代码证据 | 结论 |
|---|---|---|
| Tag/Flash/E2E vLLM 插件摄入采样摄像头帧 | `tag/flash/e2e/plugin/sophon_realtime/duplex.py` 均有 `video_frames` 过滤 + `self.frame = vf[0]` + `frame_t` 到达时间戳（tag:365-367，flash:359，e2e:365） | ✅ 一致 |
| Live 网关适配器不转发帧 | `live/sophon_live/adapters.py`、`gateway.py`、`realtime.py` 全文无 `video_frames`/image 转发逻辑 | ✅ 一致 |
| 「音频-only 网关会话不自动具备视觉能力」 | 由上两条推得，成立 | ✅ 一致 |

### §02 话轮调度参数（Tag duplex.py）
| 文档 | 代码 | 结论 |
|---|---|---|
| SPEC_AT 0.05s / SPEC_MIN_SPEECH 0.3s | L39/L41 默认值相同 | ✅ |
| CHECKS 0.2/0.35/0.5/0.8/1.3/2.0s | L36 | ✅ |
| THRESHOLDS 0.95→0.25 递减 | L37 | ✅ |
| FALLBACK 2.0s；短音抑制可配置 | L44 `FALLBACK_S=2.0`；L45 `IGNORE_SHORT` 默认关 | ✅ |
| RES_TIMEOUT 15s / RETRY_MAX 3 | L40/L44 | ✅ |
| BC_RESUME on / BC_WINDOW 4.0s | L95/L97 | ✅ |
| 检查走后台线程 HTTP 问 stage-0，一个 token，四选项归一化 | L197-220 `turn_prob_http`：`max_tokens=1`、`top_logprobs=20`、对 4 个字母 softmax，返回 P(说完)/P(附和) | ✅ |
| 世代计数器作废过期检查 | L527-528 `if self.gen != gen: return` | ✅ |
| runner-backed 元数据 | L653 `"uses_model_runner_scheduler": True, "runner_kv_backed": True` | ✅ |

### §03 数据流
| 文档 | 代码 | 结论 |
|---|---|---|
| 原生历史上限 8 条 / 120 秒用户音频（至少保留 1 条） | L100-101 `HIST_TURNS=8, HIST_SEC=120`；L1078 裁剪条件 `len>1` | ✅ |
| 辅助 ASR 是独立转写路径，非 Thinker 必需中间表示 | ASR 仅在 live 网关（to_thread+lock），引擎 prompt 直接吃音频 | ✅ |

### §04 工具调用
| 文档 | 代码 | 结论 |
|---|---|---|
| mock 模式最多 3 轮 | `tools.py:18 MAX_STEPS=3` | ✅ |
| 缺 mock 返回通用成功 | `tools.py:109-110` 未知工具返回 `{"ok": true, ...}` | ✅ |
| bridge = 本地 HTTP、per-key 列表 + Condition、长轮询 | `bridge.py`：ThreadingHTTPServer + `threading.Condition`，GET `?wait=` 长轮询（默认 20s，上限 60s） | ✅ |
| 工具调用可在引导语播完前产生 | `_announce` docstring（L1099）："as soon as the thinker has finished writing, publish its tool calls (the talker may still be speaking the lead-in)" | ✅ |

### §05 GPT-Live 委派
| 文档 | 代码 | 结论 |
|---|---|---|
| 静音窗聚合 0.6s | `gateway.py:35 DELEG_QUIET_S=0.6` | ✅ |
| 模型模式初始空闲更新 7s | `gateway.py:72 IDLE_UPDATE_S=7.0` | ✅ |
| 支持模型驱动（默认）+ 规则模式 | `_flush_model`/`_flush_rules`（L277/L314） | ✅ |
| session.update 启动后拒绝 | `gateway.py:267-268` 显式报错 | ✅ |

### §06 BackOffice
| 文档 | 代码 | 结论 |
|---|---|---|
| STEPS 默认 8 | `backend.py:23` | ✅ |
| INPUT relay（默认）/asr | `backend.py:28 RELAY` | ✅ |
| 工具结果等待 90s | `realtime.py:616 asyncio.wait_for(fut, 90)` | ✅ |
| LLM 请求最多 3 次 | `backend.py:166 for k in range(3)` | ✅ |
| HTTP 超时 120s / 思考 600s | `backend.py:160` | ✅ |
| get_/find_/search_ 失败 2 次后停止猜测 | `backend.py:186 MAX_FAILS=2` | ✅ |
| 文本上下文 = 最近 60 条对话 + 30 条动作 | `backend.py:139/141 dialog[-60:]`、L156 `actions[-30:]` | ✅ |
| 工具串行 await，无并行 DAG | `backend.py:180-190` for 循环内 await | ✅ |

### §07 并发
| 文档 | 代码 | 结论 |
|---|---|---|
| _pump 100ms 帧 | `gateway.py:33 FRAME_MS=100` | ✅ |
| 空闲馈送 0.3s 无客户端音频后 | `gateway.py:586 / realtime.py:487` | ✅ |
| 适配器 poll wait=20s / HTTP 30s | `adapters.py:130` | ✅ |
| ASR = to_thread + Lock | `gateway.py:460-461` 等 | ✅ |
| 话轮分类器 = 守护线程 + 世代校验 | `duplex.py:542 threading.Thread(daemon=True)` | ✅ |

### §08 五条风险发现（全部复现）
1. **投机工具发布**：`_announce` 在 `project()` stage-0 完成时调用（L639-640），位于 held-audio 分支（L654+）之前，`_announce` 自身无 release 检查 → 文档描述精确 ✅
2. **结果绑定最新历史**：`_bridge_result` L1136 `entry = buf.history[-1]`，注释明说「the follow-up always answers from the latest turn」→ 文档「刻意行为而非严格关联」判断正确 ✅
3. **早到结果**：`_bridge_result` L1134-1135 历史为空返回 False ✅
4. **守门三次后放行**：`realtime.py:572-573` `guard_counts[key] > 2 → let it through rather than loop forever` ✅
5. **取消无操作 / ack 先于 ID 校验**：`realtime.py:339-340 response.cancel → pass`；`gateway.py:254-258` commentary ack 先发送、后查 delegation_id（未知 ID 记 warning「accepted but has no effect」）✅

### §12–15 分支登记表（抽样 20 项全部命中）
- I05 prepare_commit「显式提交直接回复」（L556 注释）✅
- I06/I07 video_frames 缓存首帧、仅 reply 附带、TTL 3s（L552 `VISION and kind=="reply" and ... < FRAME_TTL`）✅
- I08 坏帧忽略并记 warning（L920-921「bad camera frame, ignored」）✅
- I10 文本 item 被确认后忽略（L321「text/other item ignored (speech input only)」）✅
- I13 function_call_output 解析 future 或入待发队列（L308-313）✅
- I15 response.create 无 say 时冲刷 pending_outputs，仅最后一个请求发声（L331-337 `speak=(i == len(outs)-1)`）✅
- I16/I17 cancel no-op、truncate 仅 ack、delete/retrieve/clear no-op（L339-345）✅
- I19 独立 E2E `/ws` 事件（docs/deploy.md：turn_commit/text/barge_in/metrics/done）✅
- §13.2 内部 append 载荷形状 `{"format":"pcm_f32le","sample_rate_hz":16000,"audio":...,"video_frames":[...]}`（L363-368 键名完全对应）✅
- §14.1 Mac serve 二进制 PCM16 24kHz 默认 + interrupt 帧（mac/README.md L49）✅
- §15 usage 字段为零值占位（realtime.py:532 `"total_tokens": 0...`）✅

---

## 三、出入清单

### A. 行号锚点漂移（文档已自声明，实现前必须重锚）
文档引用的行号与 2026-11-24 快照存在 **约 20–60 行整体位移**，例如：

| 文档锚点 | 快照实际位置 |
|---|---|
| `_announce` D:1037–1048 | tag duplex.py **L1098–1109** |
| `_announce` 调用点 D:604–625 | 实际 **L639–640**（在 project() 内） |
| `response.cancel` R:317–321 | realtime.py **L339–340** |
| `_bridge_result` D:1065–1077 | 实际 **L1128–1140** |

方向上是文档锚点更早 → 文档审计的快照比 11-24 略旧，或 main 在此期间有增补。**所有结论内容不受影响，但按文档行号去 11-24 快照里找代码会找偏**。文档自己在 §11 声明了 "line numbers are main-branch anchors and can drift. Re-pin before implementing"，审查确认该声明诚实。→ **建议：落地前按固定 Git SHA 重新锚定全部行号。**

### B. 可补充的代码事实（文档未错，但覆盖不全）
1. **未知工具守门同样会放行**：`realtime.py:543-555` 对不在 tools 列表里的工具最多拒 3 次（`guard_counts[k] <= 3`），第 4 次起落入 grounding 检查并最终放行。文档 §08 只点了 grounding guard 的「2 次后放行」，遗漏了这条平行的 fail-open 路径——对「防幻觉调用」同样是风险点。
2. **project() 里两个未提及的播放保护**：`LEAD_TRIM`（丢弃 talker 每句开头 ~0.5s 数字静音，L611-618）和 `REP_GUARD`（退化重复时静音后半段，L631-633）。做首包延迟测量或异常回复分析时相关。
3. **I04 中 Realtime 面用 Silero v5**（`realtime.py:61`，512 样本/32ms 帧 @16kHz），文档只写「VAD segmentation」，可更精确。

### C. 未发现实质性错误
除上述行号漂移和两处覆盖不全外，**抽核的 40+ 条论断（参数默认值、类/函数名、事件语义、分支行为、协议形状）与代码全部一致**，包括文档刻意保留的「未验证」标注（摄像头公有传输、E2E/Mac 逐行对齐、运行时竞态）经核查也确实在代码中无对应实现——即文档的「不知道」部分是准确的不知道，不是疏漏。

---

## 四、结论

1. **文档质量高，可以信任其结论层**：它是一份少见的、每条论断带行号证据、明确区分「已验证/文档/内部/缺口」的审计文档，与其对照代码高度一致。
2. **唯一必须行动项**：行号锚点按目标 commit 重锚（文档已声明）；落地时以「固定 SHA + 本地 diff」为准，不要直接信 main 链接。
3. **建议补两处**：unknown-tool guard 的 3 次放行（与 grounding 并列写入 §08）、LEAD_TRIM/REP_GUARD（写入 §07 或 §02 的时序说明）。
4. §16 的 V01–V16 验证计划和 §17 的 Mario 集成边界（复用话轮调度、单一业务状态权威、Path A/B/C/D 分流）与代码事实不冲突，可作为下一步执行基线。

---

*审查基于 2026-11-24 main 快照静态阅读；快照与文档审计基线可能存在数日差异，所有行号以快照为准。*
