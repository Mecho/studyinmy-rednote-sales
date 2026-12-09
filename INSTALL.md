# Sales 安装与使用

## GitHub 安装与自动更新

在支持本机终端的 AI 工具里发送这条指令。

> 请从 https://github.com/Mecho/studyinmy-rednote-sales 克隆 StudyInMY Sales Skill 到你使用的用户级 Skills 目录，保留 Git 仓库。安装后试查目前在租的房源并生成一篇草稿。

Codex 可用以下命令安装。Claude Code 使用相同命令，把目标目录换成 `~/.claude/skills/studyinmy-rednote-sales`。已有 ZIP 版时，先把旧目录移出技能目录，再安装 GitHub 版。

```bash
git clone --branch main --single-branch https://github.com/Mecho/studyinmy-rednote-sales.git ~/.agents/skills/studyinmy-rednote-sales
```

每次使用时，Skill 会在本机运行 `scripts/update.py` 拉取更新。临时离线时可继续使用本地版本。销售自己的工作目录和 `publish.sqlite3` 放在安装目录外，升级后继续沿用。

## ZIP 手动安装

解压，把整个 `studyinmy-rednote-sales` 文件夹交给你的 AI 工具，发这句话即可。ZIP 版需要手动替换 Skill 文件以升级。

> 请安装这个文件夹里的 studyinmy-rednote-sales Skill。按工具选择运行 `python3 install.py codex` 或 `python3 install.py claude-code`。安装后试查目前在租的房源，跨小区挑一套实拍清楚的，按 Skill 的简洁模板写草稿，并根据房源选择相关学校话题。

Codex 安装到 `~/.agents/skills/`，Claude Code 安装到 `~/.claude/skills/`。其他支持 Agent Skills 的工具可以导入整个文件夹，或运行 `python3 install.py custom --skills-dir /工具支持的技能目录`。已有旧版时，先把旧文件夹移出技能目录，再安装新版。安装后打开新会话，Codex 可以输入 `$studyinmy-rednote-sales`，Claude Code 可以输入 `/studyinmy-rednote-sales`。 [Codex Skills](https://learn.chatgpt.com/docs/build-skills) [Claude Code Skills](https://code.claude.com/docs/en/skills)

查房和下载使用 Python 3.9+ 及网络。创作中心预填走本机终端的 Playwright，还需要 Node.js/npm 和 Google Chrome。首次使用时在脚本打开的 Chrome 登录一次，后续复用本机登录会话。安装新版后保留原工作目录和 `publish.sqlite3`。旧笔记如果此前未登记，按 [发布记录说明](references/browser.md) 导入。

## 可复制的指令

**定时选房**

> 用 studyinmy-rednote-sales，每天马来西亚时间上午 10 点扫描在租房源。按我给的区域、预算和入住日期筛选，条件留空时开放筛选。每天最多留一篇简洁图文草稿和选好的实拍，保存到同一个工作目录。公开文案省略金额和起租期，话题按该房源相关学校选择。创建后告诉我下次运行时间。

**把草稿放进创作中心**

> 用 studyinmy-rednote-sales 和本机 Playwright 预填这篇草稿。交给我之前复核库存和去重记录，把编辑页打开到发布按钮。我来确认提交，请帮我记录回执。

没有原生定时功能的工具可配合本地调度器定时运行 `scripts/units.py shortlist`，把结果写到固定目录，再让可调用该技能的 AI 根据候选出稿。只做查房时不需要登录小红书。
