from pathlib import Path
from unittest.mock import AsyncMock

import pytest


@pytest.fixture
def repository(tmp_path: Path, monkeypatch):
    from nonebot_plugin_game_uid import commands
    from nonebot_plugin_game_uid.repository import UIDRepository

    instance = UIDRepository(tmp_path / "uid.db")
    monkeypatch.setattr(commands, "get_repository", lambda: instance)
    return instance


@pytest.mark.parametrize(
    ("value", "minutes"),
    [("10分钟", 10), ("30分", 30), ("6小时", 360), ("2时", 120), ("1天", 1440)],
)
def test_parse_duration(value: str, minutes: int) -> None:
    from nonebot_plugin_game_uid.reminders import parse_duration

    assert parse_duration(value) == minutes


@pytest.mark.parametrize("value", ["9分钟", "31天", "6", "六小时", "0天", ""])
def test_parse_duration_rejects_invalid_value(value: str) -> None:
    from nonebot_plugin_game_uid.reminders import parse_duration

    assert parse_duration(value) is None


def test_build_reminder_message_contains_list_command() -> None:
    from nonebot_plugin_game_uid.reminders import build_reminder_message

    assert build_reminder_message("genshin") == (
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
        "/UID帮助 — 查看完整帮助"
    )


async def test_dispatch_due_reminders(repository, monkeypatch) -> None:
    from nonebot_plugin_game_uid import reminders

    bot = AsyncMock()
    await repository.set_reminder("20001", "10000", "starry", 10, now=1000)
    monkeypatch.setattr(reminders, "get_bots", lambda: {"10000": bot})

    assert await reminders.dispatch_due_reminders(now=1599) == 0
    assert await reminders.dispatch_due_reminders(now=1600) == 1
    bot.call_api.assert_awaited_once_with(
        "send_group_msg",
        group_id=20001,
        message=(
            "想查看本群群友的星布谷地 UID 并添加游戏好友？\n"
            "发送 /群UID 星布谷地，即可查看群友主动绑定的 UID（群名片：UID）。\n\n"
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
            "/UID帮助 — 查看完整帮助"
        ),
    )
    assert await reminders.dispatch_due_reminders(now=1601) == 0


def test_retry_delay_minutes() -> None:
    from nonebot_plugin_game_uid.reminders import retry_delay_minutes

    assert retry_delay_minutes(10, 1) == 2
    assert retry_delay_minutes(10, 2) == 4
    assert retry_delay_minutes(10, 3) == 8
    assert retry_delay_minutes(10, 4) == 10
    assert retry_delay_minutes(60, 6) == 60
    assert retry_delay_minutes(10, 100) == 10


def test_build_reminder_message_tolerates_removed_game() -> None:
    from nonebot_plugin_game_uid.reminders import build_reminder_message

    message = build_reminder_message("removed_game")

    assert "removed_game" in message
    assert "/群UID removed_game" in message


async def test_dispatch_offline_bot_backs_off(repository, monkeypatch) -> None:
    from nonebot_plugin_game_uid import reminders

    monkeypatch.setattr(reminders, "get_bots", lambda: {})
    await repository.set_reminder("20001", "99999", "genshin", 10, now=1000)

    assert await reminders.dispatch_due_reminders(now=5000) == 0
    reminder = await repository.get_reminder("20001")
    assert reminder is not None
    assert reminder.retry_count == 1
    assert reminder.next_run_at == 5000 + 2 * 60

    # 退避期间不再每一分钟重试
    assert await reminders.dispatch_due_reminders(now=5000 + 60) == 0


async def test_dispatch_backoff_then_falls_back_to_interval(repository, monkeypatch) -> None:
    from nonebot_plugin_game_uid import reminders

    bot = AsyncMock()
    bot.call_api.side_effect = RuntimeError("bot was kicked")
    monkeypatch.setattr(reminders, "get_bots", lambda: {"10000": bot})
    await repository.set_reminder("20001", "10000", "genshin", 10, now=1000)

    now = 5000.0
    delays: list[int] = []
    for _ in range(reminders.MAX_REMINDER_RETRIES + 1):
        assert await reminders.dispatch_due_reminders(now=now) == 0
        reminder = await repository.get_reminder("20001")
        assert reminder is not None
        delays.append(int((reminder.next_run_at - now) // 60))
        now = reminder.next_run_at

    assert delays == [2, 4, 8, 10, 10, 10]
    reminder = await repository.get_reminder("20001")
    assert reminder is not None
    assert reminder.retry_count == reminders.MAX_REMINDER_RETRIES


async def test_dispatch_tolerates_removed_game(repository, monkeypatch) -> None:
    from nonebot_plugin_game_uid import reminders

    bot = AsyncMock()
    monkeypatch.setattr(reminders, "get_bots", lambda: {"10000": bot})
    await repository.set_reminder("20001", "10000", "removed_game", 60, now=1000)

    assert await reminders.dispatch_due_reminders(now=1000 + 60 * 60) == 1
    message = bot.call_api.await_args.kwargs["message"]
    assert "removed_game" in message


async def test_dispatch_uses_normal_interval_after_backoff(repository, monkeypatch) -> None:
    from nonebot_plugin_game_uid import reminders

    bot = AsyncMock()
    bot.call_api.side_effect = RuntimeError("bot was kicked")
    monkeypatch.setattr(reminders, "get_bots", lambda: {"10000": bot})
    await repository.set_reminder("20001", "10000", "genshin", 60, now=1000)

    now = 5000.0
    delays: list[int] = []
    for _ in range(reminders.MAX_REMINDER_RETRIES + 2):
        assert await reminders.dispatch_due_reminders(now=now) == 0
        reminder = await repository.get_reminder("20001")
        assert reminder is not None
        delays.append(int((reminder.next_run_at - now) // 60))
        now = reminder.next_run_at

    assert delays == [2, 4, 8, 16, 32, 60, 60]


async def test_dispatch_success_resets_failures(repository, monkeypatch) -> None:
    from nonebot_plugin_game_uid import reminders

    bot = AsyncMock()
    monkeypatch.setattr(reminders, "get_bots", lambda: {"10000": bot})
    await repository.set_reminder("20001", "10000", "genshin", 60, now=1000)
    await repository.update_reminder_attempt("20001", next_run_at=5000, retry_count=3)

    assert await reminders.dispatch_due_reminders(now=5000) == 1
    reminder = await repository.get_reminder("20001")
    assert reminder is not None
    assert reminder.retry_count == 0
    assert reminder.next_run_at == 5000 + 60 * 60
