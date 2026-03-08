# デジタルクローン (My Digital Clone) システム仕様書

本ドキュメントは、デジタルクローン・システムの技術アーキテクチャ、データフロー、および各コンポーネントの詳細仕様をまとめた技術解説書です。

---

## 1. システム概要
「デジタルクローン」は、特定の個人の思考や知識をAIで再現・拡張することを目的に開発された、自律型ナレッジ・マネジメント・システムです。

- **コアコンセプト**: 「記憶（脳）」「探索（パトロール）」「推論（思考コア）」の3層構造。
- **特徴**: 
    - LLMを用いた多角的な情報解析（企画・調査・要約）。
    - SQLiteによる軽量かつ高速なローカルナレッジベース。
    - 24時間稼働する自律パトロール機能。
    - 手動による詳細なWebページ深掘りクロール。

---

## 2. システム・アーキテクチャ

システムは大きく分けて以下の4つの主要層で構成されています。

```mermaid
graph TD
    User((ユーザー)) <--> UI[Streamlit Web UI]
    
    subgraph "制御層 (Orchestration)"
        UI <--> OR[Orchestrator]
        OR <--> Agents[Agent Nodes / LLMs]
    end
    
    subgraph "記憶層 (Persistence)"
        OR <--> Brain[Brain API]
        Brain <--> DB[(SQLite Database)]
    end
    
    subgraph "収集層 (Crawling/Discovery)"
        Patrol[Auto Patrol] --> OR
        Scraper[Manual Scraper] --> OR
        Web[World Wide Web] --> Crawler[Web Crawler / SimpleCrawler]
        Crawler --> Patrol
        Crawler --> Scraper
    end

    style DB fill:#f9f,stroke:#333,stroke-width:2px
    style Agents fill:#bbf,stroke:#333,stroke-width:2px
    style Brain fill:#dfd,stroke:#333,stroke-width:2px
```

---

## 3. 主要データフロー

### 3.1 ユーザーチャット・推論フロー
ユーザーの質問に対し、脳内知識を優先的に参照し、不足があれば自動でWeb調査・学習を行うハイブリッド・パイプラインです。

```mermaid
sequenceDiagram
    participant U as ユーザー
    participant UI as Web UI
    participant O as Orchestrator
    participant B as Brain (SQLite)
    participant A as LLM (Gemini/Qwen)

    U->>UI: メッセージ入力
    UI->>O: 推論リクエスト
    O->>B: 関連知識の検索 (get_context_for)
    B-->>O: 既存知識 or 知識なし

    alt 知識不足の場合
        O->>A: Researchエージェント呼び出し
        A-->>O: 最新のWeb調査結果 (Facts)
        O->>B: 新しい知識として保存 (brain_store)
        O->>B: タグの自動抽出・登録
    end

    O->>A: Planningエージェント呼び出し (コンテキスト付)
    A-->>O: 最終的な回答レポート
    O->>UI: 回答表示
    UI->>U: レポート閲覧
```

### 3.2 自律パトロール・学習フロー
バックグラウンドで定期的にトピックを巡回し、興味のある情報を自動的に脳へ蓄積します。

```mermaid
graph LR
    subgraph "Patrol Loop"
        Start[定期実行 or 手動開始] --> List[トピックリスト読み込み]
        List --> Loop{トピック毎に処理}
        Loop --> Skip[既読チェック]
        Skip -- 既読 --> Loop
        Skip -- 未読 --> Search[Web調査 / クロール]
        Search --> Store[Brainに保存]
        Store --> Judge[興味・有益性判定]
        Judge --> Tag[タグ抽出・関連度更新]
        Tag --> Cost[コスト計算・上限チェック]
        Cost --> Loop
        Loop --> End[状態保存・完了報告]
    end
```

---

## 4. コンポーネント詳細

### 4.1 記憶の「脳」 (Brain)
- **データベース**: SQLite
- **保存形式**: 本文(body)は `gzip` 圧縮してBLOB形式で保存。ストレージ効率を最大化。
- **テーブル構造**:
    - `knowledge`: 知識の本体（タイトル、要約、圧縮本文、ソース、関連度など）。
    - `tags`: カテゴリ分け用のキーワード。
    - `knowledge_tags`: 知識とタグの多対多リレーション。
    - `interests`: ユーザーが興味を示したキーワード（パトロールの優先順位に使用）。

### 4.2 思考の「オーケストレーター」 (Orchestrator)
複数の専門エージェントを使い分けます。
- **Research Agent**: ブラウザツールや検索ツールを駆使し、生の情報を収集。
- **Planning Agent**: 収集した情報を要約し、ユーザーの人格・文脈に沿ったレポートを作成。
- **Audit Agent**: 保存前の情報の正確性や重複をチェック（オプション）。

### 4.3 収集の「クローラー」 (Crawler)
- **SimpleCrawler (web_utils.py)**: `urllib` と `html.parser` を使用した、依存関係の少ない高速なクローラー。
- **ScrapeIdeas (scrape_ideas.py)**: 
    - ステップ1: 起点URLから重要そうなリンクをLLMに選別させる。
    - ステップ2: 選定されたリンク先を深掘り解析。
- **CloudScraper**: CloudflareなどのBot対策があるサイトを回避するための強化レイヤー。

---

## 5. 技術的特徴と工夫

### 5.1 言語モデルの切り替え (Hybrid AI Engine)
- **Gemini 2.5 Flash**: 高速かつ高度な推論、広範なWebツール利用。
- **Local Qwen (4B)**: ローカル環境で動作。機密情報の処理やオフライン動作に対応。
- **フォールバック機構**: 小型モデルがツール呼び出しに失敗した場合、自動的に簡易検索(DuckDuckGo等)に切り替える堅牢な設計。

### 5.2 処理効率の最適化
- **バッファリング解除**: `subprocess` 実行時に `-u` フラグを使用し、ログをリアルタイムにUIへ流し込む。
- **差分学習**: 同一URLや類似トピックは `datetime` チェックにより重複調査を回避。
- **Content-based Tagging**: トピック名だけでなく、取得したニュース本文からもタグを自動抽出。

### 5.3 環境対応
- **WSL (Windows Subsystem for Linux)**: Windowsからパス変換を行いつつ、Linux上のPython環境を透過的に利用。
- **仮想環境 (venv)**: `include-system-site-packages = true` 設定により、OS側のライブラリも安全に活用。

---

## 6. データモデル図

システムの中心となるデータベースの関連図です。

```mermaid
erDiagram
    KNOWLEDGE ||--o{ KNOWLEDGE_TAGS : relates
    TAGS ||--o{ KNOWLEDGE_TAGS : categorized_by
    KNOWLEDGE {
        int id PK
        string title
        string summary
        blob body "Compressed Gzip"
        string source
        float relevance
        datetime created_at
    }
    TAGS {
        int id PK
        string name "Unique"
    }
    INTERESTS {
        int id PK
        string keyword
        int weight
        datetime created_at
    }
```

---

## 7. 運用と拡張性
- **設定管理**: `settings.json` によりUI上の設定を永続化。
- **巡回強度**: スライダーにより、1回あたりの調査トピック数を動的に変更可能。
- **エージェント拡張**: `agents/` ディレクトリに新しいプロンプト定義を追加することで、法律学、医療、工学などの専門知識層を容易に拡張可能。

---
以上。
