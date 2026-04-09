# Sato Digital Clone システム仕様書

**日付:** 2026年03月15日
**バージョン:** 1.0.0

---

## 1. システム概要
「Sato Digital Clone」は、ユーザー（佐藤氏）の経歴、バックボーン、過去の会話履歴、および自律的に収集したWeb知識を統合し、ユーザーの「デジタルクローン」として振る舞うマルチエージェントAIシステムです。
単なるチャットボットではなく、OpenClawフレームワークとPythonオーケストレーターを組み合わせることで、**「窓口対応」→「知識検索」→「Web調査」→「最終考察（プランニング）」**という推論の連鎖（Chain of Thought）を実現しています。

## 2. アーキテクチャ図（全体構成）

```mermaid
graph TD
    User([ユーザー / Web UI]) <-->|Streamlit| UI[app.py / web_ui.py]
    UI <-->|要件定義・推論要求| Orchestrator[core/orchestrator.py]
    
    subgraph Python Backend
        Orchestrator
        Brain[core/brain.py]
        Patrol[patrol.py]
        WebUtils[core/web_utils.py]
    end
    
    subgraph Docker Infrastructure
        OpenClaw[sato-openclaw-core]
        MQTT[sato-mqtt-broker]
        BitNet[sato-bitnet-server]
    end
    
    subgraph Data Layer
        DB[(data/brain.db)]
        Mem[(data/memory/)]
        Config[(config/openclaw.json)]
        ConfigEnv[(config/global.env)]
        TempPrompts[(data/temp_prompts/)]
    end
    
    Orchestrator <-->|プロンプトファイル渡し| TempPrompts
    TempPrompts -->|docker exec| OpenClaw
    OpenClaw <-->|コンテキスト同期| Config
    OpenClaw <-->|API通信| GeminiOllama[Gemini / Qwen / BitNet API]
    
    Brain <--> DB
    Patrol -->|定期クローリング| WebUtils
    WebUtils -->|知識要約・登録| Brain
    Orchestrator -->|ベクトル検索| Brain
```

## 3. ディレクトリ構成
ルートディレクトリ: `multi-agent-AI/`

```text
├── agents/             # 各役割のエージェントプロンプト設定 (IDENTITY.md)
│   ├── ga/             # 受付・窓口担当
│   ├── management/     # 過去の会話や文脈を引き出す担当
│   ├── planning/       # 最終的な考察・思考コア（クローン本体）
│   └── research/       # Web等の調査担当
├── config/             # システム全体の設定ファイル
│   ├── openclaw.json   # OpenClawのエンジン・プロバイダー・ワークスペース定義
│   └── global.env      # APIキーや環境変数
├── core/               # Python バックエンドロジック
│   ├── orchestrator.py # マルチエージェント推論の中央制御スクリプト
│   ├── brain.py        # SQLite3を用いたベクトル検索 / 知識DBの管理
│   └── web_utils.py    # URLスクレイピング・本文抽出ロジック
├── data/               # 永続化データディレクトリ (Dockerと共有)
│   ├── brain.db        # 知識データベース (SQLite)
│   ├── memory/         # 長期記憶・チャットログ格納
│   └── temp_prompts/   # Windows-WSL間通信用の一時プロンプトファイル配置場所
├── infrastructure/     # Dockerや初期化用スクリプト
│   ├── web_ui.py       # StreamlitによるUI描画ロジック
│   └── ...
├── app.py              # Streamlit Web UIのエントリーポイント
├── patrol.py           # 自律的なWeb巡回と知識収集のバッチスクリプト
├── docker-compose.yml  # コンテナ群の環境定義
└── start_all.bat       # Windows用の一括起動スクリプト
```

## 4. 主要コンポーネント詳細

### 4.1 Orchestrator (`core/orchestrator.py`)
システムの中核となる制御盤です。Web UIから送られてきたユーザーの指示の内容を解析し、必要なエージェントを順番に呼び出します。
*   **エンジン切り替え制御:** ユーザーがUIでGemini, Qwen, BitNet等を切り替えた際、変更がある場合のみ `openclaw.json` を上書きし、`time.sleep(5)` でOpenClawゲートウェイの自動再起動を待つ安全な機構を持ちます。
*   **堅牢なプロンプト受け渡し機能:** Windowsのコマンドライン文字数制限やWSLのパイプエラーを回避するため、長大なプロンプト（ユーザーのクエリや検索した過去の知識）を一旦 `./data/temp_prompts/` にファイル出力し、コンテナ内でファイルから読み込ませる (`cat ... | openclaw agent ...`) キャッシュパイプラインを実装しています。

