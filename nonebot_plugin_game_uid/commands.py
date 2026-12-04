from __future__ import annotations

import asyncio
import math
import time
from pathlib import Path
from typing import Optional

import nonebot_plugin_localstore as localstore
from nonebot import get_plugin_config, logger, on_command
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, Message, MessageEvent, MessageSegment
from nonebot.params import CommandArg
from nonebot.permission import SUPERUSER

from .config import Config
from .games import GAME_BY_KEY, GAMES, Game, resolve_game, validate_uid
from .reminders import build_reminder_message, format_duration, parse_duration
from .repository import UIDRepository

BIND_USAGE = "用法：/绑定UID <游戏> <UID>\n例如：/绑定UID 原神 100123456"
QUERY_USAGE = "用法：/游戏UID [游戏] [@群友]\n例如：/游戏UID 星铁 @某位群友"
DELETE_USAGE = "用法：/删除UID <游戏>\n例如：/删除UID 绝区零"
CLEAR_USAGE = "用法：/清空UID [游戏]\n不填游戏时清空自己的全部 UID\n例如：/清空UID 或 /清空UID 原神"
GROUP_LIST_USAGE = "用法：/群UID <游戏>\n例如：/群UID 星布谷地"
GROUP_CLEAR_USAGE = (
    "用法：/清空群UID <游戏>\n"
    "例如：/清空群UID 星布谷地\n"
    "仅 SUPERUSER 可用，发送后需在 60 秒内发送 /确认清空群UID 确认"
)
REMINDER_USAGE = "用法：/设置UID提醒 <间隔> <游戏>\n例如：/设置UID提醒 6小时 原神\n间隔范围：10分钟～30天"
GROUP_LIST_MAX_CHARS = 1500
GROUP_LIST_MAX_MESSAGES = 10
GROUP_LIST_PAGE_INTERVAL_SECONDS = 0.5
GROUP_LIST_COOLDOWN_SECONDS = 10
GROUP_CLEAR_COOLDOWN_SECONDS = 10
GROUP_CLEAR_CONFIRM_TIMEOUT_SECONDS = 60
BIND_HELP_TEXT = (
    "UID 绑定帮助\n"
    "绑定：/绑定UID <游戏> <UID>\n"
    "示例：/绑定UID 原神 100123456\n"
    "查询：/游戏UID [游戏] [@群友]\n"
    "删除指定游戏：/删除UID <游戏>\n"
    "清空指定游戏：/清空UID <游戏>\n"
    "清空全部：/清空UID\n"
    "支持游戏：星布谷地、原神、星铁、绝区零\n"
    "UID 必须是 5～20 位半角数字。"
)

uid_bind = on_command(
    "绑定UID",
    aliases={"绑定uid", "绑定游戏UID", "绑定游戏uid"},
    priority=10,
    block=True,
)
uid_query = on_command(
    "游戏UID",
    aliases={"游戏uid", "UID", "uid", "我的UID", "我的uid"},
    priority=10,
    block=True,
)
uid_delete = on_command(
    "删除UID",
    aliases={"删除uid", "解绑UID", "解绑uid"},
    priority=10,
    block=True,
)
uid_clear = on_command(
    "清空UID",
    aliases={"清空uid", "清除UID", "清除uid", "一键清除UID", "一键清除uid", "一件清除UID", "一件清除uid"},
    priority=10,
    block=True,
)
group_uid_clear = on_command(
    "清空群UID",
    aliases={"清空群uid", "清除群UID", "清除群uid", "清空群友UID", "清空群友uid"},
    permission=SUPERUSER,
    priority=10,
    block=True,
)
group_uid_clear_confirm = on_command(
    "确认清空群UID",
    aliases={"确认清空群uid", "确认清除群UID", "确认清除群uid"},
    permission=SUPERUSER,
    priority=10,
    block=True,
)
bind_help = on_command(
    "绑定帮助",
    aliases={"绑定UID帮助", "绑定uid帮助"},
    priority=10,
    block=True,
)
uid_help = on_command(
    "UID帮助",
    aliases={"uid帮助", "游戏UID帮助", "游戏uid帮助"},
    priority=10,
    block=True,
)
group_uid_list = on_command(
    "群UID",
    aliases={"群uid", "群友UID", "群友uid", "UID列表", "uid列表"},
    priority=10,
    block=True,
)
reminder_set = on_command(
    "设置UID提醒",
    aliases={"设置uid提醒"},
    permission=SUPERUSER,
    priority=10,
    block=True,
)
reminder_close = on_command(
    "关闭UID提醒",
    aliases={"关闭uid提醒"},
    permission=SUPERUSER,
    priority=10,
    block=True,
)
reminder_status = on_command(
    "UID提醒状态",
    aliases={"uid提醒状态"},
    priority=10,
    block=True,
)

