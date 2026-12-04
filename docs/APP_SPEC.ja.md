# MCULauncher アプリ仕様書（v0.6 / 実機1台で確認）

> **状態：** ランチャー v1.6（ビルド `MCU.261205.010.S`）に対応。画面・ボタン・メニュー・Wi-Fi通信は実機で動作を確認しました。通信の所要時間、空きRAM、電池の持ちは、まだ測っていません。関数名、数値、ルールは変わる可能性があります。
> プロジェクト名：**MCULauncher**（リポジトリ：`mcu-launcher`）。Raspberry Piは、Raspberry Pi Ltdの商標です。このプロジェクトは、Raspberry Pi Ltdとは関係がなく、承認も受けていません。

この文書だけを読み、`/apps/<app_name>.py` を **1ファイル** 作成する。ランチャー本体は参照・変更しない。（English: [APP_SPEC.md](APP_SPEC.md)）

## 対象と配置

- **ハードウェア:** Raspberry Pi Pico 2 W（RP2350、MicroPython Pico 2 W ビルド）＋ Waveshare Pico-LCD-1.3（240x240、スティック＋ボタン4つ）
- **実行モデル:** 同時に動くアプリは1つだけ。`run(ctx)` が `return` すると、ランチャーがメニューに戻る。
- **ファイル構成:**
  - `/main.py` — ランチャー（編集しない）
  - `/config.py` — Wi-Fi、サーバーURL、トークン（アプリから読まない、書き込まない）
  - `/apps/<name>.py` — 1ファイル = 1アプリ（コピーまたはストア経由で追加、ホーム編集メニュー・ストア・PCから削除。`_` で始まるファイルは無視される）

## アプリが必ず持つもの

- `NAME: str` — メニューに出す名前。1×1のホーム画面では `size=2` で描くので、全角7文字または半角15文字まできれいに入る。それを超える場合は `size=1` に縮小され、選択中に自動で横スクロール（マーキー）する（2×2・3×3のグリッド表示でも長い名前は省略＋マーキー表示になる）。1行の文字列リテラルで書く（`NAME = "時計"`）。ランチャーは、アプリをimportせず、ファイルの文字から読み取る。
- `ICON: str` — 任意。ドット絵のアイコン。こちらも1行の文字列リテラルで、`"<幅>x<高さ>:<16進数>"` の形にする。1ピクセル1ビット、上の行から順に、各行は1バイト単位に切り上げ、いちばん左のピクセルが最上位ビット。最大64x64で、**32x32を推奨**（128バイト＝16進数256文字）。小さいアイコンは、1×1では64x64の枠（2×2・3×3グリッド、ドック、ストア一覧では32x32の枠）に収まる整数倍に拡大される。`ICON` を書かないと、`NAME` の頭文字を枠で囲んだ表示になる。
- `def run(ctx) -> None` — 唯一の入口。**importしたときに処理を実行しない。**

## 使えるもの・制約

- **使えるimport:** MicroPython標準の `time`、`json`、`random`、`math`、`gc` のみ。設定アプリなどの内蔵アプリは、ランチャー内部もimportしているが、外部のアプリはしてはいけない。
- **禁止:** ピン・SPI・Wi-Fiの直接操作、アプリ内の秘密情報、生のRGB565の数値、100msを超えるブロック待機（下で挙げる通信などを除く）。
- **メモリ（仮）:** チップのSRAMは520KBだが、全画面フレームバッファ（`240 x 240 x 2` バイト、約112.5KB）、MicroPython、Wi-Fiドライバ、ランチャーで使うので、アプリに残る量はずっと少ない。1回の確保は約50KB未満に収める（実機の空きRAMを測って確定する。設定アプリの「情報」タブで見られる）。大きなオブジェクトは、`return` の前に解放する。ランチャーが、アプリの起動前と終了後に `gc.collect()` を実行する。
- **エラー:** 捕捉されない例外は、ランチャーが受け止める（エラー画面を出してメニューに戻る）。それでも、通信と時刻の `None` は、アプリ側で処理する。

## `ctx` API リファレンス

アプリが使ってよいAPIは、これだけ。

### `ctx.screen`（240x240の画面）

