#!/usr/bin/env python3
"""測定ハーネスB: Antigravity (agy) の Orchestrator vs Neon単体 比較の器。

agy の実行には Mac（agy v1.5.20 ログイン済み）が必要なため、このVMからは
実測しない。今夜の初版では次を実装する:

- 共通JSONスキーマでの結果の組み立て（build_result）
- 2026-12-01 の実測値サンプル（data/sample_agy_20261201.json）の読み込み
- Mac 側ランナーが満たすべき入出力の取り決め（下記）

Mac側ランナーの取り決め（2026-12-02 実装）:
  入力: タスク文（文字列）、条件リスト [orchestrator, neon-single]
  手順: 同一タスクを各条件で1回ずつ agy に実行させ、セッションログから
        入力トークン合計・無キャッシュ入力・所要時間を抽出する
  出力: build_result() と同じ dict を JSON で返す
  実装: harness/agy_mac_runner.py（Mac上で実行）。
        measure_live() が uradori 一式を Mac へ同期し SSH 経由で起動する。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_PATH = ROOT / "data" / "sample_agy_20261201.json"

# Mac への SSH 接続先は環境変数で渡す（接続先をコードに埋め込まないため）。
# URADORI_MAC_SSH は必須（例: "user@host"）。未設定で live 実測を試みると
# 明示エラーになる（下記 _require_mac_target）。
MAC_SSH_TARGET = os.environ.get("URADORI_MAC_SSH", "")
MAC_SSH_KEY = os.environ.get(
    "URADORI_MAC_KEY", str(Path.home() / ".ssh" / "id_ed25519"))
# ProxyCommand 用スクリプトのパス（任意。直接届く環境では不要）。
MAC_PROXY = os.environ.get("URADORI_MAC_PROXY", "")


def _require_mac_target() -> str:
    """live 実測に必要な SSH 接続先を返す。未設定なら明示エラー。"""
    if not MAC_SSH_TARGET:
        raise RuntimeError(
            "環境変数 URADORI_MAC_SSH が未設定です。"
            "Mac への SSH 接続先（例: user@host）を設定してください。")
    return MAC_SSH_TARGET
MAC_REMOTE_DIR = "~/uradori"
LIVE_TIMEOUT_SEC = 1500  # 2条件 × 最大660秒 + 同期・起動の余裕

METRIC_LABELS = {
    "total_input_tokens": "入力トークン合計",
    "uncached_input_tokens": "無キャッシュ入力（絶対量）",
    "uncached_ratio_pct": "無キャッシュ割合 (%)",
    "duration_sec": "かかった時間 (秒)",
}


def build_result(measured_at: str, orchestrator: dict, neon_single: dict,
                 conclusion: list[str], source_note: str,
                 source: str = "live") -> dict:
    """生の計測値から共通スキーマの結果dictを組み立てる。"""
    return {
        "kit": "uradori",
        "version": "0.1.0",
        "harness": "agy-compare",
        "title": "Antigravity Orchestrator vs Neon単体 実測",
        "measured_at": measured_at,
        "source": source,
        "source_note": source_note,
        "task": "計算モジュール＋テスト作成（同一指示を各条件1回）",
        "conditions": [
            {"name": "Orchestrator (Neon)", "metrics": orchestrator},
            {"name": "Neon単体", "metrics": neon_single},
        ],
        "conclusion": conclusion,
    }


def load_sample() -> dict:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def measure() -> dict:
    """このVMからは agy を実行できないため、サンプルを返す。

    数字は 2026-12-01 の実測由来で、出典は source_note に明記される。
    その場で実測したい場合は measure_live()（Mac 経由）を使う。
    """
    return load_sample()


def _ssh_config(tmpdir: str) -> str:
    """ProxyCommand 込みの SSH 設定を一時ファイルに書く。

    rsync の -e は空白で分割されるため、ProxyCommand（空白を含む）を
    コマンドラインで渡すと壊れる。設定ファイル経由なら安全。
    """
    user, _, host = _require_mac_target().partition("@")
    lines = [
        "Host uradori-mac\n"
        f"  HostName {host}\n"
        f"  User {user}\n"
        f"  IdentityFile {MAC_SSH_KEY}\n"
        "  IdentitiesOnly yes\n"
        "  ServerAliveInterval 30\n",
    ]
    if MAC_PROXY:
        lines.append(f"  ProxyCommand python3 {MAC_PROXY} %h %p\n")
    lines.append(
        "  UserKnownHostsFile "
        + str(Path.home() / ".ssh" / "known_hosts") + "\n")
    config = Path(tmpdir) / "ssh_config"
    config.write_text("".join(lines), encoding="utf-8")
    return str(config)


def measure_live() -> dict:
    """Mac へ uradori 一式を同期し、agy_mac_runner.py で実測する。

    失敗した場合は例外をそのまま上げる（数字を捏造しない）。
    """
    import tempfile

    with tempfile.TemporaryDirectory(prefix="uradori-ssh-") as tmpdir:
        config = _ssh_config(tmpdir)
        ssh_cmd = f"ssh -F {config}"
        sync = subprocess.run(
            ["rsync", "-az", "--delete",
             "--exclude", "__pycache__", "--exclude", "results",
             "-e", ssh_cmd,
             f"{ROOT}/", f"uradori-mac:{MAC_REMOTE_DIR}/"],
            capture_output=True, text=True, timeout=300,
        )
        if sync.returncode != 0:
            raise RuntimeError(
                f"Mac への同期に失敗: {sync.stderr.strip()[:500]}")
        # ランナーは数分かかるため、Mac 側でデタッチ実行しポーリングする
        # （単一の長時間 SSH 接続はプロキシ経由で切れることがあるため）。
        def ssh_run(remote: str, timeout: int = 60) -> subprocess.CompletedProcess:
            return subprocess.run(
                ["ssh", "-F", config, "uradori-mac", remote],
                stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=timeout,
            )

        start = ssh_run(
            f"cd {MAC_REMOTE_DIR} && rm -f live_result.json live_done "
            "&& nohup sh -c 'python3 harness/agy_mac_runner.py "
            "> live_result.json 2> live_error.log; "
            "echo $? > live_done' > /dev/null 2>&1 &")
        if start.returncode != 0:
            raise RuntimeError(
                f"Mac 側ランナーの起動に失敗: {start.stderr.strip()[:500]}")

        import time

        deadline = time.time() + LIVE_TIMEOUT_SEC
        code = None
        while time.time() < deadline:
            time.sleep(20)
            probe = ssh_run(f"cat {MAC_REMOTE_DIR}/live_done 2>/dev/null")
            if probe.returncode == 0 and probe.stdout.strip():
                code = probe.stdout.strip()
                break
        if code is None:
            raise RuntimeError("Mac 側ランナーがタイムアウトしました")
        out = ssh_run(f"cat {MAC_REMOTE_DIR}/live_result.json")
        if code != "0":
            err = ssh_run(f"cat {MAC_REMOTE_DIR}/live_error.log")
            detail = (out.stdout.strip()[:300]
                      or err.stdout.strip()[:500])
            raise RuntimeError(f"Mac 側ランナーが失敗 (exit {code}): {detail}")
    result = json.loads(out.stdout.strip().splitlines()[-1])
    if "error" in result:
        raise RuntimeError(f"Mac 側ランナーが失敗: {result['error']}")
    return result


def main() -> int:
    result = measure()
    out_dir = ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    path = out_dir / "agy_compare_sample.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"サンプル結果を書き出しました: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
