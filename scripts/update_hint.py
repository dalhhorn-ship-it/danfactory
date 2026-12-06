"""Session hint of scripts/update.py (UPD-1): the cheap, once-a-day "template update available" check. Split out of update.py
(file size budget). Calls go through `update.git` so tests can watch them."""
import json
import os
import shutil
import tempfile
import time

import update as U


def remote_version(url, head, timeout=4):
    """Latest template version without a full fetch: a blobless depth-1 fetch of `head`, then only factory.json's blob. "" on failure."""
    d = tempfile.mkdtemp(prefix="tplhint-")
    try:
        U.git(["init", "--quiet"], d, timeout=timeout)
        U.git(["remote", "add", "origin", url], d, timeout=timeout)
        if U.git(["fetch", "--quiet", "--depth", "1", "--filter=blob:none", "origin", head], d, timeout=timeout).returncode:
            return ""
        p = U.git(["cat-file", "blob", "FETCH_HEAD:factory.json"], d, timeout=timeout)
        return str((U.parse_json_text(p.stdout.decode("utf-8", "replace")).get("template") or {}).get("version") or "") if p.returncode == 0 else ""
    finally:
        shutil.rmtree(d, ignore_errors=True)


def session_hint(root, now=None, timeout=3):
    """One line when a newer template version exists. At most one network try a day (failures are cached too: no retry until
    tomorrow), at most three cheap git calls (ls-remote, blobless fetch of one commit, one blob), each capped at `timeout` s,
    and one hint a day. "" when offline, in the template repo, or nothing is new. Cache: metrics/template-update.json (git-ignored). Never raises."""
    try:
        if U.template_mode(root=root):
            return ""
        ctx = U.Ctx(root, {})
        today = time.strftime("%Y-%m-%d", time.localtime(now))
        path = os.path.join(root, U.CACHE)
        c = U.read_json(path, {}) or {}
        if c.get("shown") == today:
            return ""

        def save():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(c, fh)

        if c.get("checked") != today:
            c["checked"] = today
            save()  # before the network: a hang or crash below still means "tried today"
            p = U.git(["ls-remote", "--", ctx.url, "HEAD"], root, timeout=timeout)
            head = U.txt(p).split()[0] if p.returncode == 0 and U.txt(p) else ""
            if U.SHA_RE.match(head) and head != c.get("head"):
                c.update(head=head, latest=remote_version(ctx.url, head, timeout))
        latest = c.get("latest") or ""
        line = ""
        if latest and U.vkey(latest) > U.vkey(ctx.version):
            line = "template update available: v%s -> v%s, run the update skill" % (ctx.version or "?", latest)
            c["shown"] = today
        save()
        return line
    except Exception:  # noqa: BLE001 - a hint must never break a session
        return ""
