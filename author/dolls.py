"""Loadout order. Stock asset names are hexadecimal (little endian on disk)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = """G-6 破片弹 4ce9eab785a79b7b 魂魄妖梦 10
G-7 菠萝 075b19b068fb1045 橙 11
G-10 燃烧弹 04653ab33f3ffb44 蕾米莉亚 8
G-12 高爆弹 6b11fc757618c57e 比那名居天子 4
TED-63 炸药 14368dc8784220b0 蓬莱山辉夜 -
G-3 烟雾弹 5de8fd02a05b4b0a 西行寺幽幽子 8
G-4 毒气榴弹 0416984f4922757b 八意永琳 8
G-8 焚身 5c14f27759dd3be0 小恶魔 11
G-11 铁蒺藜 2968deba6d6c2f09 秦心 12
G-13 燃烧冲击弹 eb725c39fc38b87c 芙兰朵露 -
G-16 冲击弹 7686544f539bb9b7 琪露诺 -
G-23 眩晕弹 0080869506299773 铃仙·优昙华院·因幡 -
G-31 电弧 db922a7afc42894b 帕秋莉·诺蕾姬 7
G-48 千兆级榴弹 46333fc9e3d4bd34 灵乌路空 9
G-50 寻踪者 2d398d1ec35e0838 古明地觉 10
G-60 反坦克追踪者 8e325c933e55bf62 博丽灵梦 10
G-89 烟幕 dab81b0d80b511c7 哆来咪·苏伊特 11
G-109 海胆 3fa94f58f596bc0b 八云蓝 12
G-123 铝热弹 c5c05fcb5747c799 小野冢小町 10
G-142 烟花术 03f31caf3a7d8f4e 古明地恋 11
G/40-K 热熔地雷 ee4c107b941ab7f4 雾雨魔理沙 9
G/SH-39 盾雷 1b9ac59697006337 圣白莲 7
K-2 飞刀 f7b35a9c5ae340b6 十六夜咲夜 -
TM-1 诱饵地雷 a20683199dfc19e8 八云紫 9
BE-3 蜂巢 e979a7ada13b26fd 爱丽丝 9"""
DOLLS = {}
for i, line in enumerate(DATA.splitlines(), 1):
    code, name, unit, doll, node = line.split()
    DOLLS[code] = dict(
        code=code,
        name=name,
        unit=unit,
        doll=doll,
        node=None if node == "-" else int(node),
        key=f"{i:02d}",
    )
FIXED = {
    "K-2": "十六夜咲夜",
    "G-48": "灵乌路空",
    "G-16": "琪露诺",
    "G/40-K": "雾雨魔理沙",
    "G-60": "博丽灵梦",
}
assert all(DOLLS[k]["doll"] == v for k, v in FIXED.items())
assert (
    len(set(d["doll"] for d in DOLLS.values()))
    == len(DOLLS)
    == len({v["unit"] for v in DOLLS.values()})
    == 25
)


def choose(which):
    return [
        v
        for k, v in DOLLS.items()
        if not which or v["key"] in which or k in which or v["doll"] in which
    ]


def check_sources():
    assert {p.stem for p in (ROOT / "source").glob("*.blend")} == {
        v["doll"] for v in DOLLS.values()
    }
