# MCULauncher アプリ仕様書（Draft v0.2.1 / 未実機確認）

> **状態：下書き。** まだ実機で確認していません。関数名、数値、ルールは変わる可能性があります。
> プロジェクト名：**MCULauncher**（リポジトリ：`mcu-launcher`）。Raspberry Piは、Raspberry Pi Ltdの商標です。このプロジェクトは、Raspberry Pi Ltdとは関係がなく、承認も受けていません。

この文書だけを読み、`/apps/<app_name>.py` を **1ファイル** 作成する。ランチャー本体は参照・変更しない。（English: [APP_SPEC.md](APP_SPEC.md)）

## 環境・配置

- **対象:** Raspberry Pi Pico 2 W（RP2350 / MicroPython）+ Waveshare Pico-LCD-1.3（240×240, スティック + ボタン4個）
- **実行モデル:** 単一アプリ実行。`run(ctx)` が `return` するとランチャーのメニューに戻る。
- **ファイル構成:** `/apps/*.py`（1ファイル = 1アプリ。追加はコピー、削除はファイル削除。`_` 始まりは無視）。秘密情報は `/config.py` にあり、アプリには書かない。

## アプリの必須インターフェース

- `NAME: str` — メニュー表示名（全角4文字 / 半角8文字まで）
- `ICON: str` — 任意。内蔵アイコン名（省略時はデフォルト）
- `def run(ctx) -> None` — 唯一のエントリーポイント。**import時に処理を実行しないこと。**

## 許可モジュールと禁止事項

- **許可import:** `time`, `json`, `random`, `math`, `gc` のみ
- **禁止:** ピン・SPI・Wi-Fiの直接操作、`/config.py` の参照、秘密情報のハードコード、生RGB565数値の記述、100ms超のブロッキング待機（`ctx.net` 除く）
- **メモリ（仮）:** 総SRAM 520KBだが、フレームバッファ（約112.5KB）・MicroPython・Wi-Fi・フォント等で消費されるため空きは少ない。単一確保は約50KB未満（実機で `gc.mem_free()` 実測後に確定）。大きなオブジェクトは `return` 前に解放する（前後でランチャーが `gc.collect()` を実行）。
- **例外:** 未捕捉例外はランチャーがエラー画面を出してメニューへ戻す。ただし通信・時刻の `None` はアプリ側で処理する。

## `ctx` API リファレンス

### `ctx.screen`（描画・240×240）

| メンバー / 関数 | 仕様・制約 |
|---|---|
| `width`, `height` | `240`, `240` |
| `BLACK`, `WHITE`, `RED`, `GREEN`, `BLUE` | 色定数 |
| `rgb(r, g, b) -> Color` | 各0〜255。返り値は不透明値（等価比較のみ可、演算・生RGB565禁止。ST7789バイト順はランチャーが吸収） |
| `clear(color=BLACK)` | バッファ塗りつぶし |
| `text(s, x, y, color=WHITE, size=1)` | `(x, y)` は1文字目の左上。折り返しなし・画面外はクリップ |
| `text_width(s, size=1) -> int` | 描画幅(px)。中央・右寄せは決め打ちせずこれを使う |
| `rect(x, y, w, h, color, fill=False)` | 矩形描画 |
| `show()` | 画面転送。変化時のみ再描画する（毎ループ描画禁止） |

**文字サイズ基準（仮・フォント決定後に確定）:** `size=1` で半角 `8×16px` / 全角 `16×16px`、`size=N` で幅・高さともN倍。

| size | 半角 / 行 | 全角 / 行 | 行数 / 画面 |
|---|---|---|---|
| 1 | 30 | 15 | 15 |
| 2 | 15 | 7 | 7 |
| 3 | 10 | 5 | 5 |

**フォントの現状:** 今のランチャーには仮のフォント（ASCIIのみ、8×16px）しか入っていません。日本語フォントを入れるまで、日本語の文字は空の四角で描かれます（「未決定のこと」を参照）。それでも、アプリは上の基準で書いてください。

### `ctx.input`（入力）

- **`poll() -> str | None`**: 非ブロッキング。イベントキュー（最大8件、満杯時は新規破棄）から最古の1件を返す。
- **イベント種別:** `"up"`, `"down"`, `"left"`, `"right"`, `"press"`（スティック押込）, `"a"`, `"b"`, `"x"`, `"y"`, `"back"`
- **検出仕様:** エッジ検出（押下時に1回のみ、長押しリピート・離しイベントなし）。**`poll()` 呼び出し時のみボタンを読む**ため、20〜50ms間隔で呼ぶこと。
- **戻る操作:** `"back"` は常にアプリ終了（即 `return`）。アプリ内の1階層戻りは `"b"` を使う。`"back"` が長押し共有ボタンの場合、短押し側は離した瞬間に発火（仮）。