| メンバー / メソッド | 仕様 |
|---|---|
| `width`, `height` | `240`, `240` |
| `BLACK`, `WHITE`, `RED`, `GREEN`, `BLUE` | 色の定数。`GREEN` は、ユーザーが選んだ**テーマカラー**（初期値 `#00FF00`）なので、強調や選択中の表示に使う |
| `rgb(r, g, b) -> Color` | 各0〜255。色の値を返す（等しいかの比較だけ。計算や、生のRGB565の数値を書かない。ST7789のバイト順はランチャーが処理する） |
| `clear(color=BLACK)` | フレームバッファを塗りつぶす |
| `text(s, x, y, color=WHITE, size=1)` | 文字を描く。`(x, y)` は、最初の文字マスの左上。折り返しなし、画面の端で切れる |
| `text_width(s, size=1) -> int` | `s` の幅（ピクセル）。中央寄せなどは、幅を決め打ちせず、これを使う |
| `rect(x, y, w, h, color, fill=False)` | 四角を描く |
| `bitmap(w, h, data, x, y, color=WHITE, scale=1)` | 1ビットの画像を、1色で描く。`data` は `bytes` か16進数の文字列（`ICON` と同じ並び）。`scale` は、1ピクセルを `scale x scale` に拡大する。画面の外は切れる |
| `show()` | フレームバッファを画面に送る。変わったときだけ再描画する |
| `show_rows(y, h)` | `y` 行目から `h` 行だけを送る（小さな変化のときに速い）。タイマーのポップアップは描かない。普通の再描画は `show()` を使う |

**文字サイズの基準:** `size=1` で、半角（ASCII）は `8 x 16 px`、全角（日本語）は `16 x 16 px`。`size=N` は、幅と高さをどちらも `N` 倍にする。

| `size` | 半角の文字数 / 行 | 全角の文字数 / 行 | 行数 / 画面 |
|---|---|---|---|
| 1 | 30 | 15 | 15 |
| 2 | 15 | 7 | 7 |
| 3 | 10 | 5 | 5 |

**フォント:** 全角は美咲ゴシックの8x8ビットマップフォントを2倍の大きさで描く（JIS X 0208相当、約6,900字）。ASCIIは、MicroPython内蔵の8x8フォントを縦に2倍にして8x16で描く。フォントに無い文字は、空の四角になる。アンチエイリアスはなく、半角と全角で太さの見え方が少し違う。

### `ctx.input`（入力）

- **`poll() -> str | None`**: 通常はブロックしない。キューにある最も古いイベントを返す。なければ `None`。キューは8個まで（いっぱいのときは、新しいイベントを捨てる）。
- **`poll()` を呼ぶこと:** ボタンは **`poll()` の中でだけ**読まれる。呼び出しの間に押して離した操作は、取りこぼすので、20〜50msごとに呼ぶ。
- **発火のしかた:** エッジ検出で、押した瞬間に1回だけ発火する。離したときのイベントはない。スティックの4方向（`"up"`、`"down"`、`"left"`、`"right"`）は、押し続けると**自動リピート**する（最初のリピートまで約0.55秒、その後は約0.13秒おき）。
- **イベント:** `"up"`、`"down"`、`"left"`、`"right"`、`"press"`（スティックの押込）、`"a"`、`"b"`、`"x"`、`"y"`、`"back"`、`"wake"`。
- **`"back"`:** **Y**ボタンの長押し（約0.6秒）。意味は、いつでも「アプリを終わる」で、すぐに `run` から `return` する。Yの短押しは、離したときに `"y"` が発火する。サブ画面で1つ戻るときは `"b"` を使う。
- **予約された組み合わせ（スクリーンショット）:** **Y**を押したまま（Yを押してから約0.6秒以内に）**A**を押すと、どの画面でもスクリーンショットを撮る。そのAの押下はランチャーが消費し、Yの押下も `"y"` や `"back"` としては届かない。アプリは、Y+Aを独自の用途には使えない。
- **`"wake"`:** スリープから画面が戻ったとき、または、ロックを解除したあとに届く。画面を起こした押下は**消費**され、普通のイベントとしては届かない。`"wake"` を受けたら、**画面全体を描き直し**、時間に関わる表示を更新する。ロック画面が出ている間、`poll()` は、ロックが解除されるまで戻らず、解除後に `"wake"` を返す。
- **`"x"`:** ホーム画面では、Xはスリープになる。アプリの中では、普通のイベント。

### `ctx.net`（通信）

| メソッド | 仕様 |
|---|---|
| `connected() -> bool` | Wi-Fiがつながっていれば `True`（すぐ返る） |
| `post_json(path, data) -> Any \| None` | `SERVER_URL + path` へ `data`（`dict`）をPOSTする。成功したら、解析したJSONを返す。失敗やタイムアウトなら `None` |
| `get_json(path) -> Any \| None` | GETして、JSONを解析する。失敗やタイムアウトなら `None` |

