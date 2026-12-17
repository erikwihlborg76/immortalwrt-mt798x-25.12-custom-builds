#!/usr/bin/env python3
"""Prepare pinned upstream sources and an optional patched investigation tree."""

import argparse
from contextlib import contextmanager
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

PROJECT = Path(__file__).resolve().parent.parent
REFERENCES = {
    "superkali": "https://github.com/SuperKali/immortalwrt-mt798x-rebase",
    "padavanonly": "https://github.com/padavanonly/immortalwrt-mt798x-6.6",
    "mediatek": "https://github.com/mediatek/mtk-openwrt-feeds",
}


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


LOCK = module("upstream_source_lock", "lock-build-sources.py")
PATCHES = module("upstream_build_patches", "apply-build-patches.py")


def git(*arguments, cwd=None):
    return LOCK.git(*arguments, cwd=cwd)


def valid_repository(repository):
    if not isinstance(repository, str) or not repository or repository.startswith("-") or any(c in repository for c in "\r\n\x00"):
        raise ValueError("Invalid repository URL/path")
    parsed = urlsplit(repository)
    if parsed.scheme in ("http", "https") and (parsed.username or parsed.password):
        raise ValueError("Use a Git credential helper, not credentials embedded in a repository URL")
    return repository


def origin_key(repository):
    valid_repository(repository)
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", repository) or re.match(r"^[^/\\]+@[^:]+:", repository):
        return repository.rstrip("/").removesuffix(".git")
    return os.path.normcase(str(Path(repository).expanduser().resolve())).rstrip("/\\").removesuffix(".git")


def workflow_defaults():
    text = (PROJECT / ".github/workflows/immortalwrt-matrix.yml").read_text(encoding="utf-8").split("\njobs:", 1)[0]
    values = []
    for field in ("REPO_URL", "BRANCH"):
        match = re.search(r"(?m)^  " + field + r":\s*[\"']([^\"']+)[\"']\s*$", text)
        if not match:
            raise ValueError("Cannot read literal " + field + " from the build workflow")
        values.append(match[1])
    return values


def timestamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    if temporary.exists() or path.is_symlink() or temporary.is_symlink():
        raise ValueError("Refusing to overwrite an unexpected metadata path: " + str(temporary))
    temporary.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def config_value(path, key, *, boolean=False):
    try:
        return git("config", *(["--bool"] if boolean else []), "--get", key, cwd=path)
    except subprocess.CalledProcessError as error:
        if error.returncode == 1:
            return ""
        raise


def working_status(path):
    # Honor the checkout's existing normalization policy when adopting a
    # manually cloned tree; overriding it can report false edits on Windows.
    result = subprocess.run(["git", "-C", str(path), "status", "--porcelain=v1", "--untracked-files=all"],
                            capture_output=True, text=True, check=True)
    return result.stdout.strip()


def current_ref(path, head):
    try:
        return git("symbolic-ref", "--quiet", "HEAD", cwd=path)
    except subprocess.CalledProcessError as error:
        if error.returncode == 1:
            return head
        raise


def inspect_checkout(path, repository, record=None):
    if path.is_symlink() or not (path / ".git").exists():
        raise ValueError("Not an independent Git checkout: " + str(path) + "; choose a fresh --root")
    top = Path(git("rev-parse", "--show-toplevel", cwd=path)).resolve()
    if top != path.resolve() or origin_key(git("remote", "get-url", "origin", cwd=path)) != origin_key(repository):
        raise ValueError("Unexpected repository origin or checkout root: " + str(path))
    if record and record.get("status") != "ready":
        raise ValueError("Checkout has an incomplete preparation record: " + str(path) + "; inspect it or choose a fresh --root")
    status = working_status(path)
    if status:
        raise ValueError("Local changes or untracked files in " + str(path) + "; inspect them or choose a fresh --root. Nothing was discarded.")
    if config_value(path, "core.sparseCheckout", boolean=True) == "true":
        raise ValueError("A complete checkout is required; sparse checkout detected: " + str(path))
    head = git("rev-parse", "HEAD", cwd=path)
    if record and (record.get("status") != "ready" or head != record.get("head")):
        raise ValueError("Checkout differs from its preparation record: " + str(path) + "; inspect it or choose a fresh --root")
    return head


