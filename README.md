# 急柴 ShibaKey V2

一款基于 Python + PySide6 开发的 **Windows 实时键鼠同步桌面宠物**。通过 Windows Raw Input 全局监听键盘敲击与鼠标移动/点击/滚轮，让桌面上的小柴犬或兽娘角色实时同步拍打键盘、滑动鼠标，并支持多套皮肤热切换与自定义皮肤扩展。

## 主要特性

- **全局键鼠实时联动**：采用 Win32 Raw Input 后台监听，支持全键盘按键高亮、拍打动画、无线鼠标滑动与左右键/滚轮同步反馈，不抢占前台焦点。
- **逐像素透明无边框悬浮窗**：无系统边框与阴影，支持左键自由拖拽（自动限位不掉出屏幕/任务栏）、始终置顶、鼠标穿透（双击托盘图标可一键召回并恢复拖拽）、5 档缩放（50%–150%）、3 档不透明度及开机自启。
- **丰富互动反馈**：
  - 鼠标悬停抚摸角色头部触发开心笑眼 `^ ^` 与飘心特效。
  - 高速打字自动进入「急柴冲刺」状态（`> <` 表情 + 汗滴 + 加速敲击）。
  - 可选开启按键气泡与右上角 APM / 今日按键计数角标。
  - 支持切换持鼠手方向（右手控鼠 / 左手控鼠，键盘与鼠标垫自动镜像）。
- **8 套内置皮肤 + 外部热加载**：支持将自定义皮肤放入 `skins/<皮肤名>/skin.json`，在托盘菜单中一键刷新生效。

## 内置皮肤一览

| 类型 | 皮肤 ID | 显示名称 |
| --- | --- | --- |
| 经典柴犬（短爪拍打） | `classic_red` | 经典三角巾柴 · 赤柴 |
| 经典柴犬（短爪拍打） | `classic_black` | 经典三角巾柴 · 黑柴 |
| 经典柴犬（短爪拍打） | `classic_white` | 经典三角巾柴 · 白柴 |
| 节日限定（圣诞外设主题） | `christmas_shiba` | 经典黄柴 · 圣诞限定 |
| 兽娘（连贯袖臂联动） | `squirrel_maid` | 兽娘 · 松鼠娘 |
| 兽娘（连贯袖臂联动） | `raccoon_hat` | 兽娘 · 浣熊娘 |
| 兽娘（连贯袖臂联动） | `honey_bear` | 兽娘 · 熊娘 |
| 兽娘（连贯袖臂联动） | `shiba_school` | 兽娘 · 柴犬娘 |

## 快速开始

### 方式一：直接运行成品 EXE
双击 `dist/ShibaKeyV2.exe` 即可启动（右键点击角色或系统托盘图标可打开完整设置菜单）。

### 方式二：源码运行（Windows + Python 3.10+）

1. 安装依赖：
   ```bash
   pip install PySide6
   ```
2. 启动桌宠：
   ```bash
   python run.py
   ```
   或直接双击 `启动柴犬桌宠V2.bat`。

### 运行单元测试与自检
```bash
python -m unittest discover -s tests -v
python run.py --smoke-test
```

## 打包单文件 EXE

直接运行根目录下的 `build_exe.bat`，或执行：
```bash
pyinstaller --clean --noconfirm ShibaKeyV2.spec
```
生成产物位于 `dist/ShibaKeyV2.exe`。

## 自定义皮肤扩展

在程序同级的 `skins/<你的皮肤名>/` 目录中放入 `skin.json` 与对应透明 PNG 贴图，点击菜单中的 **切换皮肤 → 刷新皮肤列表** 即可加载。详细字段格式请参考 [skins/README.md](skins/README.md)。

## 目录结构

```text
shiba_pet_v2/
├── run.py                    # 主程序入口（含单实例互斥锁与 --smoke-test）
├── core/
│   ├── config.py             # 配置持久化与开机自启
│   ├── desk_layout.py        # 桌面键鼠布局与 SKIN_REGISTRY 皮肤注册表
│   ├── input_listener.py     # Win32 Raw Input 全局键鼠监听
│   ├── paths.py              # 开发态 / PyInstaller 打包态路径解析
│   ├── pet_window.py         # 透明悬浮窗与系统托盘菜单
│   ├── shiba_renderer.py     # 高 DPI 贴图与矢量键鼠/袖臂渲染器
│   └── shiba_state.py        # 动画状态机、APM 与粒子效果
├── assets/                   # 经典三色柴犬基础贴图与应用图标
├── skins/                    # 内置圣诞黄柴、4 套兽娘皮肤包与自定义皮肤说明
├── tests/                    # 单元与渲染回归测试
├── ShibaKeyV2.spec           # PyInstaller 打包配置
└── build_exe.bat             # 一键打包脚本
```
