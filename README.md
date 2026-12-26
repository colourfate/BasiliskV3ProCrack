# Basilisk V3 Pro 上位机与固件工具（v1.0）

适用：雷蛇 Basilisk V3 Pro 有线版 + 本包附带的改版固件 **v0.6-hires**。
用途：**烧写改版固件 / 恢复原厂固件 / 图形化控制面板（DPI、回报率、滚轮模式与高精度档位、灯光等）**。
本包为绿色免安装目录，**目标电脑无需安装 Python 或任何运行环境**。

> 系统要求：Windows 10 / 11 x64；**当前固件仅支持有线模式**（鼠标开关拨到 OFF，并用 USB 线连接电脑）；普通用户权限即可（不需要管理员）。

## 改版固件重点新增功能

- **无极（free-spin）滚轮高精度细分**：无极模式下滚轮不再只有整格刻度，而是按"高精度档位 RM"把每一格细分为多步，
  慢转、微调、惯性滑行都能输出中间步进，滚动更平滑细腻；滚动方向与原厂一致。
- **高精度档位 RM（1–12 可调，默认 12）**：
  - `12 / 11 / 10 / 9`：每格 12 步（最细，默认 12）；
  - `8 / 7 / 6 / 5`：每格 6 步；`4`：每格 4 步；`3`：每格 3 步；`2`：每格 2 步；
  - `1`：关闭细分，整格滚动（与原厂滚轮完全相同）。
  任何档位下每格滚动的总距离都与原厂相同（速度不变），RM 只决定细分步数；
  可在控制面板"设备"页或 `CLI.cmd rm set N` 随时切换。
- **有齿（tactile）模式与原厂一致**：每齿格仍为 1 个标准滚轮刻度（不做细分）。
- **配套控制面板 / CLI**：改版固件提供完整的设置通道，无需 Synapse 即可在控制面板（`Start_GUI.cmd`）或 `CLI.cmd` 中完成常用配置：
  设备信息（固件版本、序列号、设备模式）、DPI 与 5 档 DPI 档位、USB 回报率（125 / 500 / 1000 Hz）、滚轮模式（无极 / 有齿）、
  滚轮加速、Smart Reel、滚轮 / Logo 亮度、灯效（关闭、静态颜色、光谱循环、波浪、呼吸、反应、自定义 1×13 逐列涂色）。
- **其余行为与原厂一致**：鼠标移动 / 按键、滚轮方向、DPI 档位切换键、有齿 / 无极模式切换等均与改版前相同。

> 说明：**当前固件仅支持有线模式**——需将鼠标开关拨到 OFF 并用 USB 线连接电脑，无线（2.4G / 蓝牙）模式未适配。

## ⚠ 重要：烧写改版固件后 Razer Synapse（雷云）/ 官方更新工具不再支持本鼠标

改版固件与 Razer 原厂软件不兼容：Razer Synapse（雷云 3/4）、Razer 官方固件更新工具以及 Linux 的
openrazer 均按原厂固件访问鼠标，因此刷写改版固件后：

- **Synapse 无法识别/配置该鼠标**：设备管理器中仍正常显示为 HID 鼠标、鼠标可正常使用，但雷云显示未连接或
  无法读取/修改 DPI、灯光、按键、宏、配置文件切换等；
- **Razer 官方固件更新工具无法用于升级/修复**：请改用本工具的 `Restore_Original.cmd` 恢复原厂，或
  `Flash_Firmware.cmd` 重新烧写；
- **openrazer（Linux）等第三方原厂协议驱动同样不适用**。

替代方案：鼠标的常用设置请使用本包的**控制面板**（`Start_GUI.cmd`：DPI/档位、回报率、滚轮模式与高精度
RM 档位、滚轮/Logo 亮度与灯效）或 `CLI.cmd`。

不受影响：鼠标基本移动/按键/滚轮、鼠标上的 DPI 档位切换键（按固件原有逻辑工作）、改版固件的高精度滚轮与
RM 功能。原本需要在 Synapse 里配置的改键、宏、Chroma 联动、板载配置文件切换等，改版固件下无法通过
Synapse 配置。

