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
  "rss_max_items_per_feed": 10
}
```

- `rss_feeds` 支持 RSS/Atom 链接，可按你关注源自由增删。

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

## 5) 流程说明

`采集(RSS) -> 规范化 -> 去重与评分 -> 硅基流动摘要(失败自动降级本地摘要) -> Notion 数据库 upsert -> 日报页面生成`

- 去重键：`source + url` 生成 hash
- 重复运行：数据库按 `DedupeKey` 更新，不重复新增
- 日报结构：Top3、RSS 动态、今日行动建议

## 6) 常见问题

- 硅基流动摘要未生效：检查 `SILICONFLOW_API_KEY`、`SILICONFLOW_MODEL`、`SILICONFLOW_BASE_URL`
- Notion 写入失败：确认 integration 已分享到数据库和日报父页面
- 数据过少：放宽账号/仓库列表或提高抓取数量
