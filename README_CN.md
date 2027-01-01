# STDF Viewer <img src="screenshots/stdfViewer.png" height=50>

[![CI](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/ci.yml/badge.svg)](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/ci.yml)  [![release](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/release.yml/badge.svg)](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/release.yml)  [![license](https://img.shields.io/github/license/falbany/STDF-Viewer-NG)](https://github.com/falbany/STDF-Viewer-NG/blob/main/LICENSE)

STDF Viewer是一款用于分析半导体测试STDF报告的免费、高效的图形化界面程序。

**维护者：** Florent Albany (falbany)（[GitHub](https://github.com/falbany)）— <florent.albany@gmail.com>

**原作者：** Noon Chen (noonchen)（[GitHub](https://github.com/noonchen)）

| [English](README.md) |

<img src="screenshots/mainUI.png">

## 目录
- [**编译**](#编译)
  - [使用 `uv`](#使用-uv)
  - [pip 与 pipx](#pip-与-pipx)
  - [原生安装包](#原生安装包)
- [**使用方法**](#使用方法)
  - [打开STDF文件](#打开stdf文件)
  - [合并STDF文件](#合并stdf文件)
  - [寻找失效测项](#寻找失效测项)
  - [查看DUT测试信息](#查看dut测试信息)
  - [显示GDR和DTR信息](#显示gdr和dtr信息)
  - [分析测试数据](#分析测试数据)
    - [测试原始数据](#测试原始数据)
    - [趋势图](#趋势图)
    - [直方图](#直方图)
  - [Bin桶分布](#bin桶分布)
  - [查看晶圆图](#查看晶圆图)
  - [读取特定DUT的所有测试数据](#读取特定dut的所有测试数据)
    - [在`DUT详情`中](#在dut详情中)
    - [在`数据详情`中](#在数据详情中)
    - [在图像里中](#在图像里中)
  - [生成Excel报告](#生成excel报告)
  - [设置](#设置)
  - [实用工具](#实用工具)
    - [加载/保存缓存](#加载保存缓存)
    - [添加字体](#添加字体)
    - [STDF转换](#stdf转换)
- [**遇到问题？**](#遇到问题)
- [**鸣谢**](#鸣谢)
- [**软件许可证**](#软件许可证)
- [**下载**](#下载)
- [**合作**](#合作)


## **编译**

先决条件：

- Python 3.13+
- [Rust](https://www.rust-lang.org/tools/install)，使用 `uv` 构建时可不安装：找不到工具链时 `uv` 会自行安装

> [!NOTE]
> 部分 Linux 发行版在编译时可能需要安装 `patchelf`。

### 使用 `uv`

1. 安装 [uv](https://docs.astral.sh/uv/#installation)。
2. 在项目目录中安装项目、依赖以及 `rust_stdf_helper`：

```shell
uv sync
```

3. 从源码目录运行：

```shell
uv run STDF-Viewer
```

4. 或者全局安装 `STDF-Viewer` 命令：

```shell
uv tool install --editable .
STDF-Viewer
```

### pip 与 pipx

`pip` 会忽略 `[tool.uv.sources]`，因此需要先安装 `rust_stdf_helper`。

使用 pip：

```shell
pip install ./deps/rust_stdf_helper
pip install .
STDF-Viewer
```

使用 pipx：

```shell
python -m pip wheel ./deps/rust_stdf_helper -w dist
pipx install . --pip-args="--find-links dist"
```

### 原生安装包

[Briefcase](https://briefcase.beeware.org/) 构建发行版的安装包：macOS 的 `.dmg`（仅 Apple 芯片）、Windows 的 `.msi` 和 Linux 的 `.deb`。每个安装包都在对应的系统上构建；macOS 还需要 [Xcode 命令行工具](https://developer.apple.com/xcode/)。

```shell
make briefcase-dev              # 以 Briefcase 打包时的运行方式从源码运行
make briefcase-package-local    # 构建当前系统的安装包，输出到 dist/
```

两者都会先执行 `make wheels`，构建安装包所需的 `rust_stdf_helper` wheel。安装包没有证书签名，首次启动时需要手动确认。


## **使用方法**

### 打开STDF文件

STDF Viewer可处理的文件为V4、V4-2007标准的STDF，ZIP*、GZ以及BZIP压缩的STDF文件可以不用解压直接打开。

打开的方式有三种:

1. 打开软件后点击工具栏的`打开`选择文件。
2. 文件右键选择用STDF Viewer打开（macOS 暂不支持）。
3. 将文件直接拖到程序界面上。

如果一次选择了多个文件，那么比对模式自动开启。

***注意**: ZIP格式的STDF文件支持有限，需要满足以下条件:*
- *没有密码*
- *一个ZIP只包含一个文件*
- ~~*ZIP的压缩方法为`DEFLATE`，这是各个平台的主流的压缩方式*~~ (V4.0.0)

<br>

### 合并STDF文件

(V4.0.0) 点击工具栏的`合并`按钮打开合并面板, 同一个组里的多个文件最终会合并，且序号为0的文件为第一个文件。

<img src="screenshots/merge panel.png">

支持添加多个合并组，组和组之间会进行对比。

<img src="screenshots/merge result.png">

<br>

### 寻找失效测项

点击工具栏的`标记失效`可以把所有存在失效测项标为<span style="color:red">红色</span>，如果在`设置`里开启了`搜索低Cpk测项`，Cpk低于阈值（也可在`设置`中设置）的测项会标为<span style="color:orange">橙色</span>。

<img src="screenshots/failmarker.png">

<br>

### 查看DUT测试信息

DUT测试信息位于`STDF信息` -> `DUT详情`。表格中每行代表一个DUT，失效的DUT会被标为<span style="color:red">红色</span>。

(V4.0.0) 被顶替的DUT会被标为灰色。通常的STDF文件会包含几K+ DUT，为了性能考虑，`DUT详情` 不会一次性把数据都加载到表格中，不过如果你想加载的话，表格右键选择`加载所有行`即可。

如果STDF包含多head/site测试数据，显示的DUT会根据`选择Site/Head`进行过滤。

DUT信息可以按照每列进行排列，点击对应列即可。

<img src="screenshots/dut summary.png">

<br>

### 显示GDR和DTR信息

所有GDR (Generic Data Record)和DTR (Datalog Text Record) 数据列在`STDF信息` -> `GDR & DTR汇总`中。这两种Record的精确位置不好确定，表中给出了相对于PIR/PRR的位置。

GDR的`值`的每一行代表一个V1数据，按照`{V1序列} {V1数据类型}: {V1数据}`的格式进行打印。

和DUT详情一样，想全部加载数据右键点击`加载所有行`。

*注意：`Bn`和`Dn`格式的数据使用十六进制进行表示*

<img src="screenshots/GDR DTR summary.png">

<br>

### 分析测试数据

***提示**: 功能测试 FTR 没有测试值，在趋势图和直方图中用的是FTR的测试标识（Test Flag）进行绘图*

STDF文件中所有的测项会显示在`选择测项`，可以多选。下方提供搜索框进行过滤。

测项的统计信息（Cpk、平均值、方差等）显示在`统计信息`中。

#### 测试原始数据
选择测项后在`STDF信息` -> `数据详情`查看。表格中每行代表一个DUT，每列代表一个测项。

<img src="screenshots/test summary.png">

#### 趋势图
显示测试值随DUT变化的趋势图，横轴为测试值，横轴为所选的head/site包含的所有DUT的序号。鼠标停留到数据点上可以查看详细数据。

<img src="screenshots/trend interactive.png">

如果STDF中测项开启了PAT，动态的上下限也会画出来。

<img src="screenshots/trend dynamic limit.png">

#### 直方图
显示测项的数据分布，纵轴为测试值。~~鼠标停留到区间上可以查看具体计数。~~

<img src="screenshots/histo.png">

<br>

### Bin桶分布
显示HBIN和SBIN桶的分布。

`统计信息`为每个Bin编号、名称和百分比，空的Bin自动隐藏.

<img src="screenshots/bin.png">

<br>

### 查看晶圆图
`晶圆图`只会在STDF文件存在晶圆测试信息（WCR、WIR、WRR）的时候开启。 

`选择晶圆`的第一行（`Stacked Wafer Map`）是当前文件里失效个数的分布图，每个(X, Y)坐标的数字代表这个失效的DUT的个数。

<img src="screenshots/wafer stacked.png">

`选择晶圆`的其它行则是文件中记录的晶圆数据，每个方块的颜色由SBIN决定，可在设置中自定义。

<img src="screenshots/wafer.png">

点击图例的图标可以隐藏对应的SBIN。

<img src="screenshots/wafer hide.png">

<br>

### 读取特定DUT的所有测试数据
有时你可能需要某几个DUT的所有测项的值，如下图所示，在STDF Viewer中有多种方式可以实现。

<img src="screenshots/dut data table.png">

#### 在`DUT详情`中
选择行后，右键选择`读取DUT详细数据`。

<img src="screenshots/dut summary read dut data.png">

#### 在`数据详情`中
选择单元格后，右键选`读取DUT详细数据`。

<img src="screenshots/test summary read dut data.png">

#### 在图像里中
图中右键点击`数据选择模式`，圈出感兴趣的地方后，再点击右键选择`读取DUT详细数据`，记得善用图例隐藏功能。

<img src="screenshots/trend interactive 2.png">

<img src="screenshots/histo interactive.png">

<img src="screenshots/bin interactive.png">

<img src="screenshots/wafer interactive.png">

<br>

### 生成Excel报告
程序显示的内容基本上都可以导出到报告里，导出通过单页的 Export Excel Report 对话框完成。每个控件都带有工具提示说明其作用。

<img src="screenshots/export dialog.png">

- **Current view**：只读显示本次导出使用的筛选条件和 DUT 选择；修改请在主窗口中进行。
- **Tests**：可搜索的双列表测项选择器。搜索框同时过滤 `Available` 和 `Export list`；用 `>`、`>>`、`<`、`<<` 或双击行在列表间移动。默认导出全部测项。
- **Wafers**：仅当已加载文件包含晶圆数据时显示。标签按钮选择要导出的晶圆（按文件、合并以及 Stacked 热图）；取消勾选 `Wafer Map` 时该区域禁用。
- **Report Content**：勾选要导出的 sheet；`All` / `None` 切换所有可用项。未勾选 `Modern report format` 时，仅 Modern 格式可用的选项（`Test Correlation`、`Report Overview`、`Stacked Wafer Map`、`Split Temperature`）会被禁用。
- **Output File**：输出 `.xlsx` 路径，可直接输入或点击 `Browse…` 选择。

`Report Content` 的每个选项对应 Excel 里的 sheet。

- `文件详情`：文件信息，包括MIR、MRR、ATR、RDR和SDR
- `DUT详情`：DUT信息，选择测项时会附带测试数据
- `趋势图`：趋势图+统计信息
- `直方图`：直方图+统计信息
- `Bin桶分布`：Bin桶分布+Bin桶统计
- `晶圆图`：所有晶圆图；选中 Stacked 标签时包含 Stacked 晶圆热图（仅 Modern 格式）
- `统计信息`：所选测项的统计信息；启用 `Split Temperature` 时按温度拆分（仅 Modern 格式）
- `GDR & DTR汇总`：所有的GDR和DTR
- `Test Correlation`：测项相关性图（仅 Modern 格式）
- `Report Overview`：报告概览汇总页（仅 Modern 格式）

报告的图片/数据数量取决于`Export list`中的测项和head/site的选择。

对话框会跟随浅色/深色主题；取消页脚的 `Modern report format` 可切回经典报告：

**深色主题**

<img src="screenshots/export dialog dark.png">

**经典报告格式**（仅 Modern 格式可用的选项被禁用）

<img src="screenshots/export dialog classic.png">

<br>

### 设置
STDF Viewer提供了全局设置界面，可以用来更改程序界面中或导出报告中对图像元素、site/bin的颜色等等，可自行尝试修改。

<img src="screenshots/setting.png">

### 实用工具
4.0.0在工具栏增加了`实用工具`按钮。

<img src="screenshots/utilities.png">

#### 加载/保存缓存

你可以把当间缓存保存下来，避免重复读去STDF文件。

#### 添加字体
和之前版本相比，现只需选择一个.ttf格式的字体文件，在`设置`中选择即可。

#### STDF转换
此工具可以把STDF的所有record存到xlsx文件，便于分析和调试文件。

<br>

## **遇到问题？**
如果在使用过程中遇到问题，按照以下步骤进行：
1. 打开STDF-Viewer后点击右上角的`关于`。<img src="screenshots/how to open debug panel.png">
2. 点击`调试`按钮打开调试界面。<img src="screenshots/debug panel.png">
3. 点击`显示Log内容`打印出历史报告；如果错误是和文件有关，点击`分析文件Record类型`后选择出错的文件。
4. 点击`保存结果`保存结果，在 [NG issue 页面](https://github.com/falbany/STDF-Viewer-NG/issues) 创建 issue。


## **鸣谢**

STDF Viewer使用了下列开源项目的代码，感谢作者们：

 - [rust-stdf](https://github.com/noonchen/rust-stdf) <- 作者：Noon Chen
 - [pyqtgraph](https://github.com/pyqtgraph/pyqtgraph)
 - [flate2](https://crates.io/crates/flate2)
 - [bzip2](https://crates.io/crates/bzip2)
 - [rusqlite](https://crates.io/crates/rusqlite)

 4.0.0及新版本不再使用：
 - ~~[minizip](https://www.winimage.com/zLibDll/minizip.html)~~
 - ~~[hashmap](https://gist.github.com/warmwaffles/6fb6786be7c86ed51fce)~~
 - ~~[message_queue](https://github.com/LnxPrgr3/message_queue)~~

 3.0.5及新版本不再使用：
 - ~~[pystdf](https://github.com/cmars/pystdf)~~

<br>

## **软件许可证**

STDF Viewer采用GPL V3.0，程序完全免费，由于使用本软件导致的任何问题，作者概不负责，也请使用者抱着怀疑的态度使用本软件。

我为STDF Viewer设计的图标采用[Attribution-NonCommercial 4.0 (CC BY-NC 4.0)](https://creativecommons.org/licenses/by-nc/4.0/)许可。

<br>

## **下载**

安装包发布在 [Releases 页面](https://github.com/falbany/STDF-Viewer-NG/releases)。每个版本提供三个由 Briefcase 构建的原生安装包：

- `STDF-Viewer-<版本>-macos-arm64.dmg`
- `STDF-Viewer-<版本>-windows-x64.msi`
- `STDF-Viewer-<版本>-linux-amd64.deb`

安装包没有证书签名，首次启动时需要确认：macOS 在 *隐私与安全性 → 仍要打开*，Windows 在 *SmartScreen → 更多信息 → 仍要运行*。`-linux-amd64.deb` 基于 `ubuntu-latest` 运行器的 Ubuntu 版本（当前为 Ubuntu 26.04）构建，依赖该发行版自带的 Python。

<br>

## **合作**

欢迎各种PR和Issue～ 提交 Issue、搭建开发环境及在提交 PR 前运行检查的步骤请参见 [CONTRIBUTING.md](CONTRIBUTING.md)。