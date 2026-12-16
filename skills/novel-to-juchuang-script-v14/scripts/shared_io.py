"""Same-directory UTF-8 staging for single-writer script projects."""
import os
import tempfile
from pathlib import Path


def _stage(path: Path, content: str | bytes) -> Path:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"输出目标必须是普通文件：{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Use the original platform newline policy for text and preserve backups verbatim.
    opts = {"mode": "wb"} if isinstance(content, bytes) else {"mode": "w", "encoding": "utf-8"}
    stream = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".xy-", delete=False, **opts)
    tmp = Path(stream.name)
    try:
        with stream:
            stream.write(content)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return tmp


def atomic_write_text(path: Path, content: str) -> None:
    path = Path(path)
    tmp = _stage(path, content)
    try:
        tmp.replace(path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def publish_pair(output_path: Path, output_text: str, state_path: Path, state_text: str) -> None:
    """Stage both files, rolling back a failed state replace. Not crash-atomic."""
    out, state = Path(output_path), Path(state_path)
    if out.resolve() == state.resolve() or (out.exists() and state.exists() and out.samefile(state)):
        raise ValueError("输出与断点不能是同一文件")
    draft = checkpoint = backup = None
    try:
        draft = _stage(out, output_text)
        checkpoint = _stage(state, state_text)
        if out.exists():
            backup = _stage(out, out.read_bytes())
        written = draft.stat()
        draft.replace(out)
        draft = None
        try:
            checkpoint.replace(state)
            checkpoint = None
        except BaseException:
            try:
                if not os.path.samestat(written, out.lstat()):
                    raise OSError(f"输出文件已被其他进程更换：{out}")
                if backup is None:
                    out.unlink()
                else:
                    backup.replace(out)
                    backup = None
            except OSError as error:
                if backup is not None:
                    saved, backup = backup, None
                    raise OSError(f"回滚失败，已保留原稿备份：{saved}") from error
                raise
            raise
    finally:
        for tmp in (draft, checkpoint, backup):
            if tmp is not None:
                tmp.unlink(missing_ok=True)
