# 自定义皮肤包 / Custom skin packs

把皮肤放进 `skins/<皮肤名>/`，里面放一个 `skin.json` 和 PNG 贴图；右键或托盘菜单 → `切换皮肤` → `刷新皮肤列表` 即可加载，无需改代码、无需重启。
（PNG 的画布/比例请与 `assets/body_happy_red.png` 一致，即经典柴犬同款裁切 915×1170。）

```json
{
  "label": "我的皮肤 · 小柴",
  "coat": "red",
  "ink_color": "#18120E",
  "assets": {
    "body_happy": "body_happy.png",
    "body_eyeless": "body_eyeless.png",
    "paw_down": "paw_down.png",
    "paw_up": "paw_up.png",
    "tail": "tail.png",
    "body_snack": "body_snack.png"
  },
  "rig": { "left_eye": [184.2, 90.1], "right_eye": [236.9, 79.2], "paw_scale": 1.0 }
}
```

- 必需：`body_happy`（`^ ^` 笑眼，摸头时用）、`body_eyeless`（无眼身体，动态眼睛画在上面）、`paw_down`、`paw_up`；缺任何一个文件该皮肤会被忽略。
- 可选：`tail`（独立摇尾巴）、`body_snack`（待机姿势，提供后空闲 3 秒进入）、`id`（默认取文件夹名）、`coat`、`ink_color`、`tray_crop_box`。
- 可选 `rig`：覆盖画布锚点（`left_eye` / `right_eye` / `left_wrist` / `right_wrist` / `pet_head` / `pivot` / `tail_pivot` 为 `[x, y]`，另有 `head_tilt_deg`、`eye_scale`、`paw_scale`、`shiba_x/y/w/h` 等数值）。
- 皮肤名不能与内置 `classic_red` / `classic_black` / `classic_white` 重名。
