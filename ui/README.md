# UI engine (optional)

Small pieces for showing a family on your own web page. Nothing else in this kit needs them.

| Folder | What it draws |
| --- | --- |
| [`medallions/`](medallions/) | A flag for the birth country, a ship for a crossing, and a star for war service. Two or three share one capsule. |
| [`fan/`](fan/) | A fan chart and a tree of the same family, with six ways to color them: family line, evidence, birth region, number of records, ocean crossing, and war service. |
| [`maps/`](maps/) | A map of all places of a family, with a page for each place and small maps for a profile. It needs no map service. |
| [`routes/`](routes/) | Journeys on that map, with dated stops and sources. A solid line is a recorded trip, and a dashed line is a reconstructed one. |
| [`overlays/`](overlays/) | Old maps on top of today's map, with a blend slider and a line to compare the two. A small tool lays your own scan in the right place. |
| [`scans/`](scans/) | Any scan as a map: pins and a journey on a picture that cannot lie on a map, and a line to compare two pictures of the same place. |
| [`core/`](core/) | The shared colors, drag and zoom, the compare line, and a small `Family` class for ancestor numbers. |
| [`sample/`](sample/) | An invented family for the demo pages, and two journeys of Abraham Lincoln from pages of the National Park Service. |

The code is plain JavaScript modules and CSS. There is no build step and no dependency, and the modules load only the files that you give them.

## See the demos

```bash
python3 -m http.server 8000 -d ui
```

Then open <http://localhost:8000/medallions/demo.html>. The menu at the top leads to the other pages. A page opened directly from the disk stays empty, because browsers do not load modules that way.

## Solid means proved

This rule is the same in every piece. Only `"status": "confirmed"` gets a solid ring or pin, and only `"trip": "recorded"` gets a solid line. Every other status is dashed, and so is a status that is missing or misspelled. A guess can never look like proof by accident.

| Field | Allowed status |
| --- | --- |
| `origin` | `confirmed`, `inferred` |
| `crossing` | `confirmed`, `tentative` |
| `service` | `confirmed`, `probable` |
| a place | `confirmed`, `approximate` |
| `trip` between two stops | `recorded`, `reconstructed` |

For the link between a person and their child, use `evidence`: `record`, `reported`, `family`, or `lead`. A `lead` gets a dashed edge, and so does a person without a known grade.

## Use your own family

Copy `core/` and the folders that you want. `fan/` also needs `medallions/`, `routes/` also needs `maps/`, and `scans/` also needs `maps/` and `overlays/`. Then make a file like [`sample/family.json`](sample/family.json):

```json
{
  "people": [
    { "n": 1, "name": "Clara Solheim", "born": { "date": "4 May 1896" }, "died": { "date": "1983" }, "evidence": "record" },
    { "n": 2, "name": "Anders Solheim", "evidence": "record",
      "origin": { "code": "NO", "place": "Voss, Norway", "status": "confirmed" },
      "crossing": { "from": "Bergen", "to": "New York", "when": "1889", "status": "confirmed" } }
  ]
}
```

`n` is the ancestor number (Ahnentafel): the father of person `n` is `2n`, and the mother is `2n + 1`. [`fan/schema.json`](fan/schema.json) and [`medallions/schema.json`](medallions/schema.json) describe every field.

```html
<link rel="stylesheet" href="core/theme.css">
<link rel="stylesheet" href="medallions/medallions.css">
<link rel="stylesheet" href="fan/fan.css">
<svg id="fan" aria-label="Fan chart"></svg>
<script type="module">
  import { load } from './core/dom.js';
  import { Family } from './core/family.js';
  import { colorMode } from './fan/colors.js';
  import { Fan } from './fan/fan.js';

  const family = new Family(await load('family.json'));
  const fan = new Fan(document.getElementById('fan'), family, { onPick: n => fan.draw(n) });
  fan.recolor(colorMode('evidence', family).fill);
  fan.draw(1);
</script>
```

Every color is a `--kit-…` token in [`core/theme.css`](core/theme.css). Set a token again in your own CSS to change it. The theme follows the reader's system, and `data-theme="light"` or `data-theme="dark"` on `<html>` fixes it.

## Places and journeys

```html
<link rel="stylesheet" href="core/theme.css">
<link rel="stylesheet" href="maps/map.css">
<div id="map" style="height: 480px"></div>
<script type="module">
  import { load } from './core/dom.js';
  import { PlaceMap } from './maps/map.js';
  import { Journey } from './routes/routes.js';

  const world = await load('maps/world.json');
  const map = new PlaceMap(document.getElementById('map'), { world });
  new Journey(map, {
    stops: [
      { name: 'Bergen', lon: 5.33, lat: 60.39, when: 'May 1889', status: 'confirmed' },
      { name: 'New York', lon: -74.01, lat: 40.71, when: 'June 1889', status: 'confirmed', trip: 'recorded' }
    ]
  }).go(null);
</script>
```

