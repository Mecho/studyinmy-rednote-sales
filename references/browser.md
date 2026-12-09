# 本地 Playwright 与小红书发布记录

使用本机 Python 3.9+、Node.js/npm 和 Google Chrome。运行以下命令时使用已安装的脚本路径。`WORK` 是销售自己的固定目录，`ACCOUNT` 是稳定的小红书号或固定账号代号，不要用会变动的昵称当数据库键。`NICKNAME` 是网页上显示的准确昵称。国际版 Rednote 账号在命令选项中加 `--site rednote`。

## 一次预填

首次使用运行 `open`，销售在打开的 Chrome 里登录一次。保持同一个账号和工作目录，以便复用本机 Playwright 登录会话。

```bash
python3 scripts/creator.py --workdir WORK --account ACCOUNT open
python3 scripts/creator.py --workdir WORK --account ACCOUNT --nickname NICKNAME prepare WORK/draft.json
```

把草稿写成以下 JSON 结构。将 `unit_id`、`checked_facts` 和图片替换为实际详情结果。图片路径相对于草稿文件或使用绝对路径；正文中的 `\n` 是 JSON 换行，学校话题放到 `topics`。

```json
{
  "unit_id": "实际房源UUID",
  "title": "小区名 户型",
  "body": "地区｜小区名\n户型｜面积｜家具｜入住日期\n一句实际可见的居住细节。",
  "topics": ["学校简称", "学校简称租房"],
  "images": ["photos/01.jpg", "photos/02.jpg"],
  "checked_facts": {
    "rent_price_monthly": 2000,
    "available_date": "YYYY/MM/DD",
    "minimum_lease_term_months": 12
  }
}
```

`prepare` 复核生产详情和发布记录，在已登录账号的官方创作中心一次上传图片并填写标题、正文和话题。把 `prepared` 和缺失话题交给销售检查。`check_login_or_account` 时让销售在打开的 Chrome 确认账号，解决后再运行。`editor_already_open` 表示已有编辑器，先请销售核对当前内容。遇到安装、登录、验证码或平台限制时停在当前步骤并给出草稿。销售确认学校话题、房源资格、内容声明和可见范围，并本人提交。 [小红书房源发布规则](https://ad.xiaohongshu.com/next_help/docs/69c1a398db68750fe77e40c026386649) [小红书 AI 托管运营治理公告](https://www.thepaper.cn/newsDetail_forward_32741496)

## 交接和接收回执

```bash
python3 scripts/creator.py --workdir WORK --account ACCOUNT --nickname NICKNAME handoff WORK/draft.json
python3 scripts/creator.py --workdir WORK --account ACCOUNT --nickname NICKNAME watch WORK/draft.json
```

1. 在销售准备提交时运行 `handoff`。脚本再次确认房源可租、已核对的数据无变化、账号及当前预览与草稿一致，并把创作中心带到发布控件。返回 `ready_for_review` 时，发布记录已标为 `pending`。
2. 在同一个编辑页启动 `watch`。可后台运行终端时，在脚本等待的同时请销售查看实拍、声明及可见范围，再本人点击「发布」或确认平台排期。销售若在提交前改了标题或正文，确认尚未提交后清除本次 `pending`，更新草稿再执行 `handoff`。
3. 45 秒内出现明确的发布成功提示时登记 `submitted`，出现明确的定时发布成功提示时登记 `scheduled`。`submitted` 确认提交回执，公开可见状态再去笔记管理核验。页面没有明确回执时，保留 `pending`，交由销售核验。

## 同一房源只交接一次

所有步骤用同一账号键和 `WORK/publish.sqlite3`。升级 Skill 时保留工作目录；换电脑时迁移数据库，并继续用原账号键。日常用 `units.py shortlist --db WORK/publish.sqlite3 --account ACCOUNT --compact --limit 4`，已登记的房源自动排除。旧笔记若此前没有录入，要先核对原帖和房源 UUID，再用下方的 `import-published`，标题相同的房源可能属于不同单元。

```bash
python3 scripts/creator.py --workdir WORK --account ACCOUNT --nickname NICKNAME verify '原笔记标题'
python3 scripts/publish_log.py --db WORK/publish.sqlite3 --account ACCOUNT import-published UNIT_UUID --title '原笔记标题' --note-reference NOTE_URL_OR_ID
python3 scripts/publish_log.py --db WORK/publish.sqlite3 --account ACCOUNT handoff UNIT_UUID --title '本次标题'
python3 scripts/publish_log.py --db WORK/publish.sqlite3 --account ACCOUNT record UNIT_UUID published --note-reference NOTE_URL_OR_ID
```

- `verify` 用真实笔记管理页搜索标题，返回同名笔记数量，并保留结果页给销售核对。同名或搜不到的结果均需结合图片、房源信息和实际提交记录核实。只有核实状态后才执行 `record`。平台可能显示 `published`、`reviewing`、`scheduled` 或 `rejected`。
- 已有记录时走核验。只有销售确认明确未提交且准备重新交接时，才可执行 `clear-unsubmitted UNIT_UUID`。
- 销售选择定时自动发布时，使用创作中心的「定时发布」，由销售选择时间、核对内容并确认预约。登记为 `scheduled`，它同样会从之后的选房中排除。房源变化时提醒销售在创作中心复核预约笔记。
