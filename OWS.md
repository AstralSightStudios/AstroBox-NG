# OPPO Watch S 连接与管理

**OPPO Watch S 协议参考与 Glyphix MAS 模块来源**

OronBox / OrPudding / <https://github.com/OronCanopy/OronBox> · [许可与声明](#许可与声明)

Windows 版 AstroBox 支持同时连接一块 OPPO Watch S 和一块 Mirage 模拟表。在「管理 OPPO Watch S」页顶部切换设备时，两端保持连接。安装或删除前，核对页面顶部的蓝牙地址。

## 连接手表

### Windows 蓝牙直连

1. 在 Windows 蓝牙设置中配对手表。
2. 打开 AstroBox，选择「切换设备 → 搜索设备 → OPPO Watch S」。
3. 从列表中选择手表，或输入手表的蓝牙地址。

### Mirage 模拟表

1. 启动 Mirage 中的模拟表。
2. 在「Windows 蓝牙直连」页顶部选择「Mirage 模拟表」。首次接入时会打开「Mirage Connect」。
3. 输入本机地址 `127.0.0.1` 和 Mirage 的虚拟蓝牙端口，点击「接入」。
4. 首次配对时，核对模拟表与 AstroBox 显示的六位配对码。配对码一致后，在两端确认配对。
5. 打开「管理 OPPO Watch S」。

### 绑定与重连

| 手表状态 | 操作 |
| --- | --- |
| 首次绑定 | 在手表上打开配对界面，选择「首次绑定（Fast Pair）」，点击「绑定并连接」，在手表上确认 |
| 已在 AstroBox 绑定 | 选择「使用已保存的配对记录」 |
| 已有 OronBox 配对码 | 选择「使用 OronBox 配对码」，粘贴对应手表的 Base64 配对码（56 个字符） |

每块手表使用各自的配对记录。配对码属于设备凭据，勿在截图或问题报告中公开。

## 管理手表

| 功能 | 操作 |
| --- | --- |
| 控制中心和快捷中心 | 用开关选择显示项，用箭头调整顺序，点击「保存到手表」 |
| 安装快应用 | 选择 OPPO Watch S 签名应用或已编译的 Glyphix 快应用（`.pkg`）。也可选择含一个 `.pkg` 文件的 ZIP 压缩包，Glyphix 应用可附带一张 PNG 图标 |
| 管理快应用 | 在 AstroBox 中启动 Glyphix 应用或卸载非系统应用。管理签名应用时，点击「在手表上管理」并在表端选择应用 |
| 安装表盘 | 选择 OPPO Watch S 表盘（`.bin`）或仅含一个表盘的 ZIP 压缩包。安装后可切换表盘或删除当前未启用的表盘 |
| 设备信息与操作 | 查看设备信息和电量，同步时间和时区，查找手表或保存截图 |

安装期间保持手表连接。若安装超时，先刷新列表，核对应用版本或当前表盘。

## 许可与声明

AstroBox 随附 OronBox 的原版 Glyphix MAS 模块。相关文件可在原项目中查阅。

- [许可协议](https://github.com/OronCanopy/OronBox/blob/98679be86df4fd9a0fbf89edb2040f56d8cb322a/LICENSE)
- [附加条款](https://github.com/OronCanopy/OronBox/blob/98679be86df4fd9a0fbf89edb2040f56d8cb322a/ADDITIONAL-TERMS.md)
- [模块依赖声明](https://github.com/OronCanopy/OronBox/blob/98679be86df4fd9a0fbf89edb2040f56d8cb322a/assets/licenses/glyphix_mas.txt)