`placesOf(people, spots)` in [`maps/places.js`](maps/places.js) turns a family file into pins. `spots` says where each place is, as in [`sample/places.json`](sample/places.json). A place without a spot comes back in `missing`, so that nobody disappears from the map unseen.

- **No map service.** The outlines are files in this folder, so no company learns which villages your readers look at.
- **Between two stops, the curve shows the order, not the road.** Add `via` points only when you know the path.
- **A journey over the Pacific** crosses the Pacific: the map goes on past 180°.
- **`journey.remove()`** puts back the pins that were there before.
- **The borders are today's borders.** A village can have belonged to another country when your family lived there.
- **County lines** load when the reader comes close to a state. This folder has Illinois, Indiana and Kentucky. For more: `python3 ui/maps/build_geography.py --counties IA WI`, or `--counties all`.
- **On a small map or a phone,** close pins merge into one pin with a number. A click on it zooms in.

## Old maps

```js
import { sheetControls } from './overlays/sheets.js';   // with core/wipe.css and overlays/sheets.css

const sheet = await load('overlays/sheets/illinois-1851.json');
sheetControls(document.getElementById('sheets'), map, [{ ...sheet, address: 'overlays/sheets/illinois-1851.webp' }]);
```

This adds buttons for the sheets, a slider that blends the old map with today's map, and a line to compare the two. Pins and journeys stay on top. The example has two maps from the Library of Congress: Illinois in 1851, and the railroads of 1860.

To add your own scan:

1. Find 12 or more towns on the scan, spread over the whole sheet. Write down the pixel of each town dot, and its longitude and latitude. [`sheets/colton-1860.points.json`](overlays/sheets/colton-1860.points.json) is a full example.
2. Check the towns: `python3 ui/overlays/georeference.py my-map.points.json --check`. For each town, the tool fits the sheet without that town and shows how far off the town is. A town with a large error is often a wrong pixel or a town with the same name.
3. Make the picture (needs Pillow): `python3 ui/overlays/georeference.py my-map.points.json --scan my-map.jpg`.

The page shows the typical error to your readers. An old map can put a village some kilometers from its real place, so do not read a pin on it as proof of a house. Check the rights of a map before you publish it. An archive can have its own rules for its scans, also when the map itself is old.

## Scans

A view of a town, a farm plat or a page of a register has no straight degrees, but it can still show where things happened. A place on a scan is a pixel, which any picture viewer can show you.

```html
<link rel="stylesheet" href="core/theme.css">
<link rel="stylesheet" href="maps/map.css">
<link rel="stylesheet" href="scans/scan.css">
<div id="town" style="height: 480px"></div>
<script type="module">
  import { load } from './core/dom.js';
  import { Journey } from './routes/routes.js';
  import { Scan } from './scans/scan.js';

  const town = await load('scans/pictures/springfield-1867.json');
  const scan = new Scan(document.getElementById('town'), {
    picture: { address: 'scans/pictures/springfield-1867.webp' }, size: town.size, label: town.title
  });
  new Journey(scan, { stops: scan.spots(town.stops) }, { most: 380 }).go(null);
</script>
```

- **`size`** is the width and height of the scan on which you counted the pixels. The picture on the page may be a smaller copy.
- **`scan.setPlaces(scan.spots(places))`** shows pins without a journey. Everything that a map can do works on a scan too.
- **Then and now:** with `other: { address, name }` and [`core/wipe.css`](core/wipe.css), a line divides the two pictures. Both must show exactly the same rectangle.

The example is a street block in Springfield, Illinois, in 1890 and in 2019. [`georeference.py`](overlays/georeference.py) turned the old map to the north and cut it to its `bounds`. For places in the United States, the National Map of the U.S. Geological Survey then gives an aerial picture of the same bounds, in the public domain. `WIDTH` and `HEIGHT` need the shape of the old map:

```text
https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer/exportImage?bbox=WEST,SOUTH,EAST,NORTH&bboxSR=4326&imageSR=3857&size=WIDTH,HEIGHT&format=jpg&f=image
```

Fire insurance maps are good for this, because surveyors measured every house. Our sheet of 1890 is about one meter off. The kit can find them: `python3 tools/loc_bridge.py sanborn --state Illinois --city Springfield`.

## Keep living people out

A page like this shows whatever is in its data file, and anyone who can open the page can also read that file. Hiding a person with CSS does not protect them. Leave living people out of the file, or put the whole page behind a login. The tree can start with someone who has died. See [`docs/PRIVACY_AND_ZERO_LEAKS.md`](../docs/PRIVACY_AND_ZERO_LEAKS.md).

## Tests

```bash
node --test ui/tests/*.test.js                  # Node 22 or newer
python3 -m unittest tests.test_ui_hygiene -v
```

The second one lets a sample file contain only names and places from a fixed list. To add a sample person, add the name to the list in the same change, so that a reviewer sees it.
