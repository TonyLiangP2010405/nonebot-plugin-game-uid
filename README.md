# nonebot-plugin-game-uid

一个用于记录和查询群友游戏 UID 的 NoneBot2 插件，支持星布谷地、原神、崩坏：星穹铁道和绝区零。

## 功能

- 每位 QQ 用户可分别绑定四款游戏的 UID
- 重复绑定同一游戏时自动更新 UID
- 查询自己的全部 UID 或指定游戏 UID
- 在群聊中通过 `@群友` 查询对方主动绑定的 UID
- 按“群名片：UID”列出本群已经绑定指定游戏的群友
- SUPERUSER 可设置定时播报，周期性提示群友使用 UID 列表命令
- 播报发送失败时按递增间隔自动重试，避免每分钟刷屏
- 删除自己的指定游戏 UID
- 一键清空自己的全部 UID，或只清空指定游戏 UID
- SUPERUSER 可按群清空某个游戏的 UID，需 60 秒内二次确认
- 使用 SQLite 异步持久化，无需外部数据库或游戏 API
- 兼容“星布谷底”“星铁”“铁道”“崩铁”等常用别名

## 安装

### 使用 nb-cli 安装

```bash
nb plugin install nonebot-plugin-game-uid
```

### 使用 pip 安装

```bash
pip install nonebot-plugin-game-uid
```

### 使用 Poetry 安装

```bash
poetry add nonebot-plugin-game-uid
```

插件仅支持 OneBot V11 适配器。安装后请在 NoneBot 配置中加载 `nonebot_plugin_game_uid`。

## 配置

所有配置项都有默认值，插件可以零配置加载。数据库默认由 `nonebot-plugin-localstore` 保存到插件数据目录。如需自定义数据库位置，在 `.env` 中添加：

```env
GAME_UID_DB_PATH=data/game_uid/uid.db
GAME_UID_LIST_MAX_CHARS=1500
GAME_UID_LIST_MAX_MESSAGES=10
```

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `game_uid_db_path` | 空（localstore 插件数据目录下的 `uid.db`） | 可选的自定义 SQLite 数据库文件路径 |
| `game_uid_list_max_chars` | `1500` | 群 UID 列表单条消息的字符上限，超出后自动拆成多条消息发送 |
| `game_uid_list_max_messages` | `10` | 一次 `/群UID` 最多发送的消息条数，仅作防刷屏保护，默认足够显示近千名成员 |

UID 按 QQ 用户全局保存，不按群分别存储。群友只能查询用户主动绑定的 UID。

## 使用方法

| 指令 | 权限 | 范围 | 说明 |
|---|---|---|---|
| `/绑定UID <游戏> <UID>` | 所有人 | 群聊/私聊 | 绑定或更新自己的 UID |
| `/游戏UID` | 所有人 | 群聊/私聊 | 查看自己的全部 UID |
| `/游戏UID [游戏]` | 所有人 | 群聊/私聊 | 查看自己的指定 UID |
| `/游戏UID [游戏] @群友` | 所有人 | 群聊 | 查看群友的指定 UID |
| `/游戏UID @群友` | 所有人 | 群聊 | 查看群友的全部 UID |
| `/删除UID <游戏>` | 所有人 | 群聊/私聊 | 删除自己的指定 UID |
| `/清空UID [游戏]` | 所有人 | 群聊/私聊 | 有参数时清空指定游戏；无参数时一键清空自己的全部 UID |
| `/绑定帮助` | 所有人 | 群聊/私聊 | 查看支持的游戏、绑定格式和常用操作示例 |
| `/群UID <游戏>` | 所有人 | 群聊 | 按“群名片：UID”查看本群列表，过长时自动分成多条消息 |
| `/清空群UID <游戏>` | SUPERUSER | 群聊 | 预览本群将被清空的人数，60 秒内需确认 |
| `/确认清空群UID [游戏]` | SUPERUSER | 群聊 | 确认清空本群该游戏的全部 UID |
| `/设置UID提醒 <间隔> <游戏>` | SUPERUSER | 群聊 | 开启或更新定时播报 |
| `/关闭UID提醒` | SUPERUSER | 群聊 | 关闭定时播报 |
| `/UID提醒状态` | 所有人 | 群聊 | 查看本群提醒状态 |
| `/UID帮助` | 所有人 | 群聊/私聊 | 查看命令帮助 |

### 命令别名

命令支持下列别名，效果与完整命令一致（别名区分大小写，`UID` 全大写和 `uid` 全小写两种写法均已注册）：

| 命令 | 别名 |
|---|---|
| `/绑定UID` | `/绑定uid`、`/绑定游戏UID`、`/绑定游戏uid` |
| `/游戏UID` | `/游戏uid`、`/UID`、`/uid`、`/我的UID`、`/我的uid` |
| `/删除UID` | `/删除uid`、`/解绑UID`、`/解绑uid` |
| `/清空UID` | `/清空uid`、`/清除UID`、`/清除uid`、`/一键清除UID`、`/一键清除uid`、`/一件清除UID`、`/一件清除uid` |
| `/绑定帮助` | `/绑定UID帮助`、`/绑定uid帮助` |
| `/群UID` | `/群uid`、`/群友UID`、`/群友uid`、`/UID列表`、`/uid列表` |
| `/清空群UID` | `/清空群uid`、`/清除群UID`、`/清除群uid`、`/清空群友UID`、`/清空群友uid` |
| `/确认清空群UID` | `/确认清空群uid`、`/确认清除群UID`、`/确认清除群uid` |
| `/设置UID提醒` | `/设置uid提醒` |
| `/关闭UID提醒` | `/关闭uid提醒` |
| `/UID提醒状态` | `/uid提醒状态` |
| `/UID帮助` | `/uid帮助`、`/游戏UID帮助`、`/游戏uid帮助` |

