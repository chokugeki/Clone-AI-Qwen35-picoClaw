# Cloudflare Tunnel による API 外部公開ガイド

Cloudflare Tunnel（旧 Argo Tunnel）は、自宅のネットワーク設定（ルーターのポート開放）を一切変更せずに、特定のドメイン（例: `qwen.yourdomain.com`）を通じてローカルのサービスを安全にインターネット公開できる技術です。

## 1. Cloudflare Tunnel の仕組みとメリット

### 仕組み
通常、外部から自宅にアクセスするには「家の門（ルーター）」を開ける必要がありますが、Tunnel は**「家の中から Cloudflare に向かって専用のトンネルを掘る」**イメージです。Cloudflare のサーバーを経由して通信するため、自宅の IP アドレスが直接公開されることがなく、非常に安全です。

### メリット
*   **ポート開放不要:** ルーターの設定をいじる必要がありません（二重ルーター環境でも動作します）。
*   **固定IP不要:** 自宅の IP が変わっても Cloudflare が自動的に追従します。
*   **セキュリティ:** Cloudflare の強力な防御機能（WAFやDDoS対策）を利用できます。
*   **SSL対応:** `https://` による暗号化通信が標準で提供されます。

---

## 2. 必要な準備
1.  **独自ドメイン:** お名前.com や Cloudflare 等で取得したドメインが必要です。
2.  **Cloudflare アカウント:** そのドメインの管理（DNS設定）を Cloudflare に委譲している必要があります。
3.  **クレジットカード/デポジット:** Tunnel 自体は無料で使えますが、登録に支払い情報の入力が必要な場合があります（「Zero Trust」プランの範囲内であれば課金はされません）。

---

## 3. 設定手順（ダッシュボード方式）

現在、最も簡単なのはブラウザ上のダッシュボードから全て設定する方法です。

### ① トンネルの作成
1.  [Cloudflare Zero Trust ダッシュボード](https://one.dash.cloudflare.com/)にアクセスします。
2.  「Networks」→「Tunnels」を開き、「Create a tunnel」をクリックします。
3.  「Cloudflared」を選択し、トンネルに名前（例: `my-home-server`）を付けて保存します。

### ② コネクタのインストール
1.  表示された画面でホスト OS（Windows）を選択します。
2.  表示されたコマンド（`cloudflared.exe service install ...`）をメインPCの**管理者権限プロンプト**でコピー＆ペーストして実行します。
3.  ステータスが「Healthy」になれば、トンネルがつながっています。

### ③ 公開設定（Public Hostname）
1.  「Public Hostname」タブで「Add a public hostname」をクリックします。
2.  **Subdomain:** `qwen`（任意）
3.  **Domain:** あなたのドメインを選択
4.  **Service Type:** `HTTP`
5.  **URL:** `localhost:11434`
6.  「Save hostname」を押して完了です。

これで、世界中のどこからでも `https://qwen.yourdomain.com` を通じてあなたの Qwen API にアクセスできるようになります。

---

## 4. セキュリティの強化（Zero Trust Access）
このままではURLを知っている人全員があなたの Qwen を使えてしまいます。自分だけが使えるようにするには、Cloudflare の **Access** 機能を組み合わせます。

1.  「Access」→「Applications」で新しいアプリケーションを追加します。
2.  先ほどのドメイン（`qwen.yourdomain.com`）を対象にします。
3.  ポリシーで「特定のメールアドレス」や「Googleログイン」などによる認証をかけます。

---

## 5. Tailscale との使い分け
*   **Tailscale:** 「自分（または特定の仲間）」だけが専用ソフトを入れて通信する。最も手軽で安全。
*   **Cloudflare Tunnel:** 「Web標準（https）」として公開する。ブラウザから直接アクセスしたり、外部のWebサービスと連携させたりする場合に便利。

まずは **Tailscale** で動作確認を行い、より本格的に運用したい場合に **Cloudflare Tunnel** に挑戦されるのがおすすめです。
