#!/usr/bin/env python3
"""readonly-check — 読み取り専用タスクの「副作用ゼロ」を証拠つきで確認する道具。

目的:
    「読み取り専用で調査・照合した」と言うとき、本当に1ファイルも変更されて
    いないことを感覚ではなく差分で示すためのスナップショット／差分チェッカー。
    読み取り専用を謳うタスクの「前」に snapshot、「後」に diff を回し、
    変更0件であれば副作用ゼロを証拠つきで報告できる。

由来:
    ドイツ語圏の実践（@binancechiller、2026-11-13、原物照合済み）の
    「読み取り実行で変更ファイル0件を自動検証する」テストの実装版。

使い方:
    # タスク前にスナップショットを取る
    python3 readonly_check.py snapshot <対象ディレクトリ> --out snap.json [--hash]

    # タスク後に差分を見る（終了コード: 差分なし=0 / 差分あり=1 / エラー=2）
    python3 readonly_check.py diff <対象ディレクトリ> --snap snap.json [--hash]

記録する情報（ファイルごと）:
    パス（対象ディレクトリからの相対パス）、サイズ、更新時刻（mtime, ns精度）
    --hash 指定時は SHA-256 ハッシュも記録し、mtime が変わらない内容変更も検出する。

注意:
    - スナップショットの JSON 自体は対象ディレクトリの「外」に置くこと。
      中に置くと snapshot ファイル自身が差分として現れる。
    - シンボリックリンクはリンク先を辿らず、リンク自体の情報を記録する。
    - 権限等で読めないファイルは errors に記録し、走査は継続する。
"""

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

FORMAT_VERSION = 1


def scan(root: str, use_hash: bool) -> tuple[dict, list]:
    """対象ディレクトリ配下を走査し、{相対パス: 情報} とエラーのリストを返す。"""
    entries: dict[str, dict] = {}
    errors: list[str] = []
    root_abs = os.path.abspath(root)

    def on_walk_error(err: OSError) -> None:
        errors.append(f"walk: {err.filename}: {err.strerror or err}")

    for dirpath, dirnames, filenames in os.walk(root_abs, onerror=on_walk_error, followlinks=False):
        dirnames.sort()
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root_abs)
            try:
                st = os.lstat(full)
            except OSError as e:
                errors.append(f"stat: {rel}: {e.strerror or e}")
                continue
            info = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
            if use_hash and os.path.isfile(full) and not os.path.islink(full):
                try:
                    h = hashlib.sha256()
                    with open(full, "rb") as f:
                        for chunk in iter(lambda: f.read(1024 * 1024), b""):
                            h.update(chunk)
                    info["sha256"] = h.hexdigest()
                except OSError as e:
                    errors.append(f"hash: {rel}: {e.strerror or e}")
            entries[rel] = info
    return entries, errors


def cmd_snapshot(args: argparse.Namespace) -> int:
    if not os.path.isdir(args.target):
        print(f"error: 対象ディレクトリがありません: {args.target}", file=sys.stderr)
        return 2
    entries, errors = scan(args.target, args.hash)
    snap = {
        "format": FORMAT_VERSION,
        "root": os.path.abspath(args.target),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "hash": args.hash,
        "entries": entries,
        "errors": errors,
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"snapshot: {len(entries)} files -> {args.out}")
    if errors:
        print(f"warnings: {len(errors)} 件の読み取りエラー（スナップショット内に記録）")
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    if not os.path.isdir(args.target):
        print(f"error: 対象ディレクトリがありません: {args.target}", file=sys.stderr)
        return 2
    try:
        with open(args.snap, encoding="utf-8") as f:
            snap = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"error: スナップショットを読めません: {e}", file=sys.stderr)
        return 2

    snap_root = snap.get("root")
    if snap_root and os.path.abspath(args.target) != snap_root:
        print(
            f"warning: 対象がスナップショット時と異なります（snap={snap_root}）",
            file=sys.stderr,
        )

    use_hash = args.hash or bool(snap.get("hash"))
    current, errors = scan(args.target, use_hash)
    before: dict = snap.get("entries", {})

    added = sorted(set(current) - set(before))
    removed = sorted(set(before) - set(current))
    changed: list[str] = []
    for path in sorted(set(current) & set(before)):
        old, new = before[path], current[path]
        reasons = []
        if old.get("size") != new.get("size"):
            reasons.append(f"size {old.get('size')}->{new.get('size')}")
        if old.get("mtime_ns") != new.get("mtime_ns"):
            reasons.append("mtime changed")
        if use_hash and old.get("sha256") != new.get("sha256"):
            reasons.append("sha256 changed")
        if reasons:
            changed.append(f"{path} ({', '.join(reasons)})")

    total = len(added) + len(removed) + len(changed)
    print(f"target: {os.path.abspath(args.target)}")
    print(f"before: {len(before)} files / after: {len(current)} files")
    if total == 0:
        print("diff: 変更0件（追加・削除・変更なし）")
    else:
        print(f"diff: 変更 {total} 件")
        for p in added:
            print(f"  + 追加: {p}")
        for p in removed:
            print(f"  - 削除: {p}")
        for p in changed:
            print(f"  * 変更: {p}")
    if errors:
        print(f"warnings: 現在の走査で {len(errors)} 件の読み取りエラー")
        for e in errors:
            print(f"  ! {e}")
    return 0 if total == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="読み取り専用タスク前後のファイル変更を検出するスナップショット／差分チェッカー"
    )
    sub = parser.add_subparsers(dest="mode", required=True)

    p_snap = sub.add_parser("snapshot", help="現在の状態を JSON に保存する")
    p_snap.add_argument("target", help="対象ディレクトリ")
    p_snap.add_argument("--out", required=True, help="スナップショット JSON の出力先（対象の外に置くこと）")
    p_snap.add_argument("--hash", action="store_true", help="SHA-256 ハッシュも記録する")
    p_snap.set_defaults(func=cmd_snapshot)

    p_diff = sub.add_parser("diff", help="スナップショットと現在を比較して差分を報告する")
    p_diff.add_argument("target", help="対象ディレクトリ")
    p_diff.add_argument("--snap", required=True, help="snapshot で作った JSON")
    p_diff.add_argument("--hash", action="store_true", help="ハッシュ比較を強制する（snap 側に無ければ単独では不完全）")
    p_diff.set_defaults(func=cmd_diff)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