命令前缀默认为 `/`，可在 NoneBot 的 `COMMAND_START` 配置中修改；帮助和播报文案中的 `/` 仅作示例。

支持的游戏名及常用别名：

- 星布谷地：`星布谷地`、`星布谷底`、`星布`、`谷地`、`谷底`
- 原神：`原神`、`ys`
- 崩坏：星穹铁道：`星铁`、`铁道`、`崩铁`、`星穹铁道`、`hsr`
- 绝区零：`绝区零`、`绝区`、`zzz`

UID 必须为 5～20 位半角数字。

提醒间隔支持 `分钟`、`小时`、`天`，范围为 10 分钟到 30 天。每个群保存一条提醒设置，再次设置会覆盖旧设置。机器人重启后设置仍然有效。
发送失败（机器人离线、被移出群等）时，插件会按 2、4、8…… 分钟的递增间隔重试，单次等待不超过提醒间隔；连续失败 5 次后改为按正常间隔重试，`/UID提醒状态` 会显示最近的失败次数。
同一群的 `/群UID` 每 10 秒最多触发一次；列表会完整显示本群所有已绑定成员，超过单条消息长度上限时自动拆成多条消息依次发送（后续消息以“续”开头）。
SUPERUSER 还可以发送 `/清空群UID <游戏>` 一次性清空本群群友的某个游戏 UID：先预览将清空的人数，60 秒内发送 `/确认清空群UID` 才会真正执行。由于 UID 按 QQ 全局保存，清空后这些群友在其他群的 `/群UID` 列表里也会一起消失。

## 数据存储

- 默认数据库位于 `nonebot-plugin-localstore` 的插件数据目录，文件名为 `uid.db`：Linux 为 `~/.local/share/nonebot2/nonebot_plugin_game_uid/uid.db`，macOS 为 `~/Library/Application Support/nonebot2/nonebot_plugin_game_uid/uid.db`，Windows 为 `%LOCALAPPDATA%\nonebot2\nonebot_plugin_game_uid\uid.db`。
- 配置 `GAME_UID_DB_PATH` 可改用自定义路径，相对路径按机器人启动目录解析。
- 数据库启用 WAL 模式；从 0.3.x 升级到 0.4.0 后首次启动会自动补齐 `retry_count` 列，已有绑定和提醒不会丢失。
- 备份时请先停止机器人再复制 `uid.db`，或连同同目录的 `uid.db-wal`、`uid.db-shm` 一起复制。

## 示例

```text
用户：/绑定UID 原神 100123456
机器人：已绑定原神 UID：100123456

用户：/游戏UID 原神
机器人：你的 UID：
       原神：100123456

用户：/删除UID 原神
机器人：已删除原神 UID。

用户：/清空UID
机器人：已一键清空你的全部游戏 UID（共 2 项）。

用户：/绑定帮助
机器人：UID 绑定帮助
       绑定：/绑定UID <游戏> <UID>
       示例：/绑定UID 原神 100123456
       查询：/游戏UID [游戏] [@群友]
       删除指定游戏：/删除UID <游戏>
       清空指定游戏：/清空UID <游戏>
       清空全部：/清空UID
       支持游戏：星布谷地、原神、星铁、绝区零
       UID 必须是 5～20 位半角数字。

用户：/群UID 原神
机器人：本群原神 UID 列表（2人）：
       提瓦特旅行者：100123456
       应急食品：100654321

SUPERUSER：/设置UID提醒 6小时 原神
机器人：已设置原神 UID 定时提醒，每 6小时发送一次。
       提醒内容：
       想查看本群群友的原神 UID 并添加游戏好友？
       发送 /群UID 原神，即可查看群友主动绑定的 UID（群名片：UID）。

       全部命令：
       /绑定UID <游戏> <UID> — 绑定或更新自己的 UID
       /游戏UID [游戏] [@群友] — 查询自己或群友的 UID
       /删除UID <游戏> — 删除自己的指定游戏 UID
       /清空UID [游戏] — 清空自己的指定游戏或全部 UID
       /绑定帮助 — 查看 UID 绑定说明和示例
       /群UID <游戏> — 查看本群“群名片：UID”列表
       /设置UID提醒 <间隔> <游戏> — SUPERUSER 开启或更新定时提醒
       /关闭UID提醒 — SUPERUSER 关闭定时提醒
       /UID提醒状态 — 查看本群提醒设置
       /UID帮助 — 查看完整帮助
```

## 开发

```bash
poetry install
poetry run pytest
poetry run ruff check .
poetry run python -m compileall nonebot_plugin_game_uid
```

## 许可证

MIT
