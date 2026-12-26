#!/usr/bin/env python
"""Basilisk V3 Pro host control panel (for the patched firmware).

Local web UI: a stdlib http.server on 127.0.0.1 serves a single-page control panel and JSON API,
backed by the same device.py core as cli.py. The default browser is opened automatically.

(The bundled minimal Python runtime has no tkinter, hence the stdlib web UI.)

Usage:  python gui.py [--port N] [--no-browser]
Safety: never switches the mouse into firmware-update (bootloader) mode; all writes are read back.
"""
import argparse
import json
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import razer_proto as P                     # noqa: E402
from device import Device, RazerError       # noqa: E402

RM_LABELS = [
    [12, "12 - 默认：最细（每格 12 步）"],
    [11, "11 - 最细（每格 12 步）"],
    [10, "10 - 最细（每格 12 步）"],
    [9, "9 - 最细（每格 12 步）"],
    [8, "8 - 每格 6 步"],
    [7, "7 - 每格 6 步"],
    [6, "6 - 每格 6 步"],
    [5, "5 - 每格 6 步"],
    [4, "4 - 每格 4 步"],
    [3, "3 - 每格 3 步"],
    [2, "2 - 每格 2 步"],
    [1, "1 - 关闭细分：整格滚动（与原厂相同）"],
]


class Backend:
    """Owns the Device handle; rebuilds the full state snapshot for the UI."""

    def __init__(self):
        self.dev = None
        self.lock = threading.RLock()
        self.last_error = None

    def connect(self):
        with self.lock:
            if self.dev is not None:
                try:
                    self.dev.close()
                except Exception:
                    pass
                self.dev = None
            try:
                self.dev = Device.open_first()
                self.last_error = None
            except RazerError as e:
                self.last_error = str(e)
            return self.dev is not None

    def _d(self):
        if self.dev is None:
            if not self.connect():
                raise RazerError(-1, self.last_error or "device not connected")
        return self.dev

    def state(self):
        with self.lock:
            st = {"connected": False, "errors": [], "rm_labels": RM_LABELS,
                  "limits": {"dpi_min": P.DPI_MIN, "dpi_max": P.DPI_MAX, "stages_max": P.DPI_STAGES_MAX,
                             "matrix_cols": P.MATRIX_COLS},
                  "poll_options": [1000, 500, 125]}
            if self.dev is None and not self.connect():
                st["error"] = self.last_error
                return st
            d = self.dev
            st["connected"] = True
            try:
                info = d.info()
                st["info"] = {"fw": info["fw"], "serial": info["serial"],
                              "device_mode": info["device_mode"], "rm": info["rm"]}
            except RazerError as e:
                st["errors"].append("info: %s" % e)
            try:
                x, y = d.dpi_get()
                st["dpi"] = {"x": x, "y": y}
            except RazerError as e:
                st["errors"].append("dpi: %s" % e)
            try:
                active, stages = d.dpi_stages_get()
                st["stages"] = {"active": active, "list": [sx for sx, _ in stages]}
            except RazerError as e:
                st["errors"].append("stages: %s" % e)
            try:
                st["poll"] = {"hz": d.poll_rate_get()}
            except RazerError as e:
                st["errors"].append("poll: %s" % e)
            try:
                st["scroll"] = {"mode": d.scroll_mode_get(), "accel": d.scroll_accel_get(),
                                "reel": d.smart_reel_get()}
            except RazerError as e:
                st["errors"].append("scroll: %s" % e)
            try:
                st["brightness"] = {"scroll": d.brightness_get(P.LED_SCROLL),
                                    "logo": d.brightness_get(P.LED_LOGO)}
            except RazerError as e:
                st["errors"].append("brightness: %s" % e)
            return st

    # ---- write actions (each returns a short message; raises RazerError/ValueError) -------------
    def do_action(self, action, body):
        with self.lock:
            d = self._d()
            if action == "reconnect":
                self.connect()
                return "已重新连接"
            if action == "rm":
                v = int(body["value"])
                return "RM 已设为 %d（回读 %d）" % (v, d.rm_set(v))
            if action == "dpi":
                x, y = d.dpi_set(int(body["x"]), int(body["y"]))
                return "DPI 已设为 %d x %d（回读）" % (x, y)
            if action == "dpi_stages":
                vals = [int(v) for v in body["stages"]]
                if not 1 <= len(vals) <= P.DPI_STAGES_MAX:
                    raise ValueError("1..%d 档" % P.DPI_STAGES_MAX)
                active = max(1, min(len(vals), int(body.get("active", 1))))
                act, got = d.dpi_stages_set(active, [(v, v) for v in vals])
                return "DPI 档位已写入：当前第 %d 档 %s" % (act, "/".join(str(sx) for sx, _ in got))
            if action == "poll":
                return "回报率已设为 %s Hz（回读）" % d.poll_rate_set(int(body["hz"]))
            if action == "scroll_mode":
                m = int(body["mode"])
                got = d.scroll_mode_set(m)
                return "滚轮模式已设为 %s（回读 %d）" % (P.SCROLL_NAMES.get(got, "?"), got)
            if action == "scroll_accel":
                return "滚轮加速已设为 %d（回读）" % d.scroll_accel_set(1 if body.get("on") else 0)
            if action == "smart_reel":
                return "Smart Reel 已设为 %d（回读）" % d.smart_reel_set(1 if body.get("on") else 0)
            if action == "brightness":
                led = P.LED_SCROLL if body["led"] == "scroll" else P.LED_LOGO
                got = d.brightness_set(led, int(body["value"]))
                return "%s灯亮度已设为 %d（回读）" % ("滚轮" if led == P.LED_SCROLL else "Logo", got)
            if action == "effect":
                kind = body.get("kind")
                rgb = tuple(int(v) for v in body.get("rgb", [255, 255, 255]))
                if kind == "none":
                    leds = d.apply_effect(lambda led: P.effect_none(led))
                elif kind == "static":
                    leds = d.apply_effect(lambda led: P.effect_static(rgb, led))
                elif kind == "spectrum":
                    leds = d.apply_effect(lambda led: P.effect_spectrum(led))
                elif kind == "wave":
                    leds = d.apply_effect(lambda led: P.effect_wave(int(body.get("direction", 1)), led))
                elif kind == "breath":
                    leds = d.apply_effect(lambda led: P.effect_breath_single(rgb, led))
                elif kind == "reactive":
                    leds = d.apply_effect(lambda led: P.effect_reactive(int(body.get("speed", 2)), rgb, led))
                elif kind == "custom":
                    cols = [tuple(int(c) for c in col) for col in body["colors"]]
                    d.set_custom_frame(cols)
                    return "自定义灯效已发送（%d 列）" % len(cols)
                else:
                    raise ValueError("unknown effect %r" % (kind,))
                return "灯效已应用"
            raise ValueError("unknown action %r" % (action,))