def resolve_remote(repository, ref):
    valid_repository(repository)
    if LOCK.COMMIT.fullmatch(ref):
        return ref.lower(), ref.lower()
    if not ref or ref.startswith("-") or any(c.isspace() or c == "\x00" for c in ref):
        raise ValueError("Invalid Git reference")
    if ref == "HEAD":
        rows = git("ls-remote", "--symref", "--exit-code", repository, "HEAD").splitlines()
        symbolic = next((line.split()[1] for line in rows if line.startswith("ref: ")), "HEAD")
        commit = next((line.split()[0] for line in rows if not line.startswith("ref: ") and line.split()[-1] == "HEAD"), "")
        if not LOCK.COMMIT.fullmatch(commit):
            raise ValueError("Remote HEAD did not resolve: " + repository)
        return commit.lower(), symbolic
    candidates = [ref] if ref.startswith("refs/") else ["refs/heads/" + ref, "refs/tags/" + ref]
    rows = git("ls-remote", "--exit-code", repository, *candidates, *(candidate + "^{}" for candidate in candidates)).splitlines()
    matches = {line.split()[1]: line.split()[0] for line in rows if len(line.split()) == 2}
    exact = [candidate for candidate in candidates if candidate in matches]
    if len(exact) != 1:
        raise ValueError("Reference is unavailable or ambiguous; use refs/heads/... or refs/tags/...: " + ref)
    resolved = exact[0]
    return matches.get(resolved + "^{}", matches[resolved]).lower(), resolved


def has_commit(path, commit):
    try:
        git("cat-file", "-e", commit + "^{commit}", cwd=path)
        return True
    except subprocess.CalledProcessError:
        return False


def prepare_checkout(path, repository, commit):
    if not path.exists():
        config = {"core.autocrlf": "false"}
        if os.name == "nt":
            config["core.longpaths"] = "true"
        actual = LOCK.checkout(repository, commit, path, config=config)
        if actual != commit:
            raise ValueError("Fetched checkout differs from requested commit")
    else:
        if not has_commit(path, commit):
            git("fetch", "--quiet", "--depth=1", "--filter=blob:none", "origin", commit, cwd=path)
        if git("rev-parse", "HEAD", cwd=path) != commit:
            git("checkout", "--quiet", "--no-overwrite-ignore", "--detach", commit, cwd=path)
    return git("rev-parse", "HEAD", cwd=path)


def history(path, deepen, full, commit):
    if git("rev-parse", "--is-shallow-repository", cwd=path) != "true":
        return
    if full:
        git("fetch", "--quiet", "--filter=blob:none", "--unshallow", "origin", commit, cwd=path)
    elif deepen:
        git("fetch", "--quiet", "--filter=blob:none", "--deepen=" + str(deepen), "origin", commit, cwd=path)


def same_ref(requested, recorded):
    return requested == recorded or recorded in ("refs/heads/" + requested, "refs/tags/" + requested)


def describe_feeds(record, lock):
    feeds = record.get("feeds")
    if feeds is None:
        return "not checked out"
    if lock is None:
        return "retained feed checkouts; no verified lock for this upstream revision"
    expected = {feed["name"]: (origin_key(feed["repository"]), feed["commit"]) for feed in lock["feeds"]}
    actual = {name: (origin_key(feed["repository"]), feed["head"]) for name, feed in feeds.items()}
    if actual != expected:
        return "retained feed checkouts differ from the current lock; run --feeds"
    return "recorded pinned checkouts; not installed or package-prepared"


def patch_identity(patch_dir):
    paths = sorted(path for path in patch_dir.rglob("*") if path.is_file() and path.suffix.lower() in (".patch", ".diff"))
    if not paths:
        raise ValueError("No source patches found in " + str(patch_dir))
    digest = hashlib.sha256()
    feed_patch = False
    for path in paths:
        raw = path.read_bytes()
        digest.update(path.relative_to(patch_dir).as_posix().encode() + b"\x00" + raw + b"\x00")
        text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
        if re.search(r"(?m)^(?:---|\+\+\+) (?:[ab]/)?(?:feeds/|package/feeds/)", text):
            feed_patch = True
    return digest.hexdigest(), feed_patch


@contextmanager
def patch_author():
    identity = {"GIT_AUTHOR_NAME": "Upstream preparation", "GIT_AUTHOR_EMAIL": "prepare-upstream@example.invalid",
                "GIT_COMMITTER_NAME": "Upstream preparation", "GIT_COMMITTER_EMAIL": "prepare-upstream@example.invalid"}
    previous = {key: os.environ.get(key) for key in identity}
    os.environ.update(identity)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


