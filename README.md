# GitHub Actions Batch Runner

GitHub Actions の `workflow_dispatch`（手動実行）で動作する、Python 標準ライブラリ製の汎用バッチランナーです。  
`jobs/jobs.jsonl` を 1 行ずつ処理し、`results/results.jsonl` と `results/summary.md` を生成して Artifact としてアップロードします。

現在は API キーや外部サービスを使わず、`process_job()` が決定的なモック応答を返す構成になっています。

## ディレクトリ構成

```text
.
├── .github/
│   └── workflows/
│       └── batch.yml      # workflow_dispatch 用ワークフロー
├── jobs/
│   └── jobs.jsonl         # 入力ジョブ一覧（サンプル4件入り）
├── results/               # 実行時に生成される出力先
│   ├── results.jsonl      # ジョブごとの実行結果
│   └── summary.md         # 件数・成功/失敗の集計レポート
├── runner.py              # バッチランナー本体
└── README.md
```

## 入力フォーマット (`jobs/jobs.jsonl`)

1 行につき 1 ジョブを JSON 形式で記述します（空行は無視されます）。

```json
{"id": "job-001", "type": "summarize", "text": "処理対象のテキスト...", "options": {}}
```

| フィールド | 型 | 必須 | 説明 |
| --- | --- | --- | --- |
| `id` | `string` | 必須 | ジョブを一意に識別する ID |
| `type` | `string` | 必須 | `summarize` / `classify` / `tag` / `format` のいずれか |
| `text` | `string` | 必須 | 処理対象のテキスト |
| `options` | `object` | 任意 | 種別ごとの追加オプション（省略時は `{}`） |

## 出力フォーマット

### `results/results.jsonl`

1 行につき 1 ジョブの結果を出力します。

```json
{"id": "job-001", "type": "summarize", "status": "success", "result": "[MOCK:summarize] 要約モック: ..."}
```

| フィールド | 説明 |
| --- | --- |
| `id` | 入力ジョブの ID |
| `type` | 入力ジョブの種別 |
| `status` | `"success"` または `"error"` |
| `result` | `process_job()` の戻り値、またはエラーメッセージ |

### `results/summary.md`

総件数、成功/失敗件数、成功率、種別ごとの集計、およびジョブ別のステータス一覧を Markdown 形式で出力します。  
GitHub Actions 実行時は Job Summary にも同じ内容が表示されます。

## 使い方

### ローカル実行

Python 3.10 以上があれば追加パッケージなしで実行できます。

```bash
python runner.py
```

入力ファイルや出力先を変更したい場合はオプションを指定します。

```bash
python runner.py --input jobs/jobs.jsonl --output-dir results
```

### GitHub Actions での手動実行

1. このリポジトリを GitHub にプッシュします（Public リポジトリ対応）。
2. リポジトリの **Actions** タブを開き、左メニューから **Batch Runner** を選択します。
3. **Run workflow** をクリックし、必要に応じて `jobs_file`（デフォルト: `jobs/jobs.jsonl`）を指定して実行します。
4. 完了後、実行詳細画面の **Summary** で `summary.md` を確認でき、**Artifacts** の `batch-results` から `results/` 一式をダウンロードできます。

## `process_job()` の差し替え方法

ジョブ単位の実処理は `runner.py` 内の `process_job(job: dict[str, Any]) -> str` に分離されています。  
現在は入力テキストの先頭 100 文字と種別名から決定的なモック文字列を返しています。

実際の処理（外部 API 呼び出し、ローカルモデル推論、ルールベース変換など）に差し替えるには、`process_job()` の中身のみを置き換えてください。

```python
def process_job(job: dict[str, Any]) -> str:
    job_type = job["type"]
    text = job["text"]
    options = job["options"]

    if job_type == "summarize":
        return your_summarize_func(text, **options)
    if job_type == "classify":
        return your_classify_func(text, **options)
    if job_type == "tag":
        return your_tag_func(text, **options)
    if job_type == "format":
        return your_format_func(text, **options)

    raise ValueError(f"Unsupported job type: {job_type}")
```

差し替え時のポイント:

- **戻り値**: JSON シリアライズ可能な値（通常は `str` や `dict` / `list`）を返すと、そのまま `results.jsonl` の `result` に入ります。
- **エラー処理**: 処理中に例外を送出すると、`runner.py` が自動的にキャッチしてそのジョブだけを `status: "error"` として記録し、残りのジョブ処理を継続します。
- **秘密情報の扱い**: 将来外部 API を利用する場合は、コードやワークフローに直接キーを書かず、GitHub リポジトリの Secrets と環境変数経由で渡すようにしてください。