# ---- embedded single-page UI -------------------------------------------------------------------
HTML = r"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8"><title>Basilisk V3 Pro 控制台</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root { --bg:#16181d; --card:#21242c; --line:#2f343f; --fg:#e6e8ee; --mut:#9aa3b2; --acc:#44d17a; --err:#ff6b6b; }
* { box-sizing:border-box; }
body { margin:0; font:14px/1.5 "Segoe UI",system-ui,sans-serif; background:var(--bg); color:var(--fg); }
header { display:flex; align-items:center; gap:12px; padding:12px 18px; background:#1b1e25; border-bottom:1px solid var(--line); flex-wrap:wrap; }
header h1 { font-size:16px; margin:0; font-weight:600; }
header h1 small { color:var(--mut); font-weight:400; margin-left:6px; }
#status { flex:1; color:var(--mut); min-width:200px; }
#msg { color:var(--acc); }
#msg.err { color:var(--err); }
button { background:#2c313c; color:var(--fg); border:1px solid #3a414e; border-radius:6px; padding:6px 14px; cursor:pointer; font-size:13px; }
button:hover { background:#363c49; }
button.primary { background:#1f6f43; border-color:#2a8a57; }
button.primary:hover { background:#25814f; }
button.tab { background:transparent; border:none; border-bottom:2px solid transparent; border-radius:0; padding:10px 16px; color:var(--mut); }
button.tab.active { color:var(--fg); border-bottom-color:var(--acc); }
nav { display:flex; padding:0 12px; background:#1b1e25; border-bottom:1px solid var(--line); }
main { max-width:860px; margin:18px auto; padding:0 16px 40px; }
section { display:none; }
section.active { display:block; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px; margin-bottom:14px; }
.card h2 { font-size:14px; margin:0 0 10px; font-weight:600; }
.row { display:flex; align-items:center; gap:10px; margin:6px 0; flex-wrap:wrap; }
.row label.lbl { width:110px; color:var(--mut); }
input[type=number], select { background:#16181d; color:var(--fg); border:1px solid #3a414e; border-radius:6px; padding:5px 8px; }
input[type=number] { width:90px; }
input[type=range] { width:240px; accent-color:var(--acc); }
.note { color:var(--mut); font-size:12px; margin-top:8px; white-space:pre-line; }
.grid5 { display:grid; grid-template-columns:repeat(5, 1fr); gap:8px; }
.stage { background:#1a1d23; border:1px solid var(--line); border-radius:8px; padding:8px; text-align:center; }
.stage.off { opacity:.35; }
.stage input[type=number] { width:78px; }
.stage .cur { margin-top:4px; font-size:12px; color:var(--mut); }
.cells { display:flex; gap:4px; margin-top:8px; }
.cell { width:34px; height:34px; border:1px solid #4a5260; border-radius:4px; padding:0; }
.swatch { width:28px; height:22px; border-radius:4px; border:1px solid #4a5260; }
.ok { color:var(--acc); } .bad { color:var(--err); }
</style></head>
<body>
<header>
  <h1>Basilisk V3 Pro 控制台 <small>改版固件 v0.6-hires</small></h1>
  <div id="status">连接中…</div>
  <span id="msg"></span>
  <button onclick="act('reconnect', {})">重新连接</button>
  <button onclick="quitApp()">退出程序</button>
</header>
<nav>
  <button class="tab active" data-tab="dev" onclick="showTab('dev')">设备</button>
  <button class="tab" data-tab="dpi" onclick="showTab('dpi')">灵敏度</button>
  <button class="tab" data-tab="poll" onclick="showTab('poll')">回报率</button>
  <button class="tab" data-tab="scroll" onclick="showTab('scroll')">滚轮</button>
  <button class="tab" data-tab="light" onclick="showTab('light')">灯光</button>
</nav>
<main>
<section id="tab-dev" class="active">
  <div class="card"><h2>设备信息</h2>
    <div class="row"><label class="lbl">固件版本</label><span id="fw">-</span></div>
    <div class="row"><label class="lbl">序列号</label><span id="serial">-</span></div>
    <div class="row"><label class="lbl">设备模式</label><span id="mode">-</span></div>
    <div class="row"><label class="lbl">当前 RM 档位</label><span id="rmcur">-</span></div>
  </div>
  <div class="card"><h2>高精度滚轮（Resolution Multiplier）</h2>
    <div class="row">
      <label class="lbl">档位</label>
      <select id="rmSel" style="min-width:420px"></select>
      <button class="primary" onclick="applyRm()">应用</button>
    </div>
    <div class="note">RM 档位只决定滚轮每格滚动的细分程度；任何档位下每格滚动的总距离都与原厂相同（速度不变）：
12 = 每格 12 步（默认最细）；8/7/6/5 → 每格 6 步；4 → 每格 4 步；3 → 每格 3 步；2 → 每格 2 步；1 = 关闭细分（整格滚动，与原厂相同）。</div>
  </div>
</section>

<section id="tab-dpi">
  <div class="card"><h2>当前 DPI</h2>
    <div class="row"><label class="lbl">X</label><input id="dpiX" type="number" step="100"><label class="lbl" style="width:auto">Y</label><input id="dpiY" type="number" step="100">
      <button class="primary" onclick="applyDpi()">应用 DPI</button><span class="note" id="dpiRange"></span></div>
  </div>
  <div class="card"><h2>DPI 档位（1–5 档，勾选启用，单选为当前档）</h2>
    <div class="grid5" id="stages"></div>
    <div class="row" style="margin-top:10px"><button class="primary" onclick="applyStages()">应用档位</button>
      <span class="note">每档 X=Y=设定值；鼠标 DPI 键在启用的档位间切换。</span></div>
  </div>
</section>

<section id="tab-poll">
  <div class="card"><h2>USB 回报率</h2>
    <div class="row" id="pollRow"></div>
    <div class="row"><button class="primary" onclick="applyPoll()">应用</button></div>
  </div>
</section>

<section id="tab-scroll">
  <div class="card"><h2>滚轮模式（离合）</h2>
    <div class="row">
      <label><input type="radio" name="scmode" value="1" id="sc1"> 无极（free-spin）</label>
      <label><input type="radio" name="scmode" value="0" id="sc0"> 有齿（tactile）</label>
      <button class="primary" onclick="applyScrollMode()">应用</button>
    </div>
    <div class="note">切换会驱动离合电机（可听到/感觉到阻尼变化）。</div>
  </div>
  <div class="card"><h2>滚轮选项</h2>
    <div class="row"><label><input type="checkbox" id="accel"> 滚轮加速</label><button onclick="applyAccel()">应用</button></div>
    <div class="row"><label><input type="checkbox" id="reel"> Smart Reel（智能卷轴：快速滚动时自动切到无极）</label><button onclick="applyReel()">应用</button></div>
  </div>
  <div class="card"><h2>说明</h2>
    <div class="note">· 无极模式：滚轮平滑滚动，按 RM 档位细分（默认每格 12 步）。
· 有齿模式：每格一步，与原厂一致。
· RM=1：关闭细分，整格滚动（与原厂相同）。
· 高精度档位在“设备”页设置。</div>
  </div>
</section>

<section id="tab-light">
  <div class="card"><h2>亮度</h2>
    <div class="row"><label class="lbl">滚轮灯</label><input type="range" id="briScroll" min="0" max="255"><span id="briScrollVal" style="width:30px"></span><button onclick="applyBri('scroll')">应用</button></div>
    <div class="row"><label class="lbl">Logo 灯</label><input type="range" id="briLogo" min="0" max="255"><span id="briLogoVal" style="width:30px"></span><button onclick="applyBri('logo')">应用</button></div>
  </div>
  <div class="card"><h2>灯效</h2>
    <div class="row"><label class="lbl">效果</label>
      <select id="effKind" onchange="effChanged()">
        <option value="none">关闭</option><option value="static">静态颜色</option><option value="spectrum">光谱循环</option>
        <option value="wave">波浪</option><option value="breath">呼吸（单色）</option><option value="reactive">反应（按键亮起）</option>
        <option value="custom">自定义（1×13 逐列颜色）</option>
      </select>
    </div>
    <div id="effParams">
      <div class="row"><label class="lbl">颜色</label>
        R <input type="number" id="cr" min="0" max="255"> G <input type="number" id="cg" min="0" max="255"> B <input type="number" id="cb" min="0" max="255">
        <span class="swatch" id="swatch"></span></div>
      <div class="row" id="rowWave"><label class="lbl">波浪方向</label><select id="waveDir"><option>0</option><option selected>1</option><option>2</option></select></div>
      <div class="row" id="rowReact"><label class="lbl">反应速度</label><select id="reactSpeed"><option>1</option><option selected>2</option><option>3</option><option>4</option></select></div>
    </div>
    <div id="effCustom" style="display:none">
      <div class="note">点击色块选择该列颜色（左=第 1 列，共 13 列）：</div>
      <div class="cells" id="cells"></div>
    </div>
    <div class="row" style="margin-top:10px"><button class="primary" id="effApply" onclick="applyEffect()">应用效果</button></div>
  </div>
</section>
</main>
<script>
let S = null;
let customColors = Array.from({length:13}, () => "#ffffff");
const $ = id => document.getElementById(id);
function showTab(name){
  document.querySelectorAll('nav button.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('main section').forEach(s => s.classList.toggle('active', s.id === 'tab-' + name));
}
function setMsg(text, err){ const m=$('msg'); m.textContent = text || ''; m.className = err ? 'err' : ''; }
async function api(path, body){
  const opt = body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  return await r.json();
}
async function act(action, body){
  try {
    const j = await api('/api/action/' + action, body);
    if (j.ok){ setMsg(j.message || 'OK', false); if (j.state) render(j.state); }
    else { setMsg(j.error || '操作失败', true); }
  } catch(e){ setMsg('请求失败: ' + e, true); }
}
async function loadState(){
  try { render(await api('/api/state')); } catch(e){ setMsg('读取状态失败: ' + e, true); }
}
function render(st){
  S = st;
  const i = st.info || {};
  $('status').innerHTML = st.connected
    ? `已连接：固件 <b>${i.fw||'?'}</b> ｜ 序列号 ${i.serial||'?'} ｜ 设备模式 ${i.device_mode} ｜ RM ${i.rm}`
    : `<span class="bad">未连接：${st.error || ''}</span>`;
  if (st.errors && st.errors.length) setMsg('部分读取失败: ' + st.errors.join('; '), true);
  $('fw').textContent = i.fw || '-'; $('serial').textContent = i.serial || '-';
  $('mode').textContent = i.device_mode === undefined ? '-' : (i.device_mode + (i.device_mode===0 ? '（正常）' : ''));
  $('rmcur').textContent = i.rm === undefined ? '-' : i.rm;
  const sel = $('rmSel');
  if (!sel.options.length){
    (st.rm_labels||[]).forEach(([v, lb]) => { const o=document.createElement('option'); o.value=v; o.textContent=lb; sel.appendChild(o); });
  }
  if (i.rm !== undefined) sel.value = String(i.rm);
  if (st.dpi){ $('dpiX').value = st.dpi.x; $('dpiY').value = st.dpi.y; }
  if (st.limits) $('dpiRange').textContent = `（范围 ${st.limits.dpi_min}–${st.limits.dpi_max}）`;
  renderStages(st);
  renderPoll(st);
  if (st.scroll){ $('sc1').checked = st.scroll.mode === 1; $('sc0').checked = st.scroll.mode === 0;
    $('accel').checked = !!st.scroll.accel; $('reel').checked = !!st.scroll.reel; }
  if (st.brightness){ $('briScroll').value = st.brightness.scroll; $('briLogo').value = st.brightness.logo; }
  $('briScrollVal').textContent = $('briScroll').value; $('briLogoVal').textContent = $('briLogo').value;
}
function renderStages(st){
  const box = $('stages'); const max = (st.limits && st.limits.stages_max) || 5;
  const list = (st.stages && st.stages.list) || []; const active = (st.stages && st.stages.active) || 1;
  if (!box.children.length){
    for (let k=0;k<max;k++){
      const d = document.createElement('div'); d.className='stage';
      d.innerHTML = `<div><input type="checkbox" id="stEn${k}"> <span>档 ${k+1}</span></div>
        <input type="number" id="stDpi${k}" step="100">
        <div class="cur"><input type="radio" name="stAct" id="stAct${k}" value="${k+1}"> 当前</div>`;
      box.appendChild(d);
    }
  }
  for (let k=0;k<max;k++){
    const en = $('stEn'+k), dpi = $('stDpi'+k), act = $('stAct'+k);
    en.checked = k < list.length; dpi.value = k < list.length ? list[k] : [400,800,1600,2400,3200][k]||800;
    act.checked = (k+1) === active; dpi.disabled = !en.checked;
    en.onchange = () => { dpi.disabled = !en.checked; };
  }
}
function renderPoll(st){
  const row = $('pollRow');
  if (!row.children.length){
    (st.poll_options||[1000,500,125]).forEach(hz => {
      const lb = document.createElement('label');
      lb.innerHTML = `<input type="radio" name="poll" value="${hz}" id="poll${hz}"> ${hz} Hz`;
      row.appendChild(lb);
    });
  }
  if (st.poll) { const el = $('poll' + st.poll.hz); if (el) el.checked = true; }
}
function applyRm(){ act('rm', {value: parseInt($('rmSel').value, 10)}); }
function applyDpi(){ act('dpi', {x: parseInt($('dpiX').value,10), y: parseInt($('dpiY').value,10)}); }
function applyStages(){
  const stages = []; let active = null;
  for (let k=0;k<5;k++){
    if ($('stEn'+k).checked){ stages.push(parseInt($('stDpi'+k).value,10)); if ($('stAct'+k).checked) active = stages.length; }
  }
  if (active === null) active = 1;
  act('dpi_stages', {active: active, stages: stages});
}
function applyPoll(){
  const el = document.querySelector('input[name=poll]:checked');
  if (el) act('poll', {hz: parseInt(el.value,10)});
}
function applyScrollMode(){
  const el = document.querySelector('input[name=scmode]:checked');
  if (el) act('scroll_mode', {mode: parseInt(el.value,10)});
}
function applyAccel(){ act('scroll_accel', {on: $('accel').checked}); }
function applyReel(){ act('smart_reel', {on: $('reel').checked}); }
function applyBri(led){ act('brightness', {led: led, value: parseInt(led==='scroll' ? $('briScroll').value : $('briLogo').value, 10)}); }
$('briScroll').oninput = e => $('briScrollVal').textContent = e.target.value;
$('briLogo').oninput = e => $('briLogoVal').textContent = e.target.value;
function hexToRgb(h){ h=h.replace('#',''); return [parseInt(h.slice(0,2),16), parseInt(h.slice(2,4),16), parseInt(h.slice(4,6),16)]; }
function rgbToHex(c){ return '#' + c.map(v => v.toString(16).padStart(2,'0')).join(''); }
function updSwatch(){
  const c = [parseInt($('cr').value||0,10), parseInt($('cg').value||0,10), parseInt($('cb').value||0,10)];
  $('swatch').style.background = rgbToHex(c.map(v => Math.max(0, Math.min(255, v))));
}
['cr','cg','cb'].forEach(id => $(id).oninput = updSwatch);
function renderCells(){
  const box = $('cells'); box.innerHTML = '';
  customColors.forEach((hex, idx) => {
    const inp = document.createElement('input'); inp.type = 'color'; inp.className = 'cell'; inp.value = hex;
    inp.title = '第 ' + (idx+1) + ' 列';
    inp.oninput = () => { customColors[idx] = inp.value; };
    box.appendChild(inp);
  });
}
function effChanged(){
  const k = $('effKind').value;
  $('effParams').style.display = k === 'custom' ? 'none' : 'block';
  $('effCustom').style.display = k === 'custom' ? 'block' : 'none';
  $('rowWave').style.display = k === 'wave' ? 'flex' : 'none';
  $('rowReact').style.display = k === 'reactive' ? 'flex' : 'none';
  const showsColor = ['static','breath','reactive'].includes(k);
  $('cr').parentElement.style.display = showsColor ? 'flex' : 'none';
  if (k === 'custom') renderCells();
}
function applyEffect(){
  const k = $('effKind').value;
  if (k === 'custom'){ act('effect', {kind:'custom', colors: customColors.map(hexToRgb)}); return; }
  act('effect', {kind: k, rgb: [parseInt($('cr').value||0,10), parseInt($('cg').value||0,10), parseInt($('cb').value||0,10)],
                 direction: parseInt($('waveDir').value,10), speed: parseInt($('reactSpeed').value,10)});
}
async function quitApp(){
  try { await api('/api/quit', {}); } catch(e){}
  document.body.innerHTML = '<p style="padding:30px;color:#9aa3b2">控制台已退出，可关闭本页面。</p>';
}
updSwatch(); effChanged(); loadState();
</script>
</body></html>
"""


def make_handler(backend, server_ref):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):   # quiet
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._send(200, backend.state())
            else:
                self._send(404, {"ok": False, "error": "not found"})

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                body = {}
            if self.path == "/api/quit":
                self._send(200, {"ok": True})
                threading.Thread(target=server_ref[0].shutdown, daemon=True).start()
                return
            if self.path.startswith("/api/action/"):
                action = self.path[len("/api/action/"):]
                try:
                    msg = backend.do_action(action, body)
                    self._send(200, {"ok": True, "message": msg, "state": backend.state()})
                except (RazerError, ValueError, KeyError, TypeError) as e:
                    self._send(200, {"ok": False, "error": str(e), "state": backend.state()})
                return
            self._send(404, {"ok": False, "error": "not found"})

    return Handler


def main(argv=None):
    ap = argparse.ArgumentParser(description="Basilisk V3 Pro control panel (local web UI)")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)

    backend = Backend()
    backend.connect()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), BaseHTTPRequestHandler)
    port = srv.server_address[1]
    server_ref = [srv]
    srv.RequestHandlerClass = make_handler(backend, server_ref)
    url = "http://127.0.0.1:%d/" % port
    print("Basilisk V3 Pro 控制台：", url, flush=True)
    if not a.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if backend.dev is not None:
            backend.dev.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
