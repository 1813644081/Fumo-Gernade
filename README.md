# 东方 Fumo 投掷物

<img src="recipe/icon.png" width="180" alt="东方 Fumo 投掷物">

25 种投掷物分别配一只 Fumo。可以按投掷物独立开关，并在管理器里看预览。

[下载 v1.1.0 安装包](https://github.com/1813644081/Fumo-Gernade/releases/download/fumo-v1.1.0/Touhou-Fumo-Throwables-v1.1.0-Build27243501.zip) · [发布说明](https://github.com/1813644081/Fumo-Gernade/releases/tag/fumo-v1.1.0) · [两个模组的总览](https://github.com/1813644081/Fumo-Gernade/tree/main)

支持《绝地潜兵 2》Steam Build 27243501。退出游戏，把下载的 ZIP 拖入 HD2 Arsenal，选择想用的选项并应用。

## 两个包一起使用

G-142 在 Fumo 包里是古明地恋，在手蕾包里是蕾米莉亚。只想换 G-142 时，选其中一个包即可。

要保留手蕾和其他 Fumo，请先在 Fumo 的选项中关掉 **G-4 毒气榴弹、G-12 高爆弹、G-23 眩晕弹、G-123 铝热弹和 G-142 烟花术**，再启用手蕾。这五项共用资源表 `fc5b6bff0db90aab`。另外 20 项与手蕾包没有重复的资源 ID。这个结论来自安装包比对，未在游戏内验证。

## 投掷物对照

投掷物 | Fumo | 选项目录
--- | --- | ---
K-2 飞刀 | 十六夜咲夜 | `F01_K2`
G-48 千兆级榴弹 | 灵乌路空 | `F02_G48`
G-16 冲击弹 | 琪露诺 | `F03_G16`
G/40-K 热熔地雷 | 雾雨魔理沙 | `F04_G40K`
G-60 反坦克追踪者 | 博丽灵梦 | `F05_G60`
G-6 破片弹 | 魂魄妖梦 | `F06_G6`
G-7 菠萝 | 橙 | `F07_G7`
G-10 燃烧弹 | 蕾米莉亚 | `F08_G10`
G-12 高爆弹 | 比那名居天子 | `F09_G12`
TED-63 炸药 | 蓬莱山辉夜 | `F10_TED63`
G-3 烟雾弹 | 西行寺幽幽子 | `F11_G3`
G-4 毒气榴弹 | 八意永琳 | `F12_G4`
G-8 焚身 | 小恶魔 | `F13_G8`
G-11 铁蒺藜 | 秦心 | `F14_G11`
G-13 燃烧冲击弹 | 芙兰朵露 | `F15_G13`
G-23 眩晕弹 | 铃仙·优昙华院·因幡 | `F16_G23`
G-31 电弧 | 帕秋莉·诺蕾姬 | `F17_G31`
G-50 寻踪者 | 古明地觉 | `F18_G50`
G-89 烟幕 | 哆来咪·苏伊特 | `F19_G89`
G-109 海胆 | 八云蓝 | `F20_G109`
G-123 铝热弹 | 小野冢小町 | `F21_G123`
G-142 烟花术 | 古明地恋 | `F22_G142`
G/SH-39 盾雷 | 圣白莲 | `F23_GSH39`
TM-1 诱饵地雷 | 八云紫 | `F24_TM1`
BE-3 蜂巢 | 爱丽丝 | `F25_BE3`

## 制作流程

- `author/dolls.py` 记录角色、原版模型 ID 和挂点。`author/ship_view.py` 定义舰船视角的朝向。G-11 的主体和散布模型跟随同一个选项。
- `author/export_source.py` 读取 Blender 求值后的网格，`author/lod_mesh.py` 按部件生成远近景网格。使用等比缩放和刚性挂接，保留玩偶轮廓。
- `author/model_sampling.py` 处理遮蔽采样，`author/surfaces.py` 生成材质和贴图。
- `author/make_units.py`、`author/link_dependencies.py` 和 `author/sdk_backend.py` 生成模型、依赖和 SDK 补丁。`author/link_archive.py` 整理资源对齐。

## 从发布包拆分和重打包

这个流程只需 Python 3.12。把对应 Release 的安装包放到仓库根目录，在此目录运行以下命令。

```powershell
python -X utf8 -m unittest test_modkit
python -X utf8 modkit.py verify "Touhou-Fumo-Throwables-v1.1.0-Build27243501.zip"
python -X utf8 modkit.py unpack "Touhou-Fumo-Throwables-v1.1.0-Build27243501.zip"
python -X utf8 modkit.py build
python -X utf8 modkit.py verify "dist/东方Fumo投掷物1.1.0.zip"
```

- `verify` 检查 ZIP、清单引用、补丁对齐和 164 项资源的哈希，再报告整个 ZIP 是否与发布文件逐字节一致。不同的压缩库可能改变 ZIP 字节。
- `unpack` 将每个资源的主数据和显存数据保存到 `work/parts/`。重复依赖只保留一份。再次执行会覆盖同名拆分文件。
- `build` 使用 `recipe/manifest.json`、预览图及 `recipe/layout.json` 重建 `dist/` 中的 ZIP。可以修改拆分文件或清单文案后重打包。资源内容改变后，原版哈希校验会报告差异。
- 如已有同一套资源 ID 的完整 SDK 补丁，可用 `python -X utf8 modkit.py import-patch "补丁目录/9ba626afa44a3aa3.patch_0"` 代替 `unpack`。同目录应包含配套的 `.gpu_resources` 和 `.stream`。

## 从 Blender 模型构建

已在 Windows x64、Python 3.12.10、Blender 5.3.1 和 HD2SDK-CommunityEdition 3.10.4 上运行。仓库提供脚本、参数、校验值和预览图。需自行准备原始 Blender 工程、Steam 游戏文件、SDK 和 [meshoptimizer](https://github.com/zeux/meshoptimizer/tree/6daea4695c48338363b08022d2fb15deaef6ac09) 源码。

按 [模型清单](author/recipes/models.json) 准备 25 份 Blender 文件，使用清单里的角色名加 `.blend` 作为文件名。`author/recipes/*.parts` 保存各部件的可见性与减面依据。 输入中的对象、材质、层级和命名都参与转换，改动它们时也要同步调整脚本。游戏模板列表和哈希位于 [templates.json](author/recipes/templates.json)。

用带 C++ 工具的 Visual Studio 2022 和 CMake 生成两个本地 DLL。下面采用 PowerShell，先把路径变量换成自己的目录。

```powershell
$MeshOpt = "C:/SDK/meshoptimizer"
$Sdk = "C:/SDK/HD2SDK-CommunityEdition"
$Game = "C:/Steam/steamapps/common/Helldivers 2"
$Blender = "C:/Steam/steamapps/common/Blender/blender.exe"
$Models = "C:/Models/Touhou-Fumo-Throwables"

py -3.12 -m venv .venv
$Python = "./.venv/Scripts/python.exe"
& $Python -m pip install -r requirements.txt
cmake -S . -B native-build -G "Visual Studio 17 2022" -A x64 "-DMESHOPT_SOURCE_DIR=$MeshOpt"
cmake --build native-build --config Release
& $Python -X utf8 build_models.py `
  --source $Models --game $Game --sdk $Sdk --blender $Blender `
  --meshopt native-build/bin/Release/meshoptimizer.dll `
  --sampler native-build/bin/Release/sample_model.dll
```

脚本从本地游戏的原始资源包读取模板并比对校验值，在项目目录内生成中间文件。游戏目录只读。运行时请保持 Python 断言开启。完整构建完成后会报告与发布版不同的资源，安装包写入 `dist/`。

保留上次的中间文件时，可用 `--skip-export` 复用 Blender 导出数据。`--compiled` 还会复用已编译的网格和贴图。更换游戏版本或模型后请使用干净的项目目录重新构建。

## 校验值

```text
9b2b057fb080bcafad38ee1331e253986ec46fa6401353cae73bd495125256a4  Touhou-Fumo-Throwables-v1.1.0-Build27243501.zip
```

以上为本地构建与离线检查结果，未在游戏内复测。