**想恢复 Synapse**：运行 `Restore_Original.cmd`（或 `Restore_Original_Bootloader.cmd`）刷回原厂固件 3.00.01
即可（恢复后 Synapse 重新可用）。

## 目录内容

| 文件 | 说明 |
|---|---|
| `Start_GUI.cmd` | 启动图形控制面板（本机 Web 页面，自动用默认浏览器打开） |
| `CLI.cmd` | 命令行工具（`CLI.cmd info`、`CLI.cmd selftest` 等，见下文） |
| `Flash_Firmware.cmd` | 烧写改版固件 v0.6-hires（设备正常时；自动进 bootloader → 写入 → 重启） |
| `Flash_Firmware_Bootloader.cmd` | 同上，但用于设备**已停在 bootloader**（或无法自动进入）时：先拔插/让设备进 bootloader 再运行 |
| `Restore_Original.cmd` | 恢复原厂固件 3.00.01（设备正常时） |
| `Restore_Original_Bootloader.cmd` | 恢复原厂固件（设备已停在 bootloader 时） |
| `firmware\fw_v0.6-hires.bin` | 改版固件文件（校验值见 `SHA256SUMS.txt`） |
| `firmware\fw_original_v3.00.01.bin` | 原厂固件文件（回退用） |
| `app\` | 程序文件（含运行环境）；一般无需打开 |
| `SHA256SUMS.txt` | 文件校验值 |

## 快速开始

### 1. 启动图形控制面板

双击 **`Start_GUI.cmd`**：
- 会打开一个命令行窗口（保持打开，关闭它即退出程序），同时默认浏览器打开控制台页面
  `http://127.0.0.1:<端口>/`（仅本机可访问）。
- 页面顶部显示连接状态（固件版本、序列号、设备模式、当前 RM 档位）。
- 页面右上"退出程序"可结束程序；之后可关闭命令行窗口。

五个标签页：
- **设备**：固件版本/序列号/设备模式（只读）；**高精度档位 RM**：
  12 = 默认最细（每格 12 步）；8/7/6/5 → 每格 6 步；4 → 每格 4 步；3 → 每格 3 步；2 → 每格 2 步；
  **1 = 关闭细分（整格滚动，与原厂相同）**。任何档位下每格滚动的总距离都与原厂相同，RM 只决定细分的步数。
- **灵敏度**：当前 DPI（X/Y）；DPI 档位 1–5 档（勾选启用、单选当前档、设定每档 DPI）。
- **回报率**：125 / 500 / 1000 Hz。
- **滚轮**：模式（无极 free-spin / 有齿 tactile）、滚轮加速、Smart Reel。
- **灯光**：滚轮灯 / Logo 灯亮度；灯效（关闭、静态颜色、光谱循环、波浪、呼吸、反应、自定义 1×13 逐列涂色）。

每次写入后程序会自动回读并在状态栏显示结果。所有操作即时生效并保存在鼠标当前配置中（断电后若鼠标固件不支持持久化则恢复默认）。

> 小贴士：若开启 Windows"提高指针精确度"（鼠标加速），500Hz 与 1000Hz 下指针手感速度会有差异，
> 这是 Windows 正常行为；关闭该选项后两者灵敏度一致。

### 2. 烧写改版固件

1. **将鼠标开关拨到 OFF，并用 USB 线将鼠标连接到电脑**（有线模式）。
2. 关闭控制面板（避免占用设备）。
3. 双击 **`Flash_Firmware.cmd`**，等待显示 `FLASH OK`（约 15–25 秒，期间设备会断开并重新连接，属正常）。
4. 若提示找不到设备但 bootloader 存在（或上次烧写中断），让鼠标进入 bootloader（重新插拔/按提示），
   双击 **`Flash_Firmware_Bootloader.cmd`**。
5. 刷完后可运行 `CLI.cmd info` 或 `Start_GUI.cmd` 确认固件版本与功能正常。

烧写过程约 15–25 秒，期间设备会断开并重新连接，完成后自动恢复正常使用。烧写只写入鼠标固件，
不会改动引导程序；可随时用 `Restore_Original.cmd` 恢复原厂固件。