### 4.2 Brain (`core/brain.py`)
ユーザーが入力した知識や、パトロールが拾ってきたWeb記事をベクトル化（埋め込み表現）し、SQLiteファイル (`brain.db`) に保存します。
推論時にはCos類似度計算を行い、質問内容に最も関連の高い過去の知識を抽出し、Orchestratorへ返します。

### 4.3 Patrol (`patrol.py`)
バックグラウンドで動作する自律クローラーです。指定されたURLリストやキーワードからWeb記事を取得し、LLMを用いて内容を要約、ハッシュタグ（トピック）を抽出した上で、Brainへ「新しい知識」としてストックし続けます。これにより、クローンは日々新しい知識を獲得します。

### 4.4 エージェント群 (`agents/*`)
各ディレクトリには `IDENTITY.md` が格納されており、これらがLLMに対する「システムプロンプト」として機能します。
*   **GA:** フランクで人間味のあるインターフェース担当。
*   **Planning:** 佐藤氏のクローンコア。佐藤氏のバックボーンに基づいて総合的な考察を出力。※「IT歴45年」等の経歴を表面上自慢しないようにプロンプトで制御されています。

### 4.5 インフラ (Docker)
*   `openclaw-core`: ベースとして `ghcr.io/openclaw/openclaw` を使用。内部で `openclaw gateway` プロセスが常駐しており、API通信を制御します。
*   `bitnet-server`: 実験的な1-bit LLMのホスト環境（Tool Calling非対応のため、現状はシステム側でエラーを返すよう制御）。

## 5. 構築・再構築の手順

このシステムを他の環境で同一構築するための手順です。

1. **前提環境:**
   *   Windows 10/11 + WSL2 (Ubuntu 24.04推奨)
   *   Docker Desktop (WSL2 Integration有効化)
   *   Python 3.10以上
2. **プロジェクトの配置:**
   *   上記のディレクトリ構成を環境内にクローンまたはコピーします。
3. **環境変数・APIキーの設定:**
   *   `config/global.env` ファイル内に `GLOBAL_API_KEY` （Gemini等）を設定します。
4. **Pythonモジュールのインストール:**
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
5. **Dockerコンテナの起動:**
   ```bash
   docker-compose up -d
   ```
   *初回起動時にMosquittoやOpenClawのイメージがPullされます。*
6. **システムの起動:**
   ルートディレクトリの `start_all.bat` を実行することで、文字化けを防ぎつつ、背後でパトロールスクリプトをデーモン起動し、ブラウザでWeb UI (Streamlit) を開きます。

## 6. 最新の技術的留意点 (2026-03-15時点でのノウハウ)

1. **OpenClawのGateway再起動問題:**
   OpenClawの仕様により、再起動中にエージェントプロセス(`openclaw agent`)を呼び出すと通信ができず推論結果が空(`[エラー] planning: Unknown Error`)になります。そのため、`orchestrator.py` 側で設定の重複適用を避け、真の変更時のみ再起動のウェイト時間を設ける回避処理が必須です。
2. **Windows / WSL 間の長文データのパイプ渡し不可避の挙動:**
   Windowsホスト側のスクリプトからWSLを経由してコンテナ内のプロセスへ、1万文字レベルの長文を標準入力で流し込むと文字抜けや強制終了(`exit code 137 / 1`)が発生します。そのため、ホスト・コンテナ間で共有されている永続ボリューム (`/app/data`) 経由でのテキストファイル渡しを必ず行う設計としています。
3. **Local BitNet 搭載の制約:**
   OpenClawシステムは外部関数呼び出し(Tool Calling)を前提としていますが、ローカルの `llama-server` はこれに現状未対応です。現状ではGemini 2.5 FlashまたはQwen 3.5 (4B)を本番エンジンとして指定する必要があります。
