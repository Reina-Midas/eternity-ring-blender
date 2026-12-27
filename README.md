# Eternity Ring for Blender

Free Blender add-on for eternity rings with **square, rectangular, oval and round stones**. You choose the stone and the ring size; the add-on calculates how many stones fit and builds the setting around them, for renders and as a closed mesh for 3D printing and casting.

![White metal eternity ring with stones all around, made with the add-on](docs/render.png)

> **Kurz auf Deutsch:** Kostenloses Blender-Add-on für Memoireringe mit eckigen, ovalen und runden Steinen. Aus Steingröße und Ringweite berechnet es die Anzahl der Steine und baut Schiene, Fassung und Krappen als geschlossenes, sauberes Netz, für Renderings und als STL für 3D-Druck und Guss. Krappen in drei Formen, längere Krappen und Fassmarkierungen für den Edelsteinfasser, Gewicht für jedes Material über die Dichte. Die Oberfläche ist auf Englisch. Fragen gern auf Deutsch als [Issue](https://github.com/Reina-Midas/eternity-ring-blender/issues).

## Features

- **Stones:** step cut (square or rectangular) and brilliant (oval or round), any size, with measured height if you have the real stones
- **Styles:** Classic, one solid band with an optional wave, or Open gallery with two rails
- **Prongs:** round, V or square, with adjustable width, height and notch
- **Seats:** bars, prongs only, or directly on the band
- **For the stone setter:** longer prongs and light setting marks where the stones go in
- **Weight:** choose a common metal or enter the density of your own material, for example white gold with palladium, stainless steel or resin
- **My styles:** save up to three setups of your own; the ring size stays free
- **Reset settings:** one click back to the starting values; ring size, stone, style and metal stay
- **Warnings** in red instead of locked sliders: the panel tells you when metal gets too thin or a notch too shallow, and you decide

![Six rings: different prongs, seats and stones](docs/variants.png)

![Yellow gold eternity ring with rectangular step-cut stones and V prongs](docs/yellow-gold.png)

## Installation

1. Download `eternity_ring-0.17.1.zip` from the [latest release](https://github.com/Reina-Midas/eternity-ring-blender/releases). Do not unpack it.
2. Drag the zip into the Blender window and confirm. Or use **Edit → Preferences → Add-ons → ▾ → Install from Disk…**
3. In the 3D view press **N** and open the **Eternity** tab.

Made for Blender 4.2 or newer, tested with Blender 5.3 on Linux. No internet connection needed.

## How to use it

1. Click **Use millimetres in this scene**. One Blender unit is one millimetre.
2. **Add → Mesh → Eternity Ring**.
3. Set the **inner diameter** and the **stone size**. The add-on finds the number of stones.
4. Choose style, prongs and seat, then change whatever you like.
5. **Check and weigh** tests the mesh and shows the weight.
6. **Export metal as STL** exports the metal without stones.

| For a render | For printing and casting |
|---|---|
| ![Ring with stones in the viewport](docs/ready-to-render.png) | ![Metal only, with longer prongs and setting marks](docs/ready-to-print.png) |
| Finished prongs, stones visible | **Longer for setting** and **Setting marks** switched on |

### Warnings

The panel shows in red what could cause trouble. Nothing is locked: you decide.

<img src="docs/warnings.png" width="351" alt="Four red warnings in the panel: small gap, little metal outside the stones, thin band, soft fine gold">

### Useful to know

| Setting | What it does |
|---|---|
| Min gap / Max gap | Space between two stones. If the gap would be larger than Max gap, one more stone is added and the setting is raised a little |
| Notch | How deep a stone goes into a prong. 0.15 to 0.25 mm is a good depth for daily wear |
| Lower stones / Finger gap | Bring the stones closer to the finger |
| Setting marks | Light grooves that show the stone setter where to cut the notches. The final notch is cut by hand |
| Density | Ask your caster or supplier. The weight is that of the finished ring, without sprues or casting allowance |

The stones are simple models for planning and rendering. The add-on brings basic materials; the picture at the top uses other materials and lighting.

**Before you cast:** the add-on checks the mesh, not whether a design is strong enough. Please make a test print, and talk to your caster and stone setter first.

## What this add-on is, and what it is not

It makes one kind of ring and tries to do that one well: from the stone and the ring size to the prongs, with help for the stone setter. If you need a complete toolbox for all kinds of jewellery, have a look at [JewelCraft](https://github.com/mrachinskiy/jewelcraft).

## How the mesh is built

The ring is not joined from parts. A grid of cells is laid around the finger, some cells are filled with metal, and only their outer faces become the mesh. The result is always one closed cage made of quads, and Blender's Subdivision modifier rounds it. There are no Booleans: even the setting marks are part of the same mesh.

`geometry.py` is plain Python and does not need Blender; `__init__.py` holds the panel and the operators.

## Tests

```bash
python tests/test_geometry.py      # geometry, without Blender
NO_RENDER=1 blender --background --factory-startup --python-exit-code 1 --python tests/blender_check.py -- GALLERY 0 ROUND /tmp
blender --background --factory-startup --python-exit-code 1 --python tests/blender_marks.py -- 0
```

The Blender tests build many combinations of stones, prongs and seats and check that the mesh is closed, that the stones do not sit inside the metal and that the STL file is correct.

## How it was made: human in the loop

- **Human (Walkyria Espitia, Reina-Midas):** idea, jewellery knowledge, all design decisions and proportions, testing in Blender and the decision to publish.
- **AI (Claude Code):** code, tests and documentation, following these decisions.

## Questions and ideas

Please open an [issue](https://github.com/Reina-Midas/eternity-ring-blender/issues), in English, German or Spanish. Issues are public, so please leave out confidential data.

## License

[GPL-3.0-or-later](LICENSE). The rings you make with the add-on are yours, also for commercial work.
