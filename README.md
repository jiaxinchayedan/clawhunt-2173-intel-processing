# Intel 加工侧数据层（四表模型与可逆迁移）

本仓库交付「情报条目、标签、打标关系、会员匹配」四张 PostgreSQL 表，使用
Python 3.11+（实测 3.13.14）/ SQLAlchemy 2 / Alembic / PostgreSQL 16。关键业务约束都落在数据库层，
ORM 模型、Pydantic schema 与迁移脚本共用同一套枚举和约束名。

- 单 revision：`migrations/versions/f785a7dab8fb_intel_processing_tables.py`
- 四表：`intel_items`、`intel_tags`、`intel_item_tags`、`intel_item_matches`
- 统一字段：`id`、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、`deleted_at`
- 唯一性：三组唯一索引均为 `WHERE deleted_at IS NULL` 的部分索引
- 测试数据全部虚构；仓库不含客户名称、真实企业信息、密钥或生产连接串（`docker-compose.yml` 的 `demo/demo` 仅本地演示）

## 表关系

```mermaid
erDiagram
    INTEL_ITEMS ||--o{ INTEL_ITEM_TAGS : "打标"
    INTEL_TAGS  ||--o{ INTEL_ITEM_TAGS : "被引用"
    INTEL_ITEMS ||--o{ INTEL_ITEM_MATCHES : "匹配建议"
    INTEL_TAGS  ||--o{ INTEL_TAGS : "parent_id 自关联"

    INTEL_ITEMS {
        uuid id PK
        uuid org_id
        uuid site_id
        uuid source_id "跨工单：原始来源"
        uuid raw_page_id "跨工单：抓取页面"
        text title
        text source_url "NOT NULL + 非空白 CHECK"
        text summary "<= 150 字符"
        text item_type "四值 CHECK"
        text status "十一值 CHECK"
        bigint simhash
        jsonb body_sentences
    }
    INTEL_TAGS {
        uuid id PK
        uuid org_id
        varchar code "org 内有效行唯一"
        text dimension "五维 CHECK"
        uuid parent_id FK
        varchar crm_tag_code
    }
    INTEL_ITEM_TAGS {
        uuid id PK
        uuid item_id FK
        uuid tag_id FK
        text source "ai / human"
        numeric confidence "0 - 1"
    }
    INTEL_ITEM_MATCHES {
        uuid id PK
        uuid item_id FK
        uuid member_company_id "跨工单：会员企业"
        integer score "0 - 100"
        text status "suggested / confirmed / removed"
        text removed_reason
    }
```

## 字段字典

### intel_items

| 字段 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `source_id` | UUID | 是 | 原始来源标识；跨工单对象，仅存 UUID，不建跨表外键 |
| `raw_page_id` | UUID | 是 | 抓取页面标识；跨工单对象，仅存 UUID |
| `title` | TEXT | 否 | 条目标题 |
| `publisher` | TEXT | 是 | 发布机构 |
| `published_at` | DATE | 是 | 发布日期 |
| `source_url` | TEXT | 否 | 原文链接；`length(btrim(source_url)) > 0` |
| `body_text` | TEXT | 是 | 正文纯文本 |
| `body_sentences` | JSONB | 否 | 句子序号与字符起止偏移，默认 `[]` |
| `body_sha256` | VARCHAR(64) | 是 | 正文 SHA-256（十六进制） |
| `simhash` | BIGINT | 是 | 有符号 64 位 SimHash |
| `dup_group_id` | UUID | 是 | 重复组标识 |
| `is_primary` | BOOLEAN | 否 | 是否首发，默认 `false` |
| `item_type` | VARCHAR | 否 | `policy / industry_news / event_notice / other` |
| `summary` | TEXT | 是 | 摘要；`char_length(summary) <= 150` |
| `applicable_to` | TEXT | 是 | 适用对象 |
| `key_conditions` | JSONB | 否 | 关键条件数组，默认 `[]` |
| `deadline` | DATE | 是 | 截止日期 |
| `deadline_source_text` | TEXT | 是 | 截止日期原文表述 |
| `status` | VARCHAR | 否 | `extracted / tagged / summarized / in_check / checked / approved / published / rejected / expired / discarded / processing_failed` |
| `discard_reason` | TEXT | 是 | 丢弃原因 |
| `expired_at` | TIMESTAMPTZ | 是 | 过期时间 |

### intel_tags

| 字段 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `code` | VARCHAR(64) | 否 | 标签编码；`(org_id, code)` 在有效行内唯一 |
| `name` | VARCHAR(128) | 否 | 标签名称 |
| `dimension` | VARCHAR | 否 | `policy_type / industry / region / qualification / company_size` |
| `parent_id` | UUID | 是 | 自关联父标签，`ON DELETE SET NULL` |
| `crm_tag_code` | VARCHAR(64) | 是 | 对应会员 CRM 标签编码，建普通索引 |

### intel_item_tags

