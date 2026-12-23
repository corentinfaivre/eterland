# Third-party notices

Eterland is MIT licensed. It includes the following third-party material.

## react-native-body-highlighter (MIT License)

`app/src/lib/salle/body.js` contains the SVG paths of the front and back body from
[react-native-body-highlighter](https://github.com/HichamELBSI/react-native-body-highlighter)
(Copyright (c) 2022 ELABBASSI Hicham), regrouped into Eterland's muscle list.
Licensed under the MIT License: see `licenses/react-native-body-highlighter-MIT.txt`.

## Exercise catalog

`core/gym_exercises.json` (French names, equipment, muscles) was written for Eterland. Exercise titles listed as
aliases match the names used by the Hevy app so its CSV export can be imported; no Hevy data or artwork is included.

## Table de composition nutritionnelle Ciqual 2025 (Licence Ouverte / Etalab 2.0)

`core/ciqual.json.gz` holds names, groups and per-100 g values (energy, protein, carbohydrates, fat, fibre,
sugars, salt) taken from the Anses Ciqual 2025 food composition table, built by `scripts/build_ciqual.py`.
Source: Anses, Table de composition nutritionnelle des aliments Ciqual 2025, https://ciqual.anses.fr/,
under the Licence Ouverte / Open Licence 2.0 (Etalab). Values were reduced to the columns above.

## Open Food Facts (Open Database License)

Products scanned by barcode are fetched from the Open Food Facts API (https://openfoodfacts.org) at use time and
kept in the user's own database. Open Food Facts data is available under the Open Database License (ODbL).

## barcode-detector and zxing-wasm (MIT License)

The barcode scanner uses [barcode-detector](https://github.com/Sec-ant/barcode-detector) and
[zxing-wasm](https://github.com/Sec-ant/zxing-wasm) (Copyright (c) Ze-Zheng Wu), MIT License, bundled as npm
dependencies; the ZXing C++ core is Apache-2.0.

## QG pixel art (app/public/qg)

The islands, decorations and agent characters of the Monde page were generated for this project with
PixelLab (https://www.pixellab.ai). Under PixelLab's terms the generated images belong to the project owner,
who publishes them here with the rest of Eterland under the MIT License. The map engine
(`app/src/lib/monde/engine.js`) is original code; its layout ideas (camera, depth sorting, agents walking
between desks) come from IA_QG by MericV (MIT License, https://github.com/MericV/IA_QG), no code copied.

## Anatomy model: BodyParts3D via open-anatomy-3d (CC BY 4.0)

`app/public/health/body.glb` (the body on the Santé page) is a reduced copy (skin, organs, muscles, bones; meshes
simplified and recompressed with glTF-Transform) of `anatomy-male.glb` from
[open-anatomy-3d](https://github.com/MervinR07/open-anatomy-3d) 0.1.0.
Credit: Anatomy: BodyParts3D © The Database Center for Life Science (CC BY 4.0). Modified by open-anatomy-3d,
CC BY 4.0, and reduced for Eterland. The credit line is shown under the hologram. License text:
https://creativecommons.org/licenses/by/4.0/ — see `licenses/open-anatomy-3d-ATTRIBUTION.md`. Not for diagnosis.

## three.js (MIT License)

The 3D hologram uses [three.js](https://threejs.org) (Copyright © 2010-2026 three.js authors), loaded only on the
Santé page.

## python-garminconnect (MIT License)

The Garmin connection (Réglages > Montres) uses [python-garminconnect](https://github.com/cyberjunky/python-garminconnect)
by Ron Klinkien and contributors. It is not affiliated with Garmin; it signs in like the Garmin Connect app.

## Finance: logos and prices
- Service logos in `app/src/lib/finance/services.js` and `networks.js`: Simple Icons (CC0 1.0), https://simpleicons.org.
  The names and logos belong to their owners and are only used to identify a subscription.
- Crypto prices: CoinGecko public API, credited on the page, https://www.coingecko.com
- ETF and share prices: Yahoo Finance's chart feed, which is not an official API and may stop working.
- Exchange rates: European Central Bank reference rates, through https://frankfurter.dev

## Notes: editor and formulas (MIT License)
- [Tiptap](https://tiptap.dev) 3 and its Markdown, table, list, image and mathematics extensions (Copyright © Tiptap GmbH), on
  [ProseMirror](https://prosemirror.net).
- [KaTeX](https://katex.org) (Copyright © Khan Academy and other contributors) draws the formulas. Both load only when a note opens.
