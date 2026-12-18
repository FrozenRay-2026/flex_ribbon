# QGIS FlexRibbon

A QGIS plugin that replaces the menus and toolbars of QGIS with a customizable tabbed ribbon. Tabs, groups, buttons, labels and tooltips can be adjusted in detail, icons can be replaced, and settings are saved as templates that can be shared (stored on the PC or in the project).

## Features

- Add, delete, duplicate, rename and reorder tabs, groups and buttons (several buttons can be edited at once)
- Per button: size (large / medium / small), label, icon (replaceable) and tooltip; 4 tooltip modes (off / QGIS default / your text / your text, else QGIS default)
- Fonts and colors of tab, group and button names; background colors and tile images for tabs and groups; quick access toolbar
- Add Processing algorithms and plugin buttons (browse the menu tree, filter by category, search)
- Edit directly on the ribbon: right-click tabs, groups and buttons (add, rename, hide, show or hide icon and label, size); drag and drop to move buttons and groups and to reorder tabs, with the other items sliding smoothly out of the way
- Allow or forbid moving tabs, groups and buttons; forbid color changes; reset all colors at once
- Templates: stored on the PC (`flex_ribbon_data` in the QGIS profile) or in the project (`ribbon_templates`); export and import as ZIP
- Standard and Simple templates are included in Japanese and English; every button has a name and a short description. You choose the language when adding them
- Undo / redo (two steps), Japanese / English switch (top right of the settings dialog), help (`help/manual.html`, `help/manual_en.html`)

## Usage

Open the settings dialog with the gear button at the right end of the ribbon. The first time, "My settings" is created from the Standard template. See the help in the settings dialog or `help/manual_en.html`.

## Installation

In QGIS: Plugins > Manage and Install Plugins > Install from ZIP, and select the ZIP file.

Enable only one of this plugin, the original Ribbon Toolbar and the older `ribbon_toolbar_ja`; they conflict. If settings exist in `ribbon_toolbar_ja_data`, they are copied to `flex_ribbon_data` the first time.

## Compatibility

QGIS 3.22 to 4.99. The code is written to support Qt6 (QGIS 4), but it has not been tested on a real QGIS 4 yet.

## License

MIT License (see `LICENSE`).

This plugin uses parts of Ribbon Toolbar 0.5.0 (Copyright (c) 2026 Eithan Weiss Schonberg, MIT License, https://github.com/eithanwes/ribbon_toolbar). The copyright notice and permission notice of the original are included in `LICENSE` and `LICENSE-MIT.original`.

## Repository

https://github.com/FrozenRay-2026/flex_ribbon

---

# QGIS FlexRibbon（日本語）

QGISのメニューとツールバーを、タブ形式のリボンに置き換えるプラグインです。タブ、グループ、ボタン、ラベル、Tipsを細かく調整でき、アイコンも差し替えられます。設定の保存先をPC（ローカル）かプロジェクトから選べ、テンプレートとして共有できます。

## 主な機能

- タブ、グループ、ボタンの追加、削除、複製、名前変更、並べ替え（複数のボタンをまとめて選択して編集することもできます）
- ボタンごとの大きさ（大・中・小）、ラベルの表示と表示名、アイコンの表示と画像の差し替え、ツールチップ（Tips）
- タブ名、グループ名、ボタンのフォントと色。クイックアクセスのアイコンの大きさ
- プロセシングのアルゴリズムや、プラグインのボタンの追加（メニューの階層をたどって探せます。提供元で絞り込み、検索も可能）
- 設定をテンプレートとして保存。保存先は、PC（QGISプロファイルの `flex_ribbon_data`）か、プロジェクトと同じ場所の `ribbon_templates`。プロジェクトごとに切り替えられます
- テンプレートのZIPでのエクスポート/インポート（取り込む項目を選べます）
- 標準版・簡易版のテンプレートを同梱（各ボタンに、やさしい言葉の説明つき）
- リボン上で直接編集：タブ・グループ・ボタンを右クリックして、追加・名前変更・非表示・アイコンやラベルの表示切替・大きさ変更。ドラッグ＆ドロップで、ボタンやグループの移動、タブの並べ替え（つかんだものに合わせて、ほかが滑らかに動きます）
- タブとグループの背景色、タイル画像（背景に敷き詰める画像）
- 移動の許可/禁止（タブ・グループ・ボタンごと、初期値は許可）
- 元に戻す、やり直す（2回分）
- 日本語/English の切替（設定画面の右上）。ヘルプ（`help/manual.html`、`help/manual_en.html`）つき
- ボタンのツールチップの出し方を4つから選択（表示しない／QGIS標準／設定した説明／設定した説明、未入力はQGIS標準）

## 使い方

リボン右端の歯車ボタンで設定画面を開きます。詳しくは、設定画面の「ヘルプ」、又は `help/manual.html` を参照してください。初回は、標準版を元にした「マイ設定」が作られます。

## インストール

QGISの「プラグイン」→「プラグインの管理とインストール」→「ZIPからインストール」で、本ZIPファイルを指定してください。

Ribbon Toolbar（原版）や、以前の `ribbon_toolbar_ja` と同時に有効にすると、画面が競合するため、どれか1つだけを有効にしてください。以前の `ribbon_toolbar_ja_data` に設定がある場合は、初回に `flex_ribbon_data` へコピーします。

## 対応

QGIS 3.22〜4.99。Qt6（QGIS 4）に対応するコードにしていますが、Qt6版QGISでの確認は終わっていません。

## ライセンス

MITライセンスです（`LICENSE` を参照）。

本プラグインは、Ribbon Toolbar 0.5.0（Copyright (c) 2026 Eithan Weiss Schonberg、MITライセンス、https://github.com/eithanwes/ribbon_toolbar）の一部を利用しています。原著作物の著作権表示及び許諾表示は、`LICENSE` と `LICENSE-MIT.original` に収録しています。

## リポジトリ

https://github.com/FrozenRay-2026/flex_ribbon
