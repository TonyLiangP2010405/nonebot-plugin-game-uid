from pathlib import Path

import pytest


@pytest.mark.asyncio
async def test_repository_crud(tmp_path: Path) -> None:
    from nonebot_plugin_game_uid.repository import UIDRepository

    repository = UIDRepository(tmp_path / "nested" / "uid.db")

    assert await repository.get_all("10001") == {}
    assert await repository.set_uid("10001", "genshin", "100123456") is False
    assert await repository.get_uid("10001", "genshin") == "100123456"
    assert await repository.get_all("10001") == {"genshin": "100123456"}

    assert await repository.set_uid("10001", "genshin", "200123456") is True
    assert await repository.get_uid("10001", "genshin") == "200123456"

    assert await repository.delete_uid("10001", "genshin") is True
    assert await repository.delete_uid("10001", "genshin") is False
    assert await repository.get_uid("10001", "genshin") is None


@pytest.mark.asyncio
async def test_repository_separates_users_and_games(tmp_path: Path) -> None:
    from nonebot_plugin_game_uid.repository import UIDRepository

    repository = UIDRepository(tmp_path / "uid.db")
    await repository.set_uid("10001", "genshin", "100123456")
    await repository.set_uid("10001", "starrail", "101234567")
    await repository.set_uid("10002", "genshin", "200123456")

    assert await repository.get_all("10001") == {
        "genshin": "100123456",
        "starrail": "101234567",
    }
    assert await repository.get_all("10002") == {"genshin": "200123456"}
    assert await repository.get_uids_for_users(["10001", "10002", "10003"], "genshin") == {
        "10001": "100123456",
        "10002": "200123456",
    }

    assert await repository.delete_all_uids("10001") == 2
    assert await repository.get_all("10001") == {}
    assert await repository.get_all("10002") == {"genshin": "200123456"}
    assert await repository.delete_all_uids("10001") == 0


@pytest.mark.asyncio
async def test_reminder_crud_and_due_time(tmp_path: Path) -> None:
    from nonebot_plugin_game_uid.repository import UIDRepository

    repository = UIDRepository(tmp_path / "uid.db")
    assert await repository.get_reminder("20001") is None

    await repository.set_reminder("20001", "10000", "genshin", 60, now=1000)
    reminder = await repository.get_reminder("20001")
    assert reminder is not None
    assert reminder.game == "genshin"
    assert reminder.interval_minutes == 60
    assert reminder.next_run_at == 4600
    assert await repository.get_due_reminders(now=4599) == []
    assert await repository.get_due_reminders(now=4600) == [reminder]

    await repository.mark_reminder_sent("20001", now=4600)
    updated = await repository.get_reminder("20001")
    assert updated is not None
    assert updated.next_run_at == 8200
    assert await repository.delete_reminder("20001") is True
    assert await repository.delete_reminder("20001") is False


@pytest.mark.asyncio
async def test_reminder_retry_attempt_and_reset(tmp_path: Path) -> None:
    from nonebot_plugin_game_uid.repository import UIDRepository

    repository = UIDRepository(tmp_path / "uid.db")
    await repository.set_reminder("20001", "10000", "genshin", 10, now=1000)

    await repository.update_reminder_attempt("20001", next_run_at=1200, retry_count=1)
    reminder = await repository.get_reminder("20001")
    assert reminder is not None
    assert reminder.retry_count == 1
    assert reminder.next_run_at == 1200
    assert await repository.get_due_reminders(now=1199) == []
    assert len(await repository.get_due_reminders(now=1200)) == 1

    await repository.mark_reminder_sent("20001", now=1200)
    sent = await repository.get_reminder("20001")
    assert sent is not None
    assert sent.retry_count == 0
    assert sent.next_run_at == 1200 + 10 * 60


@pytest.mark.asyncio
async def test_repository_migrates_legacy_reminder_table(tmp_path: Path) -> None:
    import sqlite3

    from nonebot_plugin_game_uid.repository import UIDRepository

    db_path = tmp_path / "legacy.db"
    connection = sqlite3.connect(db_path)
    try:
        connection.execute(
            """
            CREATE TABLE group_reminders (
                group_id TEXT PRIMARY KEY,
                bot_id TEXT NOT NULL,
                game TEXT NOT NULL,
                interval_minutes INTEGER NOT NULL,
                next_run_at REAL NOT NULL
            )
            """
        )
        connection.execute(
            "INSERT INTO group_reminders VALUES ('20001', '10000', 'genshin', 60, 1000)"
        )
        connection.commit()
    finally:
        connection.close()

    repository = UIDRepository(db_path)
    reminder = await repository.get_reminder("20001")
    assert reminder is not None
    assert reminder.retry_count == 0

    await repository.set_reminder("20001", "10000", "genshin", 60, now=2000)
    updated = await repository.get_reminder("20001")
    assert updated is not None
    assert updated.next_run_at == 2000 + 60 * 60


@pytest.mark.asyncio
async def test_delete_uids_for_users(tmp_path: Path) -> None:
    from nonebot_plugin_game_uid.repository import UIDRepository

    repository = UIDRepository(tmp_path / "uid.db")
    await repository.set_uid("10001", "starry", "100123456")
    await repository.set_uid("10002", "starry", "100654321")
    await repository.set_uid("10003", "starry", "100777777")
    await repository.set_uid("10001", "genshin", "100987654")

    assert await repository.delete_uids_for_users([], "starry") == 0
    assert await repository.delete_uids_for_users(["10001", "10002"], "starry") == 2
    assert await repository.get_uid("10001", "starry") is None
    assert await repository.get_uid("10002", "starry") is None
    assert await repository.get_uid("10003", "starry") == "100777777"
    assert await repository.get_uid("10001", "genshin") == "100987654"
    assert await repository.delete_uids_for_users(["10001", "10002"], "starry") == 0
