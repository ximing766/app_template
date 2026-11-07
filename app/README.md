# UWB Responder (Android, Kotlin)

Android 手机端 app：通过经典蓝牙 SPP（RFCOMM）直接配置 SR150 Responder 并触发 PnP，
不经过 Windows COM 口转发。只管 Responder，不做 Initiator。

## 界面

- 顶部：`Scan`（扫描蓝牙）+ 状态 + `PnP`（触发配置）。
- 其余区域：PnP 交互 log（TX/RX 十六进制 + 状态）。
- 蓝牙扫描在独立弹窗 `DeviceScanDialog` 里完成，不占用主界面。

## 打开 / 编译

用 Android Studio 打开本目录（`app/`），选择 Gradle 文件同步后直接 Build。

- AGP 8.2.2 / Kotlin 1.9.22 / Gradle 8.2（`gradle-wrapper.properties` 已指向）。
- 若本机没有 `gradle-wrapper.jar`，Android Studio 会自动用自带 Gradle 构建，无需手动下载。
- minSdk 24 / targetSdk 34。

## 关于"两个 COM 口"的问题

Windows 下的"收发分在两个 COM 口"是 Windows 特有现象（incoming/outgoing 或桥接模块暴露
两个 RFCOMM 服务）。Android 用 `BluetoothSocket`（RFCOMM 单通道）连接，收发在同一个
socket 上，**不存在双口分家问题**。只需注意：

1. 桥接模块若暴露两个 SPP 服务（两个 UUID），扫描会显示两条，选**透明透传**那条
   （标准 SPP UUID `00001101-0000-1000-8000-00805F9B34FB`，代码里已写死）。
2. 桥接模块的 **UART 波特率必须是 460800** —— Android RFCOMM 根本不设波特率，
   波特率由桥接模块的 UART 端决定。

## UCI 序列来源

`UciCommands.kt` 里的命令字节序、发送顺序，以及 `0x01 + 2字节长度 + UCI帧` 的组帧方式，
均逐条抄自桌面端 `PnP/DS-TWR_Unicast_Responser.py`（`command_queue.put(...)` 的顺序与
各 `UWB_*` 常量定义）。AoA 标定表沿用桌面端的全零模板（`AOA_CALIB_USE_THEORY = False`）。

## 文件结构

```
app/
├── settings.gradle.kts / build.gradle.kts / gradle.properties
└── app/
    ├── build.gradle.kts
    └── src/main/
        ├── AndroidManifest.xml
        ├── java/com/uwb/responder/
        │   ├── MainActivity.kt          # 主界面 + 权限 + 流程编排
        │   ├── BluetoothController.kt   # RFCOMM 连接 + UCI 帧读取/解析
        │   ├── ResponderConfig.kt       # PnP 命令序列（等待 RSP + 重试 + 会话门控）
        │   ├── UciCommands.kt           # 所有 UCI 命令字节序列
        │   └── DeviceScanDialog.kt      # 蓝牙扫描弹窗
        └── res/
            ├── layout/activity_main.xml
            └── values/{strings,colors,themes}.xml
```

## 关键行为（与桌面脚本一致）

- 每条命令发送后等待 RSP（2s 超时，最多重试 3 次）。
- `RANGE_START` 之前等待 `SESSION_STATUS_NTF` 会话状态变为 `IDLE(0x03)`。
- 收到 `0x61 0x02` 会话状态通知时更新会话状态并打印。
