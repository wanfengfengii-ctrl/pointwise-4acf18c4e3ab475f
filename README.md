# 社区影像馆字幕审阅服务

短片转写员提供字幕原段，编排员登记原轨，校对员检查分组、显示文字和时间跨度。审阅员可以从任何已发行版开页，场务按结片号固定现场采用的当前版覆盖，并在重启后查回原办理结果。

## 运行

需要 Python 3.11 和标准库 SQLite。在项目根目录启动服务，数据库文件由启动时创建。

```sh
python3 -B -m closeout.service serve --db review.sqlite3 --port 8765
```

服务监听 `127.0.0.1`，启动时初始化缺失结构。可用 `python3 -B -m closeout.service init --db review.sqlite3` 单独初始化。重复初始化保留原段、发行、审阅页、标记、结片和成功原执。重启时指定原数据库即可续用记录。

```sh
python3 -B check_project.py
python3 -B -m closeout.service demo
```

回归走真实环回 HTTP 和测试临时数据库。演示把 `samples/subtitles.json` 和 `samples/rehearsal.json` 的请求送入独立临时数据库，逐步输出真实响应，并核对本例预览与冻结版的跨度均为 900 毫秒。

## JSON HTTP 接口

所有业务入口接受 `POST` 和 `Content-Type: application/json`。请求体须为列出的字段组成的 JSON 对象，成功均返回 HTTP 200。片次、原段号、请求号及标记值使用非空字符串，版号、页号及单元号为正整数。错误为 `{"error":{"code":"…","message":"…"}}`。

| 入口 | 请求字段 | 成功结果 |
| --- | --- | --- |
| `/import` | `film_id`, `segments` | 片次及本批 `segment_ids` |
| `/preview` | `film_id`, `groups` | 片次及有序预览 `groups` |
| `/publish` | `film_id`, `groups` | `film_id`, `edition`, `units` |
| `/open` | `film_id`, `edition` | 冻结版材料、`page_id` 和 `cutoff` |
| `/submit` | `page_id`, `unit_ids`, `mark`, `request_id` | 提交原执，含版号、页号、所选原段和实际发生变更的原段 |
| `/coverage` | `film_id`, `edition` | 该版的显示单元及当前逐段覆盖 |
| `/seal` | `film_id`, `request_id` | 固定版、结片覆盖及原执，`seal_request_id` 标明首次结片号 |
| `/lookup` | `film_id`, `request_id` | 已存的当时提交或结片结果 |

### 导入、预览与发行

`segments` 是非空数组，每行包含 `segment_id`、`text`、`start_ms`、`end_ms`。原文按输入保存。时间是整数毫秒的半开区间 `[start_ms,end_ms)`，开始必须早于结束。整批先校验，再登记到片次的唯一字幕轨。片内已使用过的原段号无法再次导入，校验失败的批次可以更正后重投。

`groups` 是有序非空数组，如 `[["A","B"],["C"]]`。每组非空，每个已登记原段恰好出现一次。预览逐组给出 `segment_ids`、`text`、`start_ms`、`end_ms` 和 `duration_ms`。组内原文以换行拼接，起止为最早开始与最晚结束，跨度为终点减起点。例如 `[0,400)` 和 `[500,900)` 合组后从 0 到 900 毫秒，跨度含段间空隙。接续和重叠时间段使用同一口径。

发行在写事务内复核分组。冻结版包含预览的同样字段，另为每组按显示位置生成从 1 开始的 `unit_id`。版号按片次从 1 顺序追加，旧版的成员、文字和时间固定。`/coverage` 与 `/open` 均可按版读回这些材料。

### 审阅、覆盖与结片

审阅页关联发行版及开页时的实际标记变更截点。提交的 `unit_ids` 为该页的非空选择数组，服务按该页版本解析成员，原段在生效范围中按首次出现顺序去重。若其中任何原段在开页后实际改变过标记，整笔提交冲突且无成功原执。即使后来改回原值，仍按发生过变更裁决。无关原段的变更不阻塞提交。同值首办有原执，`changed_segment_ids` 为空。

按版回看时，每个单元报告 `coverage` 和 `marked_segments`。`none` 表示无标记，`partial` 表示部分成员有标记，`all` 表示全部成员有标记。已标原段按该版成员顺序返回，每项包含 `segment_id` 和 `mark`。

首次结片在同一事务内固定当前发行版及其覆盖，结片后拒绝新的审阅首办。后续结片号仍返还首次快照，并各自有可查原执。请求号在片次内由提交与结片共用。同号同操作同参返回原结果，关片后和重启后也可以按原页复领成功提交。对象键顺序不影响参数相等，选择数组顺序参与比较。

### 错误语义

| HTTP | 常见业务代码 |
| --- | --- |
| 400 | `invalid_request`、`invalid_segment`、`invalid_time_range`、`invalid_grouping`、`invalid_unit`、`invalid_mark` |
| 404 | `unknown_track`、`unknown_edition`、`unknown_page`、`unknown_request`、`unknown_route` |
| 409 | `duplicate_segment`、`review_conflict`、`film_sealed`、`request_number_conflict`、`no_edition` |
| 503 | `database_busy`，原请求可以重试 |

无效导入不留合法前缀，无效稿不增加版本号。审阅提交的范围验证、冲突裁决、变更与原执共用事务，结片与提交按同一写入次序裁决。失败请求不登记成功原执。
