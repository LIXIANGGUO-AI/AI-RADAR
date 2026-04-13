# AI 前沿资讯到 Notion

手动触发的 AI 资讯管道：默认走免费 RSS 信息源，并用 `硅基流动` API 做标准摘要，然后写入 Notion 数据库与日报页面。

## 1) 快速开始

1. 准备 Python 3.10+
2. 复制配置文件
   - 复制 `.env.example` 为 `.env` 并填入密钥
   - 根据你的关注列表编辑 `configs/sources.json`
3. 运行一次（先 dry-run）

```powershell
python -m src.main --config configs/sources.json --env-file .env --dry-run
```

4. 确认输出后，正式写入 Notion

```powershell
python -m src.main --config configs/sources.json --env-file .env
```

执行结果会输出统计，并在 `output/` 生成运行快照 JSON。

## 2) Notion 数据库字段

先在 Notion 新建数据库，并创建以下字段（名称需一致）：

- `Title` (title)
- `Source` (select)
- `URL` (url)
- `PublishedAt` (date)
- `Summary` (rich_text)
- `Impact` (rich_text)
- `Audience` (rich_text)
- `Tags` (multi_select)
- `Score` (number)
- `CollectedAt` (date)
- `DedupeKey` (rich_text)

同时准备一个“日报父页面”，将其 page id 配到 `.env` 的 `NOTION_DAILY_PARENT_PAGE_ID`。

## 3) 信息源配置（免费优先）

`configs/sources.json` 示例：

```json
{
  "rss_feeds": ["https://openai.com/news/rss.xml"],
  "rss_max_items_per_feed": 10,
  "github_repos": ["openai/openai-python", "langchain-ai/langchain"],
  "github_max_items_per_repo": 5
}
```

- `rss_feeds` 支持 RSS/Atom 链接，可按你关注源自由增删。
- `github_repos`：要盯的公开仓库，每项为 `拥有者/仓库名`（可与 RSS 同时采集）。管道会合并 **Release** 与 **公开 Issues**（无 Token 或 API 失败时会回退到 `releases.atom` / `issues.atom`）。
- 建议在 `.env` 中配置可选的 `GITHUB_TOKEN`（classic PAT 或 fine-grained，只读即可），减轻 GitHub 匿名接口限频。

## 4) 手动命令

- 直接命令：
  - `python -m src.main --config configs/sources.json --env-file .env --dry-run`
- PowerShell 脚本：
  - `.\scripts\run_pipeline.ps1 -DryRun`

## 4.1) 可视化面板（新）

你可以启动本地 Web 面板，直接看 Top3、筛选资讯、并一键同步到 Notion：

```powershell
python -m pip install -e .
python -m src.webapp
```

打开浏览器访问：

- `http://127.0.0.1:8000`

提供的接口：

- `GET /api/health`：健康检查
- `GET /api/news`：读取最近快照资讯
- `GET /api/daily/latest`：读取 Top3
- `POST /api/sync`：触发同步（默认可传 `dry_run=false`）
- `GET /api/summary`：AI 总结（与 RSS 快照合并；响应含 `manual_count`、`manual_ids`、`manual_signature`）
- `GET /api/manual`：列出手动资讯库条目
- `POST /api/manual`：新增一条（JSON：`raw_text` 必填；`title`、`source_note` 可选）
- `DELETE /api/manual/{id}`：删除一条

### 手动资讯库（B 正式模式）

- 看板顶栏点击 **「录入」** 从右侧打开抽屉，粘贴并保存；数据写入 `output/manual-items.json`（`items` 数组，每项含 `id`、`title`、`raw_text`、`source_note`、`created_at`、`updated_at`）。
- 「重新生成总结」时，手动条目经 `src/manual_ingest.py` 清洗（超长时在已配置 **硅基流动或 DeepSeek** 密钥的前提下走分段摘要再合并）后，与 `output/run-*.json` 快照行合并，再调用 `/api/summary` 同款逻辑。

### 部署到 Vercel（Git 连接后一键部署）

仓库已包含 [`vercel.json`](vercel.json) 与 [`api/index.py`](api/index.py)，将 **FastAPI** 单函数承接全部路由（页面 + `/api/*`）。

