# 双席审阅交片

新增业务入口接受 `POST` 和 `application/json`。字段类型及错误体沿用 README.md 的约定。`text` 指文字席，`easy` 指易读席。两席各领一次，一片限开一组。开组时指定的发行须是当时的当前版，待结期间仍可发布新版。该组认定证据与结片均以开组版为准。

| 入口 | 请求字段 | HTTP 200 的主要字段 |
| --- | --- | --- |
| `/joint-review` | `film_id`, `edition`, `request_id` | `film_id`, `edition`, `request_id`, `policy` |
| `/review-proof` | `page_id`, `unit_ids`, `seats`, `request_id` | `film_id`, `edition`, `page_id`, `proof_id`, `request_id`, `seats`, `segment_ids` |
| `/joint-claim` | `film_id`, `seat`, `request_id` | `film_id`, `edition`, `seat`, `request_id`, `proof_ids` |
| `/review-proof-return` | `film_id`, `proof_id`, `request_id` | `film_id`, `proof_id`, `request_id` |
| `/joint-review-status` | `film_id` | `film_id`, `edition`, `policy`, `valid_proofs`, `claims`, `proof_ids_by_seat` |

## 原执和领单

审阅员从开组版的已开审阅页签出原执。`unit_ids` 按普通审阅选择解释，`segment_ids` 保留原段首次出现顺序。`seats` 是适用席的非空数组，席位不可重复。`proof_id` 是本次签出的请求号，可用原 `/lookup` 查原件。内容和适用席相同的独立签出各有自己的原执。普通标记仍沿原接口办理和查询。

每席须用有效原执覆盖该版全部原段，每张原执可为同一席覆盖多段，整张只能供一个席位使用。只要能为两席各配一组有效且互不共用的原执，就必须受理未领席的首次领单。已有固定用据时按其原样核定资格。并列的合格用据均可使用。

全服务采用同一种首单口径，并在开组和查组结果的 `policy` 公布。`fixed` 表示领单时固定该席实际用据，首单的 `proof_ids` 列这些原执。`deferred` 表示第一张首单先作交片承诺，其 `proof_ids` 为 `null`，两席领齐才定据。第二张首单列本席实际用据。两席领齐后，实际用据可在查组和结片结果里核对，已经签出的首单原样复领。

撤回若触及已固定的用据，或会使已有首单失去两席共同兑现的可能，返 409。其余有效撤回应受理。撤回保留原执，被撤原执从有效用据中退出。查组的 `valid_proofs` 列当前有效原执，`claims` 按席列已经发出的首单原件，`proof_ids_by_seat` 按席列已经固定的原执号。未领席和未定据席分别省去对应键。查组不发单。

## 结片与复领

组内原 `/seal` 欠席或欠据返 202 并列缺项。待办结果带 `film_id`、开组版 `edition`、按席列出的 `missing_seats` 及布尔值 `missing_evidence`。两席无法按当前有效证据及已固定承诺配齐时，`missing_evidence` 为真。待办时没有成功结片原执，同号可续办。齐备时结片保留原有字段，`edition` 和 `units` 来自开组版，另带 `joint_review`，其中 `claims` 和 `proof_ids_by_seat` 分别记录两份首单原件和双方实际用据。后续结片号仍复用首份快照。

新增写操作的成功请求号与普通提交和结片在片次内共用。成功号可用 `/lookup` 查回，或在失答、结片与重开后以同号同参复领。无效字段返 400，未知引用返 404。已办号改参、已结片后的双席写操作首办、重复开组、已领席另号再领、不同版首办、另号重复撤回或无可兑现分配时领单均返 409。未启用双席的片次和旧结片原件照常。

## 启动与示例

项目运行清单 `.pointwise-runtime.json` 保留原业务验证和演示。启动入口在 `127.0.0.1` 监听，`GET /ready` 供启动检查。正常业务继续使用 README.md 的命令和接口。

`samples/joint_review.py` 记录两段字幕的领单、撤证与结片示例，完成双席接口后可用 `python3 -B -m unittest samples.joint_review` 重跑。示例从独立临时库开始，沿实际 HTTP 入口办理。
