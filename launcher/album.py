import gc
import json
import os
import socket
import time

import network

from launcher import qrcode, screenshot
from launcher.net import DEFAULT_DEVICE_NAME, is_ascii_name
from launcher.storage import Storage

THUMB_SIZE = 60
GRID_XS = (12, 90, 168)
GRID_YS = (26, 90, 154)
CHUNK_SIZE = 4096

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#ffffff;color:#111827;font-family:"Noto Sans JP",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:720px;margin:0 auto;padding:16px}
.heading{margin:0 0 14px;font-size:17px;font-weight:700;color:#111827;word-break:break-all}
.top{margin-bottom:14px;display:none}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:14px}
.card{display:flex;flex-direction:column;gap:8px}
.preview{width:100%;aspect-ratio:1/1;background:#f3f4f6;border-radius:8px;overflow:hidden}
.preview img{width:100%;height:100%;image-rendering:pixelated;display:block}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;width:100%;padding:9px 12px;border-radius:8px;border:1px solid #111827;background:#111827;color:#ffffff;font-size:13px;font-weight:600;text-decoration:none;cursor:pointer}
.btn:disabled{opacity:.4;cursor:default}
</style>
</head>
<body>
<main>
  <h1 class="heading">__TITLE__</h1>
  <div id="top" class="top">
    <button id="saveAll" class="btn" disabled>
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
      <span>すべて保存</span>
    </button>
  </div>
  <div id="grid" class="grid"></div>
</main>
<script>
const FILES=__FILES__;
const grid=document.getElementById("grid");
const topBox=document.getElementById("top");
const saveAll=document.getElementById("saveAll");
const doneList=[];
if(FILES.length>1)topBox.style.display="block";

function rgb565ToPng(buf){
  const u8=new Uint8Array(buf);
  const c=document.createElement("canvas");
  c.width=240;c.height=240;
  const ctx=c.getContext("2d");
  const img=ctx.createImageData(240,240);
  const d=img.data;
  for(let i=0,p=0;i<u8.length;i+=2,p+=4){
    const v=(u8[i]<<8)|u8[i+1];
    const r5=(v>>11)&31;
    const g6=(v>>5)&63;
    const b5=v&31;
    d[p]=(r5<<3)|(r5>>2);
    d[p+1]=(g6<<2)|(g6>>4);
    d[p+2]=(b5<<3)|(b5>>2);
    d[p+3]=255;
  }
  ctx.putImageData(img,0,0);
  return c.toDataURL("image/png");
}

async function loadAll(){
  const cards=[];
  for(let i=0;i<FILES.length;i++){
    const pngName=FILES[i].replace(/\\.rgb$/i,"")+".png";
    const card=document.createElement("div");
    card.className="card";
    card.innerHTML='<div class="preview"></div>';
    grid.appendChild(card);
    cards.push({card,pngName});
  }
  for(let i=0;i<FILES.length;i++){
    const pv=cards[i].card.querySelector(".preview");
    try{
      const r=await fetch("/raw/"+i);
      if(!r.ok)throw new Error("HTTP "+r.status);
      const buf=await r.arrayBuffer();
      const url=rgb565ToPng(buf);
      const im=document.createElement("img");
      im.src=url;
      pv.appendChild(im);
      const a=document.createElement("a");
      a.className="btn";
      a.href=url;
      a.download=cards[i].pngName;
      a.innerHTML='<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg><span>保存</span>';
      cards[i].card.appendChild(a);
      doneList.push({url,name:cards[i].pngName});
    }catch(e){}
  }
  if(doneList.length>1){
    saveAll.disabled=false;
    saveAll.onclick=async()=>{
      for(let i=0;i<doneList.length;i++){
        const a=document.createElement("a");
        a.href=doneList[i].url;
        a.download=doneList[i].name;
        document.body.appendChild(a);
        a.click();
        a.remove();
        await new Promise(r=>setTimeout(r,350));
      }
    };
  }
}
loadAll();
</script>
</body>
</html>
"""


def _get_device_name():
    name = Storage("settings").load("device_name", DEFAULT_DEVICE_NAME)
    if isinstance(name, str) and name.strip():
        return name.strip()
    return DEFAULT_DEVICE_NAME


def _html_escape(text):
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _qr_escape(text):
    out = []
    for ch in text:
        if ch in "\\;,:\"":
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def _draw_thumbnail(screen, filename, dx, dy):
    path = screenshot.SHOTS_DIR + "/" + filename
    buf = screen._buf
    row_stride = screen.width * 2
    try:
        with open(path, "rb") as f:
            for ty in range(THUMB_SIZE):
                f.seek(ty * 4 * row_stride)
                row = f.read(row_stride)
                if len(row) < row_stride:
                    break
                dst_base = (dy + ty) * row_stride + dx * 2
                for tx in range(THUMB_SIZE):
                    src = tx * 8
                    dst = dst_base + tx * 2
                    buf[dst] = row[src]
                    buf[dst + 1] = row[src + 1]
    except OSError:
        screen.rect(dx, dy, THUMB_SIZE, THUMB_SIZE, screen.rgb(40, 20, 20), True)


def _draw_check_badge(screen, dx, dy):
    bx = dx + THUMB_SIZE - 15
    by = dy + 2
    screen.rect(bx, by, 13, 13, screen.GREEN, True)
    screen.rect(bx, by, 13, 13, screen.BLACK, False)
    pts = ((2, 6), (3, 7), (4, 8), (5, 9), (6, 8), (7, 7), (8, 6), (9, 5), (10, 4))
    for px, py in pts:
        screen.rect(bx + px, by + py, 2, 2, screen.BLACK, True)


def _draw_cell_border(screen, idx, is_sel):
    col = idx % 3
    row = idx // 3
    x = GRID_XS[col]
    y = GRID_YS[row]
    if is_sel:
        screen.rect(x - 2, y - 2, THUMB_SIZE + 4, THUMB_SIZE + 4, screen.GREEN, False)
        screen.rect(x - 1, y - 1, THUMB_SIZE + 2, THUMB_SIZE + 2, screen.GREEN, False)
    else:
        screen.rect(x - 2, y - 2, THUMB_SIZE + 4, THUMB_SIZE + 4, screen.BLACK, False)
        screen.rect(x - 1, y - 1, THUMB_SIZE + 2, THUMB_SIZE + 2, screen.rgb(55, 60, 70), False)


def _draw_grid_header_footer(screen, shots, selected):
    screen.rect(0, 0, screen.width, 22, screen.BLACK, True)
    title = "アルバム (%d/%d)" % (len(shots), screenshot.MAX_SHOTS)
    screen.text(title, 8, 3, screen.WHITE, 1)
    if selected:
        sel_txt = "選択:%d" % len(selected)
        screen.text(sel_txt, screen.width - screen.text_width(sel_txt, 1) - 8, 3, screen.GREEN, 1)

    screen.rect(0, 218, screen.width, 22, screen.BLACK, True)
    hint = "A:見る 押込:操作 Y:選択" if selected else "A:見る Y:選択 X:転送 B:戻る"
    screen.text(hint, (screen.width - screen.text_width(hint, 1)) // 2, 220, screen.rgb(155, 160, 170), 1)


def _draw_grid_full(screen, shots, cur, selected):
    screen.clear()
    _draw_grid_header_footer(screen, shots, selected)
    for i, fn in enumerate(shots[:screenshot.MAX_SHOTS]):
        col = i % 3
        row = i // 3
        x = GRID_XS[col]
        y = GRID_YS[row]
        _draw_thumbnail(screen, fn, x, y)
        if fn in selected:
            _draw_check_badge(screen, x, y)
        _draw_cell_border(screen, i, i == cur)
    screen.show()


def _draw_empty(screen):
    screen.clear()
    t1 = "アルバム (0/%d)" % screenshot.MAX_SHOTS
    t2 = "スクショがありません"
    t3 = "Yを押しながらAで撮影"
    t4 = "B / Y長押:戻る"
    screen.text(t1, (screen.width - screen.text_width(t1, 1)) // 2, 10, screen.WHITE, 1)
    screen.text(t2, (screen.width - screen.text_width(t2, 1)) // 2, 96, screen.rgb(190, 195, 205), 1)
    screen.text(t3, (screen.width - screen.text_width(t3, 1)) // 2, 126, screen.GREEN, 1)
    screen.text(t4, (screen.width - screen.text_width(t4, 1)) // 2, 214, screen.rgb(150, 150, 150), 1)
    screen.show()


def _load_full_image(screen, filename):
    path = screenshot.SHOTS_DIR + "/" + filename
    mv = memoryview(screen._buf)
    pos = 0
    try:
        with open(path, "rb") as f:
            while pos < screenshot.FRAME_BYTES:
                n = f.readinto(mv[pos:min(pos + CHUNK_SIZE, screenshot.FRAME_BYTES)])
                if not n:
                    break
                pos += n
        return True
    except OSError:
        screen.clear()
        msg = "読み込みエラー"
        screen.text(msg, (screen.width - screen.text_width(msg, 1)) // 2, 110, screen.RED, 1)
        return False


def _draw_preview_menu(screen, sel, is_checked, index, total):
    bx, by, bw, bh = 18, 60, 204, 134
    screen.rect(bx, by, bw, bh, screen.rgb(18, 22, 28), True)
    screen.rect(bx, by, bw, bh, screen.WHITE, False)

    hdr = "%d / %d" % (index + 1, total)
    screen.text(hdr, (screen.width - screen.text_width(hdr, 1)) // 2, by + 6, screen.rgb(175, 180, 190), 1)

    chk_label = "選択を解除" if is_checked else "転送リストに追加"
    items = (
        "スマホへ送る",
        chk_label,
        "この画像を削除",
        "閉じる",
    )
    for i, label in enumerate(items):
        ry = by + 26 + i * 25
        is_s = (i == sel)
        bg = screen.GREEN if is_s else screen.rgb(32, 37, 46)
        fg = screen.BLACK if is_s else (screen.RED if i == 2 else screen.WHITE)
        screen.rect(bx + 8, ry, bw - 16, 22, bg, True)
        screen.text(label, bx + (bw - screen.text_width(label, 1)) // 2, ry + 3, fg, 1)


def _draw_batch_menu(screen, sel, sel_count, total_count):
    bx, by, bw, bh = 18, 60, 204, 134
    screen.rect(bx, by, bw, bh, screen.rgb(18, 22, 28), True)
    screen.rect(bx, by, bw, bh, screen.WHITE, False)

    hdr = "%d枚選択中" % sel_count
    screen.text(hdr, (screen.width - screen.text_width(hdr, 1)) // 2, by + 6, screen.GREEN, 1)

    all_label = "選択をすべて解除" if sel_count >= total_count else "すべて選択 (%d枚)" % total_count
    items = (
        "スマホへ送る (%d枚)" % sel_count,
        "まとめて削除 (%d枚)" % sel_count,
        all_label,
        "閉じる",
    )
    for i, label in enumerate(items):
        ry = by + 26 + i * 25
        is_s = (i == sel)
        bg = screen.GREEN if is_s else screen.rgb(32, 37, 46)
        fg = screen.BLACK if is_s else (screen.RED if i == 1 else screen.WHITE)
        screen.rect(bx + 8, ry, bw - 16, 22, bg, True)
        screen.text(label, bx + (bw - screen.text_width(label, 1)) // 2, ry + 3, fg, 1)


def _confirm_delete(ctx, count=1):
    s = ctx.screen
    sel = 1
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            bx, by, bw, bh = 22, 74, 196, 92
            s.rect(bx, by, bw, bh, s.rgb(20, 24, 30), True)
            s.rect(bx, by, bw, bh, s.RED, False)
            msg = "本当に削除しますか?" if count <= 1 else "%d枚を削除しますか?" % count
            s.text(msg, (s.width - s.text_width(msg, 1)) // 2, by + 16, s.WHITE, 1)

            for i, label in enumerate(("削除", "キャンセル")):
                rx = bx + 12 + i * 90
                ry = by + 50
                is_s = (i == sel)
                bg = (s.RED if i == 0 else s.GREEN) if is_s else s.rgb(36, 40, 50)
                fg = s.BLACK if is_s else s.WHITE
                s.rect(rx, ry, 82, 28, bg, True)
                s.text(label, rx + (82 - s.text_width(label, 1)) // 2, ry + 6, fg, 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e in ("left", "right"):
            sel ^= 1
            dirty = True
        elif e in ("b", "back"):
            return False
        elif e in ("a", "press"):
            return sel == 0
        time.sleep_ms(20)


def _open_batch_menu(ctx, shots, selected):
    s = ctx.screen
    sel = 0
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            _draw_batch_menu(s, sel, len(selected), len(shots))
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e in ("b", "back"):
            return
        elif e == "up":
            sel = (sel - 1) % 4
            dirty = True
        elif e == "down":
            sel = (sel + 1) % 4
            dirty = True
        elif e in ("a", "press"):
            if sel == 0:
                targets = [fn for fn in shots if fn in selected]
                ctx.input.clear()
                _transfer_files(ctx, targets)
                return
            elif sel == 1:
                targets = [fn for fn in shots if fn in selected]
                if _confirm_delete(ctx, len(targets)):
                    for fn in targets:
                        screenshot.delete_shot(fn)
                        selected.discard(fn)
                return
            elif sel == 2:
                if len(selected) >= len(shots):
                    selected.clear()
                else:
                    selected.update(shots)
                return
            else:
                return
        time.sleep_ms(20)


def _rand_digits(n):
    try:
        raw = os.urandom(n)
        return "".join(str(b % 10) for b in raw)
    except Exception:
        v = time.ticks_us()
        out = []
        for _ in range(n):
            v = (v * 1103515245 + 12345) & 0x7FFFFFFF
            out.append(str((v >> 16) % 10))
        return "".join(out)


def _rand_code(n):
    chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    try:
        raw = os.urandom(n)
        return "".join(chars[b % len(chars)] for b in raw)
    except Exception:
        v = time.ticks_us()
        out = []
        for _ in range(n):
            v = (v * 1103515245 + 12345) & 0x7FFFFFFF
            out.append(chars[(v >> 16) % len(chars)])
        return "".join(out)


def _start_ap(ssid, password):
    ap = network.WLAN(network.AP_IF)
    try:
        ap.active(False)
        time.sleep_ms(100)
    except Exception:
        pass
    try:
        ap.config(ssid=ssid, key=password)
    except (TypeError, ValueError):
        try:
            ap.config(essid=ssid, password=password)
        except (TypeError, ValueError):
            ap.config(essid=ssid)
    ap.active(True)
    for _ in range(30):
        if ap.active():
            break
        time.sleep_ms(100)
    time.sleep_ms(300)
    try:
        ip = ap.ifconfig()[0]
    except Exception:
        ip = "192.168.4.1"
    if not ip or ip == "0.0.0.0":
        ip = "192.168.4.1"
    return ap, ip


def _has_station(ap):
    try:
        st = ap.status("stations")
        return bool(st)
    except Exception:
        return False


def _send_all(conn, data):
    mv = memoryview(data)
    total = len(data)
    sent = 0
    while sent < total:
        n = conn.send(mv[sent:])
        if not n:
            raise OSError("socket closed")
        sent += n


def _handle_http_client(conn, filenames, html_bytes):
    try:
        conn.settimeout(3.0)
        req = conn.recv(512)
        if not req:
            return False
        first_line = req.split(b"\r\n", 1)[0]
        parts = first_line.split(b" ")
        if len(parts) < 2:
            return False
        path = parts[1].decode("utf-8", "ignore").split("?", 1)[0]

        if path == "/" or path == "/index.html":
            hdr = (
                "HTTP/1.1 200 OK\r\n"
                "Content-Type: text/html; charset=utf-8\r\n"
                "Content-Length: %d\r\n"
                "Connection: close\r\n\r\n"
            ) % len(html_bytes)
            _send_all(conn, hdr.encode("utf-8"))
            _send_all(conn, html_bytes)
            return False

        if path.startswith("/raw/"):
            idx_s = path[5:]
            if idx_s.isdigit():
                idx = int(idx_s)
                if 0 <= idx < len(filenames):
                    fpath = screenshot.SHOTS_DIR + "/" + filenames[idx]
                    hdr = (
                        "HTTP/1.1 200 OK\r\n"
                        "Content-Type: application/octet-stream\r\n"
                        "Content-Length: %d\r\n"
                        "Cache-Control: no-store\r\n"
                        "Connection: close\r\n\r\n"
                    ) % screenshot.FRAME_BYTES
                    _send_all(conn, hdr.encode("utf-8"))
                    buf = bytearray(CHUNK_SIZE)
                    mv = memoryview(buf)
                    with open(fpath, "rb") as f:
                        while True:
                            n = f.readinto(buf)
                            if not n:
                                break
                            _send_all(conn, mv[:n])
                    return True

        _send_all(conn, b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        return False
    except Exception:
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _transfer_files(ctx, filenames):
    if not filenames:
        return

    s = ctx.screen
    ctx.power.keep_awake(True)
    ctx.loading("AP起動中...", sync=True)
    ctx.net.pause_for_ap()
    gc.collect()

    dev_name = _get_device_name()
    page_title = dev_name + "の写真"
    ssid = dev_name[:32] if is_ascii_name(dev_name) else ("MCU-" + _rand_code(4))
    password = _rand_digits(8)
    ap = None
    srv = None

    try:
        ap, ip = _start_ap(ssid, password)
        wifi_qr = "WIFI:T:WPA;S:%s;P:%s;;" % (_qr_escape(ssid), password)
        url = "http://%s/" % ip

        # Step 1: Wi-Fi connection QR
        dirty = True
        step = 1
        last_check = time.ticks_ms()

        while step == 1:
            if dirty and ctx.power.screen_on():
                s.clear()
                t1 = "1/2 Wi-Fiに接続 (%d枚)" % len(filenames)
                s.text(t1, (s.width - s.text_width(t1, 1)) // 2, 4, s.GREEN, 1)
                qrcode.draw(s, wifi_qr, 120, 106, max_box=158)
                info = "%s / %s" % (ssid, password)
                if s.text_width(info, 1) > 232:
                    info = "%s.. / %s" % (ssid[:14], password)
                s.text(info, (s.width - s.text_width(info, 1)) // 2, 194, s.WHITE, 1)
                hint = "接続で自動遷移 A:次へ B:中止"
                s.text(hint, (s.width - s.text_width(hint, 1)) // 2, 218, s.rgb(150, 155, 165), 1)
                s.show()
                dirty = False

            e = ctx.input.poll()
            if e == "wake":
                dirty = True
            elif e in ("b", "back"):
                return
            elif e in ("a", "press", "right"):
                step = 2
                break

            now = time.ticks_ms()
            if time.ticks_diff(now, last_check) >= 400:
                last_check = now
                if _has_station(ap):
                    step = 2
                    break
            time.sleep_ms(20)

        # Step 2: HTTP server + Download URL QR
        gc.collect()
        html_bytes = (
            HTML_TEMPLATE
            .replace("__TITLE__", _html_escape(page_title))
            .replace("__FILES__", json.dumps(filenames))
            .encode("utf-8")
        )

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        except Exception:
            pass
        srv.bind(("0.0.0.0", 80))
        srv.listen(2)
        srv.settimeout(0.05)

        sent_count = 0
        dirty = True

        while True:
            if dirty and ctx.power.screen_on():
                s.clear()
                t1 = "2/2 ブラウザで開く (%d枚)" % len(filenames)
                s.text(t1, (s.width - s.text_width(t1, 1)) // 2, 4, s.GREEN, 1)
                qrcode.draw(s, url, 120, 108, max_box=165)
                sub = "%s  送信:%d" % (url, sent_count) if sent_count else url
                s.text(sub, (s.width - s.text_width(sub, 1)) // 2, 198, s.WHITE, 1)
                hint = "B / Y長押:終了"
                s.text(hint, (s.width - s.text_width(hint, 1)) // 2, 218, s.rgb(150, 155, 165), 1)
                s.show()
                dirty = False

            e = ctx.input.poll()
            if e == "wake":
                dirty = True
            elif e in ("b", "back"):
                break

            try:
                conn, _ = srv.accept()
            except OSError:
                conn = None

            if conn is not None:
                if _handle_http_client(conn, filenames, html_bytes):
                    sent_count += 1
                    dirty = True
                gc.collect()

    finally:
        if srv is not None:
            try:
                srv.close()
            except Exception:
                pass
        if ap is not None:
            try:
                ap.active(False)
            except Exception:
                pass
        ctx.net.resume_from_ap()
        ctx.power.keep_awake(False)
        ctx.input.clear()
        gc.collect()


def _preview(ctx, shots, cur, selected):
    s = ctx.screen
    menu_open = False
    menu_sel = 0
    dirty = True

    while True:
        if not shots:
            return cur
        cur = max(0, min(cur, len(shots) - 1))
        fn = shots[cur]

        if dirty and ctx.power.screen_on():
            _load_full_image(s, fn)
            if menu_open:
                _draw_preview_menu(s, menu_sel, fn in selected, cur, len(shots))
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
            continue

        if menu_open:
            if e in ("b", "back"):
                menu_open = False
                dirty = True
            elif e == "up":
                menu_sel = (menu_sel - 1) % 4
                dirty = True
            elif e == "down":
                menu_sel = (menu_sel + 1) % 4
                dirty = True
            elif e in ("a", "press"):
                if menu_sel == 0:
                    menu_open = False
                    ctx.input.clear()
                    _transfer_files(ctx, [fn])
                    dirty = True
                elif menu_sel == 1:
                    if fn in selected:
                        selected.discard(fn)
                    else:
                        selected.add(fn)
                    menu_open = False
                    dirty = True
                elif menu_sel == 2:
                    if _confirm_delete(ctx, 1):
                        screenshot.delete_shot(fn)
                        selected.discard(fn)
                        shots.pop(cur)
                        if cur >= len(shots) and cur > 0:
                            cur -= 1
                        menu_open = False
                        if not shots:
                            return 0
                    dirty = True
                else:
                    menu_open = False
                    dirty = True
        else:
            if e in ("b", "back"):
                return cur
            elif e == "left":
                cur = (cur - 1) % len(shots)
                dirty = True
            elif e == "right":
                cur = (cur + 1) % len(shots)
                dirty = True
            elif e == "x":
                ctx.input.clear()
                _transfer_files(ctx, [fn])
                dirty = True
            elif e in ("a", "press"):
                menu_open = True
                menu_sel = 0
                dirty = True

        time.sleep_ms(20)


def run(ctx):
    s = ctx.screen
    shots = screenshot.list_shots()
    selected = set()
    cur = 0
    full_dirty = True

    while True:
        if not shots:
            if full_dirty and ctx.power.screen_on():
                _draw_empty(s)
                full_dirty = False
            e = ctx.input.poll()
            if e == "wake":
                full_dirty = True
            elif e in ("b", "back"):
                ctx.input.clear()
                return
            time.sleep_ms(20)
            continue

        cur = max(0, min(cur, len(shots) - 1))

        if full_dirty and ctx.power.screen_on():
            _draw_grid_full(s, shots, cur, selected)
            full_dirty = False

        e = ctx.input.poll()
        if e == "wake":
            full_dirty = True
            continue
        if e in ("b", "back"):
            ctx.input.clear()
            return

        if e in ("left", "right", "up", "down"):
            old = cur
            n = len(shots)
            if e == "right":
                cur = (cur + 1) % n
            elif e == "left":
                cur = (cur - 1) % n
            elif e == "down":
                if cur + 3 < n:
                    cur += 3
            elif e == "up":
                if cur - 3 >= 0:
                    cur -= 3
            if cur != old and ctx.power.screen_on():
                _draw_cell_border(s, old, False)
                _draw_cell_border(s, cur, True)
                s.show()
        elif e == "y":
            fn = shots[cur]
            col = cur % 3
            row = cur // 3
            x = GRID_XS[col]
            y = GRID_YS[row]
            if fn in selected:
                selected.discard(fn)
                _draw_thumbnail(s, fn, x, y)
            else:
                selected.add(fn)
                _draw_check_badge(s, x, y)
            _draw_cell_border(s, cur, True)
            _draw_grid_header_footer(s, shots, selected)
            s.show()
        elif e == "x":
            targets = [fn for fn in shots if fn in selected]
            if not targets:
                targets = [shots[cur]]
            ctx.input.clear()
            _transfer_files(ctx, targets)
            shots = screenshot.list_shots()
            selected = set(fn for fn in selected if fn in shots)
            full_dirty = True
        elif e == "press" and selected:
            ctx.input.clear()
            _open_batch_menu(ctx, shots, selected)
            shots = screenshot.list_shots()
            selected = set(fn for fn in selected if fn in shots)
            full_dirty = True
        elif e in ("a", "press"):
            ctx.input.clear()
            cur = _preview(ctx, shots, cur, selected)
            shots = screenshot.list_shots()
            selected = set(fn for fn in selected if fn in shots)
            full_dirty = True

        time.sleep_ms(20)