注意：请勿在烧写过程中拔出鼠标或关闭窗口。刷写后 **Razer Synapse / 官方更新工具不再支持本鼠标**
（原因与影响见上文"⚠ 重要"一节；需要时用 `Restore_Original.cmd` 刷回原厂即可恢复 Synapse）。

### 3. 恢复原厂固件

先将鼠标开关拨到 **OFF** 并用 USB 线连接电脑，再双击 **`Restore_Original.cmd`**（设备已停在 bootloader 时用 `Restore_Original_Bootloader.cmd`），
显示 `FLASH OK` 后设备恢复为原厂 3.00.01（原厂固件、原厂滚轮行为、Razer Synapse 可正常识别）。
恢复后本控制面板无法连接（原厂固件不支持高精度档位），属正常。

### 4. 命令行（可选）

```
CLI.cmd info                                   # 读取全部状态
CLI.cmd selftest                               # 只读自检
CLI.cmd rm set 6                               # RM 档位 1..12（12 默认；1=关闭/整格）
CLI.cmd dpi set 1600                           # 当前 DPI（X=Y）；dpi set 1600 2000 可分别设 X/Y
CLI.cmd dpi-stages set 4 400,800,1600,2400,3200
CLI.cmd poll set 500                           # 125 / 500 / 1000
CLI.cmd scroll-mode set 1                      # 0=有齿 1=无极
CLI.cmd scroll-accel set 0
CLI.cmd smart-reel set 0
CLI.cmd brightness set scroll 200              # scroll / logo，0..255
CLI.cmd effect static 255 0 0                  # none/static/spectrum/wave/reactive/breath
CLI.cmd effect wave 1
CLI.cmd effect custom "#ff0000,#cc0000,#990000,#660000,#330000,#000000,#000000,#333333,#666666,#999999,#cccccc,#ffffff,#ffffff"
```

`CLI.cmd` 与 GUI 使用同一套设备访问代码；每个写命令都会回读确认。

## 常见问题

- **提示"patched Basilisk V3 Pro firmware not found"（未找到改版固件设备）**：设备当前是原厂固件或未连接
  （请确认鼠标开关拨到 OFF 并用 USB 线连接电脑）；先烧写改版固件（`Flash_Firmware.cmd`），或检查 USB 线/接口。
- **支持无线（2.4G / 蓝牙）模式吗？** 当前改版固件**仅支持有线模式**：需用 USB 线连接电脑并将鼠标开关拨到 OFF；无线模式未适配。
- **`Flash_Firmware.cmd` 提示找不到设备**：设备可能处于 bootloader 或异常状态 → 用 `Flash_Firmware_Bootloader.cmd`
  （按其提示重新插拔/等待 60 秒）；仍不行用 `Restore_Original_Bootloader.cmd` 恢复原厂。
- **浏览器没有自动打开**：手动打开命令行窗口里打印的 `http://127.0.0.1:<端口>/` 地址；或换用 Edge/Chrome。
- **滚轮方向/手感**：改版固件方向与原厂一致；在记事本/浏览器测试。无极模式滚轮可自由滑行，有齿模式为段落感。
- **误以为"1000Hz 变慢"**：见上文 Windows 指针加速提示。
- **Synapse 打不开/找不到鼠标 / 提示未连接**：刷写改版固件后的正常现象（见上文"⚠ 重要"一节）；
  请用本控制面板配置；需要 Synapse 时运行 `Restore_Original.cmd` 刷回原厂。
- **无法识别设备/需要完全回退**：`Restore_Original.cmd` 即恢复原厂固件（Synapse 随之恢复）。

## 版本与校验

- 改版固件：`fw_v0.6-hires.bin`，158208 字节，sha256 `1e1fc781fddcede292b5903fb45bf96f6c3f46885f2a6b3e4efd5cfb4b3390a2`
- 原厂固件：`fw_original_v3.00.01.bin`，157292 字节，sha256 `cd522e8431880ff25fcc4db737c91a058f53a7d675a222e2c0a091f033cce741`
- 完整校验值见 `SHA256SUMS.txt`。
