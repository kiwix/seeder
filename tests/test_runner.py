import datetime
from pathlib import Path
from unittest.mock import Mock, call

import pytest

from kiwixseeder.context import Context
from kiwixseeder.entrypoint import prepare_context


@pytest.mark.parametrize(
    ("requested_hashes", "returned_ages", "removed_hashes"),
    [
        (
            ["recent-a", "recent-b", "old"],
            [("old", 48), ("recent-a", 1), ("recent-b", 2)],
            ["old"],
        ),
        (["recent-a", "recent-b"], [("recent-a", 1), ("recent-b", 2)], []),
        (["missing", "old"], [("old", 48)], ["old"]),
    ],
)
def test_cleanup_respects_keep_for_each_torrent(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    requested_hashes: list[str],
    returned_ages: list[tuple[str, int]],
    removed_hashes: list[str],
):
    monkeypatch.setattr(Context, "_instance", None)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    prepare_context(["--keep", "1d"])

    from kiwixseeder import qbittorrent  # noqa: PLC0415
    from kiwixseeder import runner as runner_module  # noqa: PLC0415

    monkeypatch.setattr(runner_module, "context", Context.get())
    runner = runner_module.Runner()
    runner.manager.btihs = {btih: f"{btih}.zim" for btih in requested_hashes}
    backend = Mock()
    monkeypatch.setattr(qbittorrent, "client", backend)
    remove = Mock(return_value=True)
    monkeypatch.setattr(runner.manager, "remove", remove)

    rows = [
        {
            "hash": btih,
            "name": runner.manager.btihs[btih],
            "added_on": int((runner.now - datetime.timedelta(hours=age)).timestamp()),
            "size": 1024,
        }
        for btih, age in returned_ages
    ]

    def torrent_info(torrent_hashes: str | list[str], *, SIMPLE_RESPONSES: bool):  # noqa: N803
        assert SIMPLE_RESPONSES
        hashes = [torrent_hashes] if isinstance(torrent_hashes, str) else torrent_hashes
        return [row for row in rows if str(row["hash"]) in hashes]

    backend.torrents.info.side_effect = torrent_info
    runner.remove_outdated_torrents()

    assert remove.call_args_list == [call(btih) for btih in removed_hashes]
