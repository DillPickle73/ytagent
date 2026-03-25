from ytagent.tools.filesystem import ensure_channel_dirs, CHANNEL_SUBDIRS


def test_ensure_channel_dirs_creates_all(tmp_path):
    dirs = ensure_channel_dirs("mychannel", base=str(tmp_path))
    for subdir in CHANNEL_SUBDIRS:
        assert (tmp_path / "mychannel" / subdir).is_dir()


def test_ensure_channel_dirs_returns_paths(tmp_path):
    dirs = ensure_channel_dirs("ch1", base=str(tmp_path))
    assert set(dirs.keys()) == set(CHANNEL_SUBDIRS)


def test_ensure_channel_dirs_idempotent(tmp_path):
    ensure_channel_dirs("ch1", base=str(tmp_path))
    ensure_channel_dirs("ch1", base=str(tmp_path))  # no error