class Preparation:
    def __init__(self, root):
        self.root = root.expanduser().absolute()
        if self.root.is_symlink() or self.root.resolve() == PROJECT or self.root.resolve() in PROJECT.parents:
            raise ValueError("Choose a dedicated upstream directory, not the project root or its parent")
        self.root = self.root.resolve()
        if self.root.is_relative_to(PROJECT):
            relative = (self.root / ".prepare-upstream/state.json").relative_to(PROJECT)
            try:
                git("check-ignore", "--quiet", "--", relative.as_posix(), cwd=PROJECT)
            except subprocess.CalledProcessError as error:
                raise ValueError("A source root inside this project must be Git-ignored: " + str(self.root)) from error
        self.metadata = self.root / ".prepare-upstream"
        if self.metadata.is_symlink():
            raise ValueError("Metadata directory must not be a symlink")
        self.state_path = self.metadata / "state.json"
        if self.state_path.exists():
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
            if not isinstance(self.state, dict) or self.state.get("schema_version") != 1 or not isinstance(self.state.get("trees"), dict):
                raise ValueError("Unsupported preparation metadata")
            if any(not isinstance(record, dict) for record in self.state["trees"].values()):
                raise ValueError("Invalid checkout preparation record")
        else:
            if self.metadata.exists() and any(self.metadata.iterdir()):
                raise ValueError("Unrecognized metadata directory; inspect it or choose a fresh --root: " + str(self.metadata))
            self.state = {"schema_version": 1, "trees": {}}

    def path(self, name):
        path = self.root / name
        if path.is_symlink() or path.resolve().parent != self.root:
            raise ValueError("Checkout path escapes the selected root: " + str(path))
        return path

    def save(self):
        self.state["updated_at_utc"] = timestamp()
        write_json(self.state_path, self.state)

    def record(self, name, repository, ref, commit, **extra):
        path = self.path(name)
        existing = self.state["trees"].get(name, {})
        self.state["trees"][name] = {**existing, "status": "ready", "repository": repository, "requested_ref": ref,
                                    "upstream_commit": commit, "head": git("rev-parse", "HEAD", cwd=path),
                                    "tree": git("rev-parse", "HEAD^{tree}", cwd=path), "path": str(path), **extra}
        self.save()

    def primary(self, repository, ref, refresh, forced_commit=None):
        name = "chasey-dev"
        path = self.path(name)
        record = self.state["trees"].get(name)
        head = inspect_checkout(path, repository, record) if path.exists() else None
        requested = ref or (record or {}).get("requested_ref")
        if forced_commit:
            commit = forced_commit.lower()
            requested = requested or commit
        elif head and not refresh and (ref is None or (record and same_ref(ref, record["requested_ref"]))):
            commit = head
            requested = requested or current_ref(path, head)
        elif head and ref and LOCK.COMMIT.fullmatch(ref) and has_commit(path, ref):
            commit = ref.lower()
        else:
            commit, requested = resolve_remote(repository, requested or "HEAD")
        prepare_checkout(path, repository, commit)
        self.record(name, repository, requested, commit)
        return path, requested, commit

    def reference(self, name, repository, ref, refresh):
        path = self.path(name)
        record = self.state["trees"].get(name)
        head = inspect_checkout(path, repository, record) if path.exists() else None
        requested = ref or (record or {}).get("requested_ref")
        if head and not refresh and (ref is None or (record and same_ref(ref, record["requested_ref"]))):
            commit = head
            requested = requested or current_ref(path, head)
        else:
            commit, requested = resolve_remote(repository, requested or "HEAD")
        prepare_checkout(path, repository, commit)
        self.record(name, repository, requested, commit)

    def feeds(self, name, lock):
        path = self.path(name)
        if (path / "feeds").is_symlink():
            raise ValueError("Feed directory must not be a symlink")
        feed_records = self.state["trees"][name].get("feeds", {})
        for feed in lock["feeds"]:
            repository = valid_repository(feed["repository"])
            destination = path / "feeds" / feed["name"]
            if destination.is_symlink() or destination.resolve().parent != (path / "feeds").resolve():
                raise ValueError("Feed checkout escapes its source tree")
            previous = feed_records.get(feed["name"])
            if destination.exists():
                inspect_checkout(destination, repository, previous)
            commit = feed["commit"].lower()
            prepare_checkout(destination, repository, commit)
            feed_records[feed["name"]] = {"status": "ready", "repository": repository, "head": commit,
                                            "requested_ref": feed.get("ref", commit), "path": str(destination)}
        # Exclude only tool-owned paths; independent feed checkouts are validated above.
        exclude = path / ".git/info/exclude"
        if not (path / ".git").is_dir():
            raise ValueError("Feed preparation requires an independent checkout, not a linked worktree")
        existing = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        additions = [entry for entry in ("/feeds/", "/feeds.conf") if entry not in existing.splitlines()]
        if additions:
            with exclude.open("a", encoding="utf-8") as stream:
                stream.write("\n" + "\n".join(additions) + "\n")
        config = path / "feeds.conf"
        expected = LOCK.locked_feeds(lock)
        old_digest = self.state["trees"][name].get("feeds_config_sha256")
        if config.is_symlink() or (config.exists() and hashlib.sha256(config.read_bytes()).hexdigest() != old_digest and config.read_text(encoding="utf-8") != expected):
            raise ValueError("Existing feeds.conf contains unrecorded changes: " + str(config))
        with config.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write(expected)
        if git("rev-parse", "HEAD", cwd=path) == lock["upstream"]["commit"]:
            LOCK.verify_lock(self.metadata / "source-lock.json", path)
        elif self.state["trees"][name]["upstream_commit"] != lock["upstream"]["commit"]:
            raise ValueError("Effective tree base differs from source lock")
        self.state["trees"][name].update(feeds=feed_records, feeds_config_sha256=hashlib.sha256(config.read_bytes()).hexdigest(),
                                        feed_status="checked-out; not installed or package-prepared")
        self.save()

    def effective(self, repository, ref, commit, patch_dir, with_feeds, lock):
        name = "effective-build"
        path = self.path(name)
        record = self.state["trees"].get(name)
        head = inspect_checkout(path, repository, record) if path.exists() else None
        patch_id, feed_patch = patch_identity(patch_dir)
        if feed_patch:
            raise ValueError("Feed-targeting patches require CI feed installation and are not supported by this source-only helper; prepare a separate full build tree")
        if record and record.get("upstream_commit") == commit and record.get("patchset_sha256") == patch_id:
            if with_feeds:
                self.feeds(name, lock)
            return
        if head and not record and head != commit:
            raise ValueError("Cannot identify existing effective-tree patches; choose a fresh --root")
        prepare_checkout(path, repository, commit)
        self.record(name, repository, ref, commit, status="preparing")
        try:
            if with_feeds:
                self.feeds(name, lock)
            with patch_author():
                PATCHES.apply_patches(path, patch_dir, commit=True)
            extra = {key: value for key, value in self.state["trees"][name].items() if key in ("feeds", "feeds_config_sha256", "feed_status")}
            self.record(name, repository, ref, commit, patchset_sha256=patch_id,
                        project_revision=git("rev-parse", "HEAD", cwd=PROJECT), patch_directory=str(patch_dir), **extra)
        except Exception:
            self.state["trees"][name]["status"] = "incomplete"
            self.save()
            raise


