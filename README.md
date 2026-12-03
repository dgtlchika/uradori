# uradori（裏取り）— AI実測キット

AIツールについて語られる「主張」（トークンを食う／キャッシュが効かない／速い・遅い）を、
**誰でも同じ手順で再測定できる**ようにするキットです。
測定結果は、比較表＋結論サマリつきのレポート（HTML／PNG）に自動で整形されます。

数字は実測したものだけを使います。取れなかった項目は「未確認」と明記します。盛りません。

> **uradori** is a small toolkit for fact-checking claims about AI tools
> (token usage, cache efficiency, latency). Each harness re-runs the same
> task under several conditions and emits a styled comparison report (HTML/PNG).
> Past runs can be compared with `uradori.py diff <old.json> <new.json>`.
> Numbers are measured, never embellished; anything unmeasured is labeled as such.

## 測定モジュール（ハーネス）

| ハーネス | 測るもの | 状態 |
|---|---|---|
| `claude-code-tokens` | Claude Code の起動条件別（既定 / `--tools ""` / CLAUDE.md あり / MCPサーバー1個接続）の入力トークン・コスト | 実測対応（CLIを実行） |
| `agy-compare` | Antigravity の Orchestrator vs Neon単体 の入力トークン・無キャッシュ割合・時間 | 実測対応（Mac 側ランナー経由）＋実測サンプル同梱 |

## 実測スナップショット

同梱の実測結果（`results/`）から抜粋。いずれも実際にツールを実行して取得した値です。

| ハーネス | 実測日 | 結果 |
|---|---|---|
| `claude-code-tokens` | 2026-12-01 | 入力トークン合計は既定起動 **30,523** に対し `--tools ""` は **12,977**。ツール定義を外すと約 **2.35 倍**ぶんの入力が減った（`results/claude_code_tokens_20261201.json`） |
| `claude-code-tokens` | 2026-12-03 | 4条件で実測。既定起動 **30,776**（前回比 +0.8%、ほぼ再現）、`--tools ""` **13,133**、CLAUDE.md あり（約1,000字）**31,816**（既定比 +1,040）、MCPサーバー1個のみ接続 **28,384**（既定比 −2,392）（`results/claude_code_tokens_20261203.json`、前回比較は `results/claude_code_tokens_20261203_diff.json`） |
| `agy-compare` | 2026-12-02 | Orchestrator (Neon) vs Neon単体 の実測を `results/agy_compare_latest.json` に収録（Mac 側ランナー経由の live 実測） |

## 使い方

```bash
# ハーネスA: Claude Code を実際に2条件で実行して測り、レポートまで出す
python3 uradori.py run claude-code

# ハーネスB: 2026-12-01 の実測サンプルからレポートを出す
python3 uradori.py run agy-sample

# ハーネスB: Mac の agy でその場で実測してレポートまで出す（要: Mac への SSH 接続）
python3 uradori.py run agy-live

# 既存の測定JSONからレポートだけ作り直す
python3 uradori.py report results/claude_code_tokens_20261201.json

# 2回の測定を比べて、条件ごとの増減レポートを出す
python3 uradori.py diff results/claude_code_tokens_20261201.json results/claude_code_tokens_latest.json
```

出力は `results/` に出ます（測定JSON／レポートHTML／レポートPNG／中間PDF）。

PNG生成には WeasyPrint と `pdftoppm` を使います。
WeasyPrint を実行する Python は環境変数 `URADORI_PDF_PYTHON` で指定できます
（未指定なら現在のインタプリタ）。無い環境では HTML のみ生成されます（PNGは任意機能）。

`agy-live`（Mac 経由のその場実測）には、Mac への SSH 接続先を環境変数
`URADORI_MAC_SSH`（例: `user@host`）で渡す必要があります。未設定の場合は
明示エラーで停止します。鍵は `URADORI_MAC_KEY`、ProxyCommand 用スクリプトは
`URADORI_MAC_PROXY` で上書きできます。

## テスト

```bash
python3 -m unittest discover -s tests -v
```

## 測定モジュールの増やし方

1. `harness/` に新しいモジュールを置き、共通スキーマの dict を返す `measure()` を実装する
   （必須キー: `kit`, `version`, `harness`, `title`, `measured_at`, `source`,
   `source_note`, `task`, `conditions`（`name` と `metrics` のリスト）, `conclusion`）
2. 指標の表示名は `report/render.py` の `METRIC_LABELS` と `METRIC_ORDER` に追加する
3. `uradori.py` にサブコマンドを足す

`source` は `live`（その場で実測）／`sample`（実測由来の同梱データ）のどちらかを必ず入れ、
サンプルの場合は `source_note` に実測した日付と環境を明記してください。

## 配布について

配布先は **tools.dgtl-base.com**（デジタル地下室のツールサイト）を予定しています。
まずはこの repo を育て、レポートUIの見た目と測定モジュールを増やしてから公開します。

## ライセンス

MIT License（[LICENSE](LICENSE) を参照）。