### `ctx.net`（通信）

| 関数 | 仕様・制約 |
|---|---|
| `connected() -> bool` | Wi-Fi接続状態（即時返却） |
| `post_json(path, data) -> Any \| None` | 設定済みサーバーへJSON POST。失敗・タイムアウト時は `None` |
| `get_json(path) -> Any \| None` | JSON GET。失敗・タイムアウト時は `None` |

- **ブロッキング:** 通信中は停止する（タイムアウトは通信1段階ごとに仮5秒。DNS/TLSを含め6〜8秒かかる場合あり）。
- **通信中の入力:** `poll()` が呼ばれないため、**`"back"` を含む全ボタン押下が失われる。**
- **必須作法:** 呼び出し前に「送信中」画面を描画して `show()` する。成功でも `{}` が返り得るため、判定は必ず `is not None` を使う。

### `ctx.storage`（永続保存）

- **`load(key, default=None) -> Any`**: アプリ固有のJSON互換データを取得。
- **`save(key, value) -> None`**: 保存。**値が変わったときだけ呼ぶ（毎ループ呼び出し禁止・フラッシュ寿命対策）。**

### `ctx.time`（時刻）

- **`now() -> tuple[int, ...] | None`**: JSTの `(year, month, day, hour, minute, second)`。時刻未同期時は `None` を返すため必ず確認する。

### `ctx.power`（電源・バックライト）

- 無操作が続くとランチャーがバックライトを消灯する（仮60秒）。復帰時の最初の押下は点灯に消費され、アプリには届かない。
- **`keep_awake(on: bool)`**: `True` で自動消灯を抑止（時計・タイマー用）。`return` 時にランチャーが `False` に戻す。
- **`screen_on() -> bool`**: 点灯状態。消灯中もアプリは動き続けるため、再描画をスキップする。
- 電源オフAPI・深いスリープAPIはv0では非対応。

## 実装ルール・完了チェックリスト

- [ ] `NAME` と `run(ctx)` があり、import時に処理が走らない
- [ ] メインループは `time.sleep_ms(20)` 程度で `ctx.input.poll()` を回し、100ms超の待機をしない（長い待機は `time.ticks_add` / `time.ticks_diff` を使う）
- [ ] `"back"` を受けたら即 `return` する
- [ ] 通信前に「送信中」を描画して `show()` し、結果は `is not None` で判定する
- [ ] `ctx.time.now()` は `None` チェックしてから使う
- [ ] `ctx.storage.save()` は値が変わったときだけ呼ぶ
- [ ] 色は `rgb()` か定数のみ、レイアウトは `text_width()` と文字サイズ表を使う
- [ ] 許可モジュール以外・ハード直接操作・秘密情報を含まない

## 例

### 最小の例

```python
import time

NAME = "Hello"

def run(ctx):
    s = ctx.screen
    s.clear()
    s.text("Hello", 80, 110, s.WHITE, 2)
    s.show()
    while True:
        if ctx.input.poll() == "back":   # アプリを終わる
            return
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
        color = s.GREEN if i == index else s.WHITE   # 選択中は緑
        s.text(p, 20, 40 + i * 40, color, 2)
    s.show()

def draw_message(ctx, msg):
    s = ctx.screen
    s.clear()
    x = (s.width - s.text_width(msg, 2)) // 2        # 中央寄せ
    s.text(msg, x, 110, s.WHITE, 2)
    s.show()

def run(ctx):
    index = 0
    result_until = None          # 結果表示中でなければ None
    draw(ctx, index)
    while True:
        e = ctx.input.poll()
        if e == "back":
            return

        if result_until is not None:
            # 結果表示中：止まらずに待つ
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
            draw_message(ctx, "送信中...")            # 通信の前に表示する
            res = ctx.net.post_json("/send", {"text": PRESETS[index]})
            draw_message(ctx, "OK" if res is not None else "NG")   # is not None で確認する
            result_until = time.ticks_add(time.ticks_ms(), 800)    # 800ms、止まらずに待つ

        time.sleep_ms(20)
```

## 未決定のこと（実機で確定する）

- 日本語ビットマップフォントの選定と収録文字（上の文字サイズの基準が決まる）
- `"back"` に割り当てる物理ボタン（長押し案。今のコードは仮にYボタン）
- ランチャー稼働中の実際の空きRAM（`gc.mem_free()`）と、単一確保の上限
- 通信タイムアウトの最終値と、通信中に `"back"` で中断できるようにするか
- `ctx.input` に方向キーの自動リピートや `held(name)` を足すか
- `ctx.screen` にアイコン描画の補助関数を足すか
- 無操作の消灯時間、復帰の押下を消費する挙動、深いスリープ（電池での消費電流を測ってから）
- ボタンをタイマー割り込みで裏から読み、`ctx.net` 中の押下を失わずキューに溜めるか
