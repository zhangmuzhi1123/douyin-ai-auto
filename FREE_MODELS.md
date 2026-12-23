# 免费模型接入（free_models.py）

把免费层模型 API 接进流水线，免费通道优先、自动切换、没填 Key 的通道自动跳过。
接口形状于 2026-12-24 按各平台官方文档核实；额度以各平台控制台实际显示为准。

## 通道顺序

| 用途 | 顺序 |
|---|---|
| 文本（旁白文案） | 智谱 `glm-4.7-flash` → OpenRouter `openrouter/free` → Groq `openai/gpt-oss-120b` → Cloudflare `@cf/meta/llama-3.1-8b-instruct` → 豆包（原有，兜底） |
| 生图 | 智谱 `cogview-3-flash`（768x1344，FFmpeg 放大裁切到 1080x1920）→ Cloudflare Flux（原有）→ 图库素材 |
| 生视频 | 智谱 `cogvideox-flash`（1080x1920 直出，异步轮询），由 `AI_VIDEO_SCENES` 控制每条视频用几个镜头，默认 0（关） |

文本顺序可用仓库变量 `TEXT_PROVIDER_ORDER` 改，例如 `doubao,zhipu`。

## 需要填的 Secrets

仓库 Settings → Secrets and variables → Actions → Secrets。**先注册哪个填哪个**，缺的自动跳过。

| Secret | 平台 | 注册地址 | 说明 |
|---|---|---|---|
| `ZHIPU_API_KEY` | 智谱 BigModel | https://bigmodel.cn | 主通道：文本/生图/生视频三个免费模型共用一个 Key |
| `OPENROUTER_API_KEY` | OpenRouter | https://openrouter.ai | 免费模型 20 次/分钟、50 次/天（累计购买满 10 credits 后 1000 次/天）。代码只用 `openrouter/free` 免费路由，不会回退到付费模型 |
| `GROQ_API_KEY` | Groq | https://console.groq.com | 免费层限额公开文档未能完全核实，代码按保守值限流；注册后到控制台 Settings → Limits 看实际额度 |
| `CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_API_TOKEN` | Cloudflare | 已有 | 原生图通道 + 新增文本通道共用。免费额度 10,000 Neurons/天，UTC 0 点重置；Free 计划超额只会失败、不会扣费 |
| `DOUBAO_API_KEY` | 火山方舟 | 已有 | 降为文本兜底 |

可选仓库变量（Variables）：`ZHIPU_TEXT_MODEL`、`OPENROUTER_MODEL`、`GROQ_MODEL`、
`TEXT_PROVIDER_ORDER`、`AI_VIDEO_SCENES`（建议先填 `1` 试一条，确认效果和耗时再加）。

## 额度保护

- 每个通道有单次运行调用上限（环境变量 `*_LIMIT`，如 `OPENROUTER_LIMIT` 默认 45），
  防止一次 Actions 运行烧光当天免费额度。注意：计数是单次运行内的，
  一天跑多次时仍要留意平台日限额。
- 通道返回 429（限流/额度用完）后，本次运行内不再重试该通道，直接切下一个。
- 智谱免费模型的并发上限官方未公布，代码为串行调用；`cogvideox-flash` 没有
  时长参数，输出时长以 API 返回为准，流水线会自动循环/裁切到镜头时长。
- 智谱生图默认带水印（关闭水印需签署平台免责声明），介意的话把生图顺序
  改回 Cloudflare 优先：目前需改代码，暂无开关。

## 验证

```bash
python -m unittest test_free_models -v   # 离线模拟测试，不联网、不花钱
```

真实通道验证：填好任意一个 Secret 后手动触发 daily workflow，
看日志里的 `Text providers available` 和 `[free-models]` 行确认实际走了哪个通道。