| 字段 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `item_id` | UUID | 否 | `intel_items.id`，`ON DELETE CASCADE` |
| `tag_id` | UUID | 否 | `intel_tags.id`，`ON DELETE CASCADE` |
| `source` | VARCHAR | 否 | `ai / human`，默认 `ai` |
| `confidence` | NUMERIC(4,3) | 是 | `0 <= confidence <= 1`；人工打标可留空 |

### intel_item_matches

| 字段 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `item_id` | UUID | 否 | `intel_items.id`，`ON DELETE CASCADE` |
| `member_company_id` | UUID | 否 | 会员企业标识；跨工单对象，仅存 UUID |
| `score` | INTEGER | 否 | `0 <= score <= 100` |
| `matched_tags` | JSONB | 否 | 命中标签快照，默认 `[]` |
| `manager_id` | UUID | 是 | 负责会员经理；S2-IAM 用户，仅存 UUID |
| `status` | VARCHAR | 否 | `suggested / confirmed / removed`，默认 `suggested` |
| `removed_reason` | TEXT | 是 | `status = 'removed'` 时必填且非空白 |

## 约束清单

| 约束名 | 类型 | 作用 |
|---|---|---|
| `ck_intel_items_source_url_not_blank` | CHECK | 空串、纯空格被拒 |
| `ck_intel_items_summary_max_150` | CHECK | 摘要超过 150 字符被拒（按字符计，不按字节） |
| `ck_intel_items_item_type` | CHECK（由 Enum 生成） | 四值枚举 |
| `ck_intel_items_status` | CHECK（由 Enum 生成） | 十一值状态 |
| `ck_intel_tags_dimension` | CHECK（由 Enum 生成） | 五维标签 |
| `ck_intel_item_tags_source` | CHECK（由 Enum 生成） | `ai / human` |
| `ck_intel_item_tags_confidence_range` | CHECK | 置信度 0–1 |
| `ck_intel_item_matches_score_range` | CHECK | 匹配分 0–100 |
| `ck_intel_item_matches_status` | CHECK（由 Enum 生成） | 三种匹配状态 |
| `ck_intel_item_matches_removed_reason` | CHECK | 移除状态必须有原因 |
| `uq_intel_tags_org_code_active` | 部分唯一索引 | `(org_id, code) WHERE deleted_at IS NULL` |
| `uq_intel_item_tags_pair_active` | 部分唯一索引 | `(item_id, tag_id) WHERE deleted_at IS NULL` |
| `uq_intel_item_matches_item_member_active` | 部分唯一索引 | `(item_id, member_company_id) WHERE deleted_at IS NULL` |

软删除口径：`deleted_at IS NULL` 为有效行；软删后同一业务键可以重新写入。
模型提供 `Model.active()`，返回已过滤软删行的 `SELECT`。

## 跨工单对接点

| 本表字段 | 对接对象 | 处理方式 |
|---|---|---|
| `intel_items.source_id` | 情报来源表（其他工单） | 仅存 UUID，不建跨表外键；接口未就绪时按桩约定对接 |
| `intel_items.raw_page_id` | 抓取页面表（其他工单） | 仅存 UUID，不建跨表外键；接口未就绪时按桩约定对接 |
| `intel_item_matches.member_company_id` | 会员企业 / CRM | 仅存 UUID，不建跨表外键 |
| `intel_item_matches.manager_id` | S2-IAM 用户表 | 仅存 UUID，不建跨表外键 |
| `intel_tags.crm_tag_code` | 会员 CRM 标签 | 字符串对应，不建跨库外键 |

## 安装与运行

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 方式一：本机 PostgreSQL 16
createdb demo_intel
export DATABASE_URL="postgresql+psycopg://<user>:<password>@127.0.0.1:5432/demo_intel"

# 方式二：docker compose（postgres:16-alpine，映射 55432）
docker compose up -d
export DATABASE_URL="postgresql+psycopg://demo:demo@127.0.0.1:55432/demo_intel"

alembic upgrade head
alembic downgrade base
alembic upgrade head
alembic check
```

`alembic.ini` 不保存连接串；`migrations/env.py` 从 `DATABASE_URL` 读取连接串并调用
`config.set_main_option("sqlalchemy.url", ...)` 注入迁移环境。`pytest` 的迁移往返测试
在子进程中把 `MIGRATION_DATABASE_URL` 作为 `DATABASE_URL` 传给 Alembic
（`tests/test_migration_roundtrip.py`），因此两个变量分别对应约束测试库与迁移测试库。

配置与密钥只从环境变量读取；`app/config.py` 在 `DATABASE_URL` 缺失时直接报错。
仓库内无生产连接串或生产密钥；`docker-compose.yml` 中的 `demo/demo` 仅为本地演示凭据。

## 测试

测试只针对真实 PostgreSQL 16，不使用 SQLite 代替：

```bash
# 本机 PostgreSQL 16
createdb demo_intel_test
createdb demo_intel_migration
export TEST_DATABASE_URL="postgresql+psycopg://<user>:<password>@127.0.0.1:5432/demo_intel_test"
export MIGRATION_DATABASE_URL="postgresql+psycopg://<user>:<password>@127.0.0.1:5432/demo_intel_migration"
python -m pytest -q

