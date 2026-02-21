#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
学习复盘系统 v2.0
依赖：pip install customtkinter
打包：pyinstaller --onefile --windowed --collect-all customtkinter 学习复盘.py
"""

import customtkinter as ctk
from tkinter import messagebox
import json, os, sys, tkinter as tk, shutil, uuid, zipfile
from datetime import datetime, date, timedelta

try:
    import winsound
    def _beep(freq=880, ms=500):
        try: winsound.Beep(freq, ms)
        except Exception: pass
except ImportError:
    def _beep(*_): pass

# ⑨ 系统托盘依赖（可选，pip install pystray pillow）
try:
    import pystray
    from PIL import Image as _PILImage, ImageDraw as _PILDraw
    _TRAY_OK = True
except ImportError:
    _TRAY_OK = False

# matplotlib 嵌入依赖（可选，pip install matplotlib）
try:
    import matplotlib
    matplotlib.use("TkAgg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    matplotlib.rcParams.update({
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "font.size": 9,
    })
    _MPL_OK = True
except ImportError:
    _MPL_OK = False

# ══════════════════════════════════════════════════════════════
# 全局设置
# ══════════════════════════════════════════════════════════════

# ⑥ 主题初始化推迟到 App 加载配置后（支持持久化暗色主题）
ctk.set_default_color_theme("blue")

# ② 全局 undo 补丁：让所有 CTkTextbox 默认开启 Ctrl+Z 撤销
_OrigTextbox = ctk.CTkTextbox
class _UndoTextbox(_OrigTextbox):
    def __init__(self, *a, **kw):
        kw.setdefault("undo", True)
        super().__init__(*a, **kw)
ctk.CTkTextbox = _UndoTextbox

# 兼容 PyInstaller 打包：exe 运行时 __file__ 指向临时目录，
# 必须用 sys.executable 获取 exe 所在文件夹
if getattr(sys, "frozen", False):
    BASE = os.path.dirname(sys.executable)   # exe 所在目录
else:
    BASE = os.path.dirname(os.path.abspath(__file__))  # 脚本所在目录

LOG_DIR    = os.path.join(BASE, "学习日志")      # 每日记录存放文件夹
CFG_FILE   = os.path.join(BASE, "学习配置.json")
BACKUP_DIR = os.path.join(BASE, "学习备份")     # 自动 zip 备份目录

def F(size=13, bold=False):
    return ctk.CTkFont(family="微软雅黑", size=size, weight="bold" if bold else "normal")

STATUS_COLOR = {
    "进行中": "#059669", "等待": "#9ca3af", "部分完成": "#2563eb",
    "低优先级": "#dc2626", "待评估": "#d97706", "主文档": "#7c3aed",
    "参考": "#888888",
}
C_BLUE   = "#2563eb"
C_GREEN  = "#059669"
C_ORANGE = "#d97706"
C_RED    = "#dc2626"
C_PURPLE = "#7c3aed"
C_TEAL   = "#0891b2"
C_PINK   = "#db2777"
C_INDIGO = "#4f46e5"
# 淡底色（用于统计卡片背景）
BG_BLUE   = "#eff6ff";  BG_GREEN  = "#ecfdf5"
BG_ORANGE = "#fff7ed";  BG_RED    = "#fff1f2"
BG_PURPLE = "#f5f3ff";  BG_TEAL   = "#ecfeff"

# ══════════════════════════════════════════════════════════════
# 数据层
# ══════════════════════════════════════════════════════════════

def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return json.loads(json.dumps(default))   # deep copy

def save_json(path, data):
    """① 原子写入：先写 .tmp，再 os.replace，防崩溃损坏文件"""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

# ── ③ 懒加载日志：启动只扫文件名，按需读取内容 ──────────────
class LazyLogs:
    """③ 延迟加载：启动时仅扫描文件名列表，访问时才读文件内容。
    对外行为与 dict 完全兼容，支持 get/items/keys/values/__setitem__ 等。"""

    def __init__(self):
        self._cache: dict = {}
        self._dates: set  = set()
        os.makedirs(LOG_DIR, exist_ok=True)
        self._migrate_legacy()
        self._scan()

    def _migrate_legacy(self):
        """兼容旧版 学习日志.json → 分文件迁移（只做一次）"""
        old_file = os.path.join(BASE, "学习日志.json")
        if not os.path.exists(old_file):
            return
        try:
            with open(old_file, encoding="utf-8") as f:
                old_data = json.load(f)
            for ds, data in old_data.items():
                path = os.path.join(LOG_DIR, f"{ds}.json")
                if not os.path.exists(path):
                    save_log(ds, data)
            os.rename(old_file, old_file + ".migrated")
        except Exception:
            pass

    def _scan(self):
        """只扫描文件名，不读取内容（速度极快）"""
        for fn in os.listdir(LOG_DIR):
            if fn.endswith(".json") and len(fn) == 15:
                self._dates.add(fn[:-5])

    def _load(self, ds: str) -> dict:
        if ds not in self._cache:
            path = os.path.join(LOG_DIR, f"{ds}.json")
            try:
                with open(path, encoding="utf-8") as f:
                    self._cache[ds] = json.load(f)
            except Exception:
                self._cache[ds] = {}
        return self._cache[ds]

    # ── dict 接口 ──────────────────────────────────────────────
    def __contains__(self, key):      return key in self._dates
    def __len__(self):                return len(self._dates)
    def __bool__(self):               return bool(self._dates)

    def keys(self):                   return self._dates
    def values(self):
        for k in self._dates: yield self._load(k)
    def items(self):
        for k in self._dates: yield k, self._load(k)

    def get(self, key, default=None):
        return self._load(key) if key in self._dates else default

    def __getitem__(self, key):
        if key not in self._dates: raise KeyError(key)
        return self._load(key)

    def __setitem__(self, key, value):
        self._cache[key] = value
        self._dates.add(key)

    def __delitem__(self, key):
        self._dates.discard(key)
        self._cache.pop(key, None)

    def setdefault(self, key, default=None):
        if key not in self._dates:
            self[key] = {} if default is None else default
        return self._load(key)

    def invalidate(self, ds: str):
        """强制下次访问重新读文件"""
        self._cache.pop(ds, None)


def load_logs():
    """保留兼容入口，实际返回 LazyLogs 实例"""
    return LazyLogs()

def save_log(date_str: str, data: dict):
    """将单天记录写入 学习日志/YYYY-MM-DD.json（① 原子写入）"""
    os.makedirs(LOG_DIR, exist_ok=True)
    path = os.path.join(LOG_DIR, f"{date_str}.json")
    tmp  = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

def delete_log(date_str: str):
    """删除单天记录文件"""
    path = os.path.join(LOG_DIR, f"{date_str}.json")
    if os.path.exists(path):
        os.remove(path)

def backup_cfg():
    """每次启动时备份配置文件，保留最近一份 .bak"""
    if os.path.exists(CFG_FILE):
        shutil.copy2(CFG_FILE, CFG_FILE + ".bak")

def auto_backup_logs():
    """每天首次启动时，把学习日志打包成 zip，保留最近 30 天备份"""
    if not os.path.isdir(LOG_DIR):
        return
    os.makedirs(BACKUP_DIR, exist_ok=True)
    today = date.today().strftime("%Y-%m-%d")
    zip_path = os.path.join(BACKUP_DIR, f"{today}.zip")
    if os.path.exists(zip_path):          # 今天已备份过，跳过
        return
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for fn in os.listdir(LOG_DIR):
                fp = os.path.join(LOG_DIR, fn)
                if os.path.isfile(fp):
                    zf.write(fp, fn)
        # 清理 30 天前的旧备份
        cutoff = (date.today() - timedelta(days=30)).strftime("%Y-%m-%d")
        for fn in os.listdir(BACKUP_DIR):
            if fn.endswith(".zip") and fn[:10] < cutoff:
                try:
                    os.remove(os.path.join(BACKUP_DIR, fn))
                except Exception:
                    pass
    except Exception:
        pass   # 备份失败不阻塞启动

def today_s():
    return date.today().strftime("%Y-%m-%d")

def weekday_s():
    return ["周一","周二","周三","周四","周五","周六","周日"][date.today().weekday()]

def parse_h(s):
    """把各种格式的时间字符串解析成浮点小时数"""
    try: return float(str(s).replace("h","").replace("小时","").strip())
    except: return 0.0

def calc_streak(logs):
    n, d = 0, date.today()
    while d.strftime("%Y-%m-%d") in logs:
        n += 1; d -= timedelta(days=1)
    return n

DEFAULT_CFG = {
    "phases": [
        {"name":"Phase 0：毕设冲刺","period":"现在 → 3月20日","status":"进行中",
         "color":"#1a73e8",
         "tasks":["🎓 毕设：六维传感器电路调通，准备中期答辩",
                  "📚 点头教育：每天2小时，代码自己敲",
                  "📖 英语：每天1小时，CET-6 + 雅思"],
         "note":"中期答辩是最高优先级，其他围绕它"},
        {"name":"Phase 1：ML基础建立","period":"3月20日 → 5月底","status":"待开始",
         "color":"#34a853",
         "tasks":["📚 点头教育主线：新手趣闻 → AI科研影像实验室（每天4小时）",
                  "🎓 毕设收尾：写论文，准备结题答辩",
                  "📖 英语：每天1小时"],
         "note":"传感器标定用Python写，毕设学习两不误"},
        {"name":"Phase 2：DL进阶 + 竞赛","period":"5月底 → 7月","status":"待开始",
         "color":"#f57c00",
         "tasks":["📚 点头教育：完成60%，解锁论文班+竞赛班",
                  "🏆 Kaggle竞赛：完成门票题，参赛（集中2周）",
                  "📖 英语：每天1小时"],
         "note":"毕设结束，时间增加，冲刺60%"},
        {"name":"Phase 3：机器人专项","period":"7月 → 9月","status":"待开始",
         "color":"#9c27b0",
         "tasks":["🤖 主线（上午）：MuJoCo + legged_gym 双足行走RL",
                  "🧠 辅线（下午）：飞书具身智能课程（LIBERO + OpenVLA）",
                  "📖 英语：每天1小时"],
         "note":"每天8小时，飞书/ArmPi/平衡小车现在才启用"},
    ],
    "resources": {
        "🔴 当前主线": [
            {"name":"点头教育 AI系统班","status":"进行中","desc":"7月到期，目标60%，每天2小时"},
            {"name":"英语学习","status":"进行中","desc":"每天1小时，CET-6报名3-4月，6月考试"},
            {"name":"毕设：六维传感器+电控","status":"进行中","desc":"3月20日中期答辩，5月底结题"},
        ],
        "⏳ 7月后启用（课程）": [
            {"name":"飞书：具身智能Lv2","status":"等待","desc":"LIBERO仿真 + OpenVLA实验"},
            {"name":"飞书：大模型实战Lv3","status":"等待","desc":"vllm部署 + Qwen2.5-VL微调"},
            {"name":"MuJoCo付费教程","status":"等待","desc":"12个项目，选做项目1/4/7/10-11"},
            {"name":"鱼香ROS课程","status":"等待","desc":"配合鱼香ROS小车"},
            {"name":"白纸编程","status":"待评估","desc":"了解内容后决定优先级"},
            {"name":"百职帮","status":"部分完成","desc":"Python基础已完成，其余低优先级"},
        ],
        "⏳ 7月后启用（硬件）": [
            {"name":"二轮平衡小车","status":"等待","desc":"★★★ 双足平衡控制，倒立摆实践"},
            {"name":"ArmPi Pro 机械臂小车","status":"等待","desc":"★★★ 具身智能硬件，操作任务"},
            {"name":"鱼香ROS小车","status":"等待","desc":"★★ ROS2实践平台"},
            {"name":"K230开发板","status":"等待","desc":"★★ 边缘AI推理，模型部署真机"},
            {"name":"树莓派5套装","status":"等待","desc":"★ 通用计算平台"},
            {"name":"K210开发板","status":"低优先级","desc":"K230已够用，K210较老"},
            {"name":"四轮车散件","status":"低优先级","desc":"与主方向重叠度低"},
        ],
    },
    "knowledge": [],   # 知识库笔记
    "books":     [],   # 书架
    "skills":    [],   # 技能树
    "vision":    [],   # 人生愿景
}

# ══════════════════════════════════════════════════════════════
# 通用组件
# ══════════════════════════════════════════════════════════════

class RatingBar(ctk.CTkFrame):
    """横向单选按钮组（用于评分/状态选择）"""
    def __init__(self, parent, options, default="", color="#1a73e8", **kw):
        super().__init__(parent, fg_color="transparent", **kw)
        self._val = default
        self._color = color
        self._btns = {}
        for i, opt in enumerate(options):
            b = ctk.CTkButton(self, text=opt, width=56, height=28,
                              font=F(11), corner_radius=6,
                              fg_color="#eeeeee", text_color="#555",
                              hover_color="#e0e0e0",
                              command=lambda o=opt: self._pick(o))
            b.grid(row=0, column=i, padx=2)
            self._btns[opt] = b
        if default:
            self._pick(default)

    def _pick(self, opt):
        self._val = opt
        for o, b in self._btns.items():
            if o == opt:
                b.configure(fg_color=self._color, text_color="white",
                            hover_color=self._color)
            else:
                b.configure(fg_color="#eeeeee", text_color="#555",
                            hover_color="#e0e0e0")

    def get(self): return self._val
    def set(self, v): self._pick(v)


class SectionCard(ctk.CTkFrame):
    """颜色主题卡片：顶部色条 + 彩底标题栏 + 图标徽章；save_fn 显示保存按钮"""
    _TINTS = {
        "#2563eb": "#eff6ff", "#059669": "#ecfdf5", "#d97706": "#fffbeb",
        "#dc2626": "#fff1f2", "#7c3aed": "#f5f3ff", "#0891b2": "#ecfeff",
        "#db2777": "#fdf2f8", "#4f46e5": "#eef2ff", "#f97316": "#fff7ed",
    }

    def __init__(self, parent, title, icon="", save_fn=None, color=None,
                 collapsible=False, **kw):
        if color is None:
            color = C_BLUE
        self._color = color
        self._collapsible = collapsible
        self._collapsed   = False
        tint = self._TINTS.get(color, "#f0f4ff")
        super().__init__(parent, corner_radius=12,
                         fg_color="white",
                         border_width=1, border_color="#e2e8f0", **kw)
        # 顶部色条
        ctk.CTkFrame(self, fg_color=color, height=4, corner_radius=0).pack(fill="x")
        # 标题栏
        hdr = ctk.CTkFrame(self, fg_color=tint, corner_radius=0, height=44)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        # 图标徽章
        if icon:
            ib = ctk.CTkFrame(hdr, fg_color=color, corner_radius=8, width=30, height=30)
            ib.pack(side="left", padx=(12, 8), pady=7)
            ib.pack_propagate(False)
            ctk.CTkLabel(ib, text=icon, font=F(15)).pack(expand=True)
            ctk.CTkLabel(hdr, text=title, font=F(13, True), text_color="#0f172a",
                         anchor="w").pack(side="left", fill="x", expand=True, padx=(0, 8))
        else:
            ctk.CTkLabel(hdr, text=title, font=F(13, True), text_color="#0f172a",
                         anchor="w").pack(side="left", fill="x", expand=True, padx=(16, 8))
        if save_fn:
            self._sbtn = ctk.CTkButton(
                hdr, text="💾 保存", font=F(10), height=28, width=80,
                fg_color=color, text_color="white",
                hover_color=color, corner_radius=8,
                command=lambda: self._on_save(save_fn))
            self._sbtn.pack(side="right", padx=12)
        # ④ 折叠按钮
        if collapsible:
            self._fold_btn = ctk.CTkButton(
                hdr, text="▲", font=F(10), width=28, height=28,
                fg_color="transparent", text_color=color,
                hover_color=tint, corner_radius=6,
                command=self._toggle_collapse)
            self._fold_btn.pack(side="right", padx=(0, 4))
            hdr.bind("<Button-1>", lambda e: self._toggle_collapse())

        self.body = ctk.CTkFrame(self, fg_color="white", corner_radius=0)
        self.body.pack(fill="both", expand=True, padx=16, pady=12)

    def _toggle_collapse(self):
        """④ 折叠 / 展开卡片主体"""
        self._collapsed = not self._collapsed
        if self._collapsed:
            self.body.pack_forget()
            self._fold_btn.configure(text="▼")
        else:
            self.body.pack(fill="both", expand=True, padx=16, pady=12)
            self._fold_btn.configure(text="▲")

    def _on_save(self, fn):
        fn()
        if hasattr(self, "_sbtn"):
            self._sbtn.configure(text="✓ 已保存", fg_color="#16a34a", text_color="white")
            self._sbtn.after(1800, lambda: self._sbtn.configure(
                text="💾 保存", fg_color=self._color, text_color="white"))


# ══════════════════════════════════════════════════════════════
# 编辑对话框
# ══════════════════════════════════════════════════════════════

class ResourceDialog(ctk.CTkToplevel):
    def __init__(self, parent, title, item=None):
        super().__init__(parent)
        self.title(title)
        self.geometry("440x280")
        self.resizable(False, False)
        self.grab_set()
        self.result = None

        ctk.CTkLabel(self, text=title, font=F(14, True)).pack(pady=(18, 4))

        frm = ctk.CTkFrame(self, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=24)

        ctk.CTkLabel(frm, text="名称", font=F(12), anchor="w").pack(anchor="w")
        self.e_name = ctk.CTkEntry(frm, font=F(12), height=32)
        self.e_name.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(frm, text="状态", font=F(12), anchor="w").pack(anchor="w")
        self.e_status = ctk.CTkComboBox(frm, font=F(12), height=32,
            values=["进行中","等待","部分完成","低优先级","待评估","参考","主文档"])
        self.e_status.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(frm, text="说明", font=F(12), anchor="w").pack(anchor="w")
        self.e_desc = ctk.CTkEntry(frm, font=F(12), height=32)
        self.e_desc.pack(fill="x", pady=(2, 8))

        if item:
            self.e_name.insert(0, item.get("name", ""))
            self.e_status.set(item.get("status", "等待"))
            self.e_desc.insert(0, item.get("desc", ""))

        ctk.CTkButton(self, text="确定", font=F(12), height=34,
                      command=self._ok).pack(pady=10)

    def _ok(self):
        self.result = {
            "name": self.e_name.get().strip(),
            "status": self.e_status.get().strip(),
            "desc": self.e_desc.get().strip(),
        }
        self.destroy()


class PhaseDialog(ctk.CTkToplevel):
    # 可选复盘板块（时段/英语/总结 固定显示，不列入选项）
    SECTION_OPTIONS = [
        ("dt", "📚 点头教育"),
        ("by", "🎓 毕业设计"),
        ("kg", "🏆 Kaggle 竞赛"),
        ("rb", "🤖 机器人项目"),
        ("em", "🧠 具身智能课程"),
    ]

    def __init__(self, parent, phase=None):
        super().__init__(parent)
        self.title("编辑阶段")
        self.geometry("500x560")
        self.resizable(False, True)
        self.grab_set()
        self.result = None

        ctk.CTkLabel(self, text="编辑学习阶段", font=F(14, True)).pack(pady=(16, 4))
        frm = ctk.CTkScrollableFrame(self, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=22, pady=4)

        ctk.CTkLabel(frm, text="阶段名称", font=F(12), anchor="w").pack(anchor="w")
        self.e_name = ctk.CTkEntry(frm, font=F(12), height=32)
        self.e_name.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(frm, text="时间区间", font=F(12), anchor="w").pack(anchor="w")
        self.e_period = ctk.CTkEntry(frm, font=F(12), height=32)
        self.e_period.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(frm, text="状态", font=F(12), anchor="w").pack(anchor="w")
        self.e_status = ctk.CTkComboBox(frm, font=F(12), height=32,
                                        values=["进行中", "待开始", "已完成"])
        self.e_status.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(frm, text="提示说明", font=F(12), anchor="w").pack(anchor="w")
        self.e_note = ctk.CTkEntry(frm, font=F(12), height=32)
        self.e_note.pack(fill="x", pady=(2, 8))

        # ── 复盘板块选择 ──────────────────────────────────
        ctk.CTkLabel(frm, text="复盘板块  （时段/英语/总结 固定显示）",
                     font=F(12), anchor="w").pack(anchor="w", pady=(4, 2))
        sec_box = ctk.CTkFrame(frm, fg_color="#f8f9fa", corner_radius=8)
        sec_box.pack(fill="x", pady=(0, 8))

        existing = set(phase.get("sections", [])) if phase else set()
        self._sec_vars: dict[str, ctk.CTkCheckBox] = {}
        for key, label in self.SECTION_OPTIONS:
            cb = ctk.CTkCheckBox(sec_box, text=label, font=F(12),
                                 checkbox_width=18, checkbox_height=18)
            cb.pack(anchor="w", padx=14, pady=3)
            if key in existing:
                cb.select()
            self._sec_vars[key] = cb

        if phase:
            self.e_name.insert(0, phase.get("name", ""))
            self.e_period.insert(0, phase.get("period", ""))
            self.e_status.set(phase.get("status", "待开始"))
            self.e_note.insert(0, phase.get("note", ""))
            # 若该阶段无 sections 字段，根据旧 PHASE_SECTION_MAP 预勾选
            if "sections" not in phase:
                # 找阶段索引做默认勾选（旧数据兼容）
                default_map = {
                    0: {"dt","by"}, 1: {"dt","by"},
                    2: {"dt","kg"}, 3: {"rb","em"},
                }
                # 尝试从阶段名推断默认索引
                name = phase.get("name", "")
                guessed = next((i for i in range(4)
                                if f"Phase {i}" in name), None)
                dft = default_map.get(guessed, {"dt", "by"})
                for k, cb in self._sec_vars.items():
                    if k in dft:
                        cb.select()
                    else:
                        cb.deselect()

        ctk.CTkButton(self, text="确定", font=F(12), height=34,
                      command=self._ok).pack(pady=8)

    def _ok(self):
        self.result = {
            "name":     self.e_name.get().strip(),
            "period":   self.e_period.get().strip(),
            "status":   self.e_status.get().strip(),
            "note":     self.e_note.get().strip(),
            "sections": [k for k, cb in self._sec_vars.items()
                         if cb.get() == 1],
        }
        self.destroy()


# ══════════════════════════════════════════════════════════════
# 番茄钟组件
# ══════════════════════════════════════════════════════════════

class PomodoroCard(ctk.CTkFrame):
    """25min 工作 / 5min 休息番茄钟"""
    WORK  = 25 * 60
    BREAK =  5 * 60

    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="white", corner_radius=10,
                         border_width=1, border_color="#e8e8e8", **kw)
        self.app = app
        # ⑤ 从 App 全局状态恢复计时器
        st = getattr(app, "_pomo_state", {})
        self._remaining = st.get("remaining", self.WORK)
        self._running   = False          # 切回页面后暂停，让用户主动恢复
        self._mode      = st.get("mode", "work")
        self._count     = st.get("count", 0)
        self._after_id  = None
        self._build()
        # 若之前正在运行，显示"继续"按钮
        if st.get("running", False):
            self._start_btn.configure(text="▶  继续")

    def _build(self):
        # 顶部色条 + 彩底标题栏
        ctk.CTkFrame(self, fg_color=C_RED, height=4, corner_radius=0).pack(fill="x")
        hdr = ctk.CTkFrame(self, fg_color="#fff1f2", corner_radius=0, height=44)
        hdr.pack(fill="x"); hdr.pack_propagate(False)
        ib = ctk.CTkFrame(hdr, fg_color=C_RED, corner_radius=8, width=30, height=30)
        ib.pack(side="left", padx=(12, 8), pady=7); ib.pack_propagate(False)
        ctk.CTkLabel(ib, text="🍅", font=F(15)).pack(expand=True)
        ctk.CTkLabel(hdr, text="番茄钟  (25 / 5 min)",
                     font=F(13, True), text_color="#0f172a",
                     anchor="w").pack(side="left", padx=(0, 8))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="x", padx=16, pady=10)

        # 左：计时区
        lf = ctk.CTkFrame(body, fg_color="transparent")
        lf.pack(side="left", padx=(0, 24))
        self._mode_var  = ctk.StringVar(value="工作时间  25 min")
        self._time_var  = ctk.StringVar(value="25:00")
        self._count_var = ctk.StringVar(value="今日已完成  0  个")
        ctk.CTkLabel(lf, textvariable=self._mode_var,
                     font=F(10), text_color="#94a3b8").pack()
        ctk.CTkLabel(lf, textvariable=self._time_var,
                     font=ctk.CTkFont(family="微软雅黑", size=42, weight="bold"),
                     text_color=C_RED).pack(pady=(2, 0))
        # 进度条（25 min 倒计时可视化）
        self._pomo_bar = ctk.CTkProgressBar(lf, height=6, width=130,
                                             progress_color=C_RED,
                                             fg_color="#fee2e2", corner_radius=4)
        self._pomo_bar.pack(pady=(6, 2)); self._pomo_bar.set(1.0)
        ctk.CTkLabel(lf, textvariable=self._count_var,
                     font=F(10), text_color="#94a3b8").pack()

        # 右：按钮区
        rf = ctk.CTkFrame(body, fg_color="transparent")
        rf.pack(side="left")
        self._start_btn = ctk.CTkButton(
            rf, text="▶  开始", font=F(12), height=36, width=100,
            corner_radius=8, fg_color=C_RED, hover_color="#b91c1c",
            command=self._toggle)
        self._start_btn.pack(pady=(0, 8))
        ctk.CTkButton(
            rf, text="↺  重置", font=F(12), height=34, width=100,
            corner_radius=8, fg_color="#f1f5f9", text_color="#475569",
            hover_color="#e2e8f0", command=self._reset).pack()

    def _ask_subject_attribution(self):
        """功能6：番茄完成后弹窗，让用户选择时间归属学科，自动累计"""
        phases = self.app.cfg.get("phases", [])
        pi = next((i for i, p in enumerate(phases) if p.get("status") == "进行中"), 0)
        cur_phase = phases[pi] if pi < len(phases) else {}
        stored = cur_phase.get("sections")
        active = set(stored) if stored is not None else {"dt", "by", "en"}
        SUBJ_MAP = {"dt": ("点头教育",  "dt_hours"),
                    "by": ("毕业设计",  "by_hours"),
                    "kg": ("Kaggle",    "kg_hours"),
                    "rb": ("机器人",    "rb_hours"),
                    "em": ("具身智能",  "em_hours"),
                    "en": ("英语",      "en_min")}
        choices = [(k, v[0], v[1]) for k, v in SUBJ_MAP.items() if k in active]

        dlg = ctk.CTkToplevel(self)
        dlg.title("🍅 番茄完成")
        dlg.geometry("360x260"); dlg.grab_set()
        ctk.CTkLabel(dlg, text=f"第 {self._count} 个番茄完成！🎉",
                     font=F(14, True), text_color=C_RED).pack(pady=(18, 4))
        ctk.CTkLabel(dlg, text="这 25 分钟归入哪个学科？",
                     font=F(11), text_color="#555").pack()
        sel_var = ctk.StringVar(value=choices[0][0] if choices else "")
        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=10)
        for code, name, _ in choices:
            ctk.CTkRadioButton(btn_row, text=name, variable=sel_var, value=code,
                               font=F(11)).pack(anchor="w", pady=2)

        def _confirm():
            code = sel_var.get()
            match = next((x for x in choices if x[0] == code), None)
            if match:
                _, _, field = match
                rec = self.app.logs.setdefault(today_s(), {})
                if field == "en_min":                       # 英语单位是分钟
                    old = parse_h(rec.get(field, 0))
                    rec[field] = str(int(old * 60 + 25))
                else:
                    old = parse_h(rec.get(field, 0))
                    rec[field] = f"{old + 25/60:.2f}"
                self.app.logs[today_s()] = rec
                save_log(today_s(), rec)
            dlg.destroy()

        ctk.CTkButton(dlg, text="✅ 确认归入 + 休息 5 分钟",
                      font=F(12), height=36, fg_color=C_GREEN, text_color="white",
                      command=_confirm).pack(padx=20, pady=(4, 0))
        ctk.CTkButton(dlg, text="跳过", font=F(10), height=28,
                      fg_color="transparent", text_color="#aaa",
                      command=dlg.destroy).pack(pady=4)

    def destroy(self):
        """BUG2：widget 销毁时强制取消 after() 回调，防内存泄漏"""
        self._running = False
        if self._after_id:
            try: self.after_cancel(self._after_id)
            except Exception: pass
            self._after_id = None
        super().destroy()

    def _sync_state(self):
        """⑤ 将当前状态同步到 App 全局，供下次重建时恢复"""
        self.app._pomo_state.update({
            "remaining": self._remaining,
            "running":   self._running,
            "mode":      self._mode,
            "count":     self._count,
        })

    def _toggle(self):
        if self._running:
            self._running = False
            self._start_btn.configure(text="▶  继续")
            if self._after_id: self.after_cancel(self._after_id)
        else:
            self._running = True
            self._start_btn.configure(text="⏸  暂停")
            self._tick()
        self._sync_state()

    def _reset(self):
        self._running = False
        if self._after_id: self.after_cancel(self._after_id)
        self._mode = "work"; self._remaining = self.WORK
        self._mode_var.set("工作时间  25 min"); self._time_var.set("25:00")
        self._pomo_bar.set(1.0)
        self._pomo_bar.configure(progress_color=C_RED, fg_color="#fee2e2")
        self._start_btn.configure(text="▶  开始",
                                   fg_color=C_RED, hover_color="#b91c1c")
        self._sync_state()

    def _tick(self):
        if not self._running: return
        if self._remaining <= 0: self._finish(); return
        m, s = divmod(self._remaining, 60)
        self._time_var.set(f"{m:02d}:{s:02d}")
        total = self.WORK if self._mode == "work" else self.BREAK
        self._pomo_bar.set(self._remaining / total)
        self._remaining -= 1
        self._sync_state()                          # ⑤ 每秒同步一次状态
        self._after_id = self.after(1000, self._tick)

    def _finish(self):
        self._running = False
        self._start_btn.configure(text="▶  开始")
        if self._mode == "work":
            self._count += 1
            self._count_var.set(f"今日已完成  {self._count}  个")
            rec = self.app.logs.setdefault(today_s(), {})
            rec["pomodoros"] = self._count
            save_log(today_s(), rec)        # 只写当日文件
            self._mode = "break"; self._remaining = self.BREAK
            self._mode_var.set("休息时间  5 min"); self._time_var.set("05:00")
            self._pomo_bar.set(1.0)
            self._pomo_bar.configure(progress_color=C_GREEN, fg_color="#dcfce7")
            self._start_btn.configure(fg_color=C_GREEN, hover_color="#047857")
            _beep(1000, 400); _beep(1200, 300)   # 工作结束：两声提示
            self._ask_subject_attribution()   # 功能6：学科归因
        else:
            self._mode = "work"; self._remaining = self.WORK
            self._mode_var.set("工作时间  25 min"); self._time_var.set("25:00")
            self._pomo_bar.set(1.0)
            self._pomo_bar.configure(progress_color=C_RED, fg_color="#fee2e2")
            self._start_btn.configure(fg_color=C_RED, hover_color="#b91c1c")
            _beep(700, 600)   # 休息结束：一声低鸣


# ══════════════════════════════════════════════════════════════
# 今日复盘页
# ══════════════════════════════════════════════════════════════

# 每个阶段（按索引）对应显示哪些复盘板块
# "dt"=点头教育  "by"=毕设  "kg"=Kaggle  "rb"=机器人  "em"=具身智能  "en"=英语（固定）
PHASE_SECTION_MAP = {
    0: {"dt", "by", "en"},   # Phase 0 毕设冲刺
    1: {"dt", "by", "en"},   # Phase 1 ML基础
    2: {"dt", "kg", "en"},   # Phase 2 DL进阶+竞赛
    3: {"rb", "em", "en"},   # Phase 3 机器人专项
}

class ReviewPage(ctk.CTkScrollableFrame):
    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        self._build()

    @property
    def _td(self):
        """当前复盘目标日期（支持补录历史）"""
        return getattr(self.app, "_review_date", today_s())

    def _shift_date(self, delta: int):
        """向前/后移动日期；delta=0 重置为今天"""
        if delta == 0:
            self.app._review_date = today_s()
        else:
            try:
                cur = date.fromisoformat(self._td)
                self.app._review_date = (cur + timedelta(days=delta)).strftime("%Y-%m-%d")
            except Exception:
                self.app._review_date = today_s()
        self.app._force_review_rebuild()

    def _goto_date(self, ds: str):
        try:
            date.fromisoformat(ds)           # 校验格式
            self.app._review_date = ds
        except ValueError:
            messagebox.showwarning("日期格式错误", "请输入 YYYY-MM-DD 格式", parent=self)
            return
        self.app._force_review_rebuild()

    def _build(self):
        today_log = self.app.logs.get(self._td, {})

        # ── 确定当前阶段的板块 ──────────────────────────────
        phases = self.app.cfg.get("phases", [])
        phase_idx = next((i for i, p in enumerate(phases)
                          if p.get("status") == "进行中"), 0)
        cur_phase = phases[phase_idx] if phase_idx < len(phases) else {}
        # 优先读阶段自身的 sections 字段；旧数据则按索引回退
        stored = cur_phase.get("sections")
        active = set(stored) if stored is not None \
                 else PHASE_SECTION_MAP.get(phase_idx, PHASE_SECTION_MAP[0])
        phase_name = cur_phase.get("name", "") if phases else ""
        phase_color = cur_phase.get("color", C_BLUE) if cur_phase else C_BLUE

        # ── 日期导航栏（支持补录） ─────────────────────────────
        date_bar = ctk.CTkFrame(self, fg_color="white", corner_radius=8,
                                border_width=1, border_color="#e2e8f0")
        date_bar.pack(fill="x", pady=(0, 6))
        dr = ctk.CTkFrame(date_bar, fg_color="transparent")
        dr.pack(fill="x", padx=12, pady=8)
        is_today = (self._td == today_s())
        date_clr = C_BLUE if is_today else C_ORANGE
        date_icon = "✏️" if is_today else "📅"
        ctk.CTkLabel(dr, text=f"{date_icon}  复盘日期：",
                     font=F(11, True), text_color="#555").pack(side="left")
        ctk.CTkLabel(dr, text=self._td,
                     font=F(13, True), text_color=date_clr).pack(side="left", padx=6)
        if not is_today:
            ctk.CTkLabel(dr, text="（补录模式）", font=F(9),
                         text_color=C_ORANGE).pack(side="left")
        ctk.CTkButton(dr, text="今天", font=F(10), height=28, width=48,
                      fg_color=C_BLUE if not is_today else "#e2e8f0",
                      text_color="white" if not is_today else "#999",
                      corner_radius=6,
                      command=lambda: self._shift_date(0)).pack(side="right", padx=2)
        ctk.CTkButton(dr, text="▶", font=F(10), height=28, width=32,
                      fg_color="#f1f5f9", text_color="#555",
                      corner_radius=6,
                      command=lambda: self._shift_date(+1)).pack(side="right", padx=2)
        ctk.CTkButton(dr, text="◀", font=F(10), height=28, width=32,
                      fg_color="#f1f5f9", text_color="#555",
                      corner_radius=6,
                      command=lambda: self._shift_date(-1)).pack(side="right", padx=2)
        self._date_entry_var = ctk.StringVar(value=self._td)
        date_entry = ctk.CTkEntry(dr, textvariable=self._date_entry_var,
                                  font=F(11), width=110, height=28)
        date_entry.pack(side="right", padx=6)
        date_entry.bind("<Return>",
                        lambda e: self._goto_date(self._date_entry_var.get().strip()))

        # 阶段提示条（彩色渐变风格）
        tip = ctk.CTkFrame(self, fg_color=phase_color, corner_radius=10)
        tip.pack(fill="x", pady=(4, 8))
        tip_l = ctk.CTkFrame(tip, fg_color="transparent")
        tip_l.pack(side="left", padx=16, pady=10)
        ctk.CTkLabel(tip_l, text="当前阶段", font=F(9),
                     text_color="#d1d5db").pack(anchor="w")
        ctk.CTkLabel(tip_l, text=phase_name, font=F(12, True),
                     text_color="white").pack(anchor="w")
        # 右侧：活跃板块标签
        tip_r = ctk.CTkFrame(tip, fg_color="transparent")
        tip_r.pack(side="right", padx=12, pady=10)
        _TAG_LBL = {"dt":"课程","by":"毕设","kg":"Kaggle","rb":"机器人","em":"具身","en":"英语"}
        for s in sorted(active):
            lbl = _TAG_LBL.get(s, s)
            ctk.CTkLabel(tip_r, text=lbl, font=F(9, True),
                         fg_color="white", text_color=phase_color,
                         corner_radius=4).pack(side="left", padx=2)

        # ── 昨日计划提醒 ──────────────────────────────────
        yesterday = (date.today() - timedelta(days=1)).strftime("%Y-%m-%d")
        y_plan = self.app.logs.get(yesterday, {}).get("sum_plan", "")
        if y_plan:
            yc = ctk.CTkFrame(self, fg_color="#fef9c3", corner_radius=10)
            yc.pack(fill="x", pady=(0, 6))
            ctk.CTkLabel(yc, text="📌 昨日计划", font=F(10, True),
                         text_color="#92400e").pack(anchor="w", padx=14, pady=(8, 2))
            ctk.CTkLabel(yc, text=y_plan, font=F(11), text_color="#78350f",
                         anchor="w", wraplength=580,
                         justify="left").pack(anchor="w", padx=14, pady=(0, 8))

        # ── 番茄钟 ────────────────────────────────────────
        self._pomo = PomodoroCard(self, self.app)
        self._pomo.pack(fill="x", pady=(4, 6))

        # ── 时段记录（始终显示）────────────────────────────
        card_ts = SectionCard(self, "时段记录", "⏰", save_fn=self._save_ts, color=C_TEAL, collapsible=True)
        card_ts.pack(fill="x", pady=6)
        bts = card_ts.body
        for attr, label, clr in [
            ("am", "上午", C_ORANGE),
            ("pm", "下午", C_BLUE),
            ("ev", "晚上", C_PURPLE),
        ]:
            pr = ctk.CTkFrame(bts, fg_color="#f8f9fa", corner_radius=6)
            pr.pack(fill="x", pady=2)
            ctk.CTkLabel(pr, text=label, font=F(11, True), text_color=clr,
                         width=40, anchor="w").pack(side="left", padx=8, pady=6)
            task_e = ctk.CTkEntry(pr, font=F(11), height=28,
                                  placeholder_text="做了什么？")
            task_e.pack(side="left", fill="x", expand=True, padx=4)
            hrs_e = ctk.CTkEntry(pr, font=F(11), height=28, width=62,
                                 placeholder_text="小时")
            hrs_e.pack(side="left", padx=(0, 8))
            setattr(self, f"v_{attr}_task",  task_e)
            setattr(self, f"v_{attr}_hours", hrs_e)

        # ── 点头教育（Phase 0/1/2）───────────────────────
        if "dt" in active:
            card1 = SectionCard(self, "点头教育", "📚", save_fn=self._save_dt, color=C_BLUE, collapsible=True)
            card1.pack(fill="x", pady=(4, 6))
            b = card1.body

            self.v_dt_chapter = ctk.CTkEntry(b, font=F(12), height=32,
                                              placeholder_text="今天学了哪一节课？（章节名称）")
            self.v_dt_chapter.pack(fill="x", pady=(0, 6))

            row1 = ctk.CTkFrame(b, fg_color="transparent")
            row1.pack(fill="x", pady=(0, 6))
            ctk.CTkLabel(row1, text="投入时间", font=F(12), text_color="#555",
                         width=72, anchor="w").pack(side="left")
            self.v_dt_hours = ctk.CTkEntry(row1, font=F(12), height=32, width=80,
                                            placeholder_text="小时")
            self.v_dt_hours.pack(side="left", padx=(0, 20))
            self.v_dt_coded = ctk.CTkCheckBox(row1, text="代码自己敲了",
                                               font=F(12), checkbox_width=18,
                                               checkbox_height=18)
            self.v_dt_coded.pack(side="left")

            ctk.CTkLabel(b, text="理解程度", font=F(12), text_color="#555",
                         anchor="w").pack(anchor="w", pady=(4, 2))
            self.v_dt_rating = RatingBar(b,
                ["😵 没懂", "🤔 模糊", "😐 一般", "😊 清楚", "🎯 扎实"],
                default=today_log.get("dt_rating", ""),
                color="#1a73e8")
            self.v_dt_rating.pack(anchor="w", pady=(0, 6))

            ctk.CTkLabel(b, text="学习记录 / 笔记", font=F(12), text_color="#555",
                         anchor="w").pack(anchor="w", pady=(4, 2))
            self.v_dt_notes = ctk.CTkTextbox(b, font=F(12), height=80,
                                              border_width=1, border_color="#e0e0e0")
            self.v_dt_notes.pack(fill="x")

        # ── 毕业设计（Phase 0/1）─────────────────────────
        if "by" in active:
            card2 = SectionCard(self, "毕业设计", "🎓", save_fn=self._save_by, color=C_GREEN, collapsible=True)
            card2.pack(fill="x", pady=6)
            b2 = card2.body

            self.v_by_task = ctk.CTkEntry(b2, font=F(12), height=32,
                                           placeholder_text="今天完成了什么具体任务？")
            self.v_by_task.pack(fill="x", pady=(0, 6))

            row2 = ctk.CTkFrame(b2, fg_color="transparent")
            row2.pack(fill="x", pady=(0, 6))
            ctk.CTkLabel(row2, text="投入时间", font=F(12), text_color="#555",
                         width=72, anchor="w").pack(side="left")
            self.v_by_hours = ctk.CTkEntry(row2, font=F(12), height=32, width=80,
                                            placeholder_text="小时")
            self.v_by_hours.pack(side="left")

            ctk.CTkLabel(b2, text="进展状态", font=F(12), text_color="#555",
                         anchor="w").pack(anchor="w", pady=(4, 2))
            self.v_by_status = RatingBar(b2,
                ["✅ 顺利", "➡️ 推进中", "⚠️ 遇到阻碍", "❌ 未推进"],
                default=today_log.get("by_status", ""),
                color="#34a853")
            self.v_by_status.pack(anchor="w", pady=(0, 6))

            ctk.CTkLabel(b2, text="备注 / 问题记录", font=F(12), text_color="#555",
                         anchor="w").pack(anchor="w", pady=(4, 2))
            self.v_by_notes = ctk.CTkTextbox(b2, font=F(12), height=60,
                                              border_width=1, border_color="#e0e0e0")
            self.v_by_notes.pack(fill="x")

        # ── Kaggle 竞赛（Phase 2）────────────────────────
        if "kg" in active:
            card_kg = SectionCard(self, "Kaggle 竞赛", "🏆", save_fn=self._save_kg, color=C_ORANGE, collapsible=True)
            card_kg.pack(fill="x", pady=6)
            bkg = card_kg.body

            self.v_kg_task = ctk.CTkEntry(bkg, font=F(12), height=32,
                                           placeholder_text="今天完成了哪个赛题步骤？")
            self.v_kg_task.pack(fill="x", pady=(0, 6))

            row_kg = ctk.CTkFrame(bkg, fg_color="transparent")
            row_kg.pack(fill="x", pady=(0, 6))
            ctk.CTkLabel(row_kg, text="投入时间", font=F(12), text_color="#555",
                         width=72, anchor="w").pack(side="left")
            self.v_kg_hours = ctk.CTkEntry(row_kg, font=F(12), height=32, width=80,
                                            placeholder_text="小时")
            self.v_kg_hours.pack(side="left")

            ctk.CTkLabel(bkg, text="赛题状态", font=F(12), text_color="#555",
                         anchor="w").pack(anchor="w", pady=(4, 2))
            self.v_kg_status = RatingBar(bkg,
                ["🔍 探索中", "🏗 建模中", "🔧 调参中", "📤 已提交"],
                default=today_log.get("kg_status", ""),
                color="#f97316")
            self.v_kg_status.pack(anchor="w", pady=(0, 6))

            ctk.CTkLabel(bkg, text="实验记录 / 思路", font=F(12), text_color="#555",
                         anchor="w").pack(anchor="w", pady=(4, 2))
            self.v_kg_notes = ctk.CTkTextbox(bkg, font=F(12), height=60,
                                              border_width=1, border_color="#e0e0e0")
            self.v_kg_notes.pack(fill="x")

        # ── 机器人项目（Phase 3）─────────────────────────
        if "rb" in active:
            card_rb = SectionCard(self, "机器人项目", "🤖", save_fn=self._save_rb, color=C_PURPLE, collapsible=True)
            card_rb.pack(fill="x", pady=6)
            brb = card_rb.body

            self.v_rb_task = ctk.CTkEntry(brb, font=F(12), height=32,
                                           placeholder_text="今天完成了什么？（MuJoCo/legged_gym）")
            self.v_rb_task.pack(fill="x", pady=(0, 6))

            row_rb = ctk.CTkFrame(brb, fg_color="transparent")
            row_rb.pack(fill="x", pady=(0, 6))
            ctk.CTkLabel(row_rb, text="投入时间", font=F(12), text_color="#555",
                         width=72, anchor="w").pack(side="left")
            self.v_rb_hours = ctk.CTkEntry(row_rb, font=F(12), height=32, width=80,
                                            placeholder_text="小时")
            self.v_rb_hours.pack(side="left")

            ctk.CTkLabel(brb, text="进展状态", font=F(12), text_color="#555",
                         anchor="w").pack(anchor="w", pady=(4, 2))
            self.v_rb_status = RatingBar(brb,
                ["✅ 顺利", "➡️ 推进中", "⚠️ 遇到阻碍", "❌ 未推进"],
                default=today_log.get("rb_status", ""),
                color=C_PURPLE)
            self.v_rb_status.pack(anchor="w", pady=(0, 6))

            ctk.CTkLabel(brb, text="备注 / 问题记录", font=F(12), text_color="#555",
                         anchor="w").pack(anchor="w", pady=(4, 2))
            self.v_rb_notes = ctk.CTkTextbox(brb, font=F(12), height=60,
                                              border_width=1, border_color="#e0e0e0")
            self.v_rb_notes.pack(fill="x")

        # ── 具身智能（Phase 3）───────────────────────────
        if "em" in active:
            card_em = SectionCard(self, "具身智能课程", "🧠", save_fn=self._save_em, color=C_PINK, collapsible=True)
            card_em.pack(fill="x", pady=6)
            bem = card_em.body

            self.v_em_task = ctk.CTkEntry(bem, font=F(12), height=32,
                                           placeholder_text="今天学了哪个内容？（LIBERO/OpenVLA）")
            self.v_em_task.pack(fill="x", pady=(0, 6))

            row_em = ctk.CTkFrame(bem, fg_color="transparent")
            row_em.pack(fill="x", pady=(0, 6))
            ctk.CTkLabel(row_em, text="投入时间", font=F(12), text_color="#555",
                         width=72, anchor="w").pack(side="left")
            self.v_em_hours = ctk.CTkEntry(row_em, font=F(12), height=32, width=80,
                                            placeholder_text="小时")
            self.v_em_hours.pack(side="left")

            ctk.CTkLabel(bem, text="学习记录 / 笔记", font=F(12), text_color="#555",
                         anchor="w").pack(anchor="w", pady=(4, 2))
            self.v_em_notes = ctk.CTkTextbox(bem, font=F(12), height=60,
                                              border_width=1, border_color="#e0e0e0")
            self.v_em_notes.pack(fill="x")

        # ── 英语学习（始终显示）────────────────────────────
        card3 = SectionCard(self, "英语学习", "📖", save_fn=self._save_en, color=C_INDIGO, collapsible=True)
        card3.pack(fill="x", pady=6)
        b3 = card3.body

        row3 = ctk.CTkFrame(b3, fg_color="transparent")
        row3.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(row3, text="投入时间", font=F(12), text_color="#555",
                     width=72, anchor="w").pack(side="left")
        self.v_en_min = ctk.CTkEntry(row3, font=F(12), height=32, width=80,
                                      placeholder_text="分钟")
        self.v_en_min.pack(side="left", padx=(0, 20))
        ctk.CTkLabel(row3, text="单词数", font=F(12), text_color="#555").pack(side="left")
        self.v_en_words = ctk.CTkEntry(row3, font=F(12), height=32, width=80,
                                        placeholder_text="个")
        self.v_en_words.pack(side="left", padx=6)

        ctk.CTkLabel(b3, text="今日完成项", font=F(12), text_color="#555",
                     anchor="w").pack(anchor="w", pady=(4, 2))
        chk_row = ctk.CTkFrame(b3, fg_color="transparent")
        chk_row.pack(anchor="w")
        self.v_en_checks = {}
        for item in ["背单词", "听力", "阅读", "写作"]:
            cb = ctk.CTkCheckBox(chk_row, text=item, font=F(12),
                                  checkbox_width=18, checkbox_height=18)
            cb.pack(side="left", padx=(0, 16))
            self.v_en_checks[item] = cb

        # ── 今日总结（始终显示）────────────────────────────
        card4 = SectionCard(self, "今日总结", "📝", save_fn=self._save_sum, color=C_RED, collapsible=True)
        card4.pack(fill="x", pady=6)
        b4 = card4.body

        ctk.CTkLabel(b4, text="最大收获", font=F(12), text_color="#555",
                     anchor="w").pack(anchor="w", pady=(0, 2))
        self.v_sum_win = ctk.CTkTextbox(b4, font=F(12), height=60,
                                         border_width=1, border_color="#e0e0e0")
        self.v_sum_win.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(b4, text="遇到的最大困难", font=F(12), text_color="#555",
                     anchor="w").pack(anchor="w", pady=(0, 2))
        self.v_sum_block = ctk.CTkTextbox(b4, font=F(12), height=60,
                                           border_width=1, border_color="#e0e0e0")
        self.v_sum_block.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(b4, text="明日计划（具体）", font=F(12), text_color="#555",
                     anchor="w").pack(anchor="w", pady=(0, 2))
        self.v_sum_plan = ctk.CTkTextbox(b4, font=F(12), height=60,
                                          border_width=1, border_color="#e0e0e0")
        self.v_sum_plan.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(b4, text="今日综合评分", font=F(12), text_color="#555",
                     anchor="w").pack(anchor="w", pady=(0, 2))
        self.v_sum_score = RatingBar(b4,
            ["😫 1分", "😕 2分", "😐 3分", "😊 4分", "🔥 5分"],
            default=today_log.get("sum_score", ""),
            color="#f57c00")
        self.v_sum_score.pack(anchor="w", pady=(0, 4))

        # ⑧ 标签输入
        ctk.CTkLabel(b4, text="今日标签（逗号分隔）", font=F(12), text_color="#555",
                     anchor="w").pack(anchor="w", pady=(4, 2))
        self.v_sum_tags = ctk.CTkEntry(b4, font=F(12), height=30,
                                       placeholder_text="例：突破/有收获, 困难, 高效")
        self.v_sum_tags.pack(fill="x", pady=(0, 8))
        existing_tags = today_log.get("tags", [])
        if isinstance(existing_tags, list):
            self.v_sum_tags.insert(0, ", ".join(existing_tags))

        # ⑧ Feature8: 今日推进目标联动 ──────────────────────
        active_goals = [g for g in self.app.cfg.get("vision", [])
                        if g.get("status") == "进行中"
                        and g.get("horizon") in ("近期目标", "中期目标")]
        self.v_linked_goals: dict[int, ctk.CTkCheckBox] = {}
        if active_goals:
            ctk.CTkLabel(b4, text="今日推进目标（选择有关联的目标）", font=F(12),
                         text_color="#555", anchor="w").pack(anchor="w", pady=(4, 2))
            goals_frame = ctk.CTkFrame(b4, fg_color="#f8faff", corner_radius=6,
                                       border_width=1, border_color="#e2eaff")
            goals_frame.pack(fill="x", pady=(0, 8))
            saved_linked = today_log.get("linked_goals", [])
            for g in active_goals:
                uid = g.get("_uid", g.get("title", ""))   # 唯一标识符
                clr = {"近期目标": C_BLUE, "中期目标": C_GREEN}.get(
                        g.get("horizon", ""), C_BLUE)
                badge = g.get("horizon", "近期")[:2]
                cb = ctk.CTkCheckBox(goals_frame,
                                     text=f"[{badge}] {g.get('title', '')}",
                                     font=F(11), checkbox_width=16, checkbox_height=16,
                                     checkmark_color="white", fg_color=clr,
                                     hover_color=clr)
                cb.pack(anchor="w", padx=10, pady=2)
                if uid in saved_linked:
                    cb.select()
                self.v_linked_goals[uid] = cb

        # ── 保存按钮 ──────────────────────────────────────
        btn_area = ctk.CTkFrame(self, fg_color="transparent")
        btn_area.pack(fill="x", pady=10)

        if self._td in self.app.logs:
            ctk.CTkLabel(btn_area, text="✅ 今日已有记录，可继续修改",
                         font=F(11), text_color="#34a853").pack(side="left", padx=4)

        ctk.CTkButton(btn_area, text="  💾  保存今日复盘  ",
                      font=F(13, True), height=44, corner_radius=10,
                      fg_color=C_BLUE, hover_color="#1d4ed8", text_color="white",
                      command=self._save).pack(side="right", padx=4)

        # 填充已有数据
        self._load(today_log)

        # ⑩ 初始化脏标记，并为所有 Entry/Textbox 绑定变更监听
        self._dirty = False
        def _mark_dirty(*_): self._dirty = True
        for child in self.winfo_children():
            self._bind_dirty(child, _mark_dirty)

    def _bind_dirty(self, widget, fn):
        """递归为 Entry / Textbox 绑定变更回调，置位 dirty"""
        try:
            if isinstance(widget, ctk.CTkEntry):
                widget._entry.bind("<Key>", fn, add="+")
            elif isinstance(widget, ctk.CTkTextbox):
                widget._textbox.bind("<Key>", fn, add="+")
        except Exception:
            pass
        try:
            for child in widget.winfo_children():
                self._bind_dirty(child, fn)
        except Exception:
            pass

    def _load(self, log):
        def fill(attr, key):
            w = getattr(self, attr, None)
            if w is None: return
            v = log.get(key, "")
            if not v: return
            if isinstance(w, ctk.CTkEntry):
                w.delete(0, "end"); w.insert(0, v)
            elif isinstance(w, ctk.CTkTextbox):
                w.delete("1.0", "end"); w.insert("1.0", v)
        # 时段（固定）
        fill("v_am_task",    "am_task");  fill("v_am_hours", "am_hours")
        fill("v_pm_task",    "pm_task");  fill("v_pm_hours", "pm_hours")
        fill("v_ev_task",    "ev_task");  fill("v_ev_hours", "ev_hours")
        # 点头教育（条件）
        fill("v_dt_chapter", "dt_chapter"); fill("v_dt_hours",  "dt_hours")
        fill("v_dt_notes",   "dt_notes")
        if log.get("dt_coded") and hasattr(self, "v_dt_coded"):
            self.v_dt_coded.select()
        # 毕设（条件）
        fill("v_by_task",  "by_task"); fill("v_by_hours", "by_hours")
        fill("v_by_notes", "by_notes")
        # Kaggle（条件）
        fill("v_kg_task",  "kg_task"); fill("v_kg_hours", "kg_hours")
        fill("v_kg_notes", "kg_notes")
        # 机器人（条件）
        fill("v_rb_task",  "rb_task"); fill("v_rb_hours", "rb_hours")
        fill("v_rb_notes", "rb_notes")
        # 具身智能（条件）
        fill("v_em_task",  "em_task"); fill("v_em_hours", "em_hours")
        fill("v_em_notes", "em_notes")
        # 英语（固定）
        fill("v_en_min", "en_min"); fill("v_en_words", "en_words")
        for k, cb in self.v_en_checks.items():
            if k in log.get("en_checks", []): cb.select()
        # 总结（固定）
        fill("v_sum_win", "sum_win"); fill("v_sum_block", "sum_block")
        fill("v_sum_plan", "sum_plan")
        if log.get("pomodoros"):
            self._pomo._count = log["pomodoros"]
            self._pomo._count_var.set(f"今日已完成  {self._pomo._count}  个")

    def _save(self):
        e = {
            "am_task":   self.v_am_task.get().strip(),
            "am_hours":  self.v_am_hours.get().strip(),
            "pm_task":   self.v_pm_task.get().strip(),
            "pm_hours":  self.v_pm_hours.get().strip(),
            "ev_task":   self.v_ev_task.get().strip(),
            "ev_hours":  self.v_ev_hours.get().strip(),
            "pomodoros": self._pomo._count,
            "en_min":    self.v_en_min.get().strip(),
            "en_words":  self.v_en_words.get().strip(),
            "en_checks": [k for k,cb in self.v_en_checks.items() if cb.get()==1],
            "sum_win":      self.v_sum_win.get("1.0","end-1c").strip(),
            "sum_block":    self.v_sum_block.get("1.0","end-1c").strip(),
            "sum_plan":     self.v_sum_plan.get("1.0","end-1c").strip(),
            "sum_score":    self.v_sum_score.get(),
            "linked_goals": [uid for uid, cb in self.v_linked_goals.items() if cb.get()==1],
            "saved_at":     datetime.now().strftime("%H:%M"),
        }
        # 条件板块：只在当前阶段存在时写入
        if hasattr(self, "v_dt_chapter"):
            e.update({
                "dt_chapter": self.v_dt_chapter.get().strip(),
                "dt_hours":   self.v_dt_hours.get().strip(),
                "dt_coded":   self.v_dt_coded.get() == 1,
                "dt_rating":  self.v_dt_rating.get(),
                "dt_notes":   self.v_dt_notes.get("1.0","end-1c").strip(),
            })
        if hasattr(self, "v_by_task"):
            e.update({
                "by_task":   self.v_by_task.get().strip(),
                "by_hours":  self.v_by_hours.get().strip(),
                "by_status": self.v_by_status.get(),
                "by_notes":  self.v_by_notes.get("1.0","end-1c").strip(),
            })
        if hasattr(self, "v_kg_task"):
            e.update({
                "kg_task":   self.v_kg_task.get().strip(),
                "kg_hours":  self.v_kg_hours.get().strip(),
                "kg_status": self.v_kg_status.get(),
                "kg_notes":  self.v_kg_notes.get("1.0","end-1c").strip(),
            })
        if hasattr(self, "v_rb_task"):
            e.update({
                "rb_task":   self.v_rb_task.get().strip(),
                "rb_hours":  self.v_rb_hours.get().strip(),
                "rb_status": self.v_rb_status.get(),
                "rb_notes":  self.v_rb_notes.get("1.0","end-1c").strip(),
            })
        if hasattr(self, "v_em_task"):
            e.update({
                "em_task":  self.v_em_task.get().strip(),
                "em_hours": self.v_em_hours.get().strip(),
                "em_notes": self.v_em_notes.get("1.0","end-1c").strip(),
            })
        self.app.logs[self._td] = e
        save_log(self._td, e)          # 只写当日文件
        self._auto_sync_notes()   # 自动同步笔记到知识库
        messagebox.showinfo("保存成功", f"✅ {self._td} 的复盘已保存！")

    # ── 分段保存工具 ──────────────────────────────────────────
    def _save_partial(self, data):
        """把 data 合并到当日记录并持久化，不覆盖其他字段"""
        rec = self.app.logs.get(self._td, {})
        rec.update(data)
        rec["saved_at"] = datetime.now().strftime("%H:%M")
        self.app.logs[self._td] = rec
        save_log(self._td, rec)        # 只写当日文件
        self._dirty = False             # ⑩ 保存后清除脏标记

    def _save_ts(self):
        self._save_partial({
            "am_task":  self.v_am_task.get().strip(),
            "am_hours": self.v_am_hours.get().strip(),
            "pm_task":  self.v_pm_task.get().strip(),
            "pm_hours": self.v_pm_hours.get().strip(),
            "ev_task":  self.v_ev_task.get().strip(),
            "ev_hours": self.v_ev_hours.get().strip(),
        })

    def _save_dt(self):
        if not hasattr(self, "v_dt_chapter"): return
        self._save_partial({
            "dt_chapter": self.v_dt_chapter.get().strip(),
            "dt_hours":   self.v_dt_hours.get().strip(),
            "dt_coded":   self.v_dt_coded.get() == 1,
            "dt_rating":  self.v_dt_rating.get(),
            "dt_notes":   self.v_dt_notes.get("1.0", "end-1c").strip(),
        })
        self._upsert_knowledge("点头教育", self.v_dt_notes.get("1.0","end-1c"))

    def _save_by(self):
        if not hasattr(self, "v_by_task"): return
        self._save_partial({
            "by_task":   self.v_by_task.get().strip(),
            "by_hours":  self.v_by_hours.get().strip(),
            "by_status": self.v_by_status.get(),
            "by_notes":  self.v_by_notes.get("1.0", "end-1c").strip(),
        })

    def _save_kg(self):
        if not hasattr(self, "v_kg_task"): return
        self._save_partial({
            "kg_task":   self.v_kg_task.get().strip(),
            "kg_hours":  self.v_kg_hours.get().strip(),
            "kg_status": self.v_kg_status.get(),
            "kg_notes":  self.v_kg_notes.get("1.0", "end-1c").strip(),
        })
        self._upsert_knowledge("Kaggle竞赛", self.v_kg_notes.get("1.0","end-1c"))

    def _save_rb(self):
        if not hasattr(self, "v_rb_task"): return
        self._save_partial({
            "rb_task":   self.v_rb_task.get().strip(),
            "rb_hours":  self.v_rb_hours.get().strip(),
            "rb_status": self.v_rb_status.get(),
            "rb_notes":  self.v_rb_notes.get("1.0", "end-1c").strip(),
        })
        self._upsert_knowledge("机器人项目", self.v_rb_notes.get("1.0","end-1c"))

    def _save_em(self):
        if not hasattr(self, "v_em_task"): return
        self._save_partial({
            "em_task":  self.v_em_task.get().strip(),
            "em_hours": self.v_em_hours.get().strip(),
            "em_notes": self.v_em_notes.get("1.0", "end-1c").strip(),
        })
        self._upsert_knowledge("具身智能", self.v_em_notes.get("1.0","end-1c"))

    def _save_en(self):
        self._save_partial({
            "en_min":    self.v_en_min.get().strip(),
            "en_words":  self.v_en_words.get().strip(),
            "en_checks": [k for k, cb in self.v_en_checks.items() if cb.get() == 1],
        })

    def _save_sum(self):
        raw_tags = getattr(self, "v_sum_tags", None)
        tags = [t.strip() for t in raw_tags.get().split(",")
                if t.strip()] if raw_tags else []
        # ⑧ Feature8: 收集已勾选的关联目标 uid 列表
        linked = [uid for uid, cb in self.v_linked_goals.items() if cb.get() == 1]
        self._save_partial({
            "sum_win":      self.v_sum_win.get("1.0", "end-1c").strip(),
            "sum_block":    self.v_sum_block.get("1.0", "end-1c").strip(),
            "sum_plan":     self.v_sum_plan.get("1.0", "end-1c").strip(),
            "sum_score":    self.v_sum_score.get(),
            "tags":         tags,           # ⑧ 保存标签
            "linked_goals": linked,         # ⑧ Feature8: 保存关联目标
        })

    def _save_all(self):
        """③ Ctrl+S 汇总保存，BUG3 修复：失败时报告而非静默吞掉"""
        failed = []
        for fn in ("_save", "_save_ts", "_save_dt", "_save_by",
                   "_save_kg", "_save_rb", "_save_em", "_save_en", "_save_sum"):
            if hasattr(self, fn):
                try: getattr(self, fn)()
                except Exception as ex:
                    failed.append(f"{fn}: {ex}")
        if failed:
            messagebox.showwarning("保存警告",
                                   "以下分区保存出错：\n" + "\n".join(failed),
                                   parent=self)

    def _upsert_knowledge(self, section: str, content: str, date: str = ""):
        """按 title 去重地更新或新增知识库条目（upsert）"""
        if not content.strip(): return
        date = date or self._td
        phases = self.app.cfg.get("phases", [])
        pi = next((i for i,p in enumerate(phases) if p.get("status")=="进行中"), 0)
        phase_short = phases[pi].get("name","").split("：")[-1] if phases else ""
        title = f"{date} · {section}"
        note  = {
            "title":    title,
            "category": section,
            "tags":     [t for t in [date, phase_short] if t],
            "content":  content.strip(),
            "date":     date,
        }
        kb = self.app.cfg.setdefault("knowledge", [])
        idx = next((i for i,n in enumerate(kb) if n.get("title") == title), None)
        if idx is not None:
            kb[idx] = note          # 更新已有条目
        else:
            kb.append(note)         # 新增条目
        save_json(CFG_FILE, self.app.cfg)

    def _auto_sync_notes(self):
        """保存时自动把有内容的笔记框同步到知识库（静默 upsert，无弹窗）"""
        pairs = [
            ("dt", "点头教育"),
            ("kg", "Kaggle竞赛"),
            ("rb", "机器人项目"),
            ("em", "具身智能"),
        ]
        for prefix, label in pairs:
            w = getattr(self, f"v_{prefix}_notes", None)
            if w is None: continue
            self._upsert_knowledge(label, w.get("1.0", "end-1c"))


# ══════════════════════════════════════════════════════════════
# 历史记录页
# ══════════════════════════════════════════════════════════════

FIELD_MAP = [
    ("am_task",   "上午 - 任务"),
    ("am_hours",  "上午 - 时长(h)"),
    ("pm_task",   "下午 - 任务"),
    ("pm_hours",  "下午 - 时长(h)"),
    ("ev_task",   "晚上 - 任务"),
    ("ev_hours",  "晚上 - 时长(h)"),
    ("pomodoros", "番茄钟 - 完成个数"),
    ("dt_chapter","课程 - 今日章节"),
    ("dt_hours",  "课程 - 投入时间(h)"),
    ("dt_coded",  "课程 - 代码自己敲"),
    ("dt_rating", "课程 - 理解程度"),
    ("dt_notes",  "课程 - 学习笔记"),
    ("by_task",   "毕设 - 今日任务"),
    ("by_hours",  "毕设 - 投入时间(h)"),
    ("by_status", "毕设 - 进展状态"),
    ("by_notes",  "毕设 - 备注"),
    ("kg_task",   "Kaggle - 今日任务"),
    ("kg_hours",  "Kaggle - 投入时间(h)"),
    ("kg_status", "Kaggle - 赛题状态"),
    ("kg_notes",  "Kaggle - 实验记录"),
    ("rb_task",   "机器人 - 今日任务"),
    ("rb_hours",  "机器人 - 投入时间(h)"),
    ("rb_status", "机器人 - 进展状态"),
    ("rb_notes",  "机器人 - 备注"),
    ("em_task",   "具身智能 - 今日内容"),
    ("em_hours",  "具身智能 - 投入时间(h)"),
    ("em_notes",  "具身智能 - 学习记录"),
    ("en_min",    "英语 - 投入(min)"),
    ("en_words",  "英语 - 单词数"),
    ("en_checks", "英语 - 完成项目"),
    ("sum_win",   "总结 - 最大收获"),
    ("sum_block", "总结 - 最大困难"),
    ("sum_plan",  "总结 - 明日计划"),
    ("sum_score", "总结 - 综合评分"),
    ("tags",      "标签"),              # ⑧ 标签字段
]

class HistoryPage(ctk.CTkFrame):
    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        self._build()

    def _build(self):
        # 统计栏（彩色 KPI 卡片）
        total  = len(self.app.logs)
        streak = calc_streak(self.app.logs)
        scores = [v.get("sum_score","") for v in self.app.logs.values() if v.get("sum_score","")]
        avg_s  = f"{sum(int(c) for s in scores for c in s if c.isdigit())/len(scores):.1f}" if scores else "—"
        pomos  = sum(v.get("pomodoros", 0) for v in self.app.logs.values())
        stat_bar = ctk.CTkFrame(self, fg_color="transparent")
        stat_bar.pack(fill="x", padx=4, pady=(6, 4))
        for label, val, fg, bg in [
            ("累计记录", f"{total} 天",   C_BLUE,   BG_BLUE),
            ("连续打卡", f"{streak} 天",  C_GREEN,  BG_GREEN),
            ("平均评分", avg_s,           C_ORANGE, BG_ORANGE),
            ("总番茄数", f"{pomos} 个",   C_RED,    BG_RED),
        ]:
            f = ctk.CTkFrame(stat_bar, fg_color=bg, corner_radius=10)
            f.pack(side="left", expand=True, fill="x", padx=3, pady=2)
            ctk.CTkLabel(f, text=val, font=F(15, True), text_color=fg).pack(pady=(8, 0))
            ctk.CTkLabel(f, text=label, font=F(10), text_color="#94a3b8").pack(pady=(0, 8))

        # ⑧ 标签过滤栏
        flt_bar = ctk.CTkFrame(self, fg_color="transparent")
        flt_bar.pack(fill="x", padx=4, pady=(0, 4))
        ctk.CTkLabel(flt_bar, text="🔖 标签过滤：", font=F(11),
                     text_color="#555").pack(side="left")
        tag_filter_var = ctk.StringVar()
        tag_entry = ctk.CTkEntry(flt_bar, font=F(11), height=28, width=180,
                                 placeholder_text="输入标签回车过滤…",
                                 textvariable=tag_filter_var)
        tag_entry.pack(side="left", padx=6)
        ctk.CTkButton(flt_bar, text="清除", font=F(10), height=28, width=50,
                      fg_color="#f1f5f9", text_color="#555",
                      command=lambda: (tag_filter_var.set(""), _apply_filter())
                      ).pack(side="left")
        tag_entry.bind("<Return>", lambda e: _apply_filter())

        # 主区域
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=4, pady=4)

        # 左：日期列表
        left = ctk.CTkScrollableFrame(main, fg_color="white", width=138,
                                       corner_radius=8,
                                       border_width=1, border_color="#e8e8e8")
        left.pack(side="left", fill="y", padx=(0, 6))

        ctk.CTkLabel(left, text="历史日期", font=F(11, True),
                     text_color="#888").pack(pady=(8, 4))

        self._date_btns = []
        self._shown_count = [30]          # 可变容器，方便闭包修改
        all_dates = sorted(self.app.logs.keys(), reverse=True)
        dates_ref  = [all_dates]          # 可变引用，过滤后替换

        def _apply_filter():
            kw = tag_filter_var.get().strip().lower()
            if not kw:
                dates_ref[0] = all_dates
            else:
                dates_ref[0] = [
                    d for d in all_dates
                    if any(kw in t.lower()
                           for t in self.app.logs.get(d, {}).get("tags", []))
                ]
            self._shown_count[0] = 30
            _render_date_list(dates_ref[0])

        dates = all_dates

        # 右：内容
        right = ctk.CTkScrollableFrame(main, fg_color="white",
                                        corner_radius=8,
                                        border_width=1, border_color="#e8e8e8")
        right.pack(side="left", fill="both", expand=True)
        self._detail_frame = right

        def show(d):
            for w in self._detail_frame.winfo_children():
                w.destroy()
            log = self.app.logs.get(d, {})

            def del_field(k):
                """删除单个字段，保存并刷新详情"""
                if d in self.app.logs and k in self.app.logs[d]:
                    del self.app.logs[d][k]
                    save_log(d, self.app.logs[d])
                show(d)

            def _edit_field(k, label, cur_val, day):
                """功能5：弹窗编辑单个字段值"""
                dlg = ctk.CTkToplevel(self)
                dlg.title(f"编辑 {label}")
                dlg.geometry("440x230")
                dlg.grab_set()
                ctk.CTkLabel(dlg, text=f"📝  {label}", font=F(13, True),
                             text_color=C_BLUE).pack(pady=(16, 6), padx=20, anchor="w")
                tb = ctk.CTkTextbox(dlg, font=F(12), height=90,
                                    border_width=1, border_color="#e0e0e0")
                tb.pack(fill="x", padx=20, pady=(0, 10))
                tb.insert("1.0", str(cur_val))
                def _do_save():
                    new_val = tb.get("1.0", "end-1c").strip()
                    rec = self.app.logs.get(day, {})
                    rec[k] = new_val
                    self.app.logs[day] = rec
                    save_log(day, rec)
                    dlg.destroy(); show(day)
                br = ctk.CTkFrame(dlg, fg_color="transparent")
                br.pack(fill="x", padx=20)
                ctk.CTkButton(br, text="保存", font=F(12), height=32,
                              fg_color=C_BLUE, text_color="white",
                              command=_do_save).pack(side="left", padx=(0,8))
                ctk.CTkButton(br, text="取消", font=F(12), height=32,
                              fg_color="#f1f5f9", text_color="#555",
                              command=dlg.destroy).pack(side="left")

            # ── 顶部标题栏 ──────────────────────────────────────
            title_row = ctk.CTkFrame(self._detail_frame, fg_color="transparent")
            title_row.pack(fill="x", padx=16, pady=(14, 2))
            ctk.CTkLabel(title_row, text=f"📅  {d}  学习日报",
                         font=F(15, True), text_color=C_BLUE,
                         anchor="w").pack(side="left")
            ctk.CTkButton(title_row, text="删除当日全部",
                          font=F(10), height=30, width=100,
                          fg_color=C_RED, hover_color="#b91c1c",
                          text_color="white", corner_radius=6,
                          command=lambda dd=d: self._delete_log(dd)
                          ).pack(side="right")
            if "saved_at" in log:
                ctk.CTkLabel(self._detail_frame,
                             text=f"最后保存于 {log['saved_at']}",
                             font=F(10), text_color="#aaa",
                             anchor="w").pack(anchor="w", padx=18, pady=(0, 4))

            # ── KPI 快报（3 张数字卡片）───────────────────────────
            total_h = (sum(parse_h(log.get(k, 0))
                           for k in ("am_hours","pm_hours","ev_hours",
                                     "dt_hours","by_hours","kg_hours","rb_hours","em_hours"))
                       + parse_h(log.get("en_min", 0)) / 60)   # BUG1 修复：补入缺失学科+英语
            pomos   = log.get("pomodoros", 0)
            score_raw = log.get("sum_score", "")
            score_num = next((int(c) for c in str(score_raw) if c.isdigit()), None) \
                        if score_raw else None
            score_clr_map = {1: C_RED, 2: "#ea580c", 3: C_ORANGE, 4: C_GREEN, 5: C_BLUE}
            score_clr = score_clr_map.get(score_num, "#94a3b8")

            kpi_row = ctk.CTkFrame(self._detail_frame, fg_color="transparent")
            kpi_row.pack(fill="x", padx=16, pady=(0, 10))
            for val_txt, sub_txt, clr in [
                (f"{total_h:.1f}h", "总学习时长", C_BLUE),
                (str(pomos),        "番茄钟",     C_RED),
                (score_raw or "—",  "综合评分",   score_clr),
            ]:
                card = ctk.CTkFrame(kpi_row, fg_color=clr, corner_radius=12)
                card.pack(side="left", expand=True, fill="x", padx=3)
                ctk.CTkLabel(card, text=val_txt, font=F(22, True),
                             text_color="white").pack(pady=(12, 0), padx=6)
                ctk.CTkLabel(card, text=sub_txt, font=F(10),
                             text_color="white").pack(pady=(0, 10), padx=6)

            # ── 分组卡片 ─────────────────────────────────────────
            SECTIONS = [
                ("🌅 时段记录", "#eff6ff", C_BLUE,
                 [("am_task","上午任务"),("am_hours","上午时长(h)"),
                  ("pm_task","下午任务"),("pm_hours","下午时长(h)"),
                  ("ev_task","晚上任务"),("ev_hours","晚上时长(h)")]),
                ("📚 课程学习", "#f0fdf4", C_GREEN,
                 [("dt_chapter","今日章节"),("dt_hours","投入时长(h)"),
                  ("dt_coded","代码自己敲"),("dt_rating","理解程度"),
                  ("dt_notes","学习笔记")]),
                ("🎓 毕业设计", "#fffbeb", C_ORANGE,
                 [("by_task","今日任务"),("by_hours","投入时长(h)"),
                  ("by_status","进展状态"),("by_notes","备注")]),
                ("🏆 Kaggle竞赛", "#fff7ed", "#f97316",
                 [("kg_task","今日任务"),("kg_hours","投入时长(h)"),
                  ("kg_status","赛题状态"),("kg_notes","实验记录")]),
                ("🤖 机器人项目", "#faf5ff", C_PURPLE,
                 [("rb_task","今日任务"),("rb_hours","投入时长(h)"),
                  ("rb_status","进展状态"),("rb_notes","备注")]),
                ("🧠 具身智能", "#f0fdf4", C_GREEN,
                 [("em_task","今日内容"),("em_hours","投入时长(h)"),
                  ("em_notes","学习记录")]),
                ("📖 英语学习", "#faf5ff", C_PURPLE,
                 [("en_min","投入(min)"),("en_words","单词数"),
                  ("en_checks","完成项目")]),
                ("📝 今日总结", "#fff7ed", "#c2410c",
                 [("sum_win","最大收获"),("sum_block","最大困难"),
                  ("sum_plan","明日计划")]),
            ]

            for sec_title, bg_c, accent_c, fields in SECTIONS:
                items = []
                for k, lbl in fields:
                    v = log.get(k, "")
                    if isinstance(v, list): v = "、".join(v) if v else ""
                    if isinstance(v, bool): v = "✅ 是" if v else "❌ 否"
                    if str(v).strip():
                        items.append((k, lbl, str(v)))
                if not items:
                    continue

                sec = ctk.CTkFrame(self._detail_frame, fg_color=bg_c,
                                   corner_radius=10)
                sec.pack(fill="x", padx=16, pady=4)

                sec_hdr = ctk.CTkFrame(sec, fg_color="transparent")
                sec_hdr.pack(fill="x", padx=12, pady=(8, 2))
                ctk.CTkLabel(sec_hdr, text=sec_title, font=F(12, True),
                             text_color=accent_c).pack(side="left")

                for k, lbl, val in items:
                    row = ctk.CTkFrame(sec, fg_color="white", corner_radius=6)
                    row.pack(fill="x", padx=10, pady=(0, 3))
                    ctk.CTkLabel(row, text=lbl, font=F(10, True),
                                 text_color="#666", width=130,
                                 anchor="w").pack(side="left", padx=10, pady=6)
                    ctk.CTkLabel(row, text=val, font=F(11),
                                 text_color="#1a1a1a", anchor="w",
                                 wraplength=220, justify="left").pack(
                                     side="left", padx=6, pady=6,
                                     fill="x", expand=True)
                    ctk.CTkButton(row, text="删除", font=F(10), width=44, height=26,
                                  fg_color="#fdecea", text_color=C_RED,
                                  hover_color="#fca5a5", corner_radius=6,
                                  command=lambda kk=k: del_field(kk)
                                  ).pack(side="right", padx=2, pady=4)
                    ctk.CTkButton(row, text="编辑", font=F(10), width=44, height=26,
                                  fg_color="#eff6ff", text_color=C_BLUE,
                                  hover_color="#dbeafe", corner_radius=6,
                                  command=lambda kk=k, ll=lbl, vv=val, dd=d:
                                      _edit_field(kk, ll, vv, dd)
                                  ).pack(side="right", padx=2, pady=4)

                ctk.CTkFrame(sec, fg_color="transparent", height=4).pack()

        def _render_date_list(ds_list=None):
            """渲染日期按钮（支持标签过滤）"""
            if ds_list is None:
                ds_list = all_dates
            for w in list(left.winfo_children()):
                if getattr(w, "_is_date_item", False):
                    w.destroy()
            n = self._shown_count[0]
            for d in ds_list[:n]:
                rf = ctk.CTkFrame(left, fg_color="transparent")
                rf._is_date_item = True
                rf.pack(fill="x", padx=2, pady=1)
                btn = ctk.CTkButton(rf, text=d, font=F(10), height=30,
                                    fg_color="transparent", text_color="#475569",
                                    hover_color="#eff6ff", anchor="w",
                                    command=lambda x=d: show(x))
                btn.pack(side="left", fill="x", expand=True)
                ctk.CTkButton(rf, text="×", font=F(11, True), width=28, height=30,
                              fg_color="transparent", text_color="#94a3b8",
                              hover_color="#fee2e2", corner_radius=4,
                              command=lambda x=d: self._delete_log(x)
                              ).pack(side="right", padx=1)
                self._date_btns.append(btn)
            if len(ds_list) > n:
                more_btn = ctk.CTkButton(left,
                    text=f"加载更多 ({len(ds_list)-n} 条)",
                    font=F(10), height=28, corner_radius=6,
                    fg_color=BG_BLUE, text_color=C_BLUE,
                    hover_color="#dbeafe")
                more_btn._is_date_item = True
                def _load_more(dsl=ds_list):
                    self._shown_count[0] += 30
                    _render_date_list(dsl)
                more_btn.configure(command=_load_more)
                more_btn.pack(fill="x", padx=4, pady=4)
            if not ds_list:
                nf = ctk.CTkLabel(left, text="无匹配记录", font=F(10), text_color="#aaa")
                nf._is_date_item = True
                nf.pack(pady=10)

        _render_date_list(all_dates)

        target = getattr(self.app, "_hist_target", None)
        if target and target in all_dates:
            show(target)
            self.app._hist_target = None
        elif all_dates:
            show(all_dates[0])

        if not all_dates:
            ctk.CTkLabel(right, text="还没有记录\n\n开始你的第一次复盘吧 💪",
                         font=F(14), text_color="#aaa",
                         justify="center").pack(expand=True)

    def _delete_log(self, ds):
        if messagebox.askyesno("确认删除",
                               f"删除 {ds} 的全部复盘记录？\n此操作不可恢复！"):
            if ds in self.app.logs:
                del self.app.logs[ds]
                delete_log(ds)              # 删除该天文件
            for w in self.winfo_children():
                w.destroy()
            self._build()


# ══════════════════════════════════════════════════════════════
# 资源目录页（可编辑）
# ══════════════════════════════════════════════════════════════

class ResourcePage(ctk.CTkScrollableFrame):
    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        self.refresh()

    def refresh(self):
        for w in self.winfo_children(): w.destroy()
        cfg = self.app.cfg

        # 顶部：新增分类按钮
        top_row = ctk.CTkFrame(self, fg_color="transparent")
        top_row.pack(fill="x", pady=(4, 2))
        ctk.CTkButton(top_row, text="＋ 新增分类", font=F(11), height=30, width=100,
                      fg_color=C_BLUE, hover_color="#1d4ed8", text_color="white",
                      corner_radius=8,
                      command=self._add_category).pack(side="right", padx=4)

        for cat, items in cfg["resources"].items():
            # 分类标题行
            hdr = ctk.CTkFrame(self, fg_color="transparent")
            hdr.pack(fill="x", pady=(10, 2))
            ctk.CTkLabel(hdr, text=cat, font=F(12, True),
                         text_color="#333").pack(side="left", padx=4)
            ctk.CTkButton(hdr, text="＋ 添加资源", font=F(10), height=24, width=76,
                          fg_color="#e8f4fd", text_color="#1a73e8",
                          hover_color="#d0e8f8", corner_radius=6,
                          command=lambda c=cat: self._add(c)).pack(side="right", padx=4)
            ctk.CTkButton(hdr, text="删除分类", font=F(10), height=24, width=66,
                          fg_color="#fdecea", text_color=C_RED,
                          hover_color="#fca5a5", corner_radius=6,
                          command=lambda c=cat: self._del_category(c)
                          ).pack(side="right", padx=2)

            for idx, item in enumerate(items):
                card = ctk.CTkFrame(self, fg_color="white", corner_radius=8,
                                    border_width=1, border_color="#e8e8e8")
                card.pack(fill="x", padx=2, pady=2)
                inner = ctk.CTkFrame(card, fg_color="transparent")
                inner.pack(fill="x", padx=12, pady=8)

                # 左：名称+说明
                lc = ctk.CTkFrame(inner, fg_color="transparent")
                lc.pack(side="left", fill="x", expand=True)
                ctk.CTkLabel(lc, text=item["name"], font=F(12, True),
                             text_color="#222", anchor="w").pack(anchor="w")
                ctk.CTkLabel(lc, text=item["desc"], font=F(10),
                             text_color="#888", anchor="w",
                             wraplength=440, justify="left").pack(anchor="w")

                # 右：状态 + 按钮
                rc = ctk.CTkFrame(inner, fg_color="transparent")
                rc.pack(side="right", padx=(8, 0))
                sc = STATUS_COLOR.get(item["status"], "#888")
                ctk.CTkLabel(rc, text=item["status"], font=F(10, True),
                             text_color=sc).pack(anchor="e")
                btn_row = ctk.CTkFrame(rc, fg_color="transparent")
                btn_row.pack(anchor="e", pady=(4, 0))
                ctk.CTkButton(btn_row, text="编辑", font=F(10), width=42, height=24,
                              fg_color="#f0f0f0", text_color="#555",
                              hover_color="#e0e0e0", corner_radius=6,
                              command=lambda c=cat, i=idx: self._edit(c, i)
                              ).pack(side="left", padx=2)
                ctk.CTkButton(btn_row, text="删除", font=F(10), width=42, height=24,
                              fg_color="#fdecea", text_color="#ea4335",
                              hover_color="#f8d7d5", corner_radius=6,
                              command=lambda c=cat, i=idx: self._delete(c, i)
                              ).pack(side="left", padx=2)

    def _add(self, cat):
        dlg = ResourceDialog(self, "添加资源")
        self.wait_window(dlg)
        if dlg.result and dlg.result["name"]:
            self.app.cfg["resources"][cat].append(dlg.result)
            save_json(CFG_FILE, self.app.cfg)
            self.refresh()

    def _edit(self, cat, idx):
        item = self.app.cfg["resources"][cat][idx]
        dlg = ResourceDialog(self, "编辑资源", item)
        self.wait_window(dlg)
        if dlg.result:
            self.app.cfg["resources"][cat][idx] = dlg.result
            save_json(CFG_FILE, self.app.cfg)
            self.refresh()

    def _delete(self, cat, idx):
        name = self.app.cfg["resources"][cat][idx]["name"]
        if messagebox.askyesno("确认删除", f"确定删除「{name}」？"):
            del self.app.cfg["resources"][cat][idx]
            save_json(CFG_FILE, self.app.cfg)
            self.refresh()

    def _add_category(self):
        dlg = _TextInputDialog(self, "新增分类", "输入分类名称（如：论文管理）：")
        self.wait_window(dlg)
        name = (dlg.result or "").strip()
        if not name:
            return
        if name in self.app.cfg["resources"]:
            messagebox.showwarning("已存在", f"分类「{name}」已存在！")
            return
        self.app.cfg["resources"][name] = []
        save_json(CFG_FILE, self.app.cfg)
        self.refresh()

    def _del_category(self, cat):
        items = self.app.cfg["resources"].get(cat, [])
        if items:
            if not messagebox.askyesno(
                "确认删除",
                f"分类「{cat}」下还有 {len(items)} 条资源，\n删除后不可恢复，确定吗？"
            ):
                return
        else:
            if not messagebox.askyesno("确认删除", f"确定删除分类「{cat}」？"):
                return
        del self.app.cfg["resources"][cat]
        save_json(CFG_FILE, self.app.cfg)
        self.refresh()


class _TextInputDialog(ctk.CTkToplevel):
    """简单单行文本输入对话框，支持预填内容"""
    def __init__(self, parent, title, prompt, prefill=""):
        super().__init__(parent)
        self.title(title)
        self.geometry("460x160")
        self.resizable(False, False)
        self.grab_set()
        self.result = None
        ctk.CTkLabel(self, text=prompt, font=F(12)).pack(pady=(18, 6), padx=20, anchor="w")
        self._entry = ctk.CTkEntry(self, font=F(12), height=34)
        self._entry.pack(fill="x", padx=20)
        self._entry.insert(0, prefill)
        self._entry.focus_set()
        ctk.CTkButton(self, text="确定", font=F(12), height=34,
                      command=self._ok).pack(pady=14)
        self.bind("<Return>", lambda _: self._ok())

    def _ok(self):
        self.result = self._entry.get()
        self.destroy()


# ══════════════════════════════════════════════════════════════
# 学习路线页（可编辑）
# ══════════════════════════════════════════════════════════════

class PlanPage(ctk.CTkScrollableFrame):
    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        self.refresh()

    def refresh(self):
        for w in self.winfo_children(): w.destroy()

        # 添加新阶段按钮
        ctk.CTkButton(self, text="＋ 添加新阶段", font=F(12), height=34,
                      fg_color="#e8f4fd", text_color="#1a73e8",
                      hover_color="#d0e8f8", corner_radius=8,
                      command=self._add_phase).pack(anchor="e", padx=4, pady=(4, 8))

        for pi, phase in enumerate(self.app.cfg["phases"]):
            color = phase.get("color", "#1a73e8")
            card = ctk.CTkFrame(self, fg_color="white", corner_radius=10,
                                border_width=1, border_color="#e8e8e8")
            card.pack(fill="x", padx=2, pady=6)

            # 顶部色条
            bar = ctk.CTkFrame(card, fg_color=color, height=5, corner_radius=0)
            bar.pack(fill="x")

            body = ctk.CTkFrame(card, fg_color="transparent")
            body.pack(fill="x", padx=14, pady=10)

            # 标题行
            th = ctk.CTkFrame(body, fg_color="transparent")
            th.pack(fill="x")
            ctk.CTkLabel(th, text=phase["name"], font=F(13, True),
                         text_color=color).pack(side="left")
            sc = "#34a853" if phase["status"] == "进行中" else "#bbb"
            ctk.CTkLabel(th, text=f"● {phase['status']}",
                         font=F(10), text_color=sc).pack(side="right")

            ctk.CTkLabel(body, text=phase["period"], font=F(10),
                         text_color="#888", anchor="w").pack(anchor="w", pady=(2, 6))

            # 任务列表（可编辑）
            for ti, task in enumerate(phase.get("tasks", [])):
                tr = ctk.CTkFrame(body, fg_color="#f8f9fa", corner_radius=6)
                tr.pack(fill="x", pady=2)
                ctk.CTkLabel(tr, text=task, font=F(11), text_color="#444",
                             anchor="w", wraplength=500,
                             justify="left").pack(side="left", padx=10, pady=5,
                                                  fill="x", expand=True)
                ctk.CTkButton(tr, text="✎", font=F(10), width=28, height=24,
                              fg_color="#e8e8e8", text_color="#555",
                              hover_color="#d5d5d5", corner_radius=4,
                              command=lambda p=pi,t=ti,tx=task: self._edit_task(p,t,tx)
                              ).pack(side="right", padx=(2,4))
                ctk.CTkButton(tr, text="✕", font=F(10), width=28, height=24,
                              fg_color="#fdecea", text_color="#ea4335",
                              hover_color="#f8d7d5", corner_radius=4,
                              command=lambda p=pi,t=ti: self._del_task(p,t)
                              ).pack(side="right", padx=2)

            # 说明
            if phase.get("note"):
                nf = ctk.CTkFrame(body, fg_color="#fff8e1", corner_radius=6)
                nf.pack(fill="x", pady=(6, 2))
                ctk.CTkLabel(nf, text="💡  " + phase["note"],
                             font=F(10), text_color="#e65100",
                             anchor="w", wraplength=500).pack(
                                 anchor="w", padx=10, pady=4)

            # 操作按钮行
            btn_row = ctk.CTkFrame(body, fg_color="transparent")
            btn_row.pack(anchor="w", pady=(6, 0))
            ctk.CTkButton(btn_row, text="＋ 添加任务", font=F(10), height=26, width=86,
                          fg_color="#e8f4fd", text_color="#1a73e8",
                          hover_color="#d0e8f8", corner_radius=6,
                          command=lambda p=pi: self._add_task(p)
                          ).pack(side="left", padx=(0, 6))
            ctk.CTkButton(btn_row, text="编辑阶段", font=F(10), height=26, width=72,
                          fg_color="#f0f0f0", text_color="#555",
                          hover_color="#e0e0e0", corner_radius=6,
                          command=lambda p=pi: self._edit_phase(p)
                          ).pack(side="left", padx=(0, 6))
            ctk.CTkButton(btn_row, text="删除阶段", font=F(10), height=26, width=72,
                          fg_color="#fdecea", text_color="#ea4335",
                          hover_color="#f8d7d5", corner_radius=6,
                          command=lambda p=pi: self._del_phase(p)
                          ).pack(side="left")

    def _save(self):
        save_json(CFG_FILE, self.app.cfg)
        self.refresh()
        self.app._refresh_phase_box()  # 同步更新左侧阶段切换器

    def _add_task(self, pi):
        dlg = _TextInputDialog(self, "添加任务", "输入新任务内容：")
        self.wait_window(dlg)
        if dlg.result and dlg.result.strip():
            self.app.cfg["phases"][pi]["tasks"].append(dlg.result.strip()); self._save()

    def _edit_task(self, pi, ti, old):
        dlg = _TextInputDialog(self, "编辑任务", "修改任务内容：", prefill=old)
        self.wait_window(dlg)
        if dlg.result and dlg.result.strip():
            self.app.cfg["phases"][pi]["tasks"][ti] = dlg.result.strip(); self._save()

    def _del_task(self, pi, ti):
        if messagebox.askyesno("确认", "删除这条任务？"):
            del self.app.cfg["phases"][pi]["tasks"][ti]; self._save()

    def _edit_phase(self, pi):
        dlg = PhaseDialog(self, self.app.cfg["phases"][pi])
        self.wait_window(dlg)
        if dlg.result:
            for k, v in dlg.result.items():
                self.app.cfg["phases"][pi][k] = v
            self._save()

    def _del_phase(self, pi):
        name = self.app.cfg["phases"][pi]["name"]
        if messagebox.askyesno("确认删除", f"确定删除阶段「{name}」？"):
            del self.app.cfg["phases"][pi]; self._save()

    def _add_phase(self):
        dlg = PhaseDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            self.app.cfg["phases"].append({
                **dlg.result,
                "color": "#607d8b",
                "tasks": [],
            }); self._save()


# ══════════════════════════════════════════════════════════════
# 数据统计页
# ══════════════════════════════════════════════════════════════

class _HeatMap(ctk.CTkFrame):
    """GitHub 风格打卡热力图，显示近 18 周"""
    PAL = ["#ebedf0", "#c6e48b", "#7bc96f", "#239a3b", "#196127"]

    def __init__(self, parent, logs, **kw):
        super().__init__(parent, fg_color="white", corner_radius=8,
                         border_width=1, border_color="#e8e8e8", **kw)
        self._render(logs)

    def _render(self, logs):
        CELL, GAP, WEEKS = 42, 6, 5   # 近 5 周 ≈ 1 个月，大格子
        ox, oy = 36, 30
        W = ox + WEEKS * (CELL + GAP) + 16
        H = oy + 7  * (CELL + GAP) + 38
        cv = tk.Canvas(self, width=W, height=H, bg="white", highlightthickness=0)
        cv.pack(padx=14, pady=12)

        today = date.today()
        start = today - timedelta(days=today.weekday() + (WEEKS - 1) * 7)

        DAYS_CN = ["一", "二", "三", "四", "五", "六", "日"]
        for i, ch in enumerate(DAYS_CN):
            cv.create_text(ox - 8, oy + i * (CELL + GAP) + CELL // 2,
                           text=ch, font=("微软雅黑", 10), fill="#aaa", anchor="e")

        month_x = {}
        for wk in range(WEEKS):
            for dow in range(7):
                d = start + timedelta(weeks=wk, days=dow)
                if d > today:
                    continue
                ds = d.strftime("%Y-%m-%d")
                rec  = logs.get(ds, {})
                sc   = rec.get("sum_score", "")
                digits = [c for c in sc if c.isdigit()]
                lvl  = (min(4, int(digits[0])) if digits else
                        1 if ds in logs else 0)
                x = ox + wk * (CELL + GAP)
                y = oy + dow * (CELL + GAP)

                # 格子（圆角用 smooth rectangle 近似）
                rect = cv.create_rectangle(x, y, x + CELL, y + CELL,
                                           fill=self.PAL[lvl], outline="",
                                           tags="cell")
                # 日期数字（深色格子用白字，浅色用灰字）
                txt_clr = "white" if lvl >= 3 else ("#555" if lvl >= 1 else "#ccc")
                cv.create_text(x + CELL // 2, y + CELL // 2,
                               text=str(d.day),
                               font=("微软雅黑", 11, "bold"),
                               fill=txt_clr, tags="cell")

                # 悬浮提示
                hrs = (sum(parse_h(rec.get(k, 0))
                          for k in ("am_hours","pm_hours","ev_hours",
                                    "dt_hours","by_hours","kg_hours","rb_hours","em_hours"))
                       + parse_h(rec.get("en_min", 0)) / 60)   # BUG1 修复
                tip = (f"{ds}  {'📝 有记录' if ds in logs else '○ 未记录'}"
                       + (f"  |  {hrs:.1f}h" if hrs else ""))
                cv.tag_bind(rect, "<Enter>",
                            lambda e, t=tip: cv.create_text(
                                e.x + 8, e.y - 16, text=t,
                                font=("微软雅黑", 10), fill="#1e293b",
                                tags="tip"))
                cv.tag_bind(rect, "<Leave>", lambda e: cv.delete("tip"))

                mk = d.strftime("%m")
                if d.day <= 7 and mk not in month_x:
                    month_x[mk] = x

        # 月份标签
        for mk, x in month_x.items():
            cv.create_text(x, oy - 14, text=f"{mk}月",
                           font=("微软雅黑", 10), fill="#666", anchor="w")

        # 图例
        lx, ly = ox, H - 6
        cv.create_text(lx, ly, text="少", font=("微软雅黑", 10), fill="#aaa", anchor="w")
        for i, c in enumerate(self.PAL):
            cv.create_rectangle(lx + 24 + i * 22, ly - 14,
                                lx + 40 + i * 22, ly + 1, fill=c, outline="")
        cv.create_text(lx + 24 + len(self.PAL) * 22 + 4, ly,
                       text="多", font=("微软雅黑", 10), fill="#aaa", anchor="w")


class _MiniChart(ctk.CTkFrame):
    """轻量柱状/折线图（纯 tkinter Canvas 实现，无额外依赖）"""

    def __init__(self, parent, title, pairs, mode="bar", color="#1a73e8", **kw):
        super().__init__(parent, fg_color="white", corner_radius=8,
                         border_width=1, border_color="#e8e8e8", **kw)
        ctk.CTkLabel(self, text=title, font=F(11, True),
                     text_color="#444").pack(anchor="w", padx=12, pady=(8, 0))
        self._render(pairs, mode, color)

    def _render(self, pairs, mode, color):
        if not pairs or max(v for _, v in pairs) == 0:
            ctk.CTkLabel(self, text="暂无数据", font=F(10),
                         text_color="#bbb").pack(pady=20)
            return
        W, H = 330, 100
        PL, PR, PT, PB = 34, 10, 8, 22
        cv = tk.Canvas(self, width=W, height=H, bg="white", highlightthickness=0)
        cv.pack(padx=12, pady=(2, 8))

        vals = [v for _, v in pairs]
        mv = max(vals) or 1
        cw, ch = W - PL - PR, H - PT - PB

        cv.create_line(PL, PT, PL, H - PB, fill="#e0e0e0")
        for frac in [0, 0.5, 1.0]:
            y = H - PB - ch * frac
            cv.create_line(PL, y, W - PR, y, fill="#f0f0f0", dash=(2, 3))
            cv.create_text(PL - 4, y, text=f"{mv*frac:.0f}",
                           font=("微软雅黑", 7), fill="#bbb", anchor="e")

        n = len(pairs)
        if mode == "bar":
            slot = cw / n
            bw = max(4, int(slot * 0.6))
            for i, (lbl, v) in enumerate(pairs):
                bh = ch * (v / mv)
                x = PL + i * slot + (slot - bw) / 2
                y = H - PB - bh
                cv.create_rectangle(x, y, x + bw, H - PB,
                                    fill=color, outline="", width=0)
                if n <= 10:
                    cv.create_text(x + bw / 2, H - PB + 4, text=lbl[-2:],
                                   font=("微软雅黑", 7), fill="#888", anchor="n")
        else:
            pts = []
            for i, (lbl, v) in enumerate(pairs):
                x = PL + i * cw / max(n - 1, 1)
                y = H - PB - ch * (v / mv)
                pts += [x, y]
                cv.create_oval(x - 2, y - 2, x + 2, y + 2,
                               fill=color, outline="white")
                if n <= 10:
                    cv.create_text(x, H - PB + 4, text=lbl[-2:],
                                   font=("微软雅黑", 7), fill="#888", anchor="n")
            if len(pts) >= 4:
                cv.create_line(*pts, fill=color, width=2, smooth=True)


class StatsPage(ctk.CTkScrollableFrame):
    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        self._build()

    def _build(self):
        logs = self.app.logs
        today = date.today()
        days14 = [(today - timedelta(days=i)).strftime("%Y-%m-%d")
                  for i in range(13, -1, -1)]

        def sc_int(ds):
            s = logs.get(ds, {}).get("sum_score", "")
            d = [c for c in s if c.isdigit()]
            return int(d[0]) if d else 0

        dt_pairs = [(d[5:], parse_h(logs.get(d, {}).get("dt_hours", 0)))
                    for d in days14]
        by_pairs = [(d[5:], parse_h(logs.get(d, {}).get("by_hours", 0)))
                    for d in days14]
        sc_pairs = [(d[5:], sc_int(d)) for d in days14]

        # 热力图
        ctk.CTkLabel(self, text="打卡热力图（近 1 个月）",
                     font=F(13, True), text_color="#333").pack(
            anchor="w", padx=4, pady=(4, 2))
        _HeatMap(self, logs).pack(fill="x", padx=2, pady=(0, 10))

        # 时长柱状图
        ctk.CTkLabel(self, text="近 14 天学习时长（小时）",
                     font=F(13, True), text_color="#333").pack(
            anchor="w", padx=4, pady=(0, 2))
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack(fill="x", padx=2, pady=(0, 8))
        _MiniChart(r, "📚 点头教育", dt_pairs, mode="bar",
                   color="#1a73e8").pack(side="left", fill="x", expand=True, padx=(0, 4))
        _MiniChart(r, "🎓 毕业设计", by_pairs, mode="bar",
                   color="#34a853").pack(side="left", fill="x", expand=True, padx=(4, 0))

        # 评分折线
        ctk.CTkLabel(self, text="近 14 天综合评分",
                     font=F(13, True), text_color="#333").pack(
            anchor="w", padx=4, pady=(0, 2))
        _MiniChart(self, "📝 每日评分（满分 5）", sc_pairs, mode="line",
                   color="#f57c00").pack(fill="x", padx=2, pady=(0, 8))

        # 技能快照（联动技能树）
        skills = self.app.cfg.get("skills", [])
        if skills:
            ctk.CTkLabel(self, text="🌱 技能快照",
                         font=F(13, True), text_color="#333").pack(
                anchor="w", padx=4, pady=(4, 6))
            LCLRS = [C_RED, C_ORANGE, "#eab308", C_GREEN, C_BLUE]
            LEVELS = ["入门","基础","熟练","进阶","精通"]
            wrap = ctk.CTkFrame(self, fg_color="white", corner_radius=8,
                                border_width=1, border_color="#e8e8e8")
            wrap.pack(fill="x", padx=2, pady=(0, 8))
            cols = ctk.CTkFrame(wrap, fg_color="transparent")
            cols.pack(fill="x", padx=10, pady=8)
            for sk in skills:
                lv  = sk.get("level", 1)
                clr = LCLRS[min(lv-1, 4)]
                lvn = LEVELS[min(lv-1, 4)]
                sf = ctk.CTkFrame(cols, fg_color="#f8f9fa", corner_radius=8)
                sf.pack(side="left", padx=4, pady=2, ipadx=6, ipady=4)
                ctk.CTkLabel(sf, text=sk.get("name",""), font=F(11, True),
                             text_color="#222").pack(padx=8, pady=(4,0))
                sr = ctk.CTkFrame(sf, fg_color="transparent")
                sr.pack()
                for s in range(5):
                    ctk.CTkLabel(sr, text="★" if s<lv else "☆", font=F(13),
                                 text_color=clr if s<lv else "#ddd").pack(side="left")
                ctk.CTkLabel(sf, text=lvn, font=F(9), text_color=clr).pack(pady=(0,4))

        # ── ⑦ 周同比统计 ──────────────────────────────────────
        mon = today - timedelta(days=today.weekday())
        this_wk = [(mon + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]
        last_mon = mon - timedelta(days=7)
        last_wk  = [(last_mon + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]

        def wk_sum(days, field, div=1):
            return sum(parse_h(logs.get(d, {}).get(field, 0)) for d in days) / div

        tw_dt = wk_sum(this_wk, "dt_hours"); lw_dt = wk_sum(last_wk, "dt_hours")
        tw_by = wk_sum(this_wk, "by_hours"); lw_by = wk_sum(last_wk, "by_hours")
        tw_chk = sum(1 for d in this_wk if d in logs)
        lw_chk = sum(1 for d in last_wk if d in logs)

        def delta_txt(a, b, unit="h"):
            diff = a - b
            sign = "▲" if diff > 0 else ("▼" if diff < 0 else "─")
            clr  = C_GREEN if diff > 0 else (C_RED if diff < 0 else "#888")
            return f"{sign} {abs(diff):.1f}{unit}", clr

        cmp_card = ctk.CTkFrame(self, fg_color="white", corner_radius=10,
                                border_width=1, border_color="#e8e8e8")
        cmp_card.pack(fill="x", padx=2, pady=(4, 8))
        ctk.CTkLabel(cmp_card, text="📊 本周 vs 上周",
                     font=F(13, True), text_color="#222").pack(anchor="w", padx=14, pady=(10, 6))
        cmp_row = ctk.CTkFrame(cmp_card, fg_color="transparent")
        cmp_row.pack(fill="x", padx=10, pady=(0, 10))
        for label, this_v, last_v, unit in [
            ("打卡天数", tw_chk, lw_chk, "天"),
            ("点头教育", tw_dt,  lw_dt,  "h"),
            ("毕业设计", tw_by,  lw_by,  "h"),
        ]:
            cf = ctk.CTkFrame(cmp_row, fg_color="#f8f9fa", corner_radius=8)
            cf.pack(side="left", expand=True, fill="x", padx=4)
            ctk.CTkLabel(cf, text=label, font=F(10), text_color="#888").pack(pady=(8, 2))
            ctk.CTkLabel(cf, text=f"本周 {this_v:.1f}{unit}" if unit != "天"
                         else f"本周 {int(this_v)}{unit}",
                         font=F(12, True), text_color="#222").pack()
            dt_text, dt_clr = delta_txt(this_v, last_v, unit)
            ctk.CTkLabel(cf, text=dt_text, font=F(10, True), text_color=dt_clr).pack(pady=(0, 8))

        # ── 数据导出 ──────────────────────────────────────────
        exp_frame = ctk.CTkFrame(self, fg_color="white", corner_radius=10,
                                 border_width=1, border_color="#e8e8e8")
        exp_frame.pack(fill="x", padx=2, pady=(4, 8))
        eh = ctk.CTkFrame(exp_frame, fg_color="transparent")
        eh.pack(fill="x", padx=12, pady=10)
        ctk.CTkLabel(eh, text="📤  数据导出", font=F(13, True),
                     text_color="#222").pack(side="left")
        ctk.CTkButton(eh, text="导出 CSV", font=F(11), height=30, width=90,
                      fg_color=C_TEAL, hover_color="#0e7490", text_color="white",
                      corner_radius=8,
                      command=lambda: _export_csv()).pack(side="right")
        ctk.CTkButton(eh, text="导出 Markdown", font=F(11), height=30, width=120,
                      fg_color=C_PURPLE, hover_color="#6d28d9", text_color="white",
                      corner_radius=8,
                      command=lambda: _export_md()).pack(side="right", padx=6)

        def _export_md():
            from tkinter import filedialog
            path = filedialog.asksaveasfilename(
                defaultextension=".md",
                filetypes=[("Markdown", "*.md"), ("所有文件", "*.*")],
                initialfile=f"学习复盘_{today.strftime('%Y%m%d')}.md",
                title="导出 Markdown")
            if not path:
                return
            lines = [f"# 学习复盘数据导出  {today.strftime('%Y-%m-%d')}", ""]
            for ds in sorted(self.app.logs.keys(), reverse=True):
                lg = self.app.logs[ds]
                lines.append(f"## {ds}")
                for key, label in FIELD_MAP:
                    val = lg.get(key, "")
                    if not val and val is not False: continue
                    if isinstance(val, list): val = "、".join(val) if val else ""
                    if val == "": continue
                    if isinstance(val, bool): val = "是" if val else "否"
                    lines.append(f"- **{label}**：{val}")
                lines.append("")
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            messagebox.showinfo("导出成功", f"已导出 {len(self.app.logs)} 天记录到：\n{path}")

        def _export_csv():
            import csv
            from tkinter import filedialog
            path = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV", "*.csv"), ("所有文件", "*.*")],
                initialfile=f"学习复盘_{today.strftime('%Y%m%d')}.csv",
                title="导出 CSV")
            if not path:
                return
            all_keys = ["date"] + [k for k, _ in FIELD_MAP]
            rows = []
            for ds in sorted(self.app.logs.keys()):
                lg = self.app.logs[ds]
                row = {"date": ds}
                for key, _ in FIELD_MAP:
                    val = lg.get(key, "")
                    if isinstance(val, list): val = "、".join(val)
                    if isinstance(val, bool): val = "是" if val else "否"
                    row[key] = val
                rows.append(row)
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=all_keys)
                writer.writeheader()
                writer.writerows(rows)
            messagebox.showinfo("导出成功", f"已导出 {len(rows)} 行到：\n{path}")


# ══════════════════════════════════════════════════════════════
# 功能7：效率分析页
# ══════════════════════════════════════════════════════════════

class EfficiencyPage(ctk.CTkScrollableFrame):
    """时段效率 / 学科占比 / 周天分析 / 评分-时长散点
    优先使用 matplotlib 真实图表，未安装时降级为简易条形图。
    """

    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        self._figs: list = []   # 追踪所有 Figure，destroy 时关闭防内存泄漏
        self._build()

    def destroy(self):
        if _MPL_OK:
            for fig in self._figs:
                try: plt.close(fig)
                except Exception: pass
        super().destroy()

    # ── 数据收集 ────────────────────────────────────────────
    def _collect(self):
        logs = self.app.logs
        slot_scores = {"上午": [], "下午": [], "晚上": []}
        slot_hours  = {"上午": [], "下午": [], "晚上": []}
        dow_scores  = {i: [] for i in range(7)}
        subj_total  = {"dt": 0.0, "by": 0.0, "kg": 0.0,
                       "rb": 0.0, "em": 0.0, "en": 0.0}
        scatter     = []   # (total_h, score)
        trend_dates = []   # (date_obj, total_h)

        for ds, rec in sorted(logs.items()):
            sc_raw = rec.get("sum_score", "")
            sc = next((int(c) for c in sc_raw if c.isdigit()), None) if sc_raw else None
            try:
                d_obj = date.fromisoformat(ds)
                if sc: dow_scores[d_obj.weekday()].append(sc)
            except Exception:
                d_obj = None
            for slot, f_h in [("上午","am_hours"),("下午","pm_hours"),("晚上","ev_hours")]:
                h = parse_h(rec.get(f_h, 0))
                if h > 0: slot_hours[slot].append(h)
                if sc:    slot_scores[slot].append(sc)
            for k, fld in [("dt","dt_hours"),("by","by_hours"),("kg","kg_hours"),
                           ("rb","rb_hours"),("em","em_hours")]:
                subj_total[k] += parse_h(rec.get(fld, 0))
            subj_total["en"] += parse_h(rec.get("en_min", 0)) / 60
            tot_h = (sum(parse_h(rec.get(k, 0))
                         for k in ("am_hours","pm_hours","ev_hours",
                                   "dt_hours","by_hours","kg_hours","rb_hours","em_hours"))
                     + parse_h(rec.get("en_min", 0)) / 60)
            if sc and tot_h > 0:
                scatter.append((tot_h, sc))
            if d_obj and tot_h > 0:
                trend_dates.append((d_obj, tot_h))

        def avg(lst): return sum(lst) / len(lst) if lst else 0
        return slot_scores, slot_hours, dow_scores, subj_total, scatter, trend_dates, avg

    # ── matplotlib 版图表 ────────────────────────────────────
    def _card(self, title: str) -> ctk.CTkFrame:
        """带标题的白色卡片容器"""
        card = ctk.CTkFrame(self, fg_color="white", corner_radius=10,
                            border_width=1, border_color="#e8e8e8")
        card.pack(fill="x", padx=2, pady=(0, 10))
        ctk.CTkLabel(card, text=title, font=F(12, True),
                     text_color="#333").pack(anchor="w", padx=14, pady=(10, 2))
        return card

    def _embed(self, fig, card: ctk.CTkFrame):
        """将 Figure 嵌入卡片，注册到 _figs 以便清理"""
        canvas = FigureCanvasTkAgg(fig, master=card)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="x", padx=10, pady=(0, 10))
        self._figs.append(fig)

    def _mpl_hbar(self, labels, values, color_hex, unit, ylim=None):
        """水平条形图 Figure（带数值标注）"""
        fig, ax = plt.subplots(figsize=(6.2, max(1.4, len(labels) * 0.55)),
                               constrained_layout=True)
        fig.patch.set_facecolor("white")
        ax.set_facecolor("white")
        bars = ax.barh(labels, values, color=color_hex, height=0.55,
                       edgecolor="white")
        ax.bar_label(bars, fmt=f"%.1f{unit}", padding=4,
                     fontsize=8, color=color_hex)
        ax.set_xlim(0, (ylim or (max(values) if any(v>0 for v in values) else 1)) * 1.25)
        ax.tick_params(left=False, bottom=False, labelsize=8)
        ax.spines[["top","right","left","bottom"]].set_visible(False)
        ax.xaxis.set_visible(False)
        return fig

    def _mpl_pie(self, labels, values, colors):
        """饼图 Figure"""
        fig, ax = plt.subplots(figsize=(5.5, 2.8), constrained_layout=True)
        fig.patch.set_facecolor("white")
        wedges, _, autotexts = ax.pie(
            values, labels=None, colors=colors,
            autopct="%1.0f%%", startangle=90,
            wedgeprops={"edgecolor": "white", "linewidth": 2},
            pctdistance=0.75, textprops={"fontsize": 8})
        for at in autotexts:
            at.set_color("white")
        # 右侧图例
        ax.legend(wedges,
                  [f"{l}  {v:.1f}h" for l, v in zip(labels, values)],
                  loc="center left", bbox_to_anchor=(1, 0.5),
                  fontsize=8, frameon=False)
        return fig

    def _mpl_scatter(self, scatter):
        """时长 vs 评分散点图（带趋势线）"""
        import numpy as np
        xs = [h for h, _ in scatter]
        ys = [s for _, s in scatter]
        fig, ax = plt.subplots(figsize=(6.2, 2.6), constrained_layout=True)
        fig.patch.set_facecolor("white")
        ax.set_facecolor("#f8faff")
        ax.scatter(xs, ys, color="#2563eb", s=40, alpha=0.65,
                   edgecolors="white", linewidths=0.8, zorder=3)
        if len(scatter) >= 3:
            try:
                z = np.polyfit(xs, ys, 1)
                p = np.poly1d(z)
                xl = [min(xs), max(xs)]
                ax.plot(xl, [p(v) for v in xl], "--", color="#94a3b8",
                        linewidth=1.2, alpha=0.8, label="趋势线")
                ax.legend(fontsize=7, frameon=False)
            except Exception:
                pass
        ax.set_xlabel("当日总时长 (h)", fontsize=8)
        ax.set_ylabel("综合评分", fontsize=8)
        ax.set_yticks(range(1, 6))
        ax.set_ylim(0.5, 5.5)
        ax.tick_params(labelsize=8)
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.3, linewidth=0.6)
        return fig

    def _mpl_trend(self, trend_dates):
        """近 60 天学习时长趋势折线图"""
        recent = trend_dates[-60:]
        if not recent:
            return None
        xs = [d for d, _ in recent]
        ys = [h for _, h in recent]
        fig, ax = plt.subplots(figsize=(6.2, 2.4), constrained_layout=True)
        fig.patch.set_facecolor("white")
        ax.set_facecolor("#f8faff")
        ax.fill_between(xs, ys, alpha=0.15, color="#2563eb")
        ax.plot(xs, ys, color="#2563eb", linewidth=1.4)
        ax.set_ylabel("时长 (h)", fontsize=8)
        ax.tick_params(labelsize=7, rotation=20)
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.3, linewidth=0.6)
        return fig

    # ── 降级版（无 matplotlib） ──────────────────────────────
    def _fallback_bar(self, card, labels, values, color, unit):
        """无 matplotlib 时用 CTkFrame 宽度模拟条形图"""
        if not any(v > 0 for v in values):
            ctk.CTkLabel(card, text="暂无数据", font=F(11),
                         text_color="#ccc").pack(pady=8)
            return
        mv = max(values) or 1
        area = ctk.CTkFrame(card, fg_color="transparent")
        area.pack(fill="x", padx=14, pady=(0, 10))
        for lbl, val in zip(labels, values):
            row = ctk.CTkFrame(area, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=lbl, font=F(10), width=52,
                         text_color="#555", anchor="e").pack(side="left")
            bg = ctk.CTkFrame(row, fg_color="#f1f5f9", corner_radius=4, height=18)
            bg.pack(side="left", fill="x", expand=True, padx=6)
            bg.pack_propagate(False)
            ctk.CTkFrame(bg, fg_color=color, corner_radius=4,
                         width=max(4, int(val / mv * 260)), height=18).place(x=0, y=0)
            ctk.CTkLabel(row, text=f"{val:.1f}{unit}", font=F(10, True),
                         text_color=color, width=54).pack(side="left")

    # ── 主构建 ───────────────────────────────────────────────
    def _build(self):
        ctk.CTkLabel(self, text="📈  效率分析", font=F(15, True),
                     text_color="#222").pack(anchor="w", pady=(4, 8))

        slot_scores, slot_hours, dow_scores, subj_total, scatter, trend_dates, avg \
            = self._collect()

        SLOTS = ["上午", "下午", "晚上"]
        DOW   = ["周一","周二","周三","周四","周五","周六","周日"]
        SUBJ_NAMES  = {"dt":"课程","by":"毕设","kg":"Kaggle",
                       "rb":"机器人","em":"具身","en":"英语"}
        SUBJ_COLORS_HEX = {"dt":"#2563eb","by":"#16a34a","kg":"#ea580c",
                           "rb":"#7c3aed","em":"#db2777","en":"#0891b2"}

        if _MPL_OK:
            # ── 1. 时段平均评分 ──────────────────────────────
            c1 = self._card("🕐  时段平均评分（满分 5 分）")
            sc_vals = [avg(slot_scores[s]) for s in SLOTS]
            if any(v > 0 for v in sc_vals):
                self._embed(self._mpl_hbar(SLOTS, sc_vals, "#2563eb", "分", ylim=5), c1)
            else:
                ctk.CTkLabel(c1, text="暂无数据", font=F(11), text_color="#ccc").pack(pady=8)

            # ── 2. 时段平均时长 ──────────────────────────────
            c2 = self._card("⏱  时段平均学习时长")
            h_vals = [avg(slot_hours[s]) for s in SLOTS]
            if any(v > 0 for v in h_vals):
                self._embed(self._mpl_hbar(SLOTS, h_vals, "#0891b2", "h"), c2)
            else:
                ctk.CTkLabel(c2, text="暂无数据", font=F(11), text_color="#ccc").pack(pady=8)

            # ── 3. 周天平均评分 ──────────────────────────────
            c3 = self._card("📅  周天平均评分")
            dw_vals = [avg(dow_scores[i]) for i in range(7)]
            if any(v > 0 for v in dw_vals):
                self._embed(self._mpl_hbar(DOW, dw_vals, "#16a34a", "分", ylim=5), c3)
            else:
                ctk.CTkLabel(c3, text="暂无数据", font=F(11), text_color="#ccc").pack(pady=8)

            # ── 4. 学科时间占比饼图 ──────────────────────────
            sv = {k: v for k, v in subj_total.items() if v > 0.01}
            if sv:
                c4 = self._card("🎯  累计学科时间占比")
                self._embed(self._mpl_pie(
                    [SUBJ_NAMES.get(k, k) for k in sv],
                    list(sv.values()),
                    [SUBJ_COLORS_HEX.get(k, "#888") for k in sv]), c4)

            # ── 5. 时长 vs 评分散点 ──────────────────────────
            if scatter:
                c5 = self._card("📊  学习时长 vs 综合评分（散点 + 趋势线）")
                self._embed(self._mpl_scatter(scatter), c5)

            # ── 6. 近 60 天时长趋势 ──────────────────────────
            if trend_dates:
                c6 = self._card("📉  近 60 天学习时长趋势")
                fig = self._mpl_trend(trend_dates)
                if fig:
                    self._embed(fig, c6)

        else:
            # ── 降级：无 matplotlib，使用伪条形图 ────────────
            ctk.CTkLabel(self, text="⚠️  安装 matplotlib 可获得更精准的图表\n"
                                    "  pip install matplotlib",
                         font=F(10), text_color="#f59e0b",
                         justify="left").pack(anchor="w", padx=4, pady=(0, 8))
            c1 = self._card("🕐  时段平均评分（满分5）")
            self._fallback_bar(c1, SLOTS, [avg(slot_scores[s]) for s in SLOTS],
                               C_BLUE, "分")
            c2 = self._card("⏱  时段平均时长")
            self._fallback_bar(c2, SLOTS, [avg(slot_hours[s]) for s in SLOTS],
                               C_TEAL, "h")
            c3 = self._card("📅  周天平均评分")
            self._fallback_bar(c3, DOW, [avg(dow_scores[i]) for i in range(7)],
                               C_GREEN, "分")


# ══════════════════════════════════════════════════════════════
# 周报页
# ══════════════════════════════════════════════════════════════

class WeeklyPage(ctk.CTkScrollableFrame):
    DOW = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        self._build()

    def _build(self):
        logs = self.app.logs
        today = date.today()
        mon = today - timedelta(days=today.weekday())
        week_days = [mon + timedelta(days=i) for i in range(7)]
        week_logs = [logs.get(d.strftime("%Y-%m-%d"), {}) for d in week_days]

        # ── 本周总览卡 ────────────────────────────────────
        card = SectionCard(self, "本周数据概览", "📊")
        card.pack(fill="x", pady=(4, 8))
        b = card.body

        recorded = sum(1 for l in week_logs if l)
        total_dt = sum(parse_h(l.get("dt_hours", 0)) for l in week_logs)
        total_by = sum(parse_h(l.get("by_hours", 0)) for l in week_logs)
        total_en = sum(parse_h(l.get("en_min", 0)) / 60 for l in week_logs)
        scores = [int(c) for l in week_logs
                  for c in l.get("sum_score", "") if c.isdigit()]
        avg_sc = f"{sum(scores)/len(scores):.1f}" if scores else "—"

        sr = ctk.CTkFrame(b, fg_color="transparent")
        sr.pack(fill="x")
        for label, val, clr in [
            ("打卡天数", f"{recorded}/7 天", "#1a73e8"),
            ("点头教育", f"{total_dt:.1f} h", "#1565c0"),
            ("毕业设计", f"{total_by:.1f} h", "#34a853"),
            ("英语", f"{total_en:.1f} h", "#9c27b0"),
            ("平均评分", avg_sc, "#f57c00"),
        ]:
            sf = ctk.CTkFrame(sr, fg_color="#f8f9fa", corner_radius=8)
            sf.pack(side="left", padx=3, pady=2, expand=True, fill="x")
            ctk.CTkLabel(sf, text=val, font=F(15, True), text_color=clr).pack(pady=(8, 0))
            ctk.CTkLabel(sf, text=label, font=F(9), text_color="#888").pack(pady=(0, 8))

        # ── 每天卡片 ──────────────────────────────────────
        ctk.CTkLabel(self, text="本周每日记录",
                     font=F(13, True), text_color="#333").pack(
            anchor="w", padx=4, pady=(4, 4))

        for i, d in enumerate(week_days):
            ds = d.strftime("%Y-%m-%d")
            log = logs.get(ds, {})
            is_today = d == today
            is_future = d > today

            card = ctk.CTkFrame(self, fg_color="white", corner_radius=10,
                                border_width=2 if is_today else 1,
                                border_color="#1a73e8" if is_today else "#e8e8e8")
            card.pack(fill="x", padx=2, pady=3)

            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=10)

            # 左：日期标识
            lc = ctk.CTkFrame(row, fg_color="transparent", width=72)
            lc.pack(side="left")
            lc.pack_propagate(False)
            clr = "#1a73e8" if is_today else ("#ccc" if is_future else "#444")
            ctk.CTkLabel(lc, text=self.DOW[i], font=F(12, True),
                         text_color=clr).pack(anchor="w")
            ctk.CTkLabel(lc, text=d.strftime("%m/%d"), font=F(10),
                         text_color="#bbb").pack(anchor="w")

            if is_future:
                ctk.CTkLabel(row, text="未来日期", font=F(11),
                             text_color="#ddd").pack(side="left", padx=16)
            elif not log:
                ctk.CTkLabel(row, text="未记录", font=F(11),
                             text_color="#ccc").pack(side="left", padx=16)
            else:
                info = ctk.CTkFrame(row, fg_color="transparent")
                info.pack(side="left", fill="x", expand=True, padx=10)

                tags = []
                if log.get("dt_hours"):  tags.append(f"📚 {log['dt_hours']}h")
                if log.get("by_hours"):  tags.append(f"🎓 {log['by_hours']}h")
                if log.get("en_min"):    tags.append(f"📖 {log['en_min']}min")
                if log.get("sum_score"): tags.append(log["sum_score"])
                ctk.CTkLabel(info, text="   ".join(tags), font=F(11),
                             text_color="#444", anchor="w").pack(anchor="w")

                win = log.get("sum_win", "")
                if win:
                    preview = win[:60] + ("…" if len(win) > 60 else "")
                    ctk.CTkLabel(info, text=f"💡 {preview}", font=F(10),
                                 text_color="#888", anchor="w",
                                 wraplength=460).pack(anchor="w", pady=(2, 0))

        # ── ⑥ 周报草稿生成 ────────────────────────────────────
        draft_card = SectionCard(self, "📝 周报草稿自动生成", "📝", color=C_INDIGO)
        draft_card.pack(fill="x", pady=(8, 4))
        db = draft_card.body

        btn_row = ctk.CTkFrame(db, fg_color="transparent")
        btn_row.pack(fill="x", pady=(0, 6))
        ctk.CTkButton(btn_row, text="✨ 一键生成草稿", font=F(11), height=30, width=130,
                      fg_color=C_INDIGO, hover_color="#3730a3", text_color="white",
                      corner_radius=8, command=lambda: _gen_draft()).pack(side="left")
        ctk.CTkButton(btn_row, text="📋 复制", font=F(11), height=30, width=64,
                      fg_color="#f0f4ff", text_color=C_INDIGO, corner_radius=8,
                      command=lambda: _copy_draft()).pack(side="left", padx=8)
        ctk.CTkButton(btn_row, text="💾 保存文件", font=F(11), height=30, width=90,
                      fg_color="#f0f4ff", text_color=C_GREEN, corner_radius=8,
                      command=lambda: _save_draft_file()).pack(side="left")

        draft_txt = ctk.CTkTextbox(db, height=240, font=F(11), corner_radius=8,
                                   border_width=1, border_color="#e8e8e8", wrap="word")
        draft_txt.pack(fill="x", padx=2, pady=(0, 4))

        def _gen_draft():
            lines = [
                f"# 本周复盘周报  {mon.strftime('%Y-%m-%d')} ~ {week_days[-1].strftime('%Y-%m-%d')}",
                "",
                f"**打卡** {recorded}/7 天　**点头教育** {total_dt:.1f}h　"
                f"**毕业设计** {total_by:.1f}h　**英语** {total_en:.1f}h　**平均评分** {avg_sc}",
                "",
                "## 每日亮点",
            ]
            for i, d in enumerate(week_days):
                ds2 = d.strftime("%Y-%m-%d")
                lg  = logs.get(ds2, {})
                if not lg:
                    continue
                lines.append(f"\n**{self.DOW[i]} ({d.strftime('%m/%d')})**")
                win2  = lg.get("sum_win",   "").strip()
                imp   = lg.get("sum_block", "").strip()
                plan2 = lg.get("sum_plan",  "").strip()
                if win2:  lines.append(f"- 🏆 亮点：{win2}")
                if imp:   lines.append(f"- 🔧 待改：{imp}")
                if plan2: lines.append(f"- 📌 明日：{plan2}")
            lines += ["", "## 本周总结", "（在此填写本周总体感受、收获与下周目标）"]
            draft_txt.delete("1.0", "end")
            draft_txt.insert("1.0", "\n".join(lines))

        def _copy_draft():
            content = draft_txt.get("1.0", "end-1c")
            self.clipboard_clear()
            self.clipboard_append(content)
            messagebox.showinfo("已复制", "周报草稿已复制到剪贴板", parent=self)

        def _save_draft_file():
            """⑨ 将草稿保存为 Markdown 文件"""
            from tkinter import filedialog
            content = draft_txt.get("1.0", "end-1c").strip()
            if not content:
                messagebox.showwarning("提示", "请先生成草稿内容", parent=self)
                return
            path = filedialog.asksaveasfilename(
                defaultextension=".md",
                filetypes=[("Markdown", "*.md"), ("所有文件", "*.*")],
                initialfile=f"周报_{mon.strftime('%Y%m%d')}.md",
                title="保存周报草稿")
            if not path:
                return
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            messagebox.showinfo("已保存", f"周报草稿已保存到：\n{path}", parent=self)


# ══════════════════════════════════════════════════════════════
# 复盘日历页
# ══════════════════════════════════════════════════════════════

class CalendarPage(ctk.CTkFrame):
    DOW = ["一", "二", "三", "四", "五", "六", "日"]

    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app   = app
        self._year  = date.today().year
        self._month = date.today().month
        self._build_bar()
        self._grid_wrap = ctk.CTkFrame(self, fg_color="transparent")
        self._grid_wrap.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._render()

    def _build_bar(self):
        bar = ctk.CTkFrame(self, fg_color="white", corner_radius=8,
                           border_width=1, border_color="#e8e8e8", height=50)
        bar.pack(fill="x", padx=8, pady=(8, 4))
        bar.pack_propagate(False)
        ctk.CTkButton(bar, text="◀", width=36, height=32, font=F(13),
                      fg_color="transparent", text_color="#666",
                      hover_color="#f0f0f0", command=self._prev).pack(side="left", padx=8)
        self._title = ctk.StringVar()
        ctk.CTkLabel(bar, textvariable=self._title, font=F(14, True),
                     text_color="#222").pack(side="left", expand=True)
        ctk.CTkButton(bar, text="今天", width=52, height=28, font=F(11),
                      fg_color="#f0f4ff", text_color=C_BLUE,
                      hover_color="#dbeafe", corner_radius=6,
                      command=self._today).pack(side="right", padx=4)
        ctk.CTkButton(bar, text="▶", width=36, height=32, font=F(13),
                      fg_color="transparent", text_color="#666",
                      hover_color="#f0f0f0", command=self._next).pack(side="right")

    def _prev(self):
        if self._month == 1: self._year -= 1; self._month = 12
        else: self._month -= 1
        self._render()

    def _next(self):
        if self._month == 12: self._year += 1; self._month = 1
        else: self._month += 1
        self._render()

    def _today(self):
        self._year = date.today().year
        self._month = date.today().month
        self._render()

    def _render(self):
        for w in self._grid_wrap.winfo_children():
            w.destroy()
        self._title.set(f"{self._year} 年  {self._month} 月")

        # 星期标题行
        drow = ctk.CTkFrame(self._grid_wrap, fg_color="transparent")
        drow.pack(fill="x", pady=(2, 2))
        for i, d in enumerate(self.DOW):
            clr = C_RED if i >= 5 else "#999"
            ctk.CTkLabel(drow, text=d, font=F(11, True),
                         text_color=clr).grid(row=0, column=i, sticky="nsew")
            drow.columnconfigure(i, weight=1)

        # 日历网格
        first    = date(self._year, self._month, 1)
        start_c  = first.weekday()
        if self._month == 12:
            ndays = (date(self._year + 1, 1, 1) - timedelta(1)).day
        else:
            ndays = (date(self._year, self._month + 1, 1) - timedelta(1)).day

        today = date.today()
        logs  = self.app.logs
        grid  = ctk.CTkFrame(self._grid_wrap, fg_color="transparent")
        grid.pack(fill="both", expand=True)
        for c in range(7):
            grid.columnconfigure(c, weight=1)

        row, col = 0, start_c
        max_row  = 0
        for day in range(1, ndays + 1):
            d        = date(self._year, self._month, day)
            ds       = d.strftime("%Y-%m-%d")
            log      = logs.get(ds, {})
            is_today = d == today
            is_wknd  = d.weekday() >= 5
            has_log  = bool(log)

            # 评分级别 → 边框色
            sc_d  = [c for c in log.get("sum_score", "") if c.isdigit()] if has_log else []
            sc_lv = int(sc_d[0]) if sc_d else 0
            SBDR  = ["#e8e8e8", "#fca5a5", "#fcd34d", "#93c5fd", "#86efac", "#4ade80"]
            bg    = "#dbeafe" if is_today else ("white" if has_log else "#fafafa")
            bdr   = C_BLUE if is_today else (SBDR[sc_lv] if has_log else "#e8e8e8")

            cell = ctk.CTkFrame(grid, fg_color=bg, corner_radius=8,
                                border_width=2 if (is_today or has_log) else 1,
                                border_color=bdr, height=96)
            cell.grid(row=row, column=col, padx=2, pady=2, sticky="nsew")
            cell.pack_propagate(False)
            max_row = max(max_row, row)

            # 顶行：日期号 + 时长徽章
            top = ctk.CTkFrame(cell, fg_color="transparent")
            top.pack(fill="x", padx=5, pady=(4, 0))
            num_c = C_BLUE if is_today else (C_RED if is_wknd else
                                             "#bbb" if not has_log else "#333")
            ctk.CTkLabel(top, text=str(day), font=F(11, True),
                         text_color=num_c).pack(side="left")

            if has_log:
                total_h = parse_h(log.get("dt_hours", 0)) + parse_h(log.get("by_hours", 0))
                pomo    = log.get("pomodoros", 0)

                if total_h > 0:
                    badge = ctk.CTkFrame(top, fg_color=C_GREEN, corner_radius=3)
                    badge.pack(side="right")
                    ctk.CTkLabel(badge, text=f" {total_h:.1f}h ", font=F(8, True),
                                 text_color="white",
                                 fg_color="transparent").pack(padx=2, pady=0)

                # 内容摘要（优先显示收获，其次时段任务，最后课程章节）
                snippet = ""
                for fk in ["sum_win", "am_task", "pm_task", "dt_chapter", "by_task"]:
                    v = log.get(fk, "")
                    if v:
                        snippet = v[:18] + ("…" if len(v) > 18 else "")
                        break
                if snippet:
                    ctk.CTkLabel(cell, text=snippet, font=F(8),
                                 text_color="#555", anchor="w",
                                 wraplength=95).pack(anchor="w", padx=6, pady=(2, 0))

                # 底行：评分星 + 番茄数
                btm = ctk.CTkFrame(cell, fg_color="transparent")
                btm.pack(fill="x", padx=5, side="bottom", pady=(0, 3))
                if sc_d:
                    stars = "★" * sc_lv + "☆" * (5 - sc_lv)
                    ctk.CTkLabel(btm, text=stars, font=F(7),
                                 text_color=C_ORANGE).pack(side="left")
                if pomo:
                    ctk.CTkLabel(btm, text=f"x{pomo}", font=F(7),
                                 text_color=C_RED).pack(side="right")

            # 点击查看详情
            for w in [cell] + list(cell.winfo_children()):
                w.bind("<Button-1>", lambda e, dd=ds, hh=has_log: self._show_day(dd, hh))

            col += 1
            if col == 7:
                col = 0; row += 1

        for r in range(max_row + 1):
            grid.rowconfigure(r, minsize=90, weight=1)

    def _show_day(self, ds, has_log):
        if not has_log:
            messagebox.showinfo("无记录", f"{ds}\n\n该日暂无复盘记录"); return
        # ④ 直接跳转到历史页并定位该日（不再弹出小窗）
        self.app._nav_to_history(ds)

    def _show_day_popup(self, ds):
        """备用：弹窗展示单日详情（内部调用保留）"""
        log = self.app.logs[ds]
        pop = ctk.CTkToplevel(self)
        pop.title(f"复盘详情  {ds}")
        pop.geometry("500x500")
        pop.grab_set()
        ctk.CTkLabel(pop, text=f"📅  {ds}",
                     font=F(15, True), text_color=C_BLUE).pack(pady=(16, 4), padx=20, anchor="w")
        sf = ctk.CTkScrollableFrame(pop, fg_color="#f5f6fa")
        sf.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        for key, label in FIELD_MAP:
            val = log.get(key, "")
            if not val and val is not False: continue
            if isinstance(val, list): val = "、".join(val) if val else ""
            if val == "": continue
            if isinstance(val, bool): val = "是" if val else "否"
            row = ctk.CTkFrame(sf, fg_color="white", corner_radius=6)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=label, font=F(10, True), text_color="#666",
                         width=160, anchor="w").pack(side="left", padx=10, pady=6)
            ctk.CTkLabel(row, text=str(val), font=F(11), text_color="#222",
                         anchor="w", wraplength=290,
                         justify="left").pack(side="left", padx=6, pady=6)


# ══════════════════════════════════════════════════════════════
# KISS 复盘页
# ══════════════════════════════════════════════════════════════

class _KISSDialog(ctk.CTkToplevel):
    TYPES = [
        ("keep",    "保持 Keep",    C_GREEN),
        ("improve", "改进 Improve", C_BLUE),
        ("stop",    "停止 Stop",    C_RED),
        ("start",   "开始 Start",   C_PURPLE),
    ]

    def __init__(self, parent, entry=None):
        super().__init__(parent)
        self.title("KISS 记录")
        self.geometry("460x300")
        self.resizable(False, False)
        self.grab_set()
        self.result = None

        ctk.CTkLabel(self, text="添加 KISS 记录", font=F(14, True)).pack(pady=(16, 4))
        frm = ctk.CTkFrame(self, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=22, pady=4)

        ctk.CTkLabel(frm, text="类型", font=F(12), anchor="w").pack(anchor="w")
        self.e_type = ctk.CTkComboBox(frm, font=F(12), height=32,
                                      values=[t[1] for t in self.TYPES])
        self.e_type.pack(fill="x", pady=(2, 10))

        ctk.CTkLabel(frm, text="内容", font=F(12), anchor="w").pack(anchor="w")
        self.e_content = ctk.CTkTextbox(frm, font=F(12), height=90,
                                         border_width=1, border_color="#e0e0e0")
        self.e_content.pack(fill="x", pady=(2, 8))

        if entry:
            for k, l, _ in self.TYPES:
                if k == entry.get("type"): self.e_type.set(l); break
            self.e_content.insert("1.0", entry.get("content", ""))

        ctk.CTkButton(self, text="确定", font=F(12), height=34,
                      fg_color=C_BLUE, hover_color="#1d4ed8",
                      command=self._ok).pack(pady=8)

    def _ok(self):
        label = self.e_type.get()
        tkey  = next((k for k, l, _ in self.TYPES if l == label), "keep")
        self.result = {"type": tkey,
                       "content": self.e_content.get("1.0", "end-1c").strip(),
                       "date": today_s()}
        self.destroy()


class KISSPage(ctk.CTkScrollableFrame):
    SECTIONS = [
        ("keep",    "保持  Keep",    C_GREEN,  "做得好，继续坚持的事"),
        ("improve", "改进  Improve", C_BLUE,   "需要改进提升的事"),
        ("stop",    "停止  Stop",    C_RED,    "产生负效果，需要停止的"),
        ("start",   "开始  Start",   C_PURPLE, "应该开始尝试的新事物"),
    ]

    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        if "kiss" not in self.app.cfg:
            self.app.cfg["kiss"] = []
        self.refresh()

    def refresh(self):
        for w in self.winfo_children():
            w.destroy()

        # 顶部标题
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(4, 6), padx=2)
        ctk.CTkLabel(hdr, text="KISS 复盘法", font=F(16, True),
                     text_color="#222").pack(side="left")
        ctk.CTkLabel(hdr, text="  Keep · Improve · Stop · Start",
                     font=F(10), text_color="#aaa").pack(side="left")
        ctk.CTkButton(hdr, text="＋ 新增", font=F(11), height=30, width=72,
                      fg_color=C_BLUE, hover_color="#1d4ed8", corner_radius=8,
                      command=self._add).pack(side="right")

        entries = self.app.cfg.get("kiss", [])

        for tkey, tlabel, tclr, tdesc in self.SECTIONS:
            group = [(i, e) for i, e in enumerate(entries) if e.get("type") == tkey]

            # 分区标题
            sh = ctk.CTkFrame(self, fg_color="transparent")
            sh.pack(fill="x", pady=(8, 2), padx=2)
            ctk.CTkFrame(sh, fg_color=tclr, width=4, corner_radius=2,
                         height=18).pack(side="left", padx=(0, 8))
            ctk.CTkLabel(sh, text=tlabel, font=F(12, True),
                         text_color=tclr).pack(side="left")
            ctk.CTkLabel(sh, text=f"  {tdesc}", font=F(10),
                         text_color="#bbb").pack(side="left")
            ctk.CTkLabel(sh, text=f"{len(group)} 条", font=F(10),
                         text_color="#ccc").pack(side="right", padx=4)

            if not group:
                ph = ctk.CTkFrame(self, fg_color="#fafafa", corner_radius=8,
                                  border_width=1, border_color="#eee", height=40)
                ph.pack(fill="x", padx=2, pady=2)
                ph.pack_propagate(False)
                ctk.CTkLabel(ph, text="暂无，点击右上「＋ 新增」添加",
                             font=F(10), text_color="#ccc").pack(expand=True)
                continue

            for real_idx, entry in group:
                card = ctk.CTkFrame(self, fg_color="white", corner_radius=8,
                                    border_width=1, border_color="#eee")
                card.pack(fill="x", padx=2, pady=2)
                inner = ctk.CTkFrame(card, fg_color="transparent")
                inner.pack(fill="x", padx=12, pady=8)

                ctk.CTkLabel(inner, text="●", font=F(11), text_color=tclr,
                             width=14).pack(side="left")
                lc = ctk.CTkFrame(inner, fg_color="transparent")
                lc.pack(side="left", fill="x", expand=True, padx=(6, 0))
                ctk.CTkLabel(lc, text=entry.get("content", ""), font=F(12),
                             text_color="#333", anchor="w",
                             wraplength=500, justify="left").pack(anchor="w")
                ctk.CTkLabel(lc, text=entry.get("date", ""), font=F(9),
                             text_color="#ccc", anchor="w").pack(anchor="w")

                rc = ctk.CTkFrame(inner, fg_color="transparent")
                rc.pack(side="right")
                ctk.CTkButton(rc, text="编辑", font=F(10), width=42, height=24,
                              fg_color="#f0f0f0", text_color="#555",
                              hover_color="#e0e0e0", corner_radius=6,
                              command=lambda i=real_idx: self._edit(i)
                              ).pack(side="left", padx=2)
                ctk.CTkButton(rc, text="删除", font=F(10), width=42, height=24,
                              fg_color="#fdecea", text_color=C_RED,
                              hover_color="#fca5a5", corner_radius=6,
                              command=lambda i=real_idx: self._delete(i)
                              ).pack(side="left", padx=2)
                ctk.CTkButton(rc, text="💡存库", font=F(10), width=50, height=24,
                              fg_color="#fef9c3", text_color="#854d0e",
                              hover_color="#fef08a", corner_radius=6,
                              command=lambda e=entry, tk=tlabel: self._to_knowledge(e, tk)
                              ).pack(side="left", padx=2)

    def _to_knowledge(self, entry: dict, section: str):
        """把 KISS 条目存入知识库"""
        content = entry.get("content", "").strip()
        if not content: return
        note = {
            "title":    f"KISS · {entry.get('date', today_s())}",
            "category": "KISS复盘",
            "tags":     [t.split()[0] for t in [section] if t],
            "content":  f"[{section}]\n{content}",
            "date":     entry.get("date", today_s()),
        }
        self.app.cfg.setdefault("knowledge", []).append(note)
        save_json(CFG_FILE, self.app.cfg)
        messagebox.showinfo("已存入知识库", f"KISS 条目已归档")

    def _add(self):
        dlg = _KISSDialog(self)
        self.wait_window(dlg)
        if dlg.result and dlg.result["content"]:
            self.app.cfg["kiss"].append(dlg.result)
            save_json(CFG_FILE, self.app.cfg)
            self.refresh()

    def _edit(self, idx):
        dlg = _KISSDialog(self, self.app.cfg["kiss"][idx])
        self.wait_window(dlg)
        if dlg.result:
            self.app.cfg["kiss"][idx] = dlg.result
            save_json(CFG_FILE, self.app.cfg)
            self.refresh()

    def _delete(self, idx):
        name = self.app.cfg["kiss"][idx].get("content", "")[:20]
        if messagebox.askyesno("确认删除", f"删除「{name}…」？"):
            del self.app.cfg["kiss"][idx]
            save_json(CFG_FILE, self.app.cfg)
            self.refresh()


# ══════════════════════════════════════════════════════════════
# 全局搜索页
# ══════════════════════════════════════════════════════════════

class SearchPage(ctk.CTkFrame):
    """跨数据源多维全局搜索"""
    SOURCES = [
        ("全部",   None),
        ("知识库", "knowledge"),
        ("复盘日志","log"),
        ("书架",   "book"),
        ("技能树", "skill"),
        ("人生愿景","vision"),
    ]

    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        self._src = None        # None = 全部
        self._build()

    def _build(self):
        # ── 搜索栏 ────────────────────────────────────────
        top = ctk.CTkFrame(self, fg_color="white", corner_radius=8,
                           border_width=1, border_color="#e8e8e8")
        top.pack(fill="x", padx=4, pady=(6, 4))

        ctk.CTkLabel(top, text="🔍", font=F(16),
                     text_color="#aaa").pack(side="left", padx=(14, 4), pady=12)
        self._q = ctk.CTkEntry(top, font=F(13), height=36, border_width=0,
                               fg_color="transparent",
                               placeholder_text="输入关键词，支持标题 / 内容 / 标签 / 日期…")
        self._q.pack(side="left", fill="x", expand=True, pady=12)
        self._q.bind("<Return>", lambda e: self._search())
        ctk.CTkButton(top, text="搜索", font=F(12), height=34, width=68,
                      fg_color=C_BLUE, hover_color="#1d4ed8", text_color="white",
                      corner_radius=8, command=self._search).pack(side="right", padx=10, pady=10)

        # ── 过滤器行 ──────────────────────────────────────
        flt = ctk.CTkFrame(self, fg_color="transparent")
        flt.pack(fill="x", padx=4, pady=(0, 4))

        # 数据源芯片
        src_f = ctk.CTkFrame(flt, fg_color="white", corner_radius=8,
                             border_width=1, border_color="#e8e8e8")
        src_f.pack(side="left", padx=(0, 6), pady=2)
        self._chip_btns: dict = {}
        for label, key in self.SOURCES:
            b = ctk.CTkButton(src_f, text=label, font=F(11), height=28,
                              width=60, corner_radius=6,
                              fg_color=C_BLUE if key is None else "#f0f0f0",
                              text_color="white" if key is None else "#555",
                              hover_color="#dbeafe",
                              command=lambda k=key: self._set_src(k))
            b.pack(side="left", padx=2, pady=4)
            self._chip_btns[key] = b

        # 日期范围（可选）
        date_f = ctk.CTkFrame(flt, fg_color="white", corner_radius=8,
                              border_width=1, border_color="#e8e8e8")
        date_f.pack(side="left", pady=2)
        ctk.CTkLabel(date_f, text="日期", font=F(11),
                     text_color="#888").pack(side="left", padx=(10, 4))
        self._d_from = ctk.CTkEntry(date_f, font=F(11), height=28, width=100,
                                    placeholder_text="2026-01-01")
        self._d_from.pack(side="left", padx=2, pady=4)
        ctk.CTkLabel(date_f, text="至", font=F(11), text_color="#bbb").pack(side="left")
        self._d_to = ctk.CTkEntry(date_f, font=F(11), height=28, width=100,
                                  placeholder_text="今天")
        self._d_to.pack(side="left", padx=(2, 10), pady=4)

        # ── 结果区 ────────────────────────────────────────
        self._stat = ctk.CTkLabel(self, text="", font=F(10), text_color="#aaa")
        self._stat.pack(anchor="w", padx=8, pady=(0, 2))

        self._res_f = ctk.CTkScrollableFrame(self, fg_color="transparent",
                                              corner_radius=0)
        self._res_f.pack(fill="both", expand=True, padx=4)

        ctk.CTkLabel(self._res_f, text="输入关键词开始搜索",
                     font=F(13), text_color="#ccc").pack(pady=60)

    # ── 交互 ──────────────────────────────────────────────
    def _set_src(self, key):
        self._src = key
        for k, b in self._chip_btns.items():
            if k == key:
                b.configure(fg_color=C_BLUE, text_color="white")
            else:
                b.configure(fg_color="#f0f0f0", text_color="#555")
        self._search()

    def _search(self):
        q = self._q.get().strip().lower()
        for w in self._res_f.winfo_children(): w.destroy()
        if not q:
            ctk.CTkLabel(self._res_f, text="输入关键词开始搜索",
                         font=F(13), text_color="#ccc").pack(pady=60)
            self._stat.configure(text="")
            return
        d_from = self._d_from.get().strip() or "0000-00-00"
        d_to   = self._d_to.get().strip()   or "9999-99-99"
        results = self._collect(q, d_from, d_to)
        self._stat.configure(text=f"找到 {len(results)} 条结果")
        if not results:
            ctk.CTkLabel(self._res_f, text=f"未找到「{q}」相关内容",
                         font=F(12), text_color="#bbb").pack(pady=60)
            return
        for r in results:
            self._render(r, q)

    def _collect(self, q: str, d_from: str, d_to: str) -> list:
        results = []
        src = self._src

        def hit(fields):
            return any(q in str(f).lower() for f in fields if f)

        def in_range(d):
            return d_from <= d <= d_to

        # 知识库
        if src in (None, "knowledge"):
            for n in self.app.cfg.get("knowledge", []):
                d = n.get("date","")
                if not in_range(d): continue
                if hit([n.get("title"), n.get("content"),
                        n.get("category"), " ".join(n.get("tags",[]))]):
                    results.append({
                        "icon":"📒", "src":"知识库",
                        "title": n.get("title",""),
                        "snippet": n.get("content","")[:120],
                        "meta": f"{d}  ·  {n.get('category','')}",
                        "tags": n.get("tags",[]),
                    })

        # 复盘日志
        if src in (None, "log"):
            for ds, log in sorted(self.app.logs.items(), reverse=True):
                if not in_range(ds): continue
                text = " ".join(str(v) for v in log.values() if isinstance(v,str))
                if hit([ds, text]):
                    snip = (log.get("sum_win") or log.get("dt_notes") or
                            log.get("rb_notes") or "")
                    results.append({
                        "icon":"📅", "src":"复盘日志",
                        "title": f"{ds} 的复盘",
                        "snippet": snip[:120],
                        "meta": (f"评分：{log.get('sum_score','')}  "
                                 f"番茄：{log.get('pomodoros',0)}  "
                                 f"明日计划：{log.get('sum_plan','')[:30]}"),
                        "tags": [],
                    })

        # 书架
        if src in (None, "book"):
            for b in self.app.cfg.get("books", []):
                if hit([b.get("title"), b.get("author"), b.get("notes")]):
                    results.append({
                        "icon":"📚", "src":"书架",
                        "title": b.get("title",""),
                        "snippet": b.get("notes","")[:120],
                        "meta": (f"{b.get('author','')}  ·  "
                                 f"{b.get('status','')}  "
                                 f"{b.get('progress',0)}%  "
                                 f"{'★'*b.get('rating',0)}"),
                        "tags": [],
                    })

        # 技能树
        if src in (None, "skill"):
            LEVELS = ["入门","基础","熟练","进阶","精通"]
            for sk in self.app.cfg.get("skills", []):
                if hit([sk.get("name"), sk.get("category"), sk.get("notes")]):
                    lv = sk.get("level",1)
                    results.append({
                        "icon":"🌱", "src":"技能树",
                        "title": sk.get("name",""),
                        "snippet": sk.get("notes","")[:120],
                        "meta": (f"{sk.get('category','')}  ·  "
                                 f"{'★'*lv}{'☆'*(5-lv)}  "
                                 f"{LEVELS[min(lv-1,4)]}  "
                                 f"更新：{sk.get('updated','')}"),
                        "tags": [],
                    })

        # 人生愿景
        if src in (None, "vision"):
            for g in self.app.cfg.get("vision", []):
                acts = g.get("actions","")
                acts_s = " ".join(acts) if isinstance(acts,list) else str(acts)
                if hit([g.get("title"), acts_s]):
                    results.append({
                        "icon":"🌟", "src":"人生愿景",
                        "title": g.get("title",""),
                        "snippet": acts_s[:120],
                        "meta": (f"{g.get('horizon','')}  ·  "
                                 f"{g.get('status','')}  "
                                 f"{g.get('progress',0)}%  "
                                 f"截止：{g.get('deadline','')}"),
                        "tags": [],
                    })

        return results

    def _render(self, r: dict, q: str):
        card = ctk.CTkFrame(self._res_f, fg_color="white", corner_radius=8,
                            border_width=1, border_color="#e8e8e8")
        card.pack(fill="x", padx=2, pady=3)
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=10)

        # 标题行
        hdr = ctk.CTkFrame(inner, fg_color="transparent")
        hdr.pack(fill="x")
        ctk.CTkLabel(hdr, text=f"{r['icon']}  {r['title']}", font=F(13, True),
                     text_color="#1a1a1a", anchor="w").pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(hdr, text=r["src"], font=F(10), fg_color="#f0f4ff",
                     text_color=C_BLUE, corner_radius=4).pack(side="right")

        # 元信息
        if r["meta"]:
            ctk.CTkLabel(inner, text=r["meta"], font=F(10), text_color="#999",
                         anchor="w").pack(anchor="w", pady=(2, 0))

        # 摘要（高亮关键词所在行）
        if r["snippet"]:
            snip = r["snippet"].replace("\n", "  ")
            ctk.CTkLabel(inner, text=snip, font=F(11), text_color="#555",
                         anchor="w", wraplength=600,
                         justify="left").pack(anchor="w", pady=(4, 0))

        # 标签
        if r.get("tags"):
            tr = ctk.CTkFrame(inner, fg_color="transparent")
            tr.pack(anchor="w", pady=(4, 0))
            for t in r["tags"][:5]:
                ctk.CTkLabel(tr, text=f"#{t}", font=F(9),
                             fg_color="#e8f4fd", text_color=C_BLUE,
                             corner_radius=4).pack(side="left", padx=(0, 4))


# ══════════════════════════════════════════════════════════════
# 第二大脑 - 知识库
# ══════════════════════════════════════════════════════════════

class _NoteDialog(ctk.CTkToplevel):
    def __init__(self, parent, title, note=None):
        super().__init__(parent)
        self.title(title); self.geometry("560x500")
        self.resizable(False, True); self.grab_set(); self.result = None
        frm = ctk.CTkScrollableFrame(self, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=20, pady=16)
        ctk.CTkLabel(frm, text="标题", font=F(12), anchor="w").pack(anchor="w")
        self.e_title = ctk.CTkEntry(frm, font=F(12), height=32)
        self.e_title.pack(fill="x", pady=(2, 8))
        row = ctk.CTkFrame(frm, fg_color="transparent")
        row.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(row, text="分类", font=F(12), width=40, anchor="w").pack(side="left")
        self.e_cat = ctk.CTkEntry(row, font=F(12), height=30, width=150,
                                   placeholder_text="如：机器学习、毕设")
        self.e_cat.pack(side="left", padx=(4, 16))
        ctk.CTkLabel(row, text="标签", font=F(12), width=40, anchor="w").pack(side="left")
        self.e_tags = ctk.CTkEntry(row, font=F(12), height=30,
                                    placeholder_text="空格分隔，如：RL 强化学习")
        self.e_tags.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkLabel(frm, text="内容", font=F(12), anchor="w").pack(anchor="w", pady=(4, 2))
        self.e_content = ctk.CTkTextbox(frm, font=F(12), height=260,
                                         border_width=1, border_color="#e0e0e0")
        self.e_content.pack(fill="both", expand=True)
        ctk.CTkButton(frm, text="确定", font=F(12), height=34,
                      command=self._ok).pack(pady=(12, 0))
        if note:
            self.e_title.insert(0, note.get("title", ""))
            self.e_cat.insert(0, note.get("category", ""))
            self.e_tags.insert(0, " ".join(note.get("tags", [])))
            self.e_content.insert("1.0", note.get("content", ""))

    def _ok(self):
        self.result = {
            "title":    self.e_title.get().strip(),
            "category": self.e_cat.get().strip(),
            "tags":     [t for t in self.e_tags.get().strip().split() if t],
            "content":  self.e_content.get("1.0", "end-1c").strip(),
        }
        self.destroy()


class KnowledgePage(ctk.CTkFrame):
    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        self.app.cfg.setdefault("knowledge", [])
        self._query = ""
        self._build()

    def _build(self):
        top = ctk.CTkFrame(self, fg_color="white", corner_radius=8,
                           border_width=1, border_color="#e8e8e8")
        top.pack(fill="x", padx=4, pady=(6, 4))
        ctk.CTkLabel(top, text="📒  知识库", font=F(14, True),
                     text_color="#222").pack(side="left", padx=16, pady=10)
        ctk.CTkButton(top, text="＋ 新增笔记", font=F(11), height=30, width=90,
                      fg_color=C_BLUE, hover_color="#1d4ed8", text_color="white",
                      corner_radius=8, command=self._add).pack(side="right", padx=10, pady=10)
        ctk.CTkButton(top, text="搜索", font=F(11), height=30, width=54,
                      fg_color="#f0f0f0", text_color="#555", corner_radius=6,
                      command=self._do_search).pack(side="right", pady=10)
        self._search_e = ctk.CTkEntry(top, font=F(11), height=30, width=200,
                                       placeholder_text="搜索标题/内容/标签...")
        self._search_e.pack(side="right", padx=4, pady=10)
        self._search_e.bind("<Return>", lambda e: self._do_search())

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self._list_f = ctk.CTkScrollableFrame(main, fg_color="white", corner_radius=8,
                                               width=300, border_width=1,
                                               border_color="#e8e8e8")
        self._list_f.pack(side="left", fill="y", padx=(0, 4))
        self._detail_f = ctk.CTkScrollableFrame(main, fg_color="white", corner_radius=8,
                                                 border_width=1, border_color="#e8e8e8")
        self._detail_f.pack(side="left", fill="both", expand=True)
        self._render_list()

    def _do_search(self):
        self._query = self._search_e.get().strip().lower()
        self._render_list()

    def _render_list(self):
        for w in self._list_f.winfo_children(): w.destroy()
        notes = self.app.cfg.get("knowledge", [])
        q = self._query
        if q:
            notes = [n for n in notes if q in n.get("title","").lower()
                     or q in n.get("content","").lower()
                     or any(q in t.lower() for t in n.get("tags",[]))]
        ctk.CTkLabel(self._list_f, text=f"共 {len(notes)} 条笔记",
                     font=F(10), text_color="#aaa").pack(anchor="w", padx=10, pady=(6,4))
        if not notes:
            ctk.CTkLabel(self._list_f, text="暂无笔记", font=F(11),
                         text_color="#ccc").pack(pady=40)
            return
        all_notes = self.app.cfg.get("knowledge", [])
        for n in notes:
            ri = all_notes.index(n)
            card = ctk.CTkFrame(self._list_f, fg_color="#f9f9f9", corner_radius=8,
                                border_width=1, border_color="#efefef")
            card.pack(fill="x", padx=6, pady=2)
            hdr = ctk.CTkFrame(card, fg_color="transparent")
            hdr.pack(fill="x", padx=8, pady=(6,2))
            lbl = ctk.CTkLabel(hdr, text=n.get("title","无标题"), font=F(12, True),
                               text_color="#222", anchor="w", cursor="hand2")
            lbl.pack(side="left", fill="x", expand=True)
            lbl.bind("<Button-1>", lambda e, i=ri: self._show_detail(i))
            card.bind("<Button-1>", lambda e, i=ri: self._show_detail(i))
            ctk.CTkLabel(hdr, text=n.get("date",""), font=F(9), text_color="#bbb").pack(side="right")
            prev = n.get("content","")
            if prev:
                pl = ctk.CTkLabel(card, text=(prev[:55]+"…") if len(prev)>55 else prev,
                                  font=F(10), text_color="#888", anchor="w",
                                  wraplength=270, justify="left", cursor="hand2")
                pl.pack(anchor="w", padx=8, pady=(0,4))
                pl.bind("<Button-1>", lambda e, i=ri: self._show_detail(i))
            if n.get("tags"):
                tr = ctk.CTkFrame(card, fg_color="transparent")
                tr.pack(anchor="w", padx=8, pady=(0,6))
                for t in n["tags"][:4]:
                    ctk.CTkLabel(tr, text=f"#{t}", font=F(9), fg_color="#e8f4fd",
                                 text_color=C_BLUE, corner_radius=4).pack(side="left", padx=(0,4))

    def _show_detail(self, idx):
        for w in self._detail_f.winfo_children(): w.destroy()
        notes = self.app.cfg.get("knowledge", [])
        if idx >= len(notes): return
        n = notes[idx]
        tr = ctk.CTkFrame(self._detail_f, fg_color="transparent")
        tr.pack(fill="x", padx=16, pady=(14,4))
        ctk.CTkLabel(tr, text=n.get("title",""), font=F(15, True),
                     text_color="#222", anchor="w").pack(side="left", fill="x", expand=True)
        ctk.CTkButton(tr, text="删除", font=F(10), height=28, width=50,
                      fg_color="#fdecea", text_color=C_RED, corner_radius=6,
                      command=lambda: self._delete(idx)).pack(side="right", padx=(4,0))
        ctk.CTkButton(tr, text="编辑", font=F(10), height=28, width=50,
                      fg_color="#f0f0f0", text_color="#555", corner_radius=6,
                      command=lambda: self._edit(idx)).pack(side="right", padx=4)
        meta = ctk.CTkFrame(self._detail_f, fg_color="transparent")
        meta.pack(fill="x", padx=16, pady=(0,6))
        ctk.CTkLabel(meta, text=n.get("date",""), font=F(10), text_color="#aaa").pack(side="left")
        if n.get("category"):
            ctk.CTkLabel(meta, text=f"  ·  {n['category']}", font=F(10),
                         text_color="#888").pack(side="left")
        if n.get("tags"):
            trow = ctk.CTkFrame(self._detail_f, fg_color="transparent")
            trow.pack(anchor="w", padx=16, pady=(0,8))
            for t in n["tags"]:
                ctk.CTkLabel(trow, text=f"#{t}", font=F(10), fg_color="#e8f4fd",
                             text_color=C_BLUE, corner_radius=4).pack(side="left", padx=(0,6))
        ctk.CTkFrame(self._detail_f, fg_color="#e8e8e8", height=1).pack(fill="x", padx=16, pady=4)
        tb = ctk.CTkTextbox(self._detail_f, font=F(12), fg_color="transparent",
                            border_width=0)
        tb.pack(fill="both", expand=True, padx=16, pady=(4,16))
        tb.insert("1.0", n.get("content",""))
        tb.configure(state="disabled")

    def _add(self):
        dlg = _NoteDialog(self, "新增笔记")
        self.wait_window(dlg)
        if dlg.result and dlg.result["title"]:
            dlg.result["date"] = today_s()
            self.app.cfg["knowledge"].append(dlg.result)
            save_json(CFG_FILE, self.app.cfg)
            self._render_list()
            self._show_detail(len(self.app.cfg["knowledge"]) - 1)

    def _edit(self, idx):
        dlg = _NoteDialog(self, "编辑笔记", self.app.cfg["knowledge"][idx])
        self.wait_window(dlg)
        if dlg.result:
            dlg.result["date"] = self.app.cfg["knowledge"][idx].get("date", today_s())
            self.app.cfg["knowledge"][idx] = dlg.result
            save_json(CFG_FILE, self.app.cfg)
            self._render_list(); self._show_detail(idx)

    def _delete(self, idx):
        title = self.app.cfg["knowledge"][idx].get("title","")
        if messagebox.askyesno("确认删除", f"删除笔记「{title}」？"):
            del self.app.cfg["knowledge"][idx]
            save_json(CFG_FILE, self.app.cfg)
            for w in self._detail_f.winfo_children(): w.destroy()
            self._render_list()


# ══════════════════════════════════════════════════════════════
# 第二大脑 - 书架
# ══════════════════════════════════════════════════════════════

def _bk_notes(bk: dict) -> list:
    """兼容旧版 string 笔记，统一返回 list 格式"""
    n = bk.get("notes", [])
    if isinstance(n, str):
        return [{"date": today_s(), "type": "笔记", "content": n}] if n.strip() else []
    return n if isinstance(n, list) else []


class _BookInfoDialog(ctk.CTkToplevel):
    """编辑书籍基本信息（不含笔记）"""
    def __init__(self, parent, title="编辑图书", book=None):
        super().__init__(parent)
        self.title(title); self.geometry("440x260")
        self.resizable(False, False); self.grab_set(); self.result = None
        frm = ctk.CTkFrame(self, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=20, pady=16)

        ctk.CTkLabel(frm, text="书名", font=F(12), anchor="w").pack(anchor="w")
        self.e_title = ctk.CTkEntry(frm, font=F(12), height=32)
        self.e_title.pack(fill="x", pady=(2, 10))

        r1 = ctk.CTkFrame(frm, fg_color="transparent")
        r1.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(r1, text="作者", font=F(12), width=40, anchor="w").pack(side="left")
        self.e_author = ctk.CTkEntry(r1, font=F(12), height=30)
        self.e_author.pack(side="left", fill="x", expand=True, padx=(4, 12))
        ctk.CTkLabel(r1, text="状态", font=F(12), width=40, anchor="w").pack(side="left")
        self.e_status = ctk.CTkComboBox(r1, font=F(12), height=30, width=90,
                                         values=["在读", "想读", "已读"])
        self.e_status.pack(side="left", padx=4)

        r2 = ctk.CTkFrame(frm, fg_color="transparent")
        r2.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(r2, text="总页数", font=F(12), width=50, anchor="w").pack(side="left")
        self.e_pages = ctk.CTkEntry(r2, font=F(12), height=30, width=70,
                                     placeholder_text="可选")
        self.e_pages.pack(side="left", padx=(4, 16))
        ctk.CTkLabel(r2, text="评分", font=F(12), width=40, anchor="w").pack(side="left")
        self.e_rating = ctk.CTkComboBox(r2, font=F(12), height=30, width=80,
                                         values=["0", "1", "2", "3", "4", "5"])
        self.e_rating.pack(side="left", padx=4)

        if book:
            self.e_title.insert(0, book.get("title", ""))
            self.e_author.insert(0, book.get("author", ""))
            self.e_status.set(book.get("status", "想读"))
            if book.get("total_pages"):
                self.e_pages.insert(0, str(book["total_pages"]))
            self.e_rating.set(str(book.get("rating", 0)))

        ctk.CTkButton(frm, text="确定", font=F(12), height=34,
                      fg_color=C_BLUE, text_color="white",
                      command=self._ok).pack(pady=(4, 0))

    def _ok(self):
        try: pages = max(0, int(self.e_pages.get() or 0))
        except: pages = 0
        try: rating = int(self.e_rating.get() or 0)
        except: rating = 0
        self.result = {
            "title":       self.e_title.get().strip(),
            "author":      self.e_author.get().strip(),
            "status":      self.e_status.get(),
            "total_pages": pages,
            "rating":      rating,
        }
        self.destroy()


class BookshelfPage(ctk.CTkFrame):
    """书架：左侧列表 + 右侧详情（阅读视图 / 编辑视图分离）"""
    S_ORDER   = ["在读", "想读", "已读"]
    S_CLR     = {"在读": C_BLUE, "想读": "#f97316", "已读": C_GREEN}
    NOTE_TYPES = ["感想", "划线", "书摘", "问题", "笔记"]
    NOTE_CLR  = {
        "感想": (C_BLUE,   BG_BLUE),
        "划线": (C_ORANGE, BG_ORANGE),
        "书摘": (C_PURPLE, BG_PURPLE),
        "问题": (C_RED,    BG_RED),
        "笔记": (C_TEAL,   BG_TEAL),
    }

    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app
        self.app.cfg.setdefault("books", [])
        self._sel = None   # 当前选中书的索引
        self._build()

    # ── 整体布局 ────────────────────────────────────────────
    def _build(self):
        for w in self.winfo_children(): w.destroy()

        # 顶部栏
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(8, 4))
        ctk.CTkLabel(top, text="📚  书架", font=F(15, True),
                     text_color="#1e293b").pack(side="left")
        n = len(self.app.cfg.get("books", []))
        ctk.CTkLabel(top, text=f"  共 {n} 本", font=F(11),
                     text_color="#94a3b8").pack(side="left")
        ctk.CTkButton(top, text="＋ 新增", font=F(11), height=30, width=76,
                      fg_color=C_BLUE, hover_color="#1d4ed8", text_color="white",
                      corner_radius=8, command=self._add).pack(side="right")

        # 主体：左列表 + 右详情
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        self._lp = ctk.CTkScrollableFrame(body, fg_color="white", width=220,
                                           corner_radius=10,
                                           border_width=1, border_color="#e2e8f0")
        self._lp.pack(side="left", fill="y", padx=(0, 6))
        self._lp.pack_propagate(False)

        self._dp = ctk.CTkScrollableFrame(body, fg_color="white", corner_radius=10,
                                           border_width=1, border_color="#e2e8f0")
        self._dp.pack(side="left", fill="both", expand=True)

        self._render_list()
        books = self.app.cfg.get("books", [])
        if books:
            self._open(self._sel if (self._sel is not None and
                                      self._sel < len(books)) else 0)
        else:
            self._dp_empty("还没有书\n在左上角点击「＋ 新增」开始添加")

    # ── 左侧书目列表 ────────────────────────────────────────
    def _render_list(self):
        for w in self._lp.winfo_children(): w.destroy()
        books = self.app.cfg.get("books", [])
        if not books:
            ctk.CTkLabel(self._lp, text="还没有书", font=F(11),
                         text_color="#cbd5e1").pack(pady=30)
            return
        for status in self.S_ORDER:
            group = [(i, b) for i, b in enumerate(books)
                     if b.get("status") == status]
            if not group:
                continue
            clr = self.S_CLR[status]
            # 分组标题
            sh = ctk.CTkFrame(self._lp, fg_color="#f8fafc", corner_radius=6)
            sh.pack(fill="x", padx=4, pady=(6, 2))
            ctk.CTkLabel(sh, text=status, font=F(9, True),
                         fg_color=clr, text_color="white",
                         corner_radius=4).pack(side="left", padx=8, pady=4,
                                               ipadx=4, ipady=1)
            ctk.CTkLabel(sh, text=str(len(group)), font=F(9),
                         text_color="#94a3b8").pack(side="left", padx=4)
            # 书目条目
            for idx, bk in group:
                active = (idx == self._sel)
                card = ctk.CTkFrame(self._lp,
                                    fg_color=BG_BLUE if active else "transparent",
                                    corner_radius=8)
                card.pack(fill="x", padx=4, pady=1)
                for w in (card,):
                    w.bind("<Button-1>", lambda e, i=idx: self._open(i))
                inner = ctk.CTkFrame(card, fg_color="transparent")
                inner.pack(fill="x", padx=10, pady=7)
                inner.bind("<Button-1>", lambda e, i=idx: self._open(i))
                ctk.CTkLabel(inner, text=bk.get("title", "(无标题)"),
                             font=F(11, True),
                             text_color=C_BLUE if active else "#1e293b",
                             anchor="w", wraplength=160).pack(anchor="w")
                if bk.get("author"):
                    ctk.CTkLabel(inner, text=bk["author"], font=F(9),
                                 text_color="#94a3b8", anchor="w").pack(anchor="w")
                prog = bk.get("progress", 0)
                pb = ctk.CTkProgressBar(inner, height=4,
                                        progress_color=clr, fg_color="#e2e8f0")
                pb.pack(fill="x", pady=(4, 2)); pb.set(prog / 100)
                nr = len(_bk_notes(bk))
                ctk.CTkLabel(inner,
                             text=f"{prog}%  ·  {nr} 条笔记",
                             font=F(9), text_color="#94a3b8",
                             anchor="w").pack(anchor="w")

    # ── 右侧详情 ────────────────────────────────────────────
    def _open(self, idx: int):
        self._sel = idx
        self._render_list()
        self._render_detail(idx)

    def _dp_empty(self, msg=""):
        for w in self._dp.winfo_children(): w.destroy()
        ctk.CTkLabel(self._dp, text=msg, font=F(12),
                     text_color="#cbd5e1", justify="center").pack(expand=True, pady=60)

    def _render_detail(self, idx: int):
        for w in self._dp.winfo_children(): w.destroy()
        books = self.app.cfg.get("books", [])
        if idx >= len(books):
            return
        bk  = books[idx]
        clr = self.S_CLR.get(bk.get("status", "想读"), "#888")
        notes = _bk_notes(bk)

        # ── 彩色书头 ──────────────────────────────────────
        hdr = ctk.CTkFrame(self._dp, fg_color=clr, corner_radius=10)
        hdr.pack(fill="x", padx=8, pady=(8, 6))
        hl = ctk.CTkFrame(hdr, fg_color="transparent")
        hl.pack(side="left", fill="x", expand=True, padx=16, pady=12)
        ctk.CTkLabel(hl, text=bk.get("title", ""), font=F(15, True),
                     text_color="white", anchor="w", wraplength=300).pack(anchor="w")
        ctk.CTkLabel(hl, text=bk.get("author", ""), font=F(11),
                     text_color="#d1d5db", anchor="w").pack(anchor="w", pady=(2, 0))
        stars = "★" * bk.get("rating", 0) + "☆" * (5 - bk.get("rating", 0))
        ctk.CTkLabel(hl, text=stars, font=F(13),
                     text_color="#fde68a", anchor="w").pack(anchor="w")
        hr = ctk.CTkFrame(hdr, fg_color="transparent")
        hr.pack(side="right", padx=14, pady=12)
        ctk.CTkLabel(hr, text=bk.get("status", ""), font=F(10, True),
                     fg_color="white", text_color=clr,
                     corner_radius=6).pack(pady=(0, 8), ipadx=8, ipady=3)
        ctk.CTkButton(hr, text="✏ 编辑信息", font=F(10), height=28, width=82,
                      fg_color="white", text_color=clr, hover_color="#f1f5f9",
                      corner_radius=6,
                      command=lambda: self._edit(idx)).pack(pady=(0, 4))
        ctk.CTkButton(hr, text="🗑 删除", font=F(10), height=24, width=82,
                      fg_color="transparent", text_color="#fca5a5",
                      hover_color="#fee2e2", corner_radius=6,
                      command=lambda: self._delete(idx)).pack()

        # ── 进度卡 ────────────────────────────────────────
        pc = ctk.CTkFrame(self._dp, fg_color="#f8fafc", corner_radius=10,
                          border_width=1, border_color="#e2e8f0")
        pc.pack(fill="x", padx=8, pady=4)
        pi = ctk.CTkFrame(pc, fg_color="transparent")
        pi.pack(fill="x", padx=14, pady=10)

        prog  = bk.get("progress", 0)
        total = bk.get("total_pages", 0)

        # 进度标题 + 百分比
        ptop = ctk.CTkFrame(pi, fg_color="transparent")
        ptop.pack(fill="x")
        ctk.CTkLabel(ptop, text="📖 阅读进度", font=F(11, True),
                     text_color="#475569").pack(side="left")
        pct_lbl = ctk.CTkLabel(ptop, text=f"{prog}%", font=F(13, True),
                               text_color=clr)
        pct_lbl.pack(side="right")
        pb = ctk.CTkProgressBar(pi, height=10, progress_color=clr,
                                fg_color="#e2e8f0", corner_radius=5)
        pb.pack(fill="x", pady=(4, 10)); pb.set(prog / 100)

        # 页数输入行
        prow = ctk.CTkFrame(pi, fg_color="transparent")
        prow.pack(fill="x")
        ctk.CTkLabel(prow, text="当前页", font=F(11),
                     text_color="#64748b").pack(side="left")
        cur_pg = round(total * prog / 100) if total else 0
        e_cur = ctk.CTkEntry(prow, font=F(11), height=30, width=68)
        e_cur.pack(side="left", padx=(6, 4))
        if cur_pg: e_cur.insert(0, str(cur_pg))
        ctk.CTkLabel(prow, text="/ 总页数", font=F(11),
                     text_color="#64748b").pack(side="left")
        e_tot = ctk.CTkEntry(prow, font=F(11), height=30, width=68)
        e_tot.pack(side="left", padx=(6, 12))
        if total: e_tot.insert(0, str(total))

        def _upd(*_):
            try:
                c = int(e_cur.get() or 0)
                t = int(e_tot.get() or 0)
                p = min(100, round(c / t * 100)) if t else prog
            except:
                return
            bk["progress"] = p
            if t: bk["total_pages"] = t
            if t and c >= t: bk["status"] = "已读"
            books[idx] = bk
            save_json(CFG_FILE, self.app.cfg)
            pb.set(p / 100); pct_lbl.configure(text=f"{p}%")
            self._render_list()

        ctk.CTkButton(prow, text="更新", font=F(10), height=30, width=52,
                      fg_color=clr, text_color="white", corner_radius=6,
                      command=_upd).pack(side="left")

        # 快速进度按钮
        qrow = ctk.CTkFrame(pi, fg_color="transparent")
        qrow.pack(anchor="w", pady=(8, 0))
        ctk.CTkLabel(qrow, text="快速:", font=F(10),
                     text_color="#94a3b8").pack(side="left", padx=(0, 6))
        for pct, bg, tc in [(25, BG_BLUE, C_BLUE), (50, BG_BLUE, C_BLUE),
                             (75, BG_GREEN, C_GREEN), (100, "#dcfce7", C_GREEN)]:
            def _quick(p=pct):
                bk["progress"] = p
                t = int(e_tot.get() or 0)
                if t: bk["total_pages"] = t
                if p == 100: bk["status"] = "已读"
                books[idx] = bk
                save_json(CFG_FILE, self.app.cfg)
                self._open(idx)
            ctk.CTkButton(qrow, text=f"{pct}%", font=F(10), height=26, width=46,
                          fg_color=bg, text_color=tc, hover_color="#bae6fd",
                          corner_radius=6, command=_quick).pack(side="left", padx=2)

        # ── 笔记区标题 ────────────────────────────────────
        nh = ctk.CTkFrame(self._dp, fg_color="transparent")
        nh.pack(fill="x", padx=8, pady=(10, 2))
        ctk.CTkLabel(nh, text="📝 读书笔记", font=F(12, True),
                     text_color="#1e293b").pack(side="left")
        ctk.CTkLabel(nh, text=f" {len(notes)} 条", font=F(10),
                     text_color="#94a3b8").pack(side="left")
        if notes:
            ctk.CTkButton(nh, text="💡 存知识库", font=F(10), height=28, width=90,
                          fg_color="#fef3c7", text_color="#92400e",
                          hover_color="#fde68a", corner_radius=6,
                          command=lambda: self._to_knowledge(idx)
                          ).pack(side="right", padx=(0, 6))
        ctk.CTkButton(nh, text="＋ 添加笔记", font=F(10), height=28, width=88,
                      fg_color=C_INDIGO, text_color="white",
                      hover_color="#4338ca", corner_radius=6,
                      command=lambda: self._add_note(idx)).pack(side="right")

        # ── 笔记列表（最新在前）────────────────────────────
        for ni, note in enumerate(reversed(notes)):
            real_ni = len(notes) - 1 - ni
            tc, bg = self.NOTE_CLR.get(note.get("type", "笔记"),
                                        (C_TEAL, BG_TEAL))
            ncard = ctk.CTkFrame(self._dp, fg_color=bg, corner_radius=8)
            ncard.pack(fill="x", padx=8, pady=2)
            nm = ctk.CTkFrame(ncard, fg_color="transparent")
            nm.pack(fill="x", padx=12, pady=8)
            ntop = ctk.CTkFrame(nm, fg_color="transparent")
            ntop.pack(fill="x")
            ctk.CTkLabel(ntop, text=note.get("type", "笔记"),
                         font=F(9, True), fg_color=tc, text_color="white",
                         corner_radius=4).pack(side="left", ipadx=6, ipady=2)
            ctk.CTkLabel(ntop, text=f"  {note.get('date', '')}",
                         font=F(9), text_color="#94a3b8").pack(side="left")
            ctk.CTkButton(ntop, text="×", font=F(11, True), width=22, height=22,
                          fg_color="transparent", text_color="#94a3b8",
                          hover_color="#fecaca", corner_radius=4,
                          command=lambda ni=real_ni: self._del_note(idx, ni)
                          ).pack(side="right")
            ctk.CTkLabel(nm, text=note.get("content", ""),
                         font=F(11), text_color="#334155",
                         anchor="w", wraplength=500,
                         justify="left").pack(anchor="w", pady=(6, 0))

        if not notes:
            ctk.CTkLabel(self._dp,
                         text="还没有笔记，点击「＋ 添加笔记」开始记录",
                         font=F(11), text_color="#cbd5e1").pack(pady=20)

    # ── 笔记操作 ────────────────────────────────────────────
    def _add_note(self, idx: int):
        books = self.app.cfg.get("books", [])
        if idx >= len(books): return
        dlg = ctk.CTkToplevel(self)
        dlg.title("添加笔记"); dlg.geometry("500x300")
        dlg.resizable(False, False); dlg.grab_set()

        frm = ctk.CTkFrame(dlg, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=20, pady=16)

        r = ctk.CTkFrame(frm, fg_color="transparent")
        r.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(r, text="类型", font=F(12), width=40,
                     anchor="w").pack(side="left")
        e_type = ctk.CTkComboBox(r, font=F(12), height=30, width=110,
                                  values=self.NOTE_TYPES)
        e_type.set("感想"); e_type.pack(side="left", padx=6)

        ctk.CTkLabel(frm, text="内容（Ctrl+Enter 保存）",
                     font=F(11), text_color="#64748b",
                     anchor="w").pack(anchor="w")
        e_content = ctk.CTkTextbox(frm, font=F(12), height=140,
                                    border_width=1, border_color="#e2e8f0")
        e_content.pack(fill="x", pady=(4, 12))
        e_content.focus_set()

        def _save():
            content = e_content.get("1.0", "end-1c").strip()
            if not content: return
            bk = books[idx]
            nl = _bk_notes(bk)
            nl.append({"date": today_s(), "type": e_type.get(),
                        "content": content})
            bk["notes"] = nl
            books[idx] = bk
            save_json(CFG_FILE, self.app.cfg)
            dlg.destroy(); self._open(idx)

        ctk.CTkButton(frm, text="保存笔记", font=F(12), height=34,
                      fg_color=C_INDIGO, text_color="white",
                      hover_color="#4338ca", corner_radius=8,
                      command=_save).pack()
        dlg.bind("<Control-Return>", lambda e: _save())

    def _del_note(self, book_idx: int, note_idx: int):
        books = self.app.cfg.get("books", [])
        bk = books[book_idx]
        nl = _bk_notes(bk)
        if 0 <= note_idx < len(nl):
            if messagebox.askyesno("删除笔记", "确定删除这条笔记？"):
                del nl[note_idx]
                bk["notes"] = nl
                books[book_idx] = bk
                save_json(CFG_FILE, self.app.cfg)
                self._open(book_idx)

    def _to_knowledge(self, idx: int):
        bk    = self.app.cfg["books"][idx]
        notes = _bk_notes(bk)
        body  = "\n\n".join(
            f"[{n.get('type','')}  {n.get('date','')}]\n{n.get('content','')}"
            for n in notes
        )
        content = f"《{bk.get('title','')}》  {bk.get('author','')}\n\n{body}"
        t = f"读书笔记 · {bk.get('title','')}"
        entry = {"title": t, "category": "书架",
                 "tags": ["读书笔记", bk.get("status", "")],
                 "content": content, "date": today_s()}
        kb = self.app.cfg.setdefault("knowledge", [])
        i  = next((i for i, n in enumerate(kb) if n.get("title") == t), None)
        if i is not None: kb[i] = entry
        else: kb.append(entry)
        save_json(CFG_FILE, self.app.cfg)
        messagebox.showinfo("已存入知识库",
                            f"《{bk.get('title','')}》的全部笔记已归档")

    # ── 增删改 ──────────────────────────────────────────────
    def refresh(self):
        self._sel = None; self._build()

    def _add(self):
        dlg = _BookInfoDialog(self, "新增图书")
        self.wait_window(dlg)
        if dlg.result and dlg.result["title"]:
            new_bk = dict(dlg.result, progress=0, notes=[])
            self.app.cfg["books"].append(new_bk)
            save_json(CFG_FILE, self.app.cfg)
            self._sel = len(self.app.cfg["books"]) - 1
            self._build()

    def _edit(self, idx: int):
        bk = self.app.cfg["books"][idx]
        dlg = _BookInfoDialog(self, "编辑图书", bk)
        self.wait_window(dlg)
        if dlg.result:
            updated = dict(dlg.result,
                           progress=bk.get("progress", 0),
                           notes=_bk_notes(bk))
            self.app.cfg["books"][idx] = updated
            save_json(CFG_FILE, self.app.cfg)
            self._open(idx)

    def _delete(self, idx: int):
        title = self.app.cfg["books"][idx].get("title", "")
        if messagebox.askyesno("确认删除", f"删除「{title}」及其所有笔记？"):
            del self.app.cfg["books"][idx]
            save_json(CFG_FILE, self.app.cfg)
            self._sel = None; self._build()


# ══════════════════════════════════════════════════════════════
# 第二大脑 - 技能树
# ══════════════════════════════════════════════════════════════

class _SkillDialog(ctk.CTkToplevel):
    def __init__(self, parent, title, skill=None):
        super().__init__(parent)
        self.title(title); self.geometry("440x340")
        self.resizable(False, False); self.grab_set(); self.result = None
        frm = ctk.CTkFrame(self, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=20, pady=16)
        ctk.CTkLabel(frm, text="技能名称", font=F(12), anchor="w").pack(anchor="w")
        self.e_name = ctk.CTkEntry(frm, font=F(12), height=32)
        self.e_name.pack(fill="x", pady=(2, 8))
        row = ctk.CTkFrame(frm, fg_color="transparent")
        row.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(row, text="分类", font=F(12), width=40, anchor="w").pack(side="left")
        self.e_cat = ctk.CTkEntry(row, font=F(12), height=30,
                                   placeholder_text="如：编程、ML、机器人")
        self.e_cat.pack(side="left", fill="x", expand=True, padx=(4, 12))
        ctk.CTkLabel(row, text="等级", font=F(12), width=40, anchor="w").pack(side="left")
        self.e_level = ctk.CTkComboBox(row, font=F(12), height=30, width=110,
                                        values=["1 入门","2 基础","3 熟练","4 进阶","5 精通"])
        self.e_level.pack(side="left", padx=4)
        ctk.CTkLabel(frm, text="备注", font=F(12), anchor="w").pack(anchor="w", pady=(4,2))
        self.e_notes = ctk.CTkTextbox(frm, font=F(12), height=90,
                                       border_width=1, border_color="#e0e0e0")
        self.e_notes.pack(fill="x")
        ctk.CTkButton(frm, text="确定", font=F(12), height=34,
                      command=self._ok).pack(pady=(10, 0))
        if skill:
            self.e_name.insert(0, skill.get("name",""))
            self.e_cat.insert(0, skill.get("category",""))
            lvs = ["1 入门","2 基础","3 熟练","4 进阶","5 精通"]
            self.e_level.set(lvs[min(skill.get("level",1)-1, 4)])
            self.e_notes.insert("1.0", skill.get("notes",""))

    def _ok(self):
        try: level = int(self.e_level.get()[0])
        except: level = 1
        self.result = {
            "name":     self.e_name.get().strip(),
            "category": self.e_cat.get().strip() or "其他",
            "level":    level,
            "notes":    self.e_notes.get("1.0","end-1c").strip(),
        }
        self.destroy()


class SkillTreePage(ctk.CTkScrollableFrame):
    LEVELS = ["入门","基础","熟练","进阶","精通"]
    LCLRS  = [C_RED, C_ORANGE, "#eab308", C_GREEN, C_BLUE]

    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app; self.app.cfg.setdefault("skills", []); self.refresh()

    def refresh(self):
        for w in self.winfo_children(): w.destroy()
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(4, 8))
        ctk.CTkLabel(hdr, text="🌱  技能树", font=F(16, True), text_color="#222").pack(side="left")
        ctk.CTkButton(hdr, text="＋ 新增技能", font=F(11), height=30, width=90,
                      fg_color=C_BLUE, hover_color="#1d4ed8", text_color="white",
                      corner_radius=8, command=self._add).pack(side="right")
        # ⑨ 视图切换按钮
        view_mode = getattr(self, "_view_mode", "list")
        toggle_text = "📊 图谱视图" if view_mode == "list" else "📋 列表视图"
        ctk.CTkButton(hdr, text=toggle_text, font=F(11), height=30, width=96,
                      fg_color="#f0f4ff", text_color=C_BLUE, corner_radius=8,
                      command=self._toggle_view).pack(side="right", padx=6)

        skills = self.app.cfg.get("skills", [])
        if not skills:
            ctk.CTkLabel(self, text="还没有技能记录，点击「新增技能」开始", font=F(12),
                         text_color="#ccc").pack(pady=60)
            return
        if view_mode == "grid":
            self._render_grid(skills)
        else:
            self._render_list(skills)

    def _toggle_view(self):
        """⑨ 在列表视图和图谱视图之间切换"""
        self._view_mode = "grid" if getattr(self, "_view_mode", "list") == "list" else "list"
        self.refresh()

    def _render_list(self, skills):
        """详细列表视图（原有布局）"""
        cats: dict = {}
        for i, s in enumerate(skills):
            cats.setdefault(s.get("category", "其他"), []).append((i, s))
        for cat, items in cats.items():
            sh = ctk.CTkFrame(self, fg_color="transparent")
            sh.pack(fill="x", pady=(10, 4))
            ctk.CTkLabel(sh, text=cat, font=F(13, True), text_color="#333").pack(side="left")
            ctk.CTkLabel(sh, text=f"  {len(items)} 项", font=F(10), text_color="#bbb").pack(side="left")
            for idx, sk in items:
                lv = sk.get("level", 1)
                clr = self.LCLRS[min(lv-1, 4)]
                lvn = self.LEVELS[min(lv-1, 4)]
                card = ctk.CTkFrame(self, fg_color="white", corner_radius=10,
                                    border_width=1, border_color="#e8e8e8")
                card.pack(fill="x", pady=3)
                inner = ctk.CTkFrame(card, fg_color="transparent")
                inner.pack(fill="x", padx=14, pady=10)
                lc = ctk.CTkFrame(inner, fg_color="transparent")
                lc.pack(side="left", fill="x", expand=True)
                nr = ctk.CTkFrame(lc, fg_color="transparent")
                nr.pack(anchor="w", fill="x")
                ctk.CTkLabel(nr, text=sk.get("name", ""), font=F(13, True),
                             text_color="#222").pack(side="left")
                ctk.CTkLabel(nr, text=f"  {lvn}", font=F(10, True),
                             fg_color=clr, text_color="white",
                             corner_radius=4).pack(side="left", padx=6)
                sr = ctk.CTkFrame(lc, fg_color="transparent")
                sr.pack(anchor="w", pady=(4, 0))
                for s in range(5):
                    ctk.CTkLabel(sr, text="★" if s < lv else "☆", font=F(15),
                                 text_color=clr if s < lv else "#ddd").pack(side="left")
                if sk.get("notes"):
                    ctk.CTkLabel(lc, text=sk["notes"][:60], font=F(10),
                                 text_color="#aaa", anchor="w").pack(anchor="w", pady=(2, 0))
                rc = ctk.CTkFrame(inner, fg_color="transparent")
                rc.pack(side="right", padx=(12, 0))
                if sk.get("updated"):
                    ctk.CTkLabel(rc, text=sk["updated"], font=F(9),
                                 text_color="#ccc").pack(anchor="e", pady=(0, 4))
                br = ctk.CTkFrame(rc, fg_color="transparent")
                br.pack()
                ctk.CTkButton(br, text="编辑", font=F(10), width=42, height=24,
                              fg_color="#f0f0f0", text_color="#555", corner_radius=6,
                              command=lambda i=idx: self._edit(i)).pack(side="left", padx=2)
                ctk.CTkButton(br, text="删除", font=F(10), width=42, height=24,
                              fg_color="#fdecea", text_color=C_RED, corner_radius=6,
                              command=lambda i=idx: self._delete(i)).pack(side="left")

    def _render_grid(self, skills):
        """⑨ 图谱视图：按分类网格展示彩色技能卡片（4列）"""
        COLS = 4
        cats: dict = {}
        for s in skills:
            cats.setdefault(s.get("category", "其他"), []).append(s)
        for cat, items in cats.items():
            sh = ctk.CTkFrame(self, fg_color="transparent")
            sh.pack(fill="x", pady=(10, 4))
            ctk.CTkLabel(sh, text=cat, font=F(13, True), text_color="#333").pack(side="left")
            ctk.CTkLabel(sh, text=f"  {len(items)} 项", font=F(10), text_color="#bbb").pack(side="left")
            row_frame = None
            for i, sk in enumerate(items):
                if i % COLS == 0:
                    row_frame = ctk.CTkFrame(self, fg_color="transparent")
                    row_frame.pack(fill="x", pady=2)
                lv  = sk.get("level", 1)
                clr = self.LCLRS[min(lv-1, 4)]
                lvn = self.LEVELS[min(lv-1, 4)]
                card = ctk.CTkFrame(row_frame, fg_color=clr, corner_radius=12,
                                    width=148, height=96)
                card.pack(side="left", padx=4, pady=2)
                card.pack_propagate(False)
                ctk.CTkLabel(card, text=sk.get("name", ""), font=F(13, True),
                             text_color="white", wraplength=130).pack(pady=(14, 2), padx=4)
                stars = "★" * lv + "☆" * (5 - lv)
                ctk.CTkLabel(card, text=stars, font=F(12),
                             text_color="white").pack()
                ctk.CTkLabel(card, text=lvn, font=F(9),
                             text_color="white").pack(pady=(0, 10))

    def _add(self):
        dlg = _SkillDialog(self, "新增技能"); self.wait_window(dlg)
        if dlg.result and dlg.result["name"]:
            dlg.result["updated"] = today_s()
            self.app.cfg["skills"].append(dlg.result)
            save_json(CFG_FILE, self.app.cfg); self.refresh()

    def _edit(self, idx):
        dlg = _SkillDialog(self, "编辑技能", self.app.cfg["skills"][idx])
        self.wait_window(dlg)
        if dlg.result:
            dlg.result["updated"] = today_s()
            self.app.cfg["skills"][idx] = dlg.result
            save_json(CFG_FILE, self.app.cfg); self.refresh()

    def _delete(self, idx):
        name = self.app.cfg["skills"][idx].get("name","")
        if messagebox.askyesno("确认删除", f"删除技能「{name}」？"):
            del self.app.cfg["skills"][idx]
            save_json(CFG_FILE, self.app.cfg); self.refresh()


# ══════════════════════════════════════════════════════════════
# 第二大脑 - 人生愿景
# ══════════════════════════════════════════════════════════════

class _VisionDialog(ctk.CTkToplevel):
    def __init__(self, parent, title, goal=None):
        super().__init__(parent)
        self.title(title); self.geometry("500x480")
        self.resizable(False, True); self.grab_set(); self.result = None
        frm = ctk.CTkScrollableFrame(self, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=20, pady=16)
        ctk.CTkLabel(frm, text="目标标题", font=F(12), anchor="w").pack(anchor="w")
        self.e_title = ctk.CTkEntry(frm, font=F(12), height=32)
        self.e_title.pack(fill="x", pady=(2, 8))
        r1 = ctk.CTkFrame(frm, fg_color="transparent")
        r1.pack(fill="x", pady=(0,8))
        ctk.CTkLabel(r1, text="时间维度", font=F(12), width=70, anchor="w").pack(side="left")
        self.e_horizon = ctk.CTkComboBox(r1, font=F(12), height=30, width=120,
                                          values=["近期目标","中期目标","长期目标"])
        self.e_horizon.pack(side="left", padx=4)
        ctk.CTkLabel(r1, text="  状态", font=F(12), width=50, anchor="w").pack(side="left")
        self.e_status = ctk.CTkComboBox(r1, font=F(12), height=30, width=90,
                                         values=["进行中","完成","放弃"])
        self.e_status.pack(side="left", padx=4)
        r2 = ctk.CTkFrame(frm, fg_color="transparent")
        r2.pack(fill="x", pady=(0,8))
        ctk.CTkLabel(r2, text="目标时间", font=F(12), width=70, anchor="w").pack(side="left")
        self.e_deadline = ctk.CTkEntry(r2, font=F(12), height=30, width=130,
                                        placeholder_text="2025-06-01")
        self.e_deadline.pack(side="left", padx=(4,16))
        ctk.CTkLabel(r2, text="进度%", font=F(12), width=50, anchor="w").pack(side="left")
        self.e_progress = ctk.CTkEntry(r2, font=F(12), height=30, width=70,
                                        placeholder_text="0-100")
        self.e_progress.pack(side="left", padx=4)
        ctk.CTkLabel(frm, text="关键行动（每行一条）", font=F(12), anchor="w").pack(anchor="w", pady=(4,2))
        self.e_actions = ctk.CTkTextbox(frm, font=F(12), height=130,
                                         border_width=1, border_color="#e0e0e0")
        self.e_actions.pack(fill="x", pady=(0,8))
        ctk.CTkButton(frm, text="确定", font=F(12), height=34,
                      command=self._ok).pack(pady=(4,0))
        if goal:
            self.e_title.insert(0, goal.get("title",""))
            self.e_horizon.set(goal.get("horizon","近期目标"))
            self.e_status.set(goal.get("status","进行中"))
            self.e_deadline.insert(0, goal.get("deadline",""))
            self.e_progress.insert(0, str(goal.get("progress",0)))
            acts = goal.get("actions","")
            if isinstance(acts, list): acts = "\n".join(acts)
            self.e_actions.insert("1.0", acts)

    def _ok(self):
        try: prog = max(0, min(100, int(self.e_progress.get() or 0)))
        except: prog = 0
        acts_raw = self.e_actions.get("1.0","end-1c").strip()
        self.result = {
            "title":    self.e_title.get().strip(),
            "horizon":  self.e_horizon.get(),
            "status":   self.e_status.get(),
            "deadline": self.e_deadline.get().strip(),
            "progress": prog,
            "actions":  [a.strip() for a in acts_raw.split("\n") if a.strip()],
        }
        self.destroy()


class VisionPage(ctk.CTkScrollableFrame):
    HORIZONS = [
        ("近期目标", "~3个月", C_BLUE),
        ("中期目标", "~1年",   C_GREEN),
        ("长期目标", "3年+",   C_PURPLE),
    ]

    def __init__(self, parent, app, **kw):
        super().__init__(parent, fg_color="#f5f6fa", **kw)
        self.app = app; self.app.cfg.setdefault("vision", []); self.refresh()

    def refresh(self):
        for w in self.winfo_children(): w.destroy()
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(4,8))
        ctk.CTkLabel(hdr, text="🌟  人生愿景", font=F(16, True), text_color="#222").pack(side="left")
        ctk.CTkButton(hdr, text="＋ 新增目标", font=F(11), height=30, width=90,
                      fg_color=C_BLUE, hover_color="#1d4ed8", text_color="white",
                      corner_radius=8, command=self._add).pack(side="right")
        goals = self.app.cfg.get("vision", [])
        for hkey, hdesc, clr in self.HORIZONS:
            group = [(i,g) for i,g in enumerate(goals) if g.get("horizon")==hkey]
            sh = ctk.CTkFrame(self, fg_color="transparent")
            sh.pack(fill="x", pady=(10,4))
            ctk.CTkFrame(sh, fg_color=clr, width=4, height=18,
                         corner_radius=2).pack(side="left", padx=(0,8))
            ctk.CTkLabel(sh, text=hkey, font=F(13, True), text_color=clr).pack(side="left")
            ctk.CTkLabel(sh, text=f"  {hdesc}  ·  {len(group)} 个",
                         font=F(10), text_color="#bbb").pack(side="left")
            if not group:
                ctk.CTkLabel(self, text="暂无目标，点击「新增目标」", font=F(10),
                             text_color="#ddd").pack(anchor="w", padx=20, pady=2)
                continue
            for idx, g in group:
                prog = g.get("progress", 0)
                card = ctk.CTkFrame(self, fg_color="white", corner_radius=10,
                                    border_width=1, border_color="#e8e8e8")
                card.pack(fill="x", pady=4)
                ctk.CTkFrame(card, fg_color=clr, height=4, corner_radius=0).pack(fill="x")
                inner = ctk.CTkFrame(card, fg_color="transparent")
                inner.pack(fill="x", padx=16, pady=10)
                tr = ctk.CTkFrame(inner, fg_color="transparent")
                tr.pack(fill="x")
                ctk.CTkLabel(tr, text=g.get("title",""), font=F(14, True),
                             text_color="#1a1a1a", anchor="w").pack(side="left", fill="x", expand=True)
                sbg = {"完成": C_GREEN, "放弃":"#999", "进行中": clr}.get(g.get("status","进行中"), clr)
                ctk.CTkLabel(tr, text=g.get("status","进行中"), font=F(10, True),
                             fg_color=sbg, text_color="white",
                             corner_radius=4).pack(side="right", padx=4)
                if g.get("deadline"):
                    ctk.CTkLabel(inner, text=f"目标时间：{g['deadline']}",
                                 font=F(10), text_color="#aaa", anchor="w").pack(anchor="w", pady=(4,2))
                pr = ctk.CTkFrame(inner, fg_color="transparent")
                pr.pack(fill="x", pady=(4,4))
                pb = ctk.CTkProgressBar(pr, height=8, progress_color=clr, fg_color="#e8e8e8")
                pb.pack(side="left", fill="x", expand=True); pb.set(prog/100)
                ctk.CTkLabel(pr, text=f"  {prog}%", font=F(11, True),
                             text_color=clr, width=46).pack(side="left")
                acts = g.get("actions", [])
                if acts:
                    af = ctk.CTkFrame(inner, fg_color="#f8f9fa", corner_radius=6)
                    af.pack(fill="x", pady=(4,0))
                    for a in (acts if isinstance(acts, list) else acts.split("\n"))[:3]:
                        if a.strip():
                            ctk.CTkLabel(af, text=f"  · {a.strip()}", font=F(10),
                                         text_color="#555", anchor="w").pack(anchor="w", padx=8, pady=1)
                br = ctk.CTkFrame(inner, fg_color="transparent")
                br.pack(anchor="e", pady=(6,0))
                ctk.CTkButton(br, text="编辑", font=F(10), width=48, height=26,
                              fg_color="#f0f0f0", text_color="#555", corner_radius=6,
                              command=lambda i=idx: self._edit(i)).pack(side="left", padx=2)
                ctk.CTkButton(br, text="删除", font=F(10), width=48, height=26,
                              fg_color="#fdecea", text_color=C_RED, corner_radius=6,
                              command=lambda i=idx: self._delete(i)).pack(side="left")

    def _add(self):
        dlg = _VisionDialog(self, "新增目标"); self.wait_window(dlg)
        if dlg.result and dlg.result["title"]:
            dlg.result.setdefault("_uid", uuid.uuid4().hex[:8])  # 稳定唯一ID
            self.app.cfg["vision"].append(dlg.result)
            save_json(CFG_FILE, self.app.cfg); self.refresh()

    def _edit(self, idx):
        dlg = _VisionDialog(self, "编辑目标", self.app.cfg["vision"][idx])
        self.wait_window(dlg)
        if dlg.result:
            self.app.cfg["vision"][idx] = dlg.result
            save_json(CFG_FILE, self.app.cfg); self.refresh()

    def _delete(self, idx):
        title = self.app.cfg["vision"][idx].get("title","")
        if messagebox.askyesno("确认删除", f"删除目标「{title}」？"):
            del self.app.cfg["vision"][idx]
            save_json(CFG_FILE, self.app.cfg); self.refresh()


# ══════════════════════════════════════════════════════════════
# 主应用
# ══════════════════════════════════════════════════════════════

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("学习复盘系统 v2")
        self.geometry("1060x700")
        self.minsize(860, 580)

        auto_backup_logs()            # 每天首次启动自动备份日志
        self.logs = load_logs()
        self.cfg  = load_json(CFG_FILE, DEFAULT_CFG)
        # _uid 迁移：为没有 _uid 的历史目标补充稳定唯一 ID
        _changed = False
        for g in self.cfg.get("vision", []):
            if "_uid" not in g:
                g["_uid"] = uuid.uuid4().hex[:8]
                _changed = True
        if _changed:
            save_json(CFG_FILE, self.cfg)

        # ⑥ 暗色主题：读配置后设置（替代顶部硬编码 light）
        ctk.set_appearance_mode(self.cfg.get("theme", "light"))

        # ⑤ 番茄钟全局状态（跨页面不丢失）
        self._pomo_state = {"remaining": 25 * 60, "running": False,
                            "mode": "work", "count": 0}
        # 补录目标日期（ReviewPage 使用）
        self._review_date = today_s()

        # ⑩ 未保存脏标记（当前页是否有未保存内容）
        self._dirty = False

        self._build()

        # ② 窗口位置/大小记忆：恢复上次几何信息
        win_geo = self.cfg.get("_window", {}).get("geometry", "")
        if win_geo:
            try: self.geometry(win_geo)
            except Exception: pass
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # ⑨ 系统托盘 + 定时复盘提醒
        self._tray_icon = None
        self._start_tray()
        self._schedule_reminder()

    def _build(self):
        # ── 顶部栏 ────────────────────────────────────────
        top = ctk.CTkFrame(self, fg_color="#0f172a", height=56, corner_radius=0)
        top.pack(fill="x")
        top.pack_propagate(False)
        ctk.CTkLabel(top, text="📋  学习复盘系统",
                     font=F(17, True), text_color="white").pack(side="left", padx=20)
        # 右侧：日期 + 连续打卡火焰徽章 + ⑥ 暗色主题切换
        streak_n = calc_streak(self.logs)
        ctk.CTkLabel(top, text=f"📅  {today_s()}  {weekday_s()}",
                     font=F(11), text_color="#64748b").pack(side="right", padx=16)
        streak_badge = ctk.CTkFrame(top, fg_color="#431407", corner_radius=8)
        streak_badge.pack(side="right", pady=12, padx=4)
        ctk.CTkLabel(streak_badge, text=f"🔥 {streak_n} 天连续",
                     font=F(11, True), text_color="#fbbf24").pack(padx=10, pady=4)
        # ⑥ 主题切换按钮
        theme_icon = "🌙" if self.cfg.get("theme", "light") == "light" else "☀️"
        self._theme_btn = ctk.CTkButton(
            top, text=theme_icon, font=F(15), width=36, height=36,
            fg_color="transparent", hover_color="#334155",
            text_color="white", corner_radius=8,
            command=self._toggle_theme)
        self._theme_btn.pack(side="right", padx=2)

        # ── 主体 ──────────────────────────────────────────
        body = ctk.CTkFrame(self, fg_color="#f5f6fa", corner_radius=0)
        body.pack(fill="both", expand=True)

        # 左侧导航（深色，外层固定宽度，内层可滚动）
        nav_outer = ctk.CTkFrame(body, fg_color="#1e293b", width=200,
                                 corner_radius=0, border_width=0)
        nav_outer.pack(side="left", fill="y")
        nav_outer.pack_propagate(False)
        nav = ctk.CTkScrollableFrame(nav_outer, fg_color="transparent",
                                     corner_radius=0,
                                     scrollbar_button_color="#334155",
                                     scrollbar_button_hover_color="#475569")
        nav.pack(fill="both", expand=True)
        # 修复快速滚动花屏：设置滚动步进并关闭 Canvas 高亮边框
        try:
            _nc = nav._parent_canvas
            _nc.configure(yscrollincrement=20, highlightthickness=0, bd=0)
        except Exception:
            pass

        # 阶段切换器（点击即切换）
        ctk.CTkLabel(nav, text="学习阶段  点击切换", font=F(9),
                     text_color="#64748b").pack(anchor="w", padx=14, pady=(16, 2))
        self._phase_box = ctk.CTkFrame(nav, fg_color="transparent")
        self._phase_box.pack(fill="x", padx=8, pady=(0, 8))
        self._refresh_phase_box()

        # 近期目标（人生愿景联动）
        ctk.CTkLabel(nav, text="近期目标", font=F(9),
                     text_color="#64748b").pack(anchor="w", padx=14, pady=(8, 2))
        self._vision_box = ctk.CTkFrame(nav, fg_color="transparent")
        self._vision_box.pack(fill="x", padx=8, pady=(0, 8))
        self._refresh_vision_box()

        # 统计（深色迷你卡片）
        ctk.CTkLabel(nav, text="学习统计", font=F(9), text_color="#64748b").pack(
            anchor="w", padx=14, pady=(4, 2))
        sf = ctk.CTkFrame(nav, fg_color="#0f172a", corner_radius=8)
        sf.pack(fill="x", padx=8, pady=(0, 12))
        for label, val, clr in [("累计", f"{len(self.logs)} 天", "#60a5fa"),
                                 ("连续", f"{calc_streak(self.logs)} 天", "#fbbf24")]:
            r = ctk.CTkFrame(sf, fg_color="transparent")
            r.pack(fill="x", padx=8, pady=4)
            ctk.CTkLabel(r, text=label, font=F(10), text_color="#64748b").pack(side="left")
            ctk.CTkLabel(r, text=val, font=F(10, True),
                         text_color=clr).pack(side="right")

        # 导航按钮
        self._content = ctk.CTkFrame(body, fg_color="#f5f6fa", corner_radius=0)
        self._content.pack(side="left", fill="both", expand=True, padx=8, pady=8)

        self._pages = {}
        # ("__sep__", "分组名") 插入分区标题，其余为 (label, key)
        nav_items = [
            ("__sep__", "复  盘"),
            ("✏  今日复盘",  "review"),
            ("📅  历史记录",  "history"),
            ("📆  复盘日历",  "calendar"),
            ("💡  KISS复盘",  "kiss"),
            ("📋  本周周报",  "weekly"),
            ("__sep__", "数  据"),
            ("📊  数据统计",  "stats"),
            ("📈  效率分析",  "efficiency"),
            ("__sep__", "学  习"),
            ("📦  资源目录",  "resources"),
            ("📖  学习路线",  "plan"),
            ("__sep__", "工  具"),
            ("🔍  全局搜索",  "search"),
            ("__sep__", "第二大脑"),
            ("📒  知识库",    "knowledge"),
            ("📚  书架",      "bookshelf"),
            ("🌱  技能树",    "skills"),
            ("🌟  人生愿景",  "vision"),
        ]
        self._nav_btns = {}
        for label, key in nav_items:
            if label == "__sep__":
                ctk.CTkFrame(nav, fg_color="#334155", height=1,
                             corner_radius=0).pack(fill="x", padx=10, pady=(12, 2))
                ctk.CTkLabel(nav, text=key, font=F(9, True),
                             text_color="#64748b", anchor="w").pack(
                                 anchor="w", padx=14, pady=(0, 3))
                continue
            btn = ctk.CTkButton(nav, text=label, font=F(12), height=36,
                                anchor="w", corner_radius=8,
                                fg_color="transparent", text_color="#94a3b8",
                                hover_color="#334155",
                                command=lambda k=key: self._show(k))
            btn.pack(fill="x", padx=6, pady=1)
            self._nav_btns[key] = btn

        self._show("review")
        # ③ Ctrl+S 全局保存快捷键
        self.bind_all("<Control-s>", self._global_save)

    # ── 阶段切换器 ────────────────────────────────────────────
    def _refresh_phase_box(self):
        """重绘左侧阶段列表，高亮当前进行中阶段"""
        for w in self._phase_box.winfo_children():
            w.destroy()
        for i, p in enumerate(self.cfg.get("phases", [])):
            status = p.get("status", "待开始")
            clr    = p.get("color", C_BLUE)
            # 提取简短名称（"Phase 0：毕设冲刺" → "毕设冲刺"）
            raw = p.get("name", f"阶段{i}")
            short = raw.split("：", 1)[-1] if "：" in raw else raw
            num   = raw.split("：", 1)[0].strip()  # "Phase 0"

            if status == "进行中":
                bg, tc, prefix = clr,       "white",   "▶ "
            elif status == "已完成":
                bg, tc, prefix = "#14532d",  "#4ade80", "✓ "
            else:
                bg, tc, prefix = "#334155",  "#64748b", "  "

            ctk.CTkButton(
                self._phase_box,
                text=f"{prefix}{short}",
                font=F(10, status == "进行中"),
                height=30, corner_radius=6, anchor="w",
                fg_color=bg, hover_color=clr,
                text_color=tc,
                command=lambda idx=i: self._switch_phase(idx)
            ).pack(fill="x", pady=1)

    def _refresh_vision_box(self):
        """重绘左侧近期目标进度卡片"""
        for w in self._vision_box.winfo_children():
            w.destroy()
        goals = self.cfg.get("vision", [])
        active = [g for g in goals
                  if g.get("status") == "进行中" and g.get("horizon") == "近期目标"]
        if not active:
            ctk.CTkLabel(self._vision_box, text="暂无近期目标",
                         font=F(9), text_color="#475569").pack(anchor="w", padx=4)
            return
        for g in active[:2]:   # 最多显示 2 个
            gf = ctk.CTkFrame(self._vision_box, fg_color="#172554", corner_radius=8)
            gf.pack(fill="x", pady=2)
            ctk.CTkLabel(gf, text=g.get("title",""), font=F(10, True),
                         text_color="#93c5fd", wraplength=154,
                         justify="left").pack(anchor="w", padx=8, pady=(7, 2))
            prog = g.get("progress", 0)
            pb = ctk.CTkProgressBar(gf, height=5, progress_color="#3b82f6",
                                    fg_color="#1e3a5f")
            pb.pack(fill="x", padx=8, pady=(0, 2)); pb.set(prog / 100)
            ctk.CTkLabel(gf, text=f"{prog}%  {g.get('deadline','')}",
                         font=F(9), text_color="#64748b").pack(
                             anchor="e", padx=8, pady=(0, 6))

    def _switch_phase(self, idx):
        """切换进行中阶段，并刷新复盘页"""
        for i, p in enumerate(self.cfg["phases"]):
            if i == idx:
                p["status"] = "进行中"
            elif p.get("status") == "进行中":
                p["status"] = "待开始"   # 只把旧的"进行中"改回待开始
        save_json(CFG_FILE, self.cfg)
        self._refresh_phase_box()
        # 强制重建复盘页
        if "review" in self._pages:
            self._pages["review"].destroy()
            del self._pages["review"]
        self._show("review")

    def _show(self, key):
        # ⑩ 切页前检查 ReviewPage 是否有未保存内容
        if key != "review" and getattr(self, "_cur_key", None) == "review":
            rp = self._pages.get("review")
            if rp is not None and getattr(rp, "_dirty", False):
                ans = messagebox.askyesnocancel(
                    "未保存内容",
                    "今日复盘有未保存的内容，是否先保存再离开？\n"
                    "  是 → 自动保存后跳转\n"
                    "  否 → 不保存直接跳转\n"
                    "  取消 → 留在当前页")
                if ans is None:        # 取消
                    return
                if ans:                # 是 → 自动保存
                    try: rp._save_all()
                    except Exception: pass

        self._cur_key = key               # ③ 记录当前页，供 Ctrl+S 使用
        # 每次切页时刷新近期目标卡片
        if hasattr(self, "_vision_box"):
            self._refresh_vision_box()
        for w in self._content.winfo_children():
            w.pack_forget()

        for k, btn in self._nav_btns.items():
            if k == key:
                btn.configure(fg_color="#2563eb", text_color="white")
            else:
                btn.configure(fg_color="transparent", text_color="#94a3b8")

        # 数据展示页：每次切换销毁重建，确保显示最新记录
        if key in {"history", "stats", "weekly", "search", "efficiency"} and key in self._pages:
            self._pages[key].destroy()
            del self._pages[key]

        # 今日复盘：阶段变更时重建，板块随之切换
        if key == "review" and key in self._pages:
            phases = self.cfg.get("phases", [])
            cur_idx = next((i for i, p in enumerate(phases)
                            if p.get("status") == "进行中"), 0)
            if getattr(self, "_last_review_phase", None) != cur_idx:
                self._pages[key].destroy()
                del self._pages[key]
        if key == "review":
            phases = self.cfg.get("phases", [])
            self._last_review_phase = next(
                (i for i, p in enumerate(phases)
                 if p.get("status") == "进行中"), 0)

        if key not in self._pages:
            cls = {"review":    ReviewPage,   "history":   HistoryPage,
                   "stats":     StatsPage,    "weekly":    WeeklyPage,
                   "calendar":  CalendarPage, "kiss":      KISSPage,
                   "resources": ResourcePage, "plan":      PlanPage,
                   "knowledge": KnowledgePage,"bookshelf": BookshelfPage,
                   "skills":    SkillTreePage,"vision":    VisionPage,
                   "search":    SearchPage,   "efficiency":EfficiencyPage}[key]
            self._pages[key] = cls(self._content, self)

        # 日历单独处理：保留月份状态，只刷新格子
        if key == "calendar":
            self._pages[key]._render()

        self._pages[key].pack(fill="both", expand=True)


    def _force_review_rebuild(self):
        """强制销毁并重建 ReviewPage（切换补录日期后调用）"""
        if "review" in self._pages:
            self._pages["review"].destroy()
            del self._pages["review"]
        self._show("review")

    def _toggle_theme(self):
        """⑥ 亮色 / 暗色主题切换"""
        cur = self.cfg.get("theme", "light")
        new = "dark" if cur == "light" else "light"
        self.cfg["theme"] = new
        save_json(CFG_FILE, self.cfg)
        ctk.set_appearance_mode(new)
        self._theme_btn.configure(text="☀️" if new == "dark" else "🌙")

    def _on_close(self):
        """② 关闭前保存窗口大小/位置；⑨ 有托盘时最小化到托盘而非直接退出"""
        try:
            self.cfg.setdefault("_window", {})["geometry"] = self.geometry()
            save_json(CFG_FILE, self.cfg)
        except Exception:
            pass
        if self._tray_icon is not None:
            self.withdraw()   # ⑨ 隐藏窗口，图标留在托盘
        else:
            self.destroy()

    def _global_save(self, event=None):
        """③ Ctrl+S：保存当前页所有内容"""
        key = getattr(self, "_cur_key", "review")
        page = self._pages.get(key)
        if page is None:
            return
        saved = False
        # 依次尝试 _save_all（ReviewPage 汇总保存）→ _save（单页保存）
        for attr in ("_save_all", "_save"):
            if hasattr(page, attr):
                try:
                    getattr(page, attr)()
                    saved = True
                    break
                except Exception:
                    pass
        if saved:
            orig = self.title().replace("✅ 已保存  ", "")
            self.title(f"✅ 已保存  {orig}")
            self.after(1500, lambda: self.title(orig))

    def _nav_to_history(self, ds: str):
        """④ 从日历跳转到历史页并自动定位到指定日期"""
        self._hist_target = ds
        self._show("history")

    # ── ⑨ 系统托盘相关 ──────────────────────────────────────

    def _start_tray(self):
        """创建系统托盘图标（需 pystray + Pillow）"""
        if not _TRAY_OK:
            return
        try:
            # 生成 64×64 蓝底白字图标
            img = _PILImage.new("RGBA", (64, 64), (37, 99, 235, 255))
            draw = _PILDraw.Draw(img)
            draw.rectangle([4, 4, 59, 59], outline=(255, 255, 255, 180), width=2)
            draw.text((14, 14), "复", fill="white")
            draw.text((32, 34), "盘", fill="white")

            menu = pystray.Menu(
                pystray.MenuItem("打开主界面", self._show_window, default=True),
                pystray.MenuItem("今日复盘提醒", lambda icon, item: self.after(0, self._reminder_now)),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("退出程序", lambda icon, item: self.after(0, self._quit_app)),
            )
            self._tray_icon = pystray.Icon("学习复盘", img, "学习复盘系统", menu)
            import threading
            threading.Thread(target=self._tray_icon.run, daemon=True).start()
        except Exception:
            self._tray_icon = None   # 静默降级

    def _show_window(self, icon=None, item=None):
        """从托盘恢复主窗口到前台"""
        self.after(0, lambda: (self.deiconify(), self.lift(), self.focus_force()))

    def _quit_app(self):
        """彻底退出程序（含托盘图标清理）"""
        if self._tray_icon is not None:
            try: self._tray_icon.stop()
            except Exception: pass
        self.destroy()

    def _reminder_now(self):
        """手动（或托盘菜单）触发复盘提醒"""
        today = today_s()
        rec = self.logs.get(today, {})
        if rec.get("saved_at"):
            # 已复盘：只弹提示，不打扰
            self._show_window()
            messagebox.showinfo("复盘状态", f"✅ 今日（{today}）复盘已在 {rec['saved_at']} 完成！",
                                parent=self)
            return
        # 未复盘：询问是否跳转
        self._show_window()
        self.after(200, lambda: self._ask_goto_review(today))

    def _ask_goto_review(self, today: str):
        ans = messagebox.askyesno(
            "复盘提醒",
            f"⏰ 今日（{today}）还没有完成复盘！\n\n是否现在前往填写？",
            parent=self)
        if ans:
            self._show("review")

    # ── ⑨ 定时检查 ──────────────────────────────────────────

    def _schedule_reminder(self):
        """每 60 秒检查一次，21:00 后未复盘自动弹提醒（每天仅一次）"""
        self._check_reminder()
        self.after(60_000, self._schedule_reminder)

    def _check_reminder(self):
        remind_h = int(self.cfg.get("remind_hour", 21))
        now = datetime.now()
        if now.hour < remind_h:
            return
        today = today_s()
        # 每天只提醒一次
        if getattr(self, "_reminded_date", None) == today:
            return
        rec = self.logs.get(today, {})
        if rec.get("saved_at"):   # 已保存过，不打扰
            self._reminded_date = today
            return
        self._reminded_date = today
        # 优先用托盘气泡通知（Windows 10+）
        if self._tray_icon is not None:
            try:
                self._tray_icon.notify(
                    f"今日复盘未完成",
                    f"已到 {remind_h}:00，点击托盘图标打开复盘系统 📋")
                return
            except Exception:
                pass
        # 降级：主窗口弹框（只在窗口可见时）
        if self.winfo_viewable():
            self.after(0, lambda: self._ask_goto_review(today))


# ══════════════════════════════════════════════════════════════
# 启动
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    app = App()
    app.mainloop()
