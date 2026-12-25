# Fumo-Gernade

《绝地潜兵 2》投掷物外观模组 · Steam Build 27243501 · v1.1.0

预览 | 模组 | 安装包与源码
--- | --- | ---
<img src="https://raw.githubusercontent.com/1813644081/Fumo-Gernade/fumo-v1.1.0/recipe/icon.png" width="112" alt="东方 Fumo 投掷物"> | **东方 Fumo 投掷物**<br>25 种投掷物分别配一只 Fumo。可以按投掷物独立开关，并在管理器里看预览。 | [下载 ZIP](https://github.com/1813644081/Fumo-Gernade/releases/download/fumo-v1.1.0/Touhou-Fumo-Throwables-v1.1.0-Build27243501.zip) · [发布说明](https://github.com/1813644081/Fumo-Gernade/releases/tag/fumo-v1.1.0) · [源码](https://github.com/1813644081/Fumo-Gernade/tree/fumo)
<img src="https://raw.githubusercontent.com/1813644081/Fumo-Gernade/remilia-v1.1.0/recipe/icon.png" width="112" alt="手蕾替换烟花术 · 蕾米莉亚"> | **手蕾替换烟花术 · 蕾米莉亚**<br>用无钥匙扣的蕾米莉亚手蕾替换 G-142 烟花术，四路呲花变成带白芯的红色小玉。 | [下载 ZIP](https://github.com/1813644081/Fumo-Gernade/releases/download/remilia-v1.1.0/Remilia-G142-v1.1.0-Build27243501.zip) · [发布说明](https://github.com/1813644081/Fumo-Gernade/releases/tag/remilia-v1.1.0) · [源码](https://github.com/1813644081/Fumo-Gernade/tree/remilia)

## 安装

1. 退出游戏，在 HD2 Arsenal 中停用同一模组的旧版和会覆盖相同投掷物的其他模组。
2. 下载上表中的安装包。GitHub 自动生成的 `Source code` 压缩包供开发者查看。
3. 将安装包直接拖进管理器，勾选需要的选项，应用更改后再启动游戏。

需要恢复原版时，退出游戏，停用对应模组并重新应用。

## 两个包一起使用

G-142 在 Fumo 包里是古明地恋，在手蕾包里是蕾米莉亚。只想换 G-142 时，选其中一个包即可。

要保留手蕾和其他 Fumo，请先在 Fumo 的选项中关掉 **G-4 毒气榴弹、G-12 高爆弹、G-23 眩晕弹、G-123 铝热弹和 G-142 烟花术**，再启用手蕾。这五项共用资源表 `fc5b6bff0db90aab`。另外 20 项与手蕾包没有重复的资源 ID。这个结论来自安装包比对，未在游戏内验证。

## 代码与校验

[`fumo`](https://github.com/1813644081/Fumo-Gernade/tree/fumo) 和 [`remilia`](https://github.com/1813644081/Fumo-Gernade/tree/remilia) 各自包含模型处理、材质生成、打包工具和构建说明。进入对应分支即可查看完整流程。

两个 Release 都附有 SHA-256。发布包按 Steam Build 27243501 的本地资源构建，游戏更新后请先核对版本。