1. 打开 [Vercel Dashboard](https://vercel.com/new) → **Add New Project** → 导入 [LIXIANGGUO-AI/AI-RADAR](https://github.com/LIXIANGGUO-AI/AI-RADAR)。
2. **Framework Preset** 选 **Other**（或自动识别 Python 即可）；**Root Directory** 保持仓库根目录。
3. 在 **Environment Variables** 中按 [`.env.example`](.env.example) 填写（与本地相同变量名），至少按需配置：
   - `NOTION_*`；`SILICONFLOW_*` **或** `DEEPSEEK_*`（二选一即可，优先硅基）；`GITHUB_TOKEN`（可选）
   - 勿将 `.env` 提交到 Git；仅在 Vercel 控制台配置。
4. 部署完成后访问项目域名即可打开看板；健康检查：`GET /api/health`。

说明：

- 依赖来自根目录 [`requirements.txt`](requirements.txt)（与 `pyproject.toml` 一致方向）；云端可写目录默认为 `/tmp/bioradar-output`（见 [`src/paths.py`](src/paths.py)），也可通过环境变量 `BIORADAR_OUTPUT_DIR` 覆盖。
- 若 `/api/sync` 易超时：在 Vercel **Settings → Functions** 为 Python 函数调高 **Max Duration**（需套餐支持），或主要使用本地/CI 跑管道。（不在 `vercel.json` 里写 `functions`，避免与当前构建产出的函数路径不一致而报错。）
- 已不使用旧版 `builds` 字段；构建以仓库内 `requirements.txt` / `pyproject.toml` 为准。

### 部署到 Vercel 时的存储说明

- Vercel Serverless 函数实例的**本地磁盘不可作为持久化存储**：`/tmp` 仅在单次实例内短期可用，**不同冷启动实例之间不共享**；写入 `manual-items.json`、`summary-latest.json` 等**不能当作可靠云端数据库**。
- **演示 / 本地**：继续使用当前基于 `output/` 文件的实现即可。
- **生产**（需在云上持久化手动库与总结缓存时）：请将手动条目与可选缓存迁移到 **Vercel KV**、**Postgres**（如 Neon）或 **Blob 存储** 等，并在应用层替换 `src/manual_store.py` 的读写实现；环境变量中配置连接串，避免把密钥写入仓库。

## 5) 流程说明

`采集(RSS) -> 规范化 -> 去重与评分 -> 硅基流动摘要(失败自动降级本地摘要) -> Notion 数据库 upsert -> 日报页面生成`

- 去重键：`source + url` 生成 hash
- 重复运行：数据库按 `DedupeKey` 更新，不重复新增
- 日报结构：Top3、RSS 动态、今日行动建议

## 6) 常见问题

### 部署到 Vercel 后只有「本地降级」总结、没有 LLM 长文？

项目里 **没有密钥文件**：线上读的是 **Vercel 环境变量**，不是仓库里的 `.env`。若未配置或拼写不一致，会走 `local_summary`（`used_ai` 为 false）。

**任选一种**大模型后端（代码里 **优先硅基流动**，未配置 `SILICONFLOW_API_KEY` 时再读 **DeepSeek**）：

- **硅基流动**：`SILICONFLOW_API_KEY`、`SILICONFLOW_MODEL`、`SILICONFLOW_BASE_URL`
- **DeepSeek 官方 API**：`DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`（默认 `deepseek-chat`）、`DEEPSEEK_BASE_URL`（默认 `https://api.deepseek.com/v1`）

步骤：

1. 在 Vercel → **Settings → Environment Variables** 中为 **Production**（及需要的 **Preview**）添加上述变量（与 [`.env.example`](.env.example) 一致）。
2. 保存后 **Redeploy** 一次。
3. 访问 `https://你的域名/api/health`：若 **`llm_configured`** 为 `true` 且 **`llm_backend`** 为 `siliconflow` 或 `deepseek`，说明密钥已被读取；若为 `false` / `null`，说明两类密钥都未生效。
4. 若已为 `true` 仍降级：在 **Functions → Logs** 中搜索 **`LLM 总结失败`**；长请求超时已在代码中放宽，必要时在 Vercel 调高 **Function Max Duration**。

### 其它

- Notion 写入失败：确认 integration 已分享到数据库和日报父页面
- 数据过少：放宽账号/仓库列表或提高抓取数量