_repository: Optional[UIDRepository] = None
_group_list_cooldowns: dict[str, float] = {}
_group_clear_cooldowns: dict[str, float] = {}
# (group_id, user_id) -> (game_key, 过期的 monotonic 时间)
_pending_group_clears: dict[tuple[str, str], tuple[str, float]] = {}


def get_repository() -> UIDRepository:
    global _repository

    if _repository is None:
        configured_path = get_plugin_config(Config).game_uid_db_path
        path = Path(configured_path).expanduser() if configured_path else localstore.get_plugin_data_file("uid.db")
        _repository = UIDRepository(path)
    return _repository


def _cooldown_remaining(store: dict[str, float], key: str, seconds: int) -> int:
    """返回剩余冷却秒数，0 表示可以立即使用。"""

    last_used = store.get(key)
    if last_used is None:
        return 0
    remaining = seconds - (time.monotonic() - last_used)
    if remaining <= 0:
        return 0
    return math.ceil(remaining)


def group_list_cooldown_remaining(group_id: str) -> int:
    """返回本群 `/群UID` 的剩余冷却秒数。"""

    return _cooldown_remaining(_group_list_cooldowns, group_id, GROUP_LIST_COOLDOWN_SECONDS)


async def fetch_group_members(bot: Bot, group_id: int) -> Optional[list[dict]]:
    """获取群成员列表，失败时记录日志并返回 None。"""

    try:
        return await bot.get_group_member_list(group_id=group_id)
    except Exception as error:
        logger.warning(f"[game_uid] 获取群 {group_id} 成员列表失败：{error}")
        return None


def get_mentioned_user(message: Message) -> Optional[str]:
    """提取消息中的第一个 QQ @，忽略 @全体成员。"""

    for segment in message:
        if segment.type == "at":
            qq = str(segment.data.get("qq", ""))
            if qq and qq != "all":
                return qq
    return None


def parse_game_argument(text: str) -> tuple[Optional[Game], Optional[str]]:
    """解析可选的单个游戏参数，并返回面向用户的错误。"""

    parts = text.split()
    if not parts:
        return None, None
    if len(parts) > 1:
        return None, QUERY_USAGE
    game = resolve_game(parts[0])
    if game is None:
        return None, f"不支持游戏“{parts[0]}”。\n支持：星布谷地、原神、星铁、绝区零"
    return game, None


def format_bindings(bindings: dict[str, str], game: Optional[Game] = None) -> str:
    if game is not None:
        uid = bindings.get(game.key)
        return f"{game.name}：{uid}" if uid else f"尚未绑定{game.name} UID。"

    lines = [f"{item.name}：{bindings[item.key]}" for item in GAMES if item.key in bindings]
    return "\n".join(lines) if lines else "尚未绑定任何游戏 UID。"


def split_group_uid_list(
    game: Game,
    members: list[dict],
    bindings: dict[str, str],
    *,
    max_chars: int = GROUP_LIST_MAX_CHARS,
    max_messages: int = GROUP_LIST_MAX_MESSAGES,
) -> list[str]:
    """按“群名片：UID”整理列表，并按单条消息的字符上限拆成多条消息。"""

    lines: list[str] = []
    for member in members:
        user_id = str(member.get("user_id", ""))
        uid = bindings.get(user_id)
        if uid is None:
            continue
        group_card = str(member.get("card") or member.get("nickname") or user_id)
        lines.append(f"{group_card}：{uid}")

    if not lines:
        return [f"本群还没有群友绑定{game.name} UID。"]

    total = len(lines)
    first_header = f"本群{game.name} UID 列表（{total}人）："
    rest_header = f"本群{game.name} UID 列表（续）："
    max_chars = max(1, max_chars)
    max_messages = max(1, max_messages)

    pages: list[list[str]] = []
    current: list[str] = []
    used_chars = len(first_header)
    for line in lines:
        cost = len(line) + 1
        # 至少保留一行，避免超长群名片把整条消息吞掉
        if current and used_chars + cost > max_chars:
            pages.append(current)
            current = []
            used_chars = len(rest_header)
        current.append(line)
        used_chars += cost
    pages.append(current)

    if len(pages) > max_messages:
        pages = pages[:max_messages]
        shown = sum(len(page) for page in pages)
        pages[-1].append(f"……另有 {total - shown} 人未显示，请调大 game_uid_list_max_messages 配置。")

    messages: list[str] = []
    for index, page in enumerate(pages):
        header = first_header if index == 0 else rest_header
        messages.append("\n".join([header, *page]))
    return messages


