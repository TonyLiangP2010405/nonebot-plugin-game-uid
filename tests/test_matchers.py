import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from nonebug import App


def make_group_event(message, *, role="member", user_id=10001):
    from nonebot.adapters.onebot.v11 import GroupMessageEvent, Message
    from nonebot.adapters.onebot.v11.event import Sender

    return GroupMessageEvent(
        time=0,
        self_id=10000,
        post_type="message",
        message_type="group",
        sub_type="normal",
        message_id=1,
        user_id=user_id,
        group_id=20001,
        message=Message(message),
        original_message=Message(message),
        raw_message=str(message),
        font=0,
        sender=Sender(user_id=user_id, nickname="测试群友", role=role),
    )


def make_private_event(message):
    from nonebot.adapters.onebot.v11 import Message, PrivateMessageEvent
    from nonebot.adapters.onebot.v11.event import Sender

    return PrivateMessageEvent(
        time=0,
        self_id=10000,
        post_type="message",
        message_type="private",
        sub_type="friend",
        message_id=1,
        user_id=10001,
        message=Message(message),
        original_message=Message(message),
        raw_message=str(message),
        font=0,
        sender=Sender(user_id=10001, nickname="测试用户"),
    )


@pytest.fixture(autouse=True)
def reset_group_state():
    from nonebot_plugin_game_uid import commands

    commands._group_list_cooldowns.clear()
    commands._group_clear_cooldowns.clear()
    commands._pending_group_clears.clear()
    yield
    commands._group_list_cooldowns.clear()
    commands._group_clear_cooldowns.clear()
    commands._pending_group_clears.clear()


@pytest.fixture
def repository(tmp_path: Path, monkeypatch):
    from nonebot_plugin_game_uid import commands
    from nonebot_plugin_game_uid.repository import UIDRepository

    instance = UIDRepository(tmp_path / "uid.db")
    monkeypatch.setattr(commands, "get_repository", lambda: instance)
    return instance


