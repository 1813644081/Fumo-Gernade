# 手蕾替换烟花术 · 蕾米莉亚

<img src="recipe/icon.png" width="180" alt="手蕾替换烟花术 · 蕾米莉亚">

用无钥匙扣的蕾米莉亚手蕾替换 G-142 烟花术，四路呲花变成带白芯的红色小玉。

[下载 v1.1.0 安装包](https://github.com/1813644081/Fumo-Gernade/releases/download/remilia-v1.1.0/Remilia-G142-v1.1.0-Build27243501.zip) · [发布说明](https://github.com/1813644081/Fumo-Gernade/releases/tag/remilia-v1.1.0) · [两个模组的总览](https://github.com/1813644081/Fumo-Gernade/tree/main)

支持《绝地潜兵 2》Steam Build 27243501。退出游戏，把下载的 ZIP 拖入 HD2 Arsenal，选择想用的选项并应用。

## 两个包一起使用

G-142 在 Fumo 包里是古明地恋，在手蕾包里是蕾米莉亚。只想换 G-142 时，选其中一个包即可。

要保留手蕾和其他 Fumo，请先在 Fumo 的选项中关掉 **G-4 毒气榴弹、G-12 高爆弹、G-23 眩晕弹、G-123 铝热弹和 G-142 烟花术**，再启用手蕾。这五项共用资源表 `fc5b6bff0db90aab`。另外 20 项与手蕾包没有重复的资源 ID。这个结论来自安装包比对，未在游戏内验证。

## 模型和特效

- `author/geometry.py` 和 `author/fabric.py` 生成九档网格、材质和贴图。
- `author/mount.py` 把手蕾挂到 G-142 原有的骨骼节点。
- `author/orbmesh.py` 生成主弹头与小火星的球体网格。
- `author/effects.py` 设置四组粒子渲染器。原版发射时序、爆炸和音效沿用游戏本身的数据。

管理器中只有一个选项「滚木」。

## 从发布包拆分和重打包

这个流程只需 Python 3.12。把对应 Release 的安装包放到仓库根目录，在此目录运行以下命令。

```powershell
python -X utf8 -m unittest test_modkit
python -X utf8 modkit.py verify "Remilia-G142-v1.1.0-Build27243501.zip"
python -X utf8 modkit.py unpack "Remilia-G142-v1.1.0-Build27243501.zip"
python -X utf8 modkit.py build
python -X utf8 modkit.py verify "dist/手蕾替换烟花术.zip"
```

- `verify` 检查 ZIP、清单引用、补丁对齐和 17 项资源的哈希，再报告整个 ZIP 是否与发布文件逐字节一致。不同的压缩库可能改变 ZIP 字节。
- `unpack` 将每个资源的主数据和显存数据保存到 `work/parts/`。重复依赖只保留一份。再次执行会覆盖同名拆分文件。
- `build` 使用 `recipe/manifest.json`、预览图及 `recipe/layout.json` 重建 `dist/` 中的 ZIP。可以修改拆分文件或清单文案后重打包。资源内容改变后，原版哈希校验会报告差异。
- 如已有同一套资源 ID 的完整 SDK 补丁，可用 `python -X utf8 modkit.py import-patch "补丁目录/9ba626afa44a3aa3.patch_0"` 代替 `unpack`。同目录应包含配套的 `.gpu_resources` 和 `.stream`。

## 从 Blender 模型构建

已在 Windows x64、Python 3.12.10、Blender 5.3.1 和 HD2SDK-CommunityEdition 3.10.4 上运行。仓库提供脚本、参数、校验值和预览图。需自行准备原始 Blender 工程、Steam 游戏文件、SDK 和 [meshoptimizer](https://github.com/zeux/meshoptimizer/tree/6daea4695c48338363b08022d2fb15deaef6ac09) 源码。

将 `手蕾_蕾米莉亚FO_无钥匙扣.blend` 和 `红色小球_白芯红环.blend` 放在同一个输入目录。可以用[输入清单](author/shared/recipes/models.json) 核对原始模型。 输入中的对象、材质、层级和命名都参与转换，改动它们时也要同步调整脚本。游戏模板列表和哈希位于 [templates.json](author/shared/recipes/templates.json)。

用带 C++ 工具的 Visual Studio 2022 和 CMake 生成两个本地 DLL。下面采用 PowerShell，先把路径变量换成自己的目录。

```powershell
$MeshOpt = "C:/SDK/meshoptimizer"
$Sdk = "C:/SDK/HD2SDK-CommunityEdition"
$Game = "C:/Steam/steamapps/common/Helldivers 2"
$Blender = "C:/Steam/steamapps/common/Blender/blender.exe"
$Models = "C:/Models/Remilia-G142"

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
b08ad4167c8f9ab58d9c8eb27238abf879be3e39068f76c1b5fc3dbfd0a6e55b  Remilia-G142-v1.1.0-Build27243501.zip
```

以上为本地构建与离线检查结果，未在游戏内复测。