@uid_bind.handle()
async def handle_bind(event: MessageEvent, args: Message = CommandArg()) -> None:
    parts = args.extract_plain_text().strip().split()
    if len(parts) != 2:
        await uid_bind.finish(BIND_USAGE)

    game = resolve_game(parts[0])
    if game is None:
        await uid_bind.finish(f"不支持游戏“{parts[0]}”。\n支持：星布谷地、原神、星铁、绝区零")

    uid = validate_uid(parts[1])
    if uid is None:
        await uid_bind.finish("UID 必须是 5～20 位半角数字。")

    replaced = await get_repository().set_uid(event.get_user_id(), game.key, uid)
    action = "更新" if replaced else "绑定"
    await uid_bind.finish(f"已{action}{game.name} UID：{uid}")


@uid_query.handle()
async def handle_query(event: MessageEvent, args: Message = CommandArg()) -> None:
    game, error = parse_game_argument(args.extract_plain_text().strip())
    if error:
        await uid_query.finish(error)

    current_user = event.get_user_id()
    target_user = get_mentioned_user(args) or current_user
    bindings = await get_repository().get_all(target_user)
    result = format_bindings(bindings, game)

    if target_user == current_user:
        await uid_query.finish(f"你的 UID：\n{result}")

    message = Message([MessageSegment.at(target_user), MessageSegment.text(f" 的 UID：\n{result}")])
    await uid_query.finish(message)


@uid_delete.handle()
async def handle_delete(event: MessageEvent, args: Message = CommandArg()) -> None:
    parts = args.extract_plain_text().strip().split()
    if len(parts) != 1:
        await uid_delete.finish(DELETE_USAGE)

    game = resolve_game(parts[0])
    if game is None:
        await uid_delete.finish(f"不支持游戏“{parts[0]}”。\n支持：星布谷地、原神、星铁、绝区零")

    deleted = await get_repository().delete_uid(event.get_user_id(), game.key)
    if not deleted:
        await uid_delete.finish(f"你还没有绑定{game.name} UID。")
    await uid_delete.finish(f"已删除{game.name} UID。")


@uid_clear.handle()
async def handle_clear(event: MessageEvent, args: Message = CommandArg()) -> None:
    parts = args.extract_plain_text().strip().split()
    if len(parts) > 1:
        await uid_clear.finish(CLEAR_USAGE)

    repository = get_repository()
    user_id = event.get_user_id()
    if parts:
        game = resolve_game(parts[0])
        if game is None:
            await uid_clear.finish(f"不支持游戏“{parts[0]}”。\n支持：星布谷地、原神、星铁、绝区零")
        deleted = await repository.delete_uid(user_id, game.key)
        if not deleted:
            await uid_clear.finish(f"你还没有绑定{game.name} UID。")
        await uid_clear.finish(f"已清空你的{game.name} UID。")

    deleted_count = await repository.delete_all_uids(user_id)
    if deleted_count == 0:
        await uid_clear.finish("你还没有绑定任何游戏 UID。")
    await uid_clear.finish(f"已一键清空你的全部游戏 UID（共 {deleted_count} 项）。")


async def _group_member_ids(bot: Bot, group_id: int) -> Optional[list[str]]:
    members = await fetch_group_members(bot, group_id)
    if members is None:
        return None
    return [str(member.get("user_id", "")) for member in members]