async def test_bind_uid(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import uid_bind

    async with app.test_matcher(uid_bind) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/绑定UID 原神 100123456")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(uid_bind)
        ctx.should_call_send(event, "已绑定原神 UID：100123456", result=None, bot=bot)
        ctx.should_finished(uid_bind)

    assert await repository.get_uid("10001", "genshin") == "100123456"


async def test_bind_uid_rejects_empty_argument(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import BIND_USAGE, uid_bind

    async with app.test_matcher(uid_bind) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/绑定UID")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(uid_bind)
        ctx.should_call_send(event, BIND_USAGE, result=None, bot=bot)
        ctx.should_finished(uid_bind)

    assert await repository.get_all("10001") == {}


async def test_bind_uid_rejects_invalid_uid(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import uid_bind

    async with app.test_matcher(uid_bind) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/绑定UID 星布谷地 abc")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(uid_bind)
        ctx.should_call_send(event, "UID 必须是 5～20 位半角数字。", result=None, bot=bot)
        ctx.should_finished(uid_bind)

    assert await repository.get_all("10001") == {}


async def test_private_query_uid(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import uid_query

    await repository.set_uid("10001", "starrail", "101234567")
    async with app.test_matcher(uid_query) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_private_event("/游戏UID 星铁")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(uid_query)
        ctx.should_call_send(
            event,
            "你的 UID：\n崩坏：星穹铁道：101234567",
            result=None,
            bot=bot,
        )
        ctx.should_finished(uid_query)


async def test_delete_uid(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import uid_delete

    await repository.set_uid("10001", "zzz", "100987654")
    async with app.test_matcher(uid_delete) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/删除UID 绝区零")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(uid_delete)
        ctx.should_call_send(event, "已删除绝区零 UID。", result=None, bot=bot)
        ctx.should_finished(uid_delete)

    assert await repository.get_uid("10001", "zzz") is None


async def test_clear_one_uid(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import uid_clear

    await repository.set_uid("10001", "genshin", "100123456")
    await repository.set_uid("10001", "starrail", "101234567")
    async with app.test_matcher(uid_clear) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/清空UID 原神")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(uid_clear)
        ctx.should_call_send(event, "已清空你的原神 UID。", result=None, bot=bot)
        ctx.should_finished(uid_clear)

    assert await repository.get_all("10001") == {"starrail": "101234567"}


async def test_clear_all_uids_only_affects_current_user(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import uid_clear

    await repository.set_uid("10001", "genshin", "100123456")
    await repository.set_uid("10001", "zzz", "100987654")
    await repository.set_uid("10002", "genshin", "200123456")
    async with app.test_matcher(uid_clear) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/清空UID")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(uid_clear)
        ctx.should_call_send(event, "已一键清空你的全部游戏 UID（共 2 项）。", result=None, bot=bot)
        ctx.should_finished(uid_clear)

    assert await repository.get_all("10001") == {}
    assert await repository.get_all("10002") == {"genshin": "200123456"}


async def test_bind_help(app: App) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import BIND_HELP_TEXT, bind_help

    async with app.test_matcher(bind_help) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/绑定帮助")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(bind_help)
        ctx.should_call_send(event, BIND_HELP_TEXT, result=None, bot=bot)
        ctx.should_finished(bind_help)


async def test_group_uid_list_uses_group_cards(app: App, repository, monkeypatch) -> None:
    from unittest.mock import AsyncMock

    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import group_uid_list

    members = [
        {"user_id": 10001, "card": "旅行者", "nickname": "昵称一"},
        {"user_id": 10002, "card": "开拓者", "nickname": "昵称二"},
    ]
    monkeypatch.setattr(Bot, "get_group_member_list", AsyncMock(return_value=members), raising=False)
    await repository.set_uid("10001", "genshin", "100123456")
    await repository.set_uid("10002", "genshin", "100654321")

    async with app.test_matcher(group_uid_list) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/群UID 原神")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(group_uid_list)
        ctx.should_call_send(
            event,
            "本群原神 UID 列表（2人）：\n旅行者：100123456\n开拓者：100654321",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_list)


async def test_group_uid_list_splits_into_multiple_messages(app: App, repository, monkeypatch) -> None:
    from unittest.mock import AsyncMock

    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid import commands
    from nonebot_plugin_game_uid.commands import group_uid_list

    members = [{"user_id": 10000 + i, "card": f"群友{i}", "nickname": f"昵称{i}"} for i in range(1, 8)]
    monkeypatch.setattr(Bot, "get_group_member_list", AsyncMock(return_value=members), raising=False)
    monkeypatch.setattr(commands, "GROUP_LIST_PAGE_INTERVAL_SECONDS", 0)
    monkeypatch.setattr(
        commands,
        "get_plugin_config",
        lambda _model: SimpleNamespace(game_uid_list_max_chars=100, game_uid_list_max_messages=10),
    )
    for i in range(1, 8):
        await repository.set_uid(str(10000 + i), "genshin", "100123456")

    async with app.test_matcher(group_uid_list) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/群UID 原神")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(group_uid_list)
        ctx.should_call_send(
            event,
            "本群原神 UID 列表（7人）：\n"
            "群友1：100123456\n群友2：100123456\n群友3：100123456\n群友4：100123456\n群友5：100123456\n"
            "群友6：100123456",
            result=None,
            bot=bot,
        )
        ctx.should_call_send(
            event,
            "本群原神 UID 列表（续）：\n群友7：100123456",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_list)


async def test_set_reminder_as_superuser(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import reminder_set

    async with app.test_matcher(reminder_set) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/设置UID提醒 6小时 原神")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(reminder_set)
        ctx.should_call_send(
            event,
            "已设置原神 UID 定时提醒，每 6小时发送一次。\n"
            "提醒内容：\n"
            "想查看本群群友的原神 UID 并添加游戏好友？\n"
            "发送 /群UID 原神，即可查看群友主动绑定的 UID（群名片：UID）。\n\n"
            "全部命令：\n"
            "/绑定UID <游戏> <UID> — 绑定或更新自己的 UID\n"
            "/游戏UID [游戏] [@群友] — 查询自己或群友的 UID\n"
            "/删除UID <游戏> — 删除自己的指定游戏 UID\n"
            "/清空UID [游戏] — 清空自己的指定游戏或全部 UID\n"
            "/绑定帮助 — 查看 UID 绑定说明和示例\n"
            "/群UID <游戏> — 查看本群“群名片：UID”列表\n"
            "/设置UID提醒 <间隔> <游戏> — SUPERUSER 开启或更新定时提醒\n"
            "/关闭UID提醒 — SUPERUSER 关闭定时提醒\n"
            "/UID提醒状态 — 查看本群提醒设置\n"
            "/UID帮助 — 查看完整帮助",
            result=None,
            bot=bot,
        )
        ctx.should_finished(reminder_set)

    reminder = await repository.get_reminder("20001")
    assert reminder is not None
    assert reminder.game == "genshin"
    assert reminder.interval_minutes == 360


async def test_set_reminder_rejects_non_superuser_admin(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import reminder_set

    async with app.test_matcher(reminder_set) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/设置UID提醒 6小时 原神", role="admin", user_id=10002)
        ctx.receive_event(bot, event)
        ctx.should_not_pass_permission(reminder_set)
    assert await repository.get_reminder("20001") is None


async def test_query_mentioned_user(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot, Message, MessageSegment

    from nonebot_plugin_game_uid.commands import uid_query

    await repository.set_uid("10002", "starrail", "200123456")
    async with app.test_matcher(uid_query) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event(
            Message([MessageSegment.text("/游戏UID 星铁 "), MessageSegment.at("10002")])
        )
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(uid_query)
        ctx.should_call_send(
            event,
            Message(
                [
                    MessageSegment.at("10002"),
                    MessageSegment.text(" 的 UID：\n崩坏：星穹铁道：200123456"),
                ]
            ),
            result=None,
            bot=bot,
        )
        ctx.should_finished(uid_query)


async def test_query_all_uids_without_argument(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import uid_query

    await repository.set_uid("10001", "genshin", "100123456")
    await repository.set_uid("10001", "zzz", "100987654")
    async with app.test_matcher(uid_query) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/游戏UID")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(uid_query)
        ctx.should_call_send(
            event,
            "你的 UID：\n原神：100123456\n绝区零：100987654",
            result=None,
            bot=bot,
        )
        ctx.should_finished(uid_query)


async def test_reminder_status_shows_settings(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import reminder_status

    await repository.set_reminder("20001", "10000", "genshin", 60, now=1000)
    async with app.test_matcher(reminder_status) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/UID提醒状态")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(reminder_status)
        ctx.should_call_send(
            event,
            "本群 UID 提醒：已开启\n游戏：原神\n间隔：1小时",
            result=None,
            bot=bot,
        )
        ctx.should_finished(reminder_status)


async def test_reminder_status_without_settings(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import reminder_status

    async with app.test_matcher(reminder_status) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/UID提醒状态")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(reminder_status)
        ctx.should_call_send(event, "本群尚未开启 UID 定时提醒。", result=None, bot=bot)
        ctx.should_finished(reminder_status)


async def test_reminder_status_tolerates_removed_game(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import reminder_status

    await repository.set_reminder("20001", "10000", "removed_game", 60, now=1000)
    async with app.test_matcher(reminder_status) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/UID提醒状态")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(reminder_status)
        ctx.should_call_send(
            event,
            "本群 UID 提醒：已开启\n游戏：removed_game\n间隔：1小时",
            result=None,
            bot=bot,
        )
        ctx.should_finished(reminder_status)


async def test_reminder_status_reports_failures(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import reminder_status

    await repository.set_reminder("20001", "10000", "genshin", 60, now=1000)
    await repository.update_reminder_attempt("20001", next_run_at=5000, retry_count=3)
    async with app.test_matcher(reminder_status) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/UID提醒状态")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(reminder_status)
        ctx.should_call_send(
            event,
            "本群 UID 提醒：已开启\n游戏：原神\n间隔：1小时\n"
            "最近发送失败 3 次，将自动重试。",
            result=None,
            bot=bot,
        )
        ctx.should_finished(reminder_status)


async def test_reminder_close(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import reminder_close

    await repository.set_reminder("20001", "10000", "genshin", 60, now=1000)
    async with app.test_matcher(reminder_close) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/关闭UID提醒")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(reminder_close)
        ctx.should_call_send(event, "已关闭本群 UID 定时提醒。", result=None, bot=bot)
        ctx.should_finished(reminder_close)

    assert await repository.get_reminder("20001") is None

    async with app.test_matcher(reminder_close) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/关闭UID提醒")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(reminder_close)
        ctx.should_call_send(event, "本群尚未开启 UID 定时提醒。", result=None, bot=bot)
        ctx.should_finished(reminder_close)


async def test_group_commands_reject_private_chat(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import group_uid_list, reminder_close, reminder_set, reminder_status

    for matcher, message in (
        (group_uid_list, "/群UID 原神"),
        (reminder_set, "/设置UID提醒 6小时 原神"),
        (reminder_close, "/关闭UID提醒"),
        (reminder_status, "/UID提醒状态"),
    ):
        async with app.test_matcher(matcher) as ctx:
            bot = ctx.create_bot(base=Bot, self_id="10000")
            event = make_private_event(message)
            ctx.receive_event(bot, event)
            ctx.should_pass_rule(matcher)
            ctx.should_call_send(event, "该命令只能在群聊中使用。", result=None, bot=bot)
            ctx.should_finished(matcher)


async def test_group_uid_list_rate_limited(app: App, repository, monkeypatch) -> None:
    from unittest.mock import AsyncMock

    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid import commands
    from nonebot_plugin_game_uid.commands import group_uid_list

    monkeypatch.setattr(commands, "time", SimpleNamespace(monotonic=lambda: 1000.0))
    members = [{"user_id": 10001, "card": "旅行者", "nickname": "昵称一"}]
    monkeypatch.setattr(Bot, "get_group_member_list", AsyncMock(return_value=members), raising=False)
    await repository.set_uid("10001", "genshin", "100123456")

    async with app.test_matcher(group_uid_list) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/群UID 原神")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(group_uid_list)
        ctx.should_call_send(
            event,
            "本群原神 UID 列表（1人）：\n旅行者：100123456",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_list)

    async with app.test_matcher(group_uid_list) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/群UID 原神")
        ctx.receive_event(bot, event)
        ctx.should_pass_rule(group_uid_list)
        ctx.should_call_send(event, "查询太频繁，请 10 秒后再试。", result=None, bot=bot)
        ctx.should_finished(group_uid_list)


def test_group_list_cooldown_remaining() -> None:
    from nonebot_plugin_game_uid import commands

    assert commands.group_list_cooldown_remaining("20001") == 0

    commands._group_list_cooldowns["20001"] = time.monotonic()
    remaining = commands.group_list_cooldown_remaining("20001")
    assert 1 <= remaining <= commands.GROUP_LIST_COOLDOWN_SECONDS

    commands._group_list_cooldowns["20001"] = time.monotonic() - commands.GROUP_LIST_COOLDOWN_SECONDS - 1
    assert commands.group_list_cooldown_remaining("20001") == 0


def _members(*users):
    return [{"user_id": uid, "card": f"群名片{uid}", "nickname": f"昵称{uid}"} for uid in users]


async def test_group_clear_requires_confirmation(app: App, repository, monkeypatch) -> None:
    from unittest.mock import AsyncMock

    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import group_uid_clear

    members = _members(10001, 10002, 10003)
    monkeypatch.setattr(Bot, "get_group_member_list", AsyncMock(return_value=members), raising=False)
    await repository.set_uid("10001", "starry", "100123456")
    await repository.set_uid("10002", "starry", "100654321")
    await repository.set_uid("10003", "genshin", "100987654")

    async with app.test_matcher(group_uid_clear) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/清空群UID 星布谷地")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(group_uid_clear)
        ctx.should_call_send(
            event,
            "将清空本群 2 位成员绑定的星布谷地 UID（会同时影响他们在其他群的展示）。\n"
            "60 秒内发送 /确认清空群UID 确认，忽略本条消息即取消。",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_clear)

    # 未确认前不能删除
    assert await repository.get_uid("10001", "starry") == "100123456"
    assert await repository.get_uid("10002", "starry") == "100654321"


async def test_group_clear_confirmed(app: App, repository, monkeypatch) -> None:
    from unittest.mock import AsyncMock

    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import group_uid_clear, group_uid_clear_confirm

    members = _members(10001, 10002, 10003)
    monkeypatch.setattr(Bot, "get_group_member_list", AsyncMock(return_value=members), raising=False)
    await repository.set_uid("10001", "starry", "100123456")
    await repository.set_uid("10002", "starry", "100654321")
    await repository.set_uid("10003", "genshin", "100987654")

    async with app.test_matcher(group_uid_clear) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/清空群UID 星布谷地")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(group_uid_clear)
        ctx.should_call_send(
            event,
            "将清空本群 2 位成员绑定的星布谷地 UID（会同时影响他们在其他群的展示）。\n"
            "60 秒内发送 /确认清空群UID 确认，忽略本条消息即取消。",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_clear)

    async with app.test_matcher(group_uid_clear_confirm) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/确认清空群UID")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(group_uid_clear_confirm)
        ctx.should_call_send(event, "已清空本群 2 位成员的星布谷地 UID。", result=None, bot=bot)
        ctx.should_finished(group_uid_clear_confirm)

    assert await repository.get_all("10001") == {}
    assert await repository.get_all("10002") == {}
    # 其他游戏不受影响
    assert await repository.get_all("10003") == {"genshin": "100987654"}


async def test_group_clear_confirmation_times_out(app: App, repository, monkeypatch) -> None:
    from unittest.mock import AsyncMock

    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid import commands
    from nonebot_plugin_game_uid.commands import group_uid_clear, group_uid_clear_confirm

    clock = [1000.0]
    monkeypatch.setattr(commands, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    members = _members(10001)
    monkeypatch.setattr(Bot, "get_group_member_list", AsyncMock(return_value=members), raising=False)
    await repository.set_uid("10001", "starry", "100123456")

    async with app.test_matcher(group_uid_clear) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/清空群UID 星布谷地")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(group_uid_clear)
        ctx.should_call_send(
            event,
            "将清空本群 1 位成员绑定的星布谷地 UID（会同时影响他们在其他群的展示）。\n"
            "60 秒内发送 /确认清空群UID 确认，忽略本条消息即取消。",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_clear)

    clock[0] += commands.GROUP_CLEAR_CONFIRM_TIMEOUT_SECONDS + 1

    async with app.test_matcher(group_uid_clear_confirm) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/确认清空群UID")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(group_uid_clear_confirm)
        ctx.should_call_send(
            event,
            "确认已超时（60 秒），请重新发送 /清空群UID <游戏>。",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_clear_confirm)

    assert await repository.get_uid("10001", "starry") == "100123456"


async def test_group_clear_confirmation_requires_matching_game(app: App, repository, monkeypatch) -> None:
    from unittest.mock import AsyncMock

    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import group_uid_clear, group_uid_clear_confirm

    members = _members(10001)
    monkeypatch.setattr(Bot, "get_group_member_list", AsyncMock(return_value=members), raising=False)
    await repository.set_uid("10001", "starry", "100123456")

    async with app.test_matcher(group_uid_clear) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/清空群UID 星布谷地")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(group_uid_clear)
        ctx.should_call_send(
            event,
            "将清空本群 1 位成员绑定的星布谷地 UID（会同时影响他们在其他群的展示）。\n"
            "60 秒内发送 /确认清空群UID 确认，忽略本条消息即取消。",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_clear)

    async with app.test_matcher(group_uid_clear_confirm) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/确认清空群UID 原神")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(group_uid_clear_confirm)
        ctx.should_call_send(
            event,
            "待确认的是星布谷地，请发送 /确认清空群UID 或 /确认清空群UID 星布谷地。",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_clear_confirm)

    # 游戏不匹配时保留待确认状态，用户可以用正确的游戏重试
    assert await repository.get_uid("10001", "starry") == "100123456"

    async with app.test_matcher(group_uid_clear_confirm) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/确认清空群UID 星布谷地")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(group_uid_clear_confirm)
        ctx.should_call_send(event, "已清空本群 1 位成员的星布谷地 UID。", result=None, bot=bot)
        ctx.should_finished(group_uid_clear_confirm)

    assert await repository.get_uid("10001", "starry") is None


async def test_group_clear_without_pending_confirmation(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import group_uid_clear_confirm

    async with app.test_matcher(group_uid_clear_confirm) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/确认清空群UID")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(group_uid_clear_confirm)
        ctx.should_call_send(
            event,
            "没有待确认的清空操作，请先发送 /清空群UID <游戏>。",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_clear_confirm)


async def test_group_clear_requires_superuser(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import group_uid_clear, group_uid_clear_confirm

    for matcher, message in (
        (group_uid_clear, "/清空群UID 星布谷地"),
        (group_uid_clear_confirm, "/确认清空群UID"),
    ):
        async with app.test_matcher(matcher) as ctx:
            bot = ctx.create_bot(base=Bot, self_id="10000")
            event = make_group_event(message, role="admin", user_id=10002)
            ctx.receive_event(bot, event)
            ctx.should_not_pass_permission(matcher)


async def test_group_clear_rejects_private_chat(app: App, repository) -> None:
    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import group_uid_clear, group_uid_clear_confirm

    for matcher, message in (
        (group_uid_clear, "/清空群UID 星布谷地"),
        (group_uid_clear_confirm, "/确认清空群UID"),
    ):
        async with app.test_matcher(matcher) as ctx:
            bot = ctx.create_bot(base=Bot, self_id="10000")
            event = make_private_event(message)
            ctx.receive_event(bot, event)
            ctx.should_pass_rule(matcher)
            ctx.should_call_send(event, "该命令只能在群聊中使用。", result=None, bot=bot)
            ctx.should_finished(matcher)


async def test_group_clear_reports_empty_group(app: App, repository, monkeypatch) -> None:
    from unittest.mock import AsyncMock

    from nonebot.adapters.onebot.v11 import Bot

    from nonebot_plugin_game_uid.commands import group_uid_clear

    monkeypatch.setattr(Bot, "get_group_member_list", AsyncMock(return_value=_members(10001)), raising=False)

    async with app.test_matcher(group_uid_clear) as ctx:
        bot = ctx.create_bot(base=Bot, self_id="10000")
        event = make_group_event("/清空群UID 原神")
        ctx.receive_event(bot, event)
        ctx.should_pass_permission(group_uid_clear)
        ctx.should_call_send(
            event,
            "本群还没有群友绑定原神 UID。",
            result=None,
            bot=bot,
        )
        ctx.should_finished(group_uid_clear)
