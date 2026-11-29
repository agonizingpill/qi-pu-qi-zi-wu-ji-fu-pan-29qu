# 棋谱棋子误记复盘

合川围棋裁判组保留原棋谱，将筛出的手次交给棋盘重放，并把提子差写入有签认的勘误簿。

## 现场工作与联系人

模拟客户为合川围棋裁判组。赛事对局、棋钟手次、误记嫌疑分类、裁判勘误；提子冲突未重放禁止锁定勘误。

- 对局原件 `matches`，字段为 `white`（白方）、`black`（黑方）、`round_no`（轮次）、`open`（复核中）。模型约束位于 `backend/domain/matches_model.py`，规则位于 `matches_service.py`。
- 棋钟与手次 `plies`，字段为 `game`（对局）、`number`（手次）、`gap`（棋钟差秒）、`capture_claim`（记录提子数）、`replayed`（重放提子数）、`repeat_move`（重复落点）、`witness`（已重放）、`adjudicated`（勘误后确认）。模型约束位于 `backend/domain/plies_model.py`，规则位于 `plies_service.py`。
- 嫌疑签条 `referee_flags`，字段为 `ply`（手次号）、`reason`（模型复核方向）、`holdout`（留出正确率）、`token`（计算号）、`model_version`（算分时的模型版本）。模型约束位于 `backend/domain/referee_flags_model.py`，规则位于 `referee_flags_service.py`。
- 裁判勘误本 `errata`，字段为 `flag`（嫌疑签条）、`official`（签认提子数）、`corrigendum`（勘误说明）。模型约束位于 `backend/domain/errata_model.py`，规则位于 `errata_service.py`。
- 签条异议 `appeals`，字段为 `flag`（嫌疑签条）、`status`（open/closed/unrecomputable）、`model_version`（签条当时的模型）、`items`（待查项）、`candidates`（备选值）、`verified`（已查实值）、`revision`（试算版本）、`min_changes`（最少改动项数）、`combinations`（并列的最小组合）。模型约束位于 `backend/domain/appeals_model.py`，试算位于 `appeal_engine.py`，规则位于 `appeals_service.py`。

团队为模拟的6 人裁判组，维护业余联赛现场棋谱。

棋钟、转录格和裁判手写更正单分开登记。跳手时序难定位，提子票据可能和实盘不符，封账后难证明勘误采用了哪次重放。

原始手次和裁判重放进入复盘台，比赛记录员签发可追溯的正式勘误。

### 一天的业务操作

1. 09:00 查阅 G-41 黑白双方原始谱。
2. 09:20 登记第 32 手，记录提子四枚。
3. 10:00 计算嫌疑类别。
4. 11:00 把疑似重复落点锁定到 FLAG-44。
5. 13:00 重放前签认被拒绝。
6. 13:30 裁判重放，发现仅提两枚。
7. 14:00 签发 ER-44，原谱提子数字仍保留。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

打开 `http://127.0.0.1:18314`。FastAPI OpenAPI 在 `http://127.0.0.1:19314/docs`。
Compose 运行 Nginx、Python FastAPI、独立 Redis 消费进程、SQL 数据库和 Redis，SQL 与 Redis 使用命名卷。
本机开发时，在 Python 3.11 环境安装 `backend/requirements.txt` 后从 backend 目录运行 `uvicorn core.app:app`。须提供 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`，`SEED_DEMO` 控制演示初始化。

| 演示账号 | 权限 |
|---|---|
| operator@demo.test | 提交领域记录和计算请求 |
| reviewer@demo.test | 提交记录并执行有业务约束的复核操作 |
| viewer@demo.test | 浏览业务台账 |

三个本地演示账号均使用 `DemoC0de!2026`。角色在 `backend/core/roles.py` 和 `frontend/src/store.js` 中声明。计算状态在 worker、queueing、API 和同一前端 store 中使用。

## 页面与接口

| 业务任务 | FastAPI 路由 | 页面 |
|---|---|---|
| 对局原件 | `/matches` /matches/review-window | `frontend/src/pages/matches.js` |
| 棋钟与手次 | `/plies` /plies/attach-ply，/plies/verify-replay | `frontend/src/pages/plies.js` |
| 嫌疑签条 | `/referee_flags` /referee_flags/triage，/referee_flags/attach-flag | `frontend/src/pages/referee_flags.js` |
| 裁判勘误本 | `/errata` /errata/issue-erratum | `frontend/src/pages/errata.js` |
| 签条异议 | `/appeals` /appeals/open，/appeals/apply-trial，/appeals/record-reading，/appeals/resume | `frontend/src/pages/appeals.js` |

签条异议的处理约定：复核员只针对待查项填备选值，试算一律使用签条记录的 `model_version`；引擎输出能改变分类且改动项最少的组合，并列组合全部保留。实读值报来后固定已查实项并重算，旧版本试算（revision 不符）不再采用。中断后 `/appeals/resume` 沿用已查实值重排。实读值已能改变分类，或其余备选都改不了分类，即结案，原签条照留。缺少当时的算分依据（模型版本不可复现或标签无法由原件复算）时标记 `unrecomputable`，不臆造结果。

SQL 实体与约束在 `backend/domain` 下维护。前端使用原生 ES modules。核心算子为 SGDClassifier hinge。在固定种子生成的三类模拟原件特征上训练 SGD hinge，按类留出 27 条，回传判别分数。

棋谱手次只记录统计特征，线下重放负责核对围棋规则。

[MIT](LICENSE)
