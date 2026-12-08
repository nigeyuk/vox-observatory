"""Permissions and publication for local Observatory runtime files."""

import os
import stat


def private_directory(path, *, create=False):
    if create:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise PermissionError("Runtime directory must be owned by the service user and protected from other writers.")


def private_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PermissionError("Runtime file must be a private regular file owned by the service user.")


class PublicationDurabilityError(OSError):
    """The validated file was published but its directory sync failed."""


def publish_file(temporary, destination):
    with temporary.open("rb") as file:
        os.fsync(file.fileno())
    directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.replace(temporary, destination)
        try:
            os.fsync(directory)
        except OSError:
            raise PublicationDurabilityError("Published file, but directory sync failed.") from None
    finally:
        os.close(directory)