- **ブロックとタイムアウト:** どちらも、完了かタイムアウトまで止まる。タイムアウトはランチャーが決める（仮：**通信の1段階ごと**に5秒。DNSとTLSで、1回の通信に6〜8秒かかることがある。タイムアウトを無視するWi-Fiライブラリだと、もっと長くなる）。
- **通信中の入力:** 止まっている間は入力を**読まない**。通信中のボタン（`"back"` を含む）は、キューに溜まらず、**失われる**。
- **必ずやること:** `post_json` / `get_json` の**前に**、「送信中」を出す。自分で描いて `show()` するか、`ctx.loading("...")` を呼ぶ。`{}` のような空のJSONも成功なので、結果は必ず `is not None` で確認する（真偽では判定しない）。

**システム向けのメソッド**（設定アプリが使う。普通のアプリはほぼ使わない。ブロックするメソッドの実行中は入力が失われる）:

| メソッド | 仕様 |
|---|---|
| `scan_wifi() -> list[(ssid, rssi, auth)]` | 近くのアクセスポイントを、電波の強い順に返す。数秒かかる |
| `connect_now(ssid, password, timeout_ms=10000) -> bool` | いま接続して、最大 `timeout_ms` 待つ。入力した情報は、再接続のために覚えておく |
| `sync_time() -> bool` | いまNTPで時計を合わせる |
| `set_hostname(name)` | 端末のホスト名を更新する（ASCII名のみ） |
| `current_ssid() -> str`、`wifi_state() -> "ok" \| "off"`、`wifi_rssi() -> int \| None`、`wifi_bars() -> 0〜4` | 状態の確認（すぐ返る） |

### `ctx.storage`（保存）

- **`load(key, default=None) -> Any`**: このアプリ専用の、JSONで表せる値を読む。リストや辞書は、コピーが返る。
- **`save(key, value) -> None`**: JSONで表せる値を書く。**値が変わったときだけ呼ぶ**（フラッシュを守るため、毎ループは呼ばない）。ランチャー側も、同じ値の書き込みは飛ばす。1アプリの合計は、約32KB（32,768バイト）まで。超えると `ValueError` になる。
- データは、`/data/<アプリ名>.json` に平文で入る。PCから読まれて困る秘密は、入れない。ストアやホームの編集メニューからアプリを削除するとき、ユーザーはデータを残すか一緒に削除するかを選べる。

### `ctx.time`（時計）

- **`now() -> tuple[int, ...] | None`**: 日本時間の `(年, 月, 日, 時, 分, 秒)`。ランチャーが時刻合わせをするまでは `None`。使う前に必ず確認する。

### `ctx.power`（バックライトと無操作）

- 無操作が続くと、バックライトが消える（時間は、ユーザーが設定アプリで決める。初期値60秒、`0` なら消えない）。画面が消えている間も、アプリは動き続ける。画面を起こした押下は消費されて、`"wake"` イベントに置き換わる（`ctx.input` を参照）。
- **`keep_awake(on: bool)`**: `True` の間、バックライトを点けたままにする（時計・タイマー向け）。`run` が戻ると、自動で `False` に戻る。
- **`screen_on() -> bool`**: バックライトが点いている間は `True`。`False` のときは、再描画を省く。
- **設定アプリ向け:** `get_brightness() -> int` / `set_brightness(pct)`（10〜100）、`get_idle_seconds() -> int` / `set_idle_seconds(seconds)`。普通のアプリは、ユーザーの設定を変えない。
- 「自動スリープ時にロック」がONのとき（初期値）、画面が戻るとロック画面が先に出る：Aを押し、パスコードがあれば入力する。ランチャーが `poll()` の中で処理する。
- 電源オフとディープスリープのAPIはない。

### `ctx.timer` と `ctx.sw`（共有のタイマーとストップウォッチ）

タイマー1つとストップウォッチ1つを、全アプリで共有する。アプリを出ても動き続ける。1×1のホーム画面では下部（2×2・3×3のグリッド表示では上部中央）に状態が出て、タイマーが終わると、どの画面でもポップアップが出る。

| オブジェクト | メンバー |
|---|---|
| `ctx.timer` | `duration_ms`、`running`、`alarm_at`（アラームが出ている間以外は `None`）、`set_duration(ms)`、`start()`、`pause()`、`toggle()`、`reset()`、`remaining_ms()`、`dismiss_alarm() -> bool` |
| `ctx.sw` | `running`、`start()`、`pause()`、`toggle()`、`reset()`、`current_ms()` |

ポップアップは `show()` の中で自動的に描かれる。アプリは描かなくてよい。どれかのボタンを押すと、閉じる。

### `ctx.loading(msg="loading...", sync=False)`