@group_uid_clear.handle()
async def handle_group_uid_clear(bot: Bot, event: MessageEvent, args: Message = CommandArg()) -> None:
    if not isinstance(event, GroupMessageEvent):
        await group_uid_clear.finish("该命令只能在群聊中使用。")

    parts = args.extract_plain_text().strip().split()
    if len(parts) != 1:
        await group_uid_clear.finish(GROUP_CLEAR_USAGE)
    game = resolve_game(parts[0])
    if game is None:
        await group_uid_clear.finish(f"不支持游戏“{parts[0]}”。\n支持：星布谷地、原神、星铁、绝区零")

    group_id = str(event.group_id)
    remaining = _cooldown_remaining(_group_clear_cooldowns, group_id, GROUP_CLEAR_COOLDOWN_SECONDS)
    if remaining:
        await group_uid_clear.finish(f"操作太频繁，请 {remaining} 秒后再试。")
    _group_clear_cooldowns[group_id] = time.monotonic()

    user_ids = await _group_member_ids(bot, event.group_id)
    if user_ids is None:
        await group_uid_clear.finish("暂时无法获取本群成员列表，请稍后再试。")
    bindings = await get_repository().get_uids_for_users(user_ids, game.key)
    if not bindings:
        await group_uid_clear.finish(f"本群还没有群友绑定{game.name} UID。")

    _pending_group_clears[(group_id, event.get_user_id())] = (
        game.key,
        time.monotonic() + GROUP_CLEAR_CONFIRM_TIMEOUT_SECONDS,
    )
    await group_uid_clear.finish(
        f"将清空本群 {len(bindings)} 位成员绑定的{game.name} UID（会同时影响他们在其他群的展示）。\n"
        f"{GROUP_CLEAR_CONFIRM_TIMEOUT_SECONDS} 秒内发送 /确认清空群UID 确认，忽略本条消息即取消。"
    )


@group_uid_clear_confirm.handle()
async def handle_group_uid_clear_confirm(bot: Bot, event: MessageEvent, args: Message = CommandArg()) -> None:
    if not isinstance(event, GroupMessageEvent):
        await group_uid_clear_confirm.finish("该命令只能在群聊中使用。")

    key = (str(event.group_id), event.get_user_id())
    pending = _pending_group_clears.get(key)
    if pending is None:
        await group_uid_clear_confirm.finish("没有待确认的清空操作，请先发送 /清空群UID <游戏>。")

    game_key, expires_at = pending
    game = GAME_BY_KEY.get(game_key)
    if game is None:
        _pending_group_clears.pop(key, None)
        await group_uid_clear_confirm.finish("对应的游戏已不再支持，请重新发送 /清空群UID <游戏>。")
    if time.monotonic() > expires_at:
        _pending_group_clears.pop(key, None)
        await group_uid_clear_confirm.finish(
            f"确认已超时（{GROUP_CLEAR_CONFIRM_TIMEOUT_SECONDS} 秒），请重新发送 /清空群UID <游戏>。"
        )

    parts = args.extract_plain_text().strip().split()
    if parts:
        requested = resolve_game(parts[0])
        if requested is None or requested.key != game_key:
            await group_uid_clear_confirm.finish(
                f"待确认的是{game.name}，请发送 /确认清空群UID 或 /确认清空群UID {game.name}。"
            )

    _pending_group_clears.pop(key, None)
    user_ids = await _group_member_ids(bot, event.group_id)
    if user_ids is None:
        await group_uid_clear_confirm.finish("暂时无法获取本群成员列表，请稍后再试。")
    deleted = await get_repository().delete_uids_for_users(user_ids, game_key)
    if deleted == 0:
        await group_uid_clear_confirm.finish(f"本群已经没有任何群友绑定{game.name} UID。")
    logger.warning(
        f"[game_uid] SUPERUSER {event.get_user_id()} 清空了群 {event.group_id} 的{game.name} UID，共 {deleted} 人"
    )
    await group_uid_clear_confirm.finish(f"已清空本群 {deleted} 位成员的{game.name} UID。")


@bind_help.handle()
async def handle_bind_help() -> None:
    await bind_help.finish(BIND_HELP_TEXT)


