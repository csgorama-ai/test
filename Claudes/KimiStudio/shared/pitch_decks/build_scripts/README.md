# build_scripts

pptxgenjs scripts that generate PlacementHub pitch deck versions into the parent folder.

| Script | Output |
|---|---|
| `build_v01.js` | PlacementHub Pitch Deck v01 |
| `build_v02_kimi.js` | v02, Kimi "Professional Pitch Deck" template style |
| `build_v03_kimi.js`, `build_v05.js`, `build_v06.js`, `build_v07.js` | v03, v05, v06, v07, driven by a JSON spec and facts file |

Dependencies (pptxgenjs) are defined in `package.json` in this folder; run `npm install` here once. `node_modules/` holds the installed packages.

Run from `pitch_decks/`: `node build_scripts/build_v07.js [spec.json]`.

Scripts v03 and later read their default spec and facts JSON from `C:\Users\sandeep\Downloads\Claudes\KimiStudio\data\`, outside this workspace. Pass a spec path as the first argument to use another file. Assets are read from `../building_blocks/_assets`.