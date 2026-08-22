# sandbox.py
# Security — Phase "ongoing" from ROADMAP.md
#
# Job: replace ambient filesystem authority (today: a Codora script
# can read_file/write_file/append_file *any path the host process can
# reach*) with an explicit capability model. The host embedding Codora
# decides what a script may touch; the script gets nothing by default
# unless the host grants it.
#
# This does NOT provide memory safety or process isolation — that's
# inherited for free from running inside Python/JS today (see
# ROADMAP.md's Security section) and stops being automatic once a
# native JIT or WASM target is involved. This module only closes the
# *file-access* hole: unrestricted read/write/append to any path.

import os


class SandboxError(Exception):
    """Raised when a script attempts an operation its capabilities don't permit."""
    pass


class Capabilities:
    """
    A capability set granted to one running Codora script.

    - allow_all():   today's default — no restriction (ambient authority).
      Use this for trusted, locally-authored scripts (the common case
      when you're the one writing the .cd file).
    - none():        no filesystem access at all. Use for untrusted code.
    - restricted(...): an explicit allow-list of paths/directories a
      script may read and/or write. This is what "safe to run
      untrusted code" should look like per ROADMAP.md.

    Paths are normalized and matched by prefix, so granting a
    directory implicitly grants everything under it.
    """

    def __init__(self, read_paths=None, write_paths=None, allow_all=False):
        self._allow_all = allow_all
        self._read_paths = [os.path.abspath(p) for p in (read_paths or [])]
        self._write_paths = [os.path.abspath(p) for p in (write_paths or [])]

    @classmethod
    def allow_all(cls):
        return cls(allow_all=True)

    @classmethod
    def none(cls):
        return cls(read_paths=[], write_paths=[])

    @classmethod
    def restricted(cls, read_paths=None, write_paths=None):
        return cls(read_paths=read_paths, write_paths=write_paths)

    def _is_permitted(self, path, allow_list):
        if self._allow_all:
            return True
        target = os.path.abspath(path)
        for allowed in allow_list:
            if target == allowed or target.startswith(allowed + os.sep):
                return True
        return False

    def check_read(self, path):
        if not self._is_permitted(path, self._read_paths):
            raise SandboxError(
                f"Sandbox error: this script does not have read access to '{path}'. "
                f"The host running it did not grant that capability."
            )

    def check_write(self, path):
        if not self._is_permitted(path, self._write_paths):
            raise SandboxError(
                f"Sandbox error: this script does not have write access to '{path}'. "
                f"The host running it did not grant that capability."
            )

    def __repr__(self):
        if self._allow_all:
            return "Capabilities(allow_all)"
        return f"Capabilities(read={self._read_paths}, write={self._write_paths})"
