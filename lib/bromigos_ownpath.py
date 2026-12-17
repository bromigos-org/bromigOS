"""bromigos_ownpath: is a file or folder this user's alone to change, all the way from /?

    checked(path)      an open descriptor of what `path` leads to, or None when there is none; raises Unsafe, naming
                       the real file or folder that isn't safe
    unsafe(st, parent) why one file or folder isn't, from its stat, or None

Used where whoever can write a path decides what this user's program does or keeps: VECTOR's builder host
(lib/bromigos_builders.py) and the website sign-in (lib/bromigos_site_connect.py). Standard library only, Linux.
"""
from __future__ import annotations

import os
import stat


class Unsafe(Exception):
    """What isn't safe and why, in words."""


def unsafe(st, parent):
    """Why a file or folder isn't this user's alone to change, or None. A parent may also be root's sticky folder (/tmp)."""
    if st.st_uid not in (os.getuid(), 0):
        return "belongs to another user"
    if st.st_mode & (stat.S_IWGRP | stat.S_IWOTH) and not (parent and st.st_uid == 0 and st.st_mode & stat.S_ISVTX):
        return "can be written by others"
    return None


def checked(path):
    """An open descriptor of the file or folder `path` leads to (None when there is none), once every step there is this
    user's or root's alone to change. The walk goes from / one name at a time, each opened without following a link and
    judged by its own descriptor, so what was judged is what is used. A link is followed by hand: the folder that holds it
    has passed, its owner is checked, and its target is walked the same way; its own mode says nothing and is never read.
    Raises Unsafe, naming the real file or folder that isn't safe."""
    path = os.path.join(os.getcwd(), path)
    todo = [n for n in path.split("/") if n not in ("", ".")]
    stack = [(os.open("/", os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC), "/")]
    links = 0

    def judge(fd, real, parent):
        why = unsafe(os.fstat(fd), parent)
        if why:
            raise Unsafe(f"{real} {why}")

    try:
        judge(*stack[0], parent=True)
        while todo:
            name = todo.pop(0)
            here, at = stack[-1]
            if name == "..":
                if len(stack) > 1:
                    os.close(stack.pop()[0])
                continue
            real = os.path.join(at, name)
            try:
                fd = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=here)
            except FileNotFoundError:
                return None
            except OSError as e:
                raise Unsafe(f"{real} couldn't be checked ({type(e).__name__})") from None
            st = os.fstat(fd)
            if stat.S_ISDIR(st.st_mode):
                stack.append((fd, real))
                judge(fd, real, parent=True)
                continue
            try:
                if stat.S_ISLNK(st.st_mode):
                    links += 1
                    if links > 40:
                        raise Unsafe(f"{real} is a link in a circle")
                    if st.st_uid not in (os.getuid(), 0):
                        raise Unsafe(f"{real} is another user's link")
                    target = os.readlink("", dir_fd=fd)
                    if target.startswith("/"):
                        while len(stack) > 1:
                            os.close(stack.pop()[0])
                    todo = [n for n in target.split("/") if n not in ("", ".")] + todo
                    continue
                if todo or not stat.S_ISREG(st.st_mode):
                    raise Unsafe(f"{real} isn't a {'folder' if todo else 'plain file'}")
                judge(fd, real, parent=False)
                return os.open(f"/proc/self/fd/{fd}", os.O_RDONLY | os.O_CLOEXEC)      # the very file that was judged
            finally:
                os.close(fd)
        judge(*stack[-1], parent=False)
        return os.dup(stack[-1][0])
    finally:
        for fd, _at in stack:
            os.close(fd)
