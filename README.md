# 📋 学习复盘系统

> 一个专为自律学习者设计的个人成长追踪工具，帮助你记录每天的学习过程、分析效率规律、管理长期目标。

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/GUI-CustomTkinter-2563eb)
![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey?logo=windows)
![License](https://img.shields.io/badge/License-MIT-green)

---

## ✨ 功能亮点

| 模块 | 功能 |
|------|------|
| ✏️ **今日复盘** | 分时段记录学习内容、番茄钟计时、综合评分、每日标签 |
| 📅 **历史记录** | 查看 / 编辑任意历史日志，支持补录历史日期 |
| 📆 **复盘日历** | 热力图展示打卡记录，直观了解学习连续性 |
| 📊 **数据统计** | 时长趋势、评分分布、连续打卡天数 |
| 📈 **效率分析** | 时段效率、周天规律、学科占比饼图、时长-评分散点图 |
| 🍅 **番茄钟** | 跨页面持久计时，完成后归因到具体学科 |
| 🌟 **人生愿景** | 管理近中长期目标，与每日复盘关联追踪 |
| 📒 **知识库** | 笔记自动同步，分类沉淀学习内容 |
| 📚 **书架** | 管理在读 / 已读书单及读书笔记 |
| 🌱 **技能树** | 可视化技能成长路径 |
| 💡 **KISS复盘** | 结构化思考框架，每周提炼关键问题 |
| 📋 **周报** | 自动汇总周报，一键导出 |
| 🔍 **全局搜索** | 跨日志全文检索 |

---

## 🖥️ 界面预览

> _截图待更新_

---

## 🚀 快速开始

### 方式一：直接使用 exe（推荐）

1. 前往 [Releases](../../releases) 下载最新版 `学习复盘.exe`
2. 将 exe 放到一个**固定文件夹**（不要放桌面根目录）
3. 双击运行，数据文件会自动创建在同目录下

```
📁 你的文件夹/
├── 学习复盘.exe
├── 学习配置.json      ← 自动生成
├── 学习日志/          ← 自动生成，存放每日记录
└── 学习备份/          ← 自动生成，每日自动备份
```

### 方式二：源码运行

```bash
# 1. 克隆仓库
git clone https://github.com/你的用户名/学习复盘系统.git
cd 学习复盘系统

# 2. 安装依赖
pip install customtkinter matplotlib pystray pillow

# 3. 运行
python 学习复盘.py
```

---

## 🔨 自行打包

```bash
pip install pyinstaller

pyinstaller --onefile --windowed \
  --icon=icon.ico \
  --name=学习复盘 \
  --collect-all customtkinter \
  --collect-all matplotlib \
  --collect-all numpy \
  --collect-all pystray \
  --collect-all PIL \
  --hidden-import pystray._win32 \
  学习复盘.py
```

或直接双击项目根目录的 **`打包.bat`**（Windows）。

---

## 📦 依赖说明

| 库 | 用途 | 是否必须 |
|----|------|----------|
| `customtkinter` | 现代化 GUI 框架 | ✅ 必须 |
| `matplotlib` | 效率分析真实图表 | 可选（缺失自动降级） |
| `pystray` | 系统托盘图标 | 可选（缺失自动降级） |
| `pillow` | 托盘图标生成 | 可选（配合 pystray）|

---

## 💾 数据说明

- 所有数据以 **JSON 格式**本地存储，无云端，完全私密
- 每天首次启动自动打包备份到 `学习备份/`，保留最近 30 天
- 配置文件 `学习配置.json` 包含阶段设置、人生愿景等个性化数据

---

## ⌨️ 快捷键

| 快捷键 | 功能 |
|--------|------|
| `Ctrl + S` | 保存当前页所有内容 |
| `Ctrl + Z` | 撤销文本输入 |

---

## 📁 项目结构

```
学习复盘.py          # 主程序（单文件）
打包.bat             # Windows 一键打包脚本
icon.ico             # 应用图标
学习日志/            # 每日记录（YYYY-MM-DD.json）
学习备份/            # 自动备份（YYYY-MM-DD.zip）
学习配置.json        # 用户配置
```

---

## 🛠️ 技术栈

- **语言**：Python 3.10+
- **GUI**：CustomTkinter
- **图表**：Matplotlib (TkAgg backend)
- **打包**：PyInstaller
- **存储**：本地 JSON（原子写入，防崩溃损坏）

---

## 📄 License

MIT License · 自用 / 学习用途随意 · 欢迎 PR

---

<div align="center">
  <sub>用 Python 写的，给自己用的，顺手放上来了。</sub>
</div>