画面を消して、読み込み中のアイコンと `msg`（中央、`size=1`）を出し、`show()` まで行う。動くアニメーションではなく、止まった1枚の絵（ブロックする処理中は動かせないため）。ブロックする処理（`ctx.net`、`scan_wifi` など）の直前に使う。`sync=True` だと、同期のアイコンになる。操作したのと同じ扱いになるので、その瞬間にバックライトは消えない。

## 基本ルールと提出前チェックリスト

1. **アプリのループでブロックしない:** `ctx.input.poll()` を、1周につき `time.sleep_ms(20)` 以内で呼ぶ（100msを超えない）。もっと長く待つとき（例：800ms）は、`time.ticks_add()` / `time.ticks_diff()` を使い、`poll()` を呼び続ける。ブロックしてよいのは、通信とシステム向けのメソッドだけ。
2. **`"back"` には必ず従う:** 受け取ったら、すぐ `run` から `return` する。
3. **`"wake"` のときと、変わったときに再描画する**（`ctx.power.screen_on()` が `False` の間は、再描画を省く）。

- [ ] `NAME` と `run(ctx)` を定義し、importしたときに何も実行しない
- [ ] `NAME`（と、あれば `ICON`）は、1行の文字列リテラル
- [ ] ループで `ctx.input.poll()` を呼び、`"back"` ですぐ `return` する
- [ ] `"wake"` で、画面全体を描き直す
- [ ] 100msを超える待機をしない（長い待ちは `time.ticks_ms()` で）
- [ ] 通信の前に、「送信中」の画面（自分で描いて `show()`、または `ctx.loading()`）を出す
- [ ] 通信の結果を `is not None` で確認する
- [ ] `ctx.time.now()` を、使う前に `None` か確認する
- [ ] `ctx.storage.save()` は、値が変わったときだけ呼ぶ
- [ ] `ctx.screen.rgb()` か定数を使い、生のRGB565の数値を書かない
- [ ] 配置は `text_width()` と文字サイズの表で決める
- [ ] ピン・SPI・Wi-Fiの直接操作と秘密情報がなく、許可されたimportだけを使う

## 例

### 最小の例

```python
import time

NAME = "Hello"


def draw(ctx):
    s = ctx.screen
    s.clear()
    s.text("Hello", 80, 110, s.WHITE, 2)
    s.show()


def run(ctx):
    draw(ctx)
    while True:
        e = ctx.input.poll()
        if e == "back":
            return
        if e == "wake":
            draw(ctx)
        time.sleep_ms(20)
```

### 定型メッセージを選んで送る

```python
import time

NAME = "送信"
PRESETS = ["帰宅", "今から行く", "ありがとう"]


def draw(ctx, index):
    s = ctx.screen
    s.clear()
    for i, p in enumerate(PRESETS):
        color = s.GREEN if i == index else s.WHITE
        s.text(p, 20, 40 + i * 40, color, 2)
    s.show()


def draw_message(ctx, msg):
    s = ctx.screen
    s.clear()
    x = (s.width - s.text_width(msg, 2)) // 2
    s.text(msg, x, 110, s.WHITE, 2)
    s.show()


def run(ctx):
    index = 0
    result_until = None
    draw(ctx, index)
    while True:
        e = ctx.input.poll()
        if e == "back":
            return
        if e == "wake":
            draw(ctx, index)

        if result_until is not None:
            if time.ticks_diff(time.ticks_ms(), result_until) >= 0:
                result_until = None
                draw(ctx, index)
        elif e == "down":
            index = (index + 1) % len(PRESETS)
            draw(ctx, index)
        elif e == "up":
            index = (index - 1) % len(PRESETS)
            draw(ctx, index)
        elif e == "press":
            ctx.loading("送信中...")
            res = ctx.net.post_json("/send", {"text": PRESETS[index]})
            draw_message(ctx, "OK" if res is not None else "NG")
            result_until = time.ticks_add(time.ticks_ms(), 800)

        time.sleep_ms(20)
```

## 未決定のこと

- ランチャー稼働中の実際の空きRAMと、1回の確保の上限
- 通信タイムアウトの最終値と、通信中に `"back"` で中断できるようにするか
- 文字入力・パスコード入力・マーキーのAPIを `ctx` に入れるか（いまは `launcher.keyboard` / `launcher.lock` / `launcher.marquee` がランチャー内部の機能で、内蔵アプリが直接importしている）
- ボタンをタイマーで裏から読み、`ctx.net` 中の押下を失わずにキューへ溜めるか
- `ctx.power` の明るさ・無操作の設定を、別の「システム用API」に分けるか
- 保存しているWi-Fiのパスワードとパスコードの、暗号化やハッシュ化
- ディープスリープと電池での動作（消費電流を測ってから）
- 表示言語の切り替え（標準は日本語。英語は、あとで追加する予定）