@group_uid_list.handle()
async def handle_group_uid_list(bot: Bot, event: MessageEvent, args: Message = CommandArg()) -> None:
    if not isinstance(event, GroupMessageEvent):
        await group_uid_list.finish("该命令只能在群聊中使用。")

    parts = args.extract_plain_text().strip().split()
    if len(parts) != 1:
        await group_uid_list.finish(GROUP_LIST_USAGE)
    game = resolve_game(parts[0])
    if game is None:
        await group_uid_list.finish(f"不支持游戏“{parts[0]}”。\n支持：星布谷地、原神、星铁、绝区零")

    group_id = str(event.group_id)
    remaining = group_list_cooldown_remaining(group_id)
    if remaining:
        await group_uid_list.finish(f"查询太频繁，请 {remaining} 秒后再试。")
    _group_list_cooldowns[group_id] = time.monotonic()

    members = await fetch_group_members(bot, event.group_id)
    if members is None:
        await group_uid_list.finish("暂时无法获取本群成员列表，请稍后再试。")

    user_ids = [str(member.get("user_id", "")) for member in members]
    bindings = await get_repository().get_uids_for_users(user_ids, game.key)
    settings = get_plugin_config(Config)
    messages = split_group_uid_list(
        game,
        members,
        bindings,
        max_chars=max(1, settings.game_uid_list_max_chars),
        max_messages=max(1, settings.game_uid_list_max_messages),
    )
    for message in messages[:-1]:
        await group_uid_list.send(message)
        await asyncio.sleep(GROUP_LIST_PAGE_INTERVAL_SECONDS)
    await group_uid_list.finish(messages[-1])


@reminder_set.handle()
async def handle_reminder_set(bot: Bot, event: MessageEvent, args: Message = CommandArg()) -> None:
    if not isinstance(event, GroupMessageEvent):
        await reminder_set.finish("该命令只能在群聊中使用。")

    parts = args.extract_plain_text().strip().split()
    if len(parts) != 2:
        await reminder_set.finish(REMINDER_USAGE)
    interval_minutes = parse_duration(parts[0])
    game = resolve_game(parts[1])
    if interval_minutes is None:
        await reminder_set.finish("时间格式不正确或超出范围。\n" + REMINDER_USAGE)
    if game is None:
        await reminder_set.finish(f"不支持游戏“{parts[1]}”。\n支持：星布谷地、原神、星铁、绝区零")

    await get_repository().set_reminder(
        str(event.group_id),
        bot.self_id,
        game.key,
        interval_minutes,
    )
    await reminder_set.finish(
        f"已设置{game.name} UID 定时提醒，每 {format_duration(interval_minutes)}发送一次。\n"
        f"提醒内容：\n{build_reminder_message(game.key)}"
    )


@reminder_close.handle()
async def handle_reminder_close(event: MessageEvent) -> None:
    if not isinstance(event, GroupMessageEvent):
        await reminder_close.finish("该命令只能在群聊中使用。")
    deleted = await get_repository().delete_reminder(str(event.group_id))
    if not deleted:
        await reminder_close.finish("本群尚未开启 UID 定时提醒。")
    await reminder_close.finish("已关闭本群 UID 定时提醒。")


@reminder_status.handle()
async def handle_reminder_status(event: MessageEvent) -> None:
    if not isinstance(event, GroupMessageEvent):
        await reminder_status.finish("该命令只能在群聊中使用。")
    reminder = await get_repository().get_reminder(str(event.group_id))
    if reminder is None:
        await reminder_status.finish("本群尚未开启 UID 定时提醒。")
    game = GAME_BY_KEY.get(reminder.game)
    game_name = game.name if game else reminder.game
    lines = [
        "本群 UID 提醒：已开启",
        f"游戏：{game_name}",
        f"间隔：{format_duration(reminder.interval_minutes)}",
    ]
    if reminder.retry_count:
        lines.append(f"最近发送失败 {reminder.retry_count} 次，将自动重试。")
    await reminder_status.finish("\n".join(lines))


@uid_help.handle()
async def handle_help() -> None:
    await uid_help.finish(
        "游戏 UID 记录\n"
        "/绑定UID <游戏> <UID> — 绑定或更新自己的 UID\n"
        "/游戏UID [游戏] [@群友] — 查询 UID\n"
        "/删除UID <游戏> — 删除自己的绑定\n"
        "/清空UID [游戏] — 清空自己的指定游戏或全部 UID\n"
        "/清空群UID <游戏> — SUPERUSER 清空本群群友的指定游戏 UID（需确认）\n"
        "/绑定帮助 — 查看 UID 绑定说明和示例\n"
        "/群UID <游戏> — 按“群名片：UID”查看本群列表\n"
        "/设置UID提醒 <间隔> <游戏> — SUPERUSER 开启定时提醒\n"
        "/关闭UID提醒 — SUPERUSER 关闭定时提醒\n"
        "/UID提醒状态 — 查看本群提醒设置\n"
        "/UID帮助 — 查看帮助\n"
        "支持游戏：星布谷地、原神、星铁、绝区零"
    )