# docker compose 路径（端口 55432；两个测试库需在容器内创建）
docker compose exec postgres createdb -U demo demo_intel_test
docker compose exec postgres createdb -U demo demo_intel_migration
export TEST_DATABASE_URL="postgresql+psycopg://demo:demo@127.0.0.1:55432/demo_intel_test"
export MIGRATION_DATABASE_URL="postgresql+psycopg://demo:demo@127.0.0.1:55432/demo_intel_migration"
python -m pytest -q
```

`TEST_DATABASE_URL` 用于约束测试，每个用例后清空四表；
`MIGRATION_DATABASE_URL` 用于迁移往返测试，会重建 public schema，必须指向可丢弃库。

不连接数据库的结构自检：

```bash
python scripts/offline_selfcheck.py
# offline_selfcheck=ok
# tables=4 revisions=1 partial_unique_indexes=3
```

## 真实验证记录（2026-12-03，PostgreSQL 16.14 / Python 3.13.14）

以下输出取自本仓库冻结版本的实跑，不是示例。

### 1. 迁移链

```text
$ alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade  -> f785a7dab8fb, intel processing tables
exit=0

$ alembic downgrade base
INFO  [alembic.runtime.migration] Running downgrade f785a7dab8fb -> , intel processing tables
exit=0

$ alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade  -> f785a7dab8fb, intel processing tables
exit=0

$ alembic check
No new upgrade operations detected.
exit=0
```

`alembic check` 同时验证：预置的无关表 `unrelated_probe` 不会被识别为漂移，
降级后仍然存在；四张 `intel_*` 表在降级后全部消失。

### 2. 约束与迁移测试

```text
$ python -m pytest -q tests/test_constraints.py tests/test_migration_roundtrip.py
..........                                                               [100%]
10 passed in 7.42s
exit=0
```

覆盖：`source_url` 空串/纯空格/NULL、`summary` 150 与 151 字符边界、
同一 `(item_id, member_company_id)` 重复写入、软删后可重新匹配、
标签编码同组织唯一、同一 item/tag 重复打标、score 越界、
`removed` 无原因、confidence 越界、枚举非法值、七字段与软删除过滤、
JSONB/BIGINT 存储、迁移往返与零漂移。

### 3. 虚构数据扫描

```text
$ python scripts/check_fixtures.py --path tests/fixtures
hits=0
exit=0
```

扫描项：非 `example.com/org/net/test` 的 URL 主机、个人邮箱域、
中国大陆手机号、18 位身份证号。脚本是护栏，不是数据分类器；
交付前仍需人工确认交付物不含客户名称。

### 4. 离线结构自检

```text
$ python scripts/offline_selfcheck.py
offline_selfcheck=ok
tables=4 revisions=1 partial_unique_indexes=3
exit=0
```

该脚本只使用 Python 标准库，不导入 `app`、不依赖 SQLAlchemy/Pydantic、不连接数据库；
它检查四张表、关键 CHECK、三条部分唯一索引与单 revision，作为运行测试之外的结构护栏。

## 错误码映射

数据库约束名到公开错误码的映射集中在 `app/errors.py`。REST 层不在本单范围内，
但接口层可以直接复用该映射：

| 数据库约束 | 错误码 | HTTP |
|---|---|---|
| `ck_intel_items_source_url_not_blank` / `source_url IS NULL` | `SOURCE_URL_REQUIRED` | 422 |
| `ck_intel_items_summary_max_150` | `SUMMARY_TOO_LONG` | 422 |
| `uq_intel_item_matches_item_member_active` | `MATCH_ALREADY_EXISTS` | 409 |
| `uq_intel_item_tags_pair_active` | `ITEM_TAG_ALREADY_EXISTS` | 409 |
| `uq_intel_tags_org_code_active` | `TAG_CODE_ALREADY_EXISTS` | 409 |
| `ck_intel_item_matches_score_range` | `SCORE_OUT_OF_RANGE` | 422 |
| `ck_intel_item_matches_removed_reason` | `REMOVED_REASON_REQUIRED` | 422 |

## 范围边界

包含：四张表 ORM 模型、单 revision 可逆迁移、Pydantic schema、约束测试、
离线结构自检脚本、虚构数据扫描脚本、本 README。

不包含：情报抓取、正文解析、摘要生成与打标算法，生产库变更执行与历史数据回填，
其他工单的 REST 接口实现（仅保留 UUID 对接点与桩约定）。

## 保密

本单信息仅用于完成本单。仓库只含虚构测试数据，不含客户名称、真实企业/个人信息、
密钥、生产连接串，也未引入向境外发送数据的第三方 SDK。
