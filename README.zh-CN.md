# NuPhy Air75 初代（V1）/ Keychron Q11 × Claude Code 键盘状态灯

[English](README.md) | 简体中文

把**初代 NuPhy Air75** 的键盘背光和侧边灯条（呼吸灯）变成 [Claude Code](https://claude.com/claude-code) agent 的状态灯。agent 是在运行、在等你、已完成还是出错了，抬眼看一下键盘就知道。同时开多个会话、在远程服务器上跑也都能显示。

两个灯各管一件事：

- **侧灯：有没有 agent 需要我？** 有 agent 在等你就亮橙色，有 agent 出错亮红色，有 agent 做完了亮绿色，全都还在跑就亮蓝色。
- **背光：还有没有 agent 在跑？** 只要还有 agent 在跑，就是蓝色呼吸；都停了就和侧灯同色。如果有 agent 卡在等你批准，整块键盘都会变成橙色。

| 情况 | 背光 | 侧灯 |
|---|---|---|
| 所有 agent 都在跑 | 蓝色呼吸 | 蓝色 |
| 一个做完了，其他还在跑 | 蓝色呼吸 | **绿色** |
| 一个出错了，其他还在跑 | 蓝色呼吸 | **红色** |
| 有一个在等你批准或回答 | **橙色** | **橙色** |
| 全部做完 | 绿色 | 绿色 |
| 没有会话了 | 恢复你自己的灯效 | 关闭 |

| 会话状态 | 对应的 Claude Code hook 事件 |
|---|---|
| 运行中 | `UserPromptSubmit`、`PreToolUse`、`PostToolUse` |
| **等你处理** | `PermissionRequest`、类型为 `permission_prompt` 的 `Notification`，或以提问结束的 `Stop`（见下文） |
| 出错 | `StopFailure` |
| 完成 | `Stop`、`Interrupt` |
| 会话结束 | `SessionEnd` |

键盘控制部分建立在前人的逆向工作之上。apelleti 的 [**nupsi**](https://github.com/apelleti/nupsi) 从 NuPhy 官方软件中解析出了 RGB 灯光协议；nupsi 移植自 Mohamed Gaber 的 [**nudelta**](https://github.com/donn/nudelta)，后者最早逆向出了这些键盘的 USB 协议。没有他们的工作，就不会有这个项目。详见[致谢与许可证](#致谢与许可证)。

终端、Claude 桌面 app、VS Code 插件里的 Claude Code 都能用，因为它们都读取 `~/.claude/settings.json`。远程机器上的 Claude Code（比如 VS Code Remote-SSH）可以通过 SSH 隧道接入。

## 兼容性

- **键盘**：Keychron Q11（见[下文](#keychron-q11-及其他-via-键盘)），以及初代 NuPhy Air75（V1），USB ID `05ac:024f`，原厂固件，在固件 0x0119 上测试过。Air75 V2 和 V3 的固件不同，**不支持**。（V3 可以看 NuPhy 官方的 Air75-V3-RGB-Lab。）
- **连接方式**：USB 线连接，开关拨到有线模式。蓝牙模式下访问不到键盘，hook 会静默跳过。键盘重新插上后，下一个 hook 事件就会显示当前状态；装了接收器的话最多一分钟，不需要任何操作。
- **系统**：macOS（在 Apple Silicon 上测试过），Python 3.8 或更高版本。

> 非官方项目，用到的是逆向得到的厂商指令，与 NuPhy 无关，使用风险自负。灯效不对的话，运行 `nuphy_light.py restore` 或者用 NuPhy 官方软件就能恢复。

## 安装

```bash
git clone https://github.com/LYL010-ADELA/nuphy-air75-claude-light.git
cd nuphy-air75-claude-light
./install.sh
```

先用 USB 线连上键盘。`install.sh` 会做三件事：

1. 创建 `.venv/` 并安装 [`hidapi`](https://pypi.org/project/hidapi/)。
2. 把你当前的灯效备份到 `state/`，之后用来恢复。
3. 在 `~/.claude/settings.json` 里给上表中的事件各加一条 hook。你原有的设置和 hook 都会保留，修改前会先备份。

装好后，在任意 Claude Code 会话里发一条消息，键盘就会变蓝。

如果 hook 打不开键盘（`state/log.txt` 里出现 `FAILED`），到 **系统设置 → 隐私与安全性 → 输入监控** 里，给运行 Claude Code 的 app（终端、iTerm、VS Code 等）打开权限，然后重启这个 app。

## 同时运行多个会话

每个会话的最新状态记录在 `state/sessions.json`，键盘把它们合成起来显示：

- **侧灯**：等你处理 > 出错 > 完成 > 运行中。停下来的会话就是轮到你了，所以优先于还在跑的会话。
- **背光**：等你处理 > 运行中 > 其余情况和侧灯相同。

所以一个 agent 做完了、另一个还在跑时，侧灯变绿，背光保持蓝色。即使做完的那个 agent 提问时没用问号，你也能看到有事需要你处理。做完的会话会一直保持绿色，直到你在那个会话里发新消息或者关掉它，最长 **1 小时**。超过 1 小时会自动熄灭，不会一直亮着浪费电。

会话从最后一个事件开始计时，超时后自动移除：

| 会话状态 | 超时时间 |
|---|---|
| 完成 | 1 小时 |
| 出错 | 1 小时 |
| 这一轮以向你提问结束 | 12 小时 |
| 运行中，或卡在等你批准（大概率已经崩溃） | 2 小时 |

所有会话都结束后，恢复你自己的灯效，但为了省电，NuPhy 的侧灯会关掉；Q11 原来关灯就关灯。（想保留侧灯效果，把 `nuphy_light.py` 里的 `IDLE_SIDE_OFF` 改成 `False`。`nuphy_light.py restore` 和 `uninstall.sh` 始终会恢复你完整的原始灯效。）每次有 hook 事件时都会检查超时；如果装了接收器（`./install.sh --receiver`），还会每分钟检查一次，这样电脑闲着时灯也会按时熄灭。这个检查只读一个小文件，只有状态变化时才写键盘。

查看每个会话当前的状态：

```bash
.venv/bin/python nuphy_light.py status
```

只有合成后的状态发生变化时，才会写入键盘。

## 区分「做完了」和「在问你」

agent 做完了，和这一轮以向你提问结束，Claude Code 触发的都是同一个 `Stop` 事件。为了区分这两种情况，`turn_check.py` 会读取会话记录的最后一部分：

- 如果这一轮调用了 Claude 桌面 app 的收尾工具（带按钮的「下一步」框），那么框里有问题就算「等你处理」。
- 其他情况下，最后一段文字以 `?` 或 `？` 结尾就算「等你处理」。

这是启发式判断。如果回复只是在结尾引用了一个问句，灯也会变成橙色。

## Keychron Q11 及其他 VIA 键盘

用 USB 连接的 Keychron Q11 会和 NuPhy 同时显示状态，由同一套 hook 驱动，不需要额外设置。它走的是 QMK 公开的 VIA 协议，通过 raw HID 接口（usage page `0xff60`）通信，不涉及逆向。

Q11 只有一整片 RGB 背光，没有侧灯，所以用另一种方式表达同样的两件事：

- **颜色 = 有没有 agent 需要我**：和 NuPhy 侧灯一致，橙 > 红 > 绿 > 蓝。
- **呼吸 = 还有没有在跑的**：有 agent 在跑就呼吸，全部停下来就常亮。

| 情况 | Q11 |
|---|---|
| 所有 agent 都在跑 | 蓝色呼吸 |
| 一个做完了，其他还在跑 | **绿色呼吸** |
| 有一个在等你批准或回答 | **橙色常亮** |
| 全部做完 | 绿色常亮 |
| 没有会话了 | 恢复你自己的灯效 |

这些设置都是即时生效的，但不会写进键盘的 EEPROM，因为脚本从不发送 VIA 的保存命令。所以频繁切换状态不会磨损存储，拔掉键盘重插就会回到你自己的灯效。脚本第一次检测到键盘时，会把你的灯效记录到 `state/via_base.json`，之后用它来恢复。

**其他带 RGB 矩阵的 QMK/VIA 键盘**理论上也能用：把键盘的 USB 厂商 ID 和产品 ID 加到 `via_rgb.py` 的 `KNOWN` 里即可。前提是固件的 VIA 灯效列表和 Q11 一样，0 是关、1 是单色常亮、2 是呼吸。目前只在 Q11 上测试过。

## 远程服务器（VS Code Remote-SSH、ssh）

服务器上的 Claude Code 碰不到你的 USB 键盘，所以服务器上的 hook 会把每个事件通过 SSH 隧道发回 Mac 上的一个小接收器。

```
服务器：Claude Code hook（nuphy_forward.py）──▶ 127.0.0.1:47575 ══ SSH RemoteForward ══▶ Mac：receiver.py ──▶ 键盘
```

1. **在 Mac 上**运行 `./install.sh --receiver`。
   - 这一步会把 `receiver.py` 作为 launchd 服务启动。它只监听 `127.0.0.1:47575`，请求必须带共享 token，而且只接受 hook 事件。
   - 接收器用的是单独复制的一份 Python。给这份 Python 打开**输入监控**权限（脚本会打开设置页，并在 Finder 里选中这个文件），然后重启接收器，命令脚本会打印出来。
2. **在 Mac 的 `~/.ssh/config` 里**，给每台要用的服务器加一行：
   ```
   Host my-server
     RemoteForward 47575 127.0.0.1:47575
   ```
3. **在每台服务器上安装 hook**（服务器需要有 `python3`），TOKEN 用第 1 步打印出来的那个：
   ```bash
   ssh my-server 'bash -s -- TOKEN' < server_install.sh
   ```
4. **建立新的 SSH 连接。** 端口转发只对新建立的连接生效，而 VS Code 会复用已有的连接，Reload Window 不够。要在命令面板里运行 **Remote-SSH: Kill Local Connection Server**，或者关掉远程窗口，再重新连接。

检查是否配置好：

- 在服务器上运行 `curl -s http://127.0.0.1:47575/health`，应该输出 `{"ok":true}`。
- 在 Mac 上运行 `nuphy_light.py status`，应该能看到 ID 以 `remote:` 开头的会话。

隧道断开时（比如 VPN 断了、电脑睡眠），服务器上的 hook 会立即静默失败，后台不会有任何重试。

## 常用命令

```bash
.venv/bin/python nuphy_light.py list                    # 列出键盘的 HID 接口
.venv/bin/python nuphy_light.py backup                  # 把当前灯效存为恢复点
.venv/bin/python nuphy_light.py set orange --effect 1 --side orange
.venv/bin/python nuphy_light.py restore                 # 恢复到备份的灯效
.venv/bin/python nuphy_light.py status                  # 查看各会话状态
touch state/paused                                      # 暂停 hook 写入（删掉这个文件即恢复）
```

如果用 NuPhy 官方软件改了灯效，记得重新运行一次 `backup`，这样恢复时才会恢复成新的设置。每次备份也会另存一份到 `state/*.orig-*.bin`。

颜色和灯效可以在 `nuphy_light.py` 的 `HOOK_STATES` 里修改。灯效：1 常亮，2 呼吸。侧灯颜色：red、green、blue、yellow、magenta、orange。

## 卸载

```bash
./uninstall.sh                                                # 删除 hook 和接收器，并恢复你的灯效
ssh my-server 'bash -s -- uninstall' < server_install.sh      # 每台服务器各运行一次
```

然后从 `~/.ssh/config` 里删掉 `RemoteForward` 那一行。

## 工作原理（协议说明）

键盘通过厂商接口（usage page `0xff00`）上的 HID feature report 控制。基础协议来自 [nupsi](https://github.com/apelleti/nupsi)，它逆向了 NuPhy 官方的 NuPhy Console；其余部分是在固件 0x0119 上实测得出的。

- **读取 config**：发送 `05 83 b6 00 00 00`，再 GET 报告 `0x06`（262 字节）。
- **读取 frame**：发送 `05 88 b8 00 00 00`，再 GET 报告 `0x06`（1032 字节）。
- **写入**：依次发送 `HS_CONFIG`、`HS_FRAME`、frame（包头 `06 08 b8 00 40 00 00 00`）、config（包头 `06 03 b6 00 … 01 …`）。正文用键盘自己读出来的内容，补零到 1032 字节。
- **config**：有两个配置块（`5a a5 03 03 …`），分别从第 14 和第 137 字节开始，对应 Mac/Win 开关的两个档位。
  - `块+7`：灯效 ID（1 常亮、2 呼吸、12 按键反应……）
  - `块+24+2·(灯效−1)`：`[颜色序号 0–6（7 为彩虹）, 速度<<4 | 亮度]`
  - 侧灯：`块+16` 是模式（0 关、1 彩虹流动、2 多色轮流呼吸、3 单色常亮），`块+17` 是颜色序号（0 红、1 绿、2 蓝、3 黄、4 玫红、6 橙），`块+20` 是亮度（0 为关）
- **frame**：8 字节包头之后是一张颜色表，共 48 组，每组 7 个 RGB 颜色。组号 = `档位·24 + 灯效`，实际使用的是每组的第一个颜色。
- **macOS**：hidapi 默认以独占方式打开设备，键盘会拒绝。脚本会调用 `hid_darwin_set_open_exclusive(0)` 改为共享打开。

`poke.py` 和 `snap.py` 是摸索这些字节时用的小工具：

- `poke.py 16=3 17=2`：同时修改两个配置块里的 `块+16` 和 `块+17`。
- `snap.py NAME` 拍一次快照，`snap.py diff A B` 对比两次快照。

## 注意事项

- `turn_check.py` 读取的会话记录格式属于 Claude Code 的内部实现，以后可能会变。如果变了，影响只是本该亮橙灯的情况会显示成绿色。
- 每次状态变化都会写一次键盘设置，这些设置很可能存在 flash 里。虽然只在合成状态变化时才写入，但如果一整天频繁跑很多短任务，还是要留意 flash 磨损。
- hook 是同步执行的，超时 5 秒；一次写入约 0.3 秒。

## 致谢与许可证

本项目建立在两项逆向工作之上：

- apelleti 的 [**nupsi**](https://github.com/apelleti/nupsi) 通过对 NuPhy 官方软件抓包，解析出了 Air75 的 RGB 灯光协议，详见 [`util/nuphy-console-notes.md`](https://github.com/apelleti/nupsi/blob/main/util/nuphy-console-notes.md)。本项目直接用到了它的以下成果：
  - 读取和写入的流程，包括报告头和时序
  - frame 里第 533 字节的颜色位置、config 第 144 字节的灯效 ID
  - 灯效 ID 列表
  - 固件行为说明（写入前先读一次，写入后等待）
- Mohamed Gaber 的 [**nudelta**](https://github.com/donn/nudelta) 最早逆向出了这些键盘的 USB 协议，nupsi 就是从它移植而来的。

本项目在此基础上新增的内容：

- 两个配置块的结构
- 每个灯效的颜色序号和亮度字节
- frame 颜色表的结构
- 侧灯的字节
- macOS 上的非独占打开
- Claude Code 集成

这些新发现已经反馈给 nupsi，见 [apelleti/nupsi#1](https://github.com/apelleti/nupsi/issues/1)。

许可证为 **GNU General Public License v3.0**，与 nupsi 和 nudelta 一致，详见 [LICENSE](LICENSE)。

NuPhy® 是 NuPhy Studio 的注册商标。本项目为非官方项目，与 NuPhy Studio 无关。Claude 和 Claude Code 是 Anthropic 的商标。

使用 Claude Code 开发。