def assignments(values, allowed):
    result = {}
    for value in values:
        name, separator, content = value.partition("=")
        if name not in allowed or not separator or not content or name in result:
            raise ValueError("Expected a unique NAME=VALUE for: " + ", ".join(allowed))
        result[name] = content
    return result


def main(argv=None):
    default_repository, default_branch = workflow_defaults()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=PROJECT / "upstream", help="Ignored workspace root (default: repository upstream/)")
    parser.add_argument("--repository", help="Primary repository override (default: build workflow)")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--ref", help="Primary branch, tag or full commit SHA; defaults to the workflow branch for a new checkout")
    choice.add_argument("--lock", type=Path, help="Use an existing source-lock.json without resolving newer inputs")
    parser.add_argument("--refresh", action="store_true", help="Explicitly resolve moving refs and feeds again")
    parser.add_argument("--effective", action="store_true", help="Prepare a separate tree with this project's patches committed locally")
    parser.add_argument("--feeds", action="store_true", help="Check out pinned Git feeds; does not install feeds or prepare package archives")
    parser.add_argument("--patch-dir", type=Path, default=PROJECT / "patches", help="Project patch directory")
    parser.add_argument("--reference", choices=tuple(REFERENCES), action="append", default=[], help="Prepare an optional reference repository")
    parser.add_argument("--reference-ref", action="append", default=[], metavar="NAME=REF", help="Explicit ref for an optional reference; otherwise discover remote HEAD")
    parser.add_argument("--reference-repository", action="append", default=[], metavar="NAME=URL", help="Override a reference repository URL")
    history_group = parser.add_mutually_exclusive_group()
    history_group.add_argument("--deepen", type=int, help="Fetch this many additional commits of history")
    history_group.add_argument("--full-history", action="store_true", help="Fetch complete ancestry of the selected upstream/reference commits")
    args = parser.parse_args(argv)
    if args.lock and args.refresh:
        parser.error("--lock cannot be combined with --refresh")
    if args.deepen is not None and args.deepen < 1:
        parser.error("--deepen must be positive")
    reference_refs = assignments(args.reference_ref, REFERENCES)
    reference_repositories = assignments(args.reference_repository, REFERENCES)
    if (set(reference_refs) | set(reference_repositories)) - set(args.reference):
        parser.error("Reference overrides require the corresponding --reference")
    supplied = LOCK.load_lock(args.lock) if args.lock else None
    preparation = Preparation(args.root)
    recorded = preparation.state["trees"].get("chasey-dev")
    source_already_present = preparation.path("chasey-dev").exists()
    repository = valid_repository(args.repository or (supplied["upstream"]["repository"] if supplied else (recorded or {}).get("repository", default_repository)))
    if supplied and origin_key(repository) != origin_key(supplied["upstream"]["repository"]):
        parser.error("--repository must match the source lock's upstream repository")
    ref = args.ref or (supplied["upstream"].get("ref") if supplied else None)
    if not recorded and not preparation.path("chasey-dev").exists() and ref is None:
        ref = "refs/heads/" + default_branch
    source, requested, commit = preparation.primary(repository, ref, args.refresh,
                                                    supplied["upstream"]["commit"] if supplied else None)
    lock_path = preparation.metadata / "source-lock.json"
    resolve_inputs = not source_already_present or args.refresh or args.feeds
    if supplied:
        lock = supplied
    elif lock_path.exists() and not args.refresh:
        lock = LOCK.load_lock(lock_path)
        if origin_key(lock["upstream"]["repository"]) != origin_key(repository) or lock["upstream"]["commit"] != commit:
            lock = LOCK.create_lock_from_checkout(repository, requested, source, preparation.metadata) if resolve_inputs else None
    elif resolve_inputs:
        lock = LOCK.create_lock_from_checkout(repository, requested, source, preparation.metadata)
    else:
        lock = None
    if lock is not None:
        for feed in lock["feeds"]:
            valid_repository(feed["repository"])
        write_json(lock_path, lock)
    preparation.state["trees"]["chasey-dev"]["source_lock"] = str(lock_path) if lock is not None else None
    preparation.save()
    if args.feeds:
        preparation.feeds("chasey-dev", lock)
    if args.effective:
        preparation.effective(repository, requested, commit, args.patch_dir.resolve(), args.feeds, lock)
    for name in dict.fromkeys(args.reference):
        preparation.reference(name, valid_repository(reference_repositories.get(name, REFERENCES[name])), reference_refs.get(name), args.refresh)
    for name in ["chasey-dev", *( ["effective-build"] if args.effective else []), *dict.fromkeys(args.reference)]:
        record = preparation.state["trees"][name]
        history(preparation.path(name), args.deepen, args.full_history, record["upstream_commit"])
        print(f'{name}: {record["path"]}\n  ref: {record["requested_ref"]}\n  upstream: {record["upstream_commit"]}\n  HEAD: {record["head"]}')
        if name == "effective-build":
            print("  patched source only; external package/driver archives are not prepared")
        print("  feeds: " + describe_feeds(record, lock))
    print("Source lock: " + (str(lock_path) if lock is not None else "unresolved for this revision; use --lock, --feeds or --refresh to establish feed provenance"))
    print("Metadata: " + str(preparation.state_path))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        if getattr(error, "stderr", None):
            print(error.stderr.strip(), file=sys.stderr)
        print("Upstream preparation failed: " + str(error), file=sys.stderr)
        sys.exit(1)
