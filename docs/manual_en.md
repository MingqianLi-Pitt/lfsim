# LFSim manual

For LFSim 1.6.0 and Blender 5.3.

## What this manual gets you

Work through chapters 1 to 6 and you will have prepared, shot and reviewed one real large format location shoot:

- before the shoot, you build the place, the person, the camera, the light and the exposure on the computer, pick the time, and export a shooting plan to take with you;
- on the day, you shoot from the plan and know what to change when your meter disagrees with it;
- afterwards, you record how the sheets came out, so the add-on is more accurate next time.

You don't need to know Blender. Every step says what to click and what you should see when it worked.

| Chapter | What you do | About |
|---|---|---|
| 1 | Install Blender and LFSim | 10 min |
| 2 | Learn to look around and move things in Blender | 15 min |
| 3 | Open the demo and play | 10 min |
| 4 | Prepare a shoot on the computer | 1–2 hours |
| 5 | On location: scouting, calibration, the day | as needed |
| 6 | Review afterwards, so next time is more accurate | 20 min |
| 7 | A second location, indoors, maps that won't download, and more | when needed |
| 8 | My settings and my gear | when needed |
| 9–11 | Questions, quick reference, glossary | any time |

The whole manual uses one example: a full-length portrait of "Model A" at "Location A", 4×5, 210 mm lens, Kodak Portra 400, one sheet on an overcast afternoon and one after sunset in the blue hour. Use your own place, person and gear instead.

**How this manual is written**

- **Bold** is a button or menu to click, named as on screen.
- "→" means click through, e.g. **Edit → Preferences**.
- Keys are written **Ctrl + S**, numpad **0**. The numpad is the block of number keys on the right of the keyboard.
- LFSim's sidebar panels are numbered in order: ① Location and people, ② Time and weather, ③ Camera, ④ Lights and shaping, ⑤ Exposure and metering, ⑥ Shots and export. At the top is the unnumbered **LFSim Overview**, at the bottom **Project**.
- Each panel has a **?** next to its title with two or three sentences on that step.
- A panel shows only what you need most. The rest is in folded sections (such as **More settings**, **Lens values**, **More tools**, **Advanced**); click the small triangle to open one.

## 1 Install Blender and LFSim

**Blender**: download Blender 5.3 from blender.org and install it.

**LFSim**: do this once, and again for each new version (it replaces the old one).

1. Open Blender, menu **Edit → Preferences**.
2. Choose **Get Extensions** on the left, click the small arrow **⌄** at the top right, choose **Install from Disk…**.
3. Pick `lfsim-1.6.0.zip` and click **Install from Disk**. Don't unzip it.
4. For the "sculpture" and "real human" people you also need MPFB: type `MPFB` in the search box at the top of the same page and click **Install**. Without it people are mannequins.
5. Close Preferences, quit Blender and open it again.

You should see: "Welcome to LFSim" when Blender opens. Click **Beginner setup**, tick what you need and click **OK**:

- Emulate numpad: tick it on a laptop without a numpad; the number keys along the top then work as the numpad.
- Emulate 3-button mouse: tick it without a mouse wheel; **Alt + left drag** then works like a middle-button drag.
- Zoom toward the mouse: the wheel zooms toward where the mouse points.
- Render on the NVIDIA card: tick it if you have one; rendering is much faster.
- Allow online access: off by default. Downloading sites, terrain, forecasts and realistic materials needs it; tick it only if you agree.

The interface language follows Blender: Chinese if Blender is in Chinese, English otherwise. Restart Blender after changing its language.

## 2 Look around and move things in Blender

Keys only work while the mouse is over the 3D view in the middle. Try each item in a new file; you'll use them all the time.

**Open LFSim**

With the mouse over the 3D view press **N**: a sidebar opens on the right. Click the vertical **LFSim** tab.

**Looking around**

- Orbit: hold the middle mouse button (wheel) and drag.
- Zoom: the wheel. Slower: hold **Ctrl** and drag up/down with the middle button.
- Pan: hold **Shift** and drag with the middle button.
- Zoom to something: left-click it, press numpad **.** (period).
- See the whole scene: **Home**.
- Look through the camera: numpad **0**, again to leave. In the camera view the wheel only enlarges the picture, it doesn't change the focal length.
- Without a keyboard: at the top right of the 3D view, drag the coloured axis ball to orbit, the magnifier up/down to zoom, the hand to pan; the camera icon looks through the camera.
- Laptop touchpad: pinch to zoom. After the beginner setup, **Alt + left drag** works like a middle drag.

The overview also has four view buttons: **Camera** looks through the camera; **People** turns to a person (the selected one); **Cursor** centres on the 3D cursor; **All** shows the whole scene.

**Selecting and moving**

- Select: left-click. Clicking a real human's body, hair or clothes selects the whole person; clicking a light's head, softbox or stand selects the whole light.
- Move: select, press **G**, move the mouse, left-click to confirm, right-click to cancel.
- Along one direction only: after G press **X**, **Y** or **Z**.
- Turn: select, press **R** then **Z** to turn on the spot.
- **Keep on ground** in the overview is on by default: people stay on the surface under their feet and step onto stairs and low walls; lights, reflectors and the camera keep their height above the ground (press G then Z to raise or lower them). If something floats or sinks, select it and click **Put on ground**.

**The 3D cursor**

The small red-and-white ring on the ground. It's only a position and is never rendered; it tells the add-on "put it here".

- Move it: **Shift + right-click** where you want it.
- Back to the origin: **Shift + C** (the view also zooms out).

**Save and undo**

- Save: **Ctrl + S**. Save before big changes.
- Undo: **Ctrl + Z**. Downloading a site can't be undone.

**Not sure what to do next**

Look at **Next** in the overview: from how far you've got, it says what to click next.

**If the view is a mess**

Click **Restore view** at the top of the overview: solid display, no wireframe or x-ray, nothing selected, looking at the person. Whatever you pressed by mistake, click this first.

## 3 Open the demo and play

The demo is a portrait in front of the Palace of Fine Arts in San Francisco, with a person, a camera, a light, a reflector and two shots already set up. Seeing a finished project first tells you where chapter 4 is heading.

1. Click **Demo** in the overview and confirm. It opens a new file; unsaved changes in the current file are lost, so save first.
2. The first time, it downloads the buildings, trees and terrain around the Palace. The status bar shows progress; it takes from tens of seconds to a few minutes. The interface is slower while downloading but still works.
3. When it's done press **Ctrl + S**, so it doesn't download again next time.

You should see: a dome (an approximate model), "Model A" in front of it, a light with a softbox and a reflector beside her; two saved shots in ⑥.

Try:

- Click **Light** in the overview and drag the light (select it, press G): the picture follows at once.
- Click **Render a preview**, choose **Film** from the small arrow next to it: a window renders slowly. Blender stays usable meanwhile; Esc stops it.
- In ⑥ pick "Blue hour · fill" and click **Switch to selected**: the time and the lights change to that shot.
- In ⑥ click **This location's plan**: a finished plan opens in the browser. You'll export your own at the end of chapter 4.

## 4 Prepare a shoot on the computer

This chapter goes from an empty file to a shooting plan you can take on location. The order is the order of real preparation: decide what to shoot, then build the place, place the person, set up the camera, choose the time, light, meter, and export.

### 4.1 New file

1. Menu **File → New → General**. The grey cube, light and camera of a new file are removed when you start a project.
2. **Ctrl + S**, e.g. as `ModelA_location.blend`. Exported plans go into the `lfsim_shots` folder next to it, and before each export the add-on saves `_lfsim备份.blend` (a backup) beside it.

### 4.2 New project

1. Click **New** in the overview. A form opens:
   - Project name: `Model A location`
   - Client, purpose, style, deliverables: fill in what you know; they're printed at the top of the plan. Leave them empty for now if you like.
   - First location: **Search an address / paste coordinates or a map link**. For a place with no map, choose **Empty location (flat)** (see 7.3).
   - Address or coordinates: the address or name of Location A. Most precise: right-click the spot in Google Maps, click the numbers on the first line, and paste them here.
   - Location name: `Location A`
   - Format: 4×5. Lens: choose **Decide later** if unsure; you can change it in ③ any time.
   - Film: Kodak Portra 400
   - Subject: `Model A`, height `1.60`
   - Date: a week from now by default; change it to your shoot day; time 15:00
2. Click **OK**.

You should see: the camera, a mannequin and a meter point at the origin; the status bar says it's downloading buildings, trees, roads and terrain, and you can keep orbiting meanwhile; then buildings, trees, lawns and terrain appear together. Press **Home** for the whole view. The time zone and daylight saving are looked up for you.

Press **Ctrl + S** after the download.

If you saved your own defaults (chapter 8), the form is filled in for you.

### 4.3 Check the site

The map comes from OpenStreetMap. It's good enough in most places, but not every building has a height. Building heights decide where shadows fall and when the sun goes behind them, so spend a few minutes checking.

1. **Position**: Shift + right-click to put the 3D cursor on a spot you recognise, such as a corner. ① → Advanced → **Latitude/longitude of the 3D cursor**; paste the numbers into Google Maps and check it's the same spot.
2. **Building heights**: orbit around. If a building is clearly too low or too high (buildings without a height use a default number of floors), left-click it, then ① → Advanced → **Set building height**, in metres or floors. Estimate from street view, photos or the number of floors: about 3 m a floor.
3. **Trees**: ① → Advanced → **Winter (bare trees let light through)**. On for winter, off for summer. Then click the small refresh button next to **Import real site** to rebuild with the new setting without downloading again.
4. **Range**: only buildings within the **radius** in ① are downloaded. If a tall building further away blocks the sun, increase the radius and click **Import real site** again.
5. **Terrain**: the grey box says where the terrain data came from. In most of the US it is **USGS 3DEP**, one point every metre (a little coarser when the radius is over 300 m), so grassy slopes, mounds and river banks show. If it says 20 m or 90 m there is no fine data here: small slopes and steps may not show, and you get a yellow warning.
6. **Things on the ground**: lawns, squares, car parks and water are painted onto the terrain and follow the slope. Paths and roads follow the ground between junctions too; a bridge is a straight deck and doesn't drop into the valley; roads in tunnels are left out. Steps are drawn at about 16 cm a step, and retaining walls and walls are real walls (1.2 m and 1.5 m when the map gives no height). All of this comes from OpenStreetMap: what the map doesn't have, the scene doesn't either.

You should see: looking out from where you'll shoot, the buildings and trees look like you remember, or like street view; on a slope, the person stands with their feet on the grass.

Sites downloaded before 1.6 download once more when you click **Import real site**, to get the 1 m terrain.

### 4.4 Place the person

1. Select the mannequin (left-click), press **G**, drag it to where she'll stand, left-click.
2. Press **R** then **Z** to turn her roughly toward the camera.
3. Look: in ① click **Mannequin / Sculpture / Real person**. Use the mannequin or the sculpture while working and switch to the real person for final pictures; it's slower.
4. A second person: **Add person**, fill in name and height, then move the mouse over the ground and click to place.
5. Sitting on steps, kneeling, standing on a box: select the person, tick **Keep height above ground** in ①, then **G** and **Z** to the height you want. Moving her afterwards keeps that height instead of putting her back on the ground.
6. To use a scan of the model herself or an AI-made figure, see 7.8. When she sits, looks down or turns: in ① → **Face position and ground** set a **Face target**: an Empty at the face, or the armature plus a head or eye bone. Meters, light aim and focus then follow the real face; its position is shown below.
7. When roofs, props or furniture make people or stands land in the wrong place: put the real ground in a collection and pick it as **Ground collection**; only objects in it count as ground.

You should see: the person stands on the ground, not floating or sunk.

### 4.5 Set up the camera and compose

A view camera is usually kept level, and you frame with rise/fall and shift instead of tilting the whole camera, so verticals stay straight. The add-on's camera works the same way.

1. In ③ choose the format (e.g. 4×5) and the orientation. There are no camera bodies: each format brings generic bellows and movement limits.
2. Lens: **210 mm · portrait**. The list holds generic lenses by focal length. If yours differs, open **Lens values**: focal length, maximum aperture, image circle and longest bellows can all be changed; an edited lens is called custom in the plan.
3. Left-click the person, then **Level and aim**: the camera turns toward her but stays level.
4. **Focus selected**: focuses on her face.
5. Press numpad **0** to look through the camera. The yellow frame is what the film really records (when **True frame** is on).
6. To change the framing:
   - Move the camera: select it, G, drag, then click "Level and aim" and "Focus selected" again.
   - Too high or low: **front rise/fall** in **Movements**, positive is up. Left/right: **shift**.
   - To see the camera and person from above: numpad **7**.
7. ③'s grey box shows the lens's maximum aperture, the bellows draw, the depth of field, and, from your longest bellows, the longest lens you can focus at this distance. The aperture is set in ⑤, not here. The movement limits are in ③ → Advanced; set them for your camera.

You should see: she's where you want her in the frame, and verticals are straight.

### 4.6 Focus and movements

For a full-length portrait you usually want everything from the ground at her feet to her face sharp. A view camera lays the plane of sharp focus down with front tilt instead of stopping down a lot.

**Lay the plane of focus on the ground**

1. Make sure the camera is level ("Level and aim" does that).
2. In ③ click **Focus plane on the ground**. From the camera's height above the ground under it and the focal length, the add-on sets the front tilt and the bellows so the plane of sharp focus lies on the ground.
3. Tick **DOF range** to see the sharp range in the camera view.

The ground is now sharp near and far. She is standing, so her head is above the ground, and the further from that plane the softer; you usually stop down a little in ⑤, or use three-point focus.

**Three points sharp at once: three-point focus**

For example her feet, her face and a tree in the distance.

1. Hold **Shift** and left-click those three things, exactly three (a person counts as her face).
2. In ③ click **Three-point focus**. The add-on sets front tilt, swing and bellows so the plane of sharp focus passes through all three.
3. If the three points can't share a plane, it tells you the error.

**Check on the ground glass**

1. Choose **Ground glass** from the arrow next to **Render a preview** and click it. You see the focusing screen as under the dark cloth: upside down and reversed, dim, brighter in the middle. That's normal.
2. To look at the face with a loupe: select her, ③ → **Ground-glass preview options** → **Point the loupe at the selected object**, then render a ground glass preview again.
3. **Viewing aperture** is wide open by default, as when you focus on location.

To set all movements back to zero: ③ → Movements → **Zero movements**.

### 4.7 Choose the time and weather

1. In ② fill in year, month, day and time. Decimals work: 15.5 is 15:30.
2. Four buttons jump to **Noon**, **Golden**, **Sunset**, **Blue hour**.
3. Pick the nearest weather: clear, thin cloud, overcast and so on. For clear or thin cloud there is also **Air**: very clear (after rain, winter, high altitude), normal, hazy (muggy summer, cities), very hazy. The hazier the air, the weaker the direct sun, the brighter the sky, and the softer the shadows.
4. If the shoot is within 16 days: open **Weather forecast**, click **Get weather forecast**, then **Use the forecast weather**. The weather becomes **By forecast**: the direct sun and sky light come straight from that hour's forecast irradiance (how much direct sun, how much sky light), converted to illuminance; if the forecast is half cloudy, you get half cloudy. The grey box shows the forecast direct, diffuse and clearness.

**How far to trust it**: when fetching, LFSim also gets three independent weather models: European (ECMWF), American (GFS) and German (ICON). The grey box says whether the three **agree**, **differ somewhat** or **disagree strongly** for that hour (by how much cloud and direct sun), and the forecast panel has a line for each day. When they disagree strongly the one-click check warns you: the light may be nothing like the simulation, so plan for both sun and cloud. Three models can also be wrong together; agreement just makes it more trustworthy.

**Has the forecast changed**: click **Get weather forecast** again and it remembers the previous numbers. When cloud or direct sun for the same hour changes a lot, the grey box says e.g. "Since the last fetch: cloud +40%, direct −300 W/m²". The closer the shoot and the steadier the forecast from fetch to fetch, the more you can rely on it.

**Air from the forecast**: forecasts within 5 days also carry aerosol optical depth (haze and dust in the air), which LFSim turns into turbidity: **Use the forecast weather** picks the **Air** setting for you, and under By forecast heavy haze takes some direct sun and brightens the sky, shown as "Haze in the forecast: direct sun reduced by …".

If a **By forecast** time is outside the forecast, or no forecast has been fetched, it uses overcast for now, with a warning in the grey box and in the one-click check. Forecasts are wrong sometimes too: fetch again a day or two before the shoot.

You should see: the grey box shows the sun's height and direction, sunrise and sunset, golden hour and blue hour, and the modelled illuminance.

**Not sure which time is best?** Both tools below make a page of small pictures to compare in the browser:

- **Comparison renders**: ⑥ → **Comparison renders** → **Compare times**, choose from/to and the step. The same shot is rendered at each time and metered automatically. **Compare weather** does clear, thin cloud, overcast and heavy overcast at one time.
- **Time sweep**: click **Time sweep** in ⑥, choose the number of days, the hours, the step, and the weather (forecast, or one row clear and one overcast). It renders in the background; Esc stops it. The table has times across and dates down; each cell shows the sun's height, roughly how many lux on the face, and the shutter speed.

Shutter speeds are estimated from the last metering; meter again on location before you shoot.

### 4.8 Ways to look at the picture

The overview has three:

- **Place**: shapes only, fastest. For placing things and composing.
- **Light**: lights and sky in real time; dragging a light shows the change at once. It's approximate and ignores tilt and swing.
- **Render a preview**: one exact picture in its own window. Choose the look from the small arrow:
  - **Photo**: no film curve.
  - **Film**: the film's colour and contrast, closest to the developed sheet.
  - **False colour**: colours show how many stops each area is above or below mid grey, so blown highlights and blocked shadows are obvious.
  - **Ground glass**: see 4.6.

If previews are slow, lower **Render long side (px)** in ③ → Advanced.

### 4.9 Lighting (skip on an overcast day without lights)

**Add a light**

1. Select the person, click **Add light** in ④: choose a preset (speedlight, pocket strobe, location strobe, studio strobe, COB light, LED panel, tube, tungsten fresnel…), a modifier (softbox, octa, beauty dish, umbrella, grid, snoot…), stand, azimuth, elevation and distance. The light aims at her face.
2. **Select a light**: click any part of it in the view, the head, the softbox or the stand, and the whole light is selected; or click its name in ④'s list of lights. Click **×** next to a name to delete a light.
3. **The four you change most** are on top: preset, modifier, power (in stops: 0 is full power, -1 half), colour temperature.
4. **Everything else** is under **More settings**, all editable: flash or continuous; for a flash the energy (Ws) and guide number (changing the energy updates the guide number); for a continuous light the watts and the illuminance at 1 m (changing the watts updates the illuminance); the CCT range and lowest power; without a modifier, the beam angle and the size of the emitting surface (panels and tubes light from their surface); gels, stand and measured reading. When a light is set up the way you like, **Save as my light** puts it in every preset list.
5. To move it: select it and press **G**. To go around her: **Drag around subject**: mouse left/right goes around her, up/down changes the height, the wheel the distance; left-click confirms.
6. For a classic portrait light: select the light, click **Classic positions** and pick butterfly, loop, Rembrandt, split, rim or clamshell, and the side. The distance stays the same.
7. **Lights differ in colour** (**Emitter** under **More settings**):
   - **LED**: same colour at any power. Bi-colour lights are usually dimmer at the warm end: **Warm-end output** is 85% by default; set it for your light. In between it changes smoothly, and the light's info shows "xx% output at this colour".
   - **Tungsten**: gets warmer when dimmed, about 8% lower K per stop (3200 K one stop down ≈ 2950 K). The info shows the real colour temperature now.
   - **RGB** (pocket, panel, tube and COB presets): a **White / Colour** switch appears. White sets the colour temperature and **Green/magenta**; Colour picks a colour, and the more saturated it is the dimmer it gets (pure red is about 1/5 of white), as on real RGB lights.

**Reflectors, silks and flags**

- **Add reflector**: choose a size and a face (white, silver, gold, black, and mirrors for a hard patch of light). Select it and click **Aim reflection**: it turns to bounce the sun (or the chosen light) onto her.
- **Add silk / flag** (in ④ → **More tools**): with a light selected, a silk goes between the light and her; with no light selected it goes beside her. A flag blocks light to make one side darker.
- **Add hazer** (also in **More tools**): an 8×8×3.5 m box of haze around her, so light beams show and the air takes a little contrast. Select it to set **Visibility** (light haze 30–50 m, visible beams 10–20 m, thick smoke 2–5 m) and size. Haze shows in renders and Light view; metering counts the light it takes; renders and metering get slower.

**Setting the power**

The easiest way is by ratio: meter first (4.10), select the light, then ⑤ → Metering → **Set power by ratio**, e.g. +1: at the meter point the light is then one stop brighter than the natural light.

**Keep the lights out of the picture**

- ④ → **More tools** → **Frame check** lists lights, stands and reflectors inside the frame.
- To see stands and softboxes in previews: **Show stands in renders** in the same place.

### 4.10 Metering and exposure

The add-on meters like an incident meter: the meter point is in front of her face, facing the camera, and measures the light falling on her.

1. In ⑤ choose film, ISO, shutter, aperture and filters. The aperture is only set here: ◀ ▶ beside it move a third of a stop and never go wider than the lens; the shutter menu is in third stops too. Both count the way light meters do (f/11 as 11.3, 1/60 as 1/64) and show the numbers marked on the lens and shutter.
2. Meter points: a new project already has one in front of her face. For more: select a person and click **Add meter point**; to meter somewhere else, select nothing, click **Add meter point** and click in the scene.
3. Click **Meter**. After a few seconds each meter point shows:
   - the ambient light in lux and EV;
   - how much of it is natural light, and how many stops brighter the lights are;
   - with flash, the flash amount;
   - the aperture an incident meter would suggest;
   - whether the current settings are right, or over/under by how many stops.
   - **the colour of the light**: kelvin, how many mired warmer or cooler than the film (daylight film, 5500 K), greenish or magenta. When it is far off it suggests a lens filter (81, 82, 85, 80 series); a button such as **Add 81A** fits it. With daylight and lights mixed it says which light is cooler or warmer than the daylight and which CTO/CTB gel matches it, with a button that puts it on the light. Meter again afterwards.
4. If it's wrong, change the shutter or aperture and click **Meter** again. If you only changed a light's power or switched it on/off, the second reading is instant.

Bellows, filter and reciprocity corrections are already included; ⑤'s grey box lists each one.

**More detail**

- **Measure face lighting ratio**: select the person and click it: it meters both sides of her face, says which side is brighter, by how many stops, and the ratio 1:n.
- **Place in zone N**: use it like a spot meter. Select something (a white wall, her face), choose the zone, and whether to change the shutter or the aperture. For her face on zone VI, choose VI.
- **Zone analysis**: renders a small picture and reports on the whole frame: which zone the middle is in, what share of highlights exceed the film's latitude, what share of shadows block up, which zone the face is in.

You should see: the overview's third line reads "… lux on the face · exposure right". If a reading says "out of date", you've changed the time, a light, the camera or a position since: meter again.

### 4.11 Save shots

A shot = camera position, lens, time and weather, lights, exposure, saved together. Each shot is one section of the plan.

1. In ⑥ type a name, e.g. `Overcast afternoon · full length`, and the notes, number of sheets and bracketing (e.g. `0, +1/3`).
2. Click **Save as new shot**.
3. To overwrite after changes: select it in the list and click **Overwrite selected**. To go back to a shot: select it and click **Switch to selected**. To remove one: **Delete selected**.

**A second shot in the blue hour**

1. In ② click **Blue hour**, set the weather to thin cloud.
2. In ④ add a warm light (a CTO gel, for example).
3. In ⑤ click **Meter** and set the suggested shutter. Blue hour shutters are often over a second; reciprocity is already included.
4. In ⑥ change the name, e.g. `Blue hour · warm light`, and click **Save as new shot**. Don't click "Overwrite selected": that replaces the overcast shot.

### 4.12 Check everything

Click **Check everything** in the overview. It meters every meter point, checks for gear in the frame, runs a zone analysis, and lists warnings in the overview, for example:

- a stand is in the picture;
- a meter point is over or under by some stops;
- highlights exceed the film's latitude, shadows will block up;
- the shutter is slow enough for the person to move;
- reciprocity needs many stops and the colour will shift;
- the sun is below the horizon and the blue hour is over;
- the forecast weather is risky.
- **Metering trust**: the camera is an ordinary camera, there are ordinary Blender lights, glowing materials, a non-LFSim sky, or two cameras share camera data. Then renders show positions only and are not an exposure reference.

Switch to each shot and check it.

### 4.13 Export the shooting plan

1. Click **This location's plan** in ⑥.
2. A web page is written into the `lfsim_shots` folder next to the .blend file and opened in the browser. On a phone it's one shot per screen; you can print it or save it as PDF.

The plan contains:

- **Schedule**: shots in time order, with warnings when shots are too close together, how long it takes to walk between locations, or when too many shots fall in the blue hour.
- Per shot: preview pictures, a plan view and a side view of the set-up, camera and movement settings, the lighting table, exposure, the on-set procedure, risks.
- **If the reading on site differs**: what shutter to use if the light is 1/3, 2/3 or 1 stop brighter or darker than expected.
- **Clear / overcast backup exposures**: for when the weather differs from the plan.
- The gear list.

**Lighting setup picture**: click **Lighting setup picture** in the overview. A separate observer camera shows the whole set from outside: lights, modifiers, stands, reflectors and the view camera on its tripod, the clearest way to show an assistant where things go and how high.

- Leave the view on **Auto**: it finds the direction with the least hidden. Or pick from the camera side, left, right, from behind the subject, or top (top is most like a lighting diagram).
- Columns, walls or buildings in the way are hidden from the observer only; shadows and reflections stay, and a cut column leaves a dark ring where it stood.
- A stand or tripod foot hanging over an edge (bridge, step) or going into a wall is reported.
- The picture goes into `lfsim_shots/setup`, with a .json next to it listing each light's and the camera's position, height and distance. The scene is exactly as before afterwards.

Other exports:

- **Export only this shot's sheet**: one page, just this shot, to print and keep with the holders.
- **Whole project (all locations)**: one plan for several locations (see 7.1).
- **Include previews** and **Long side**: whether the plan has pictures and how big. Bigger is slower.

The preparation on the computer is done.

## 5 On location

### 5.1 Scouting: go once beforehand if you can

Take your meter and go at the time of day you'll shoot. What you bring back makes the plan much more accurate.

**Record the location**

In ① → **Scouting notes**: how to get there, permits, power, the best time in your view, notes, and **Add scouting photo**. These are printed in the plan.

**Calibrate the sky to your meter**

The sky brightness is a model. Meter it once on location and the add-on uses your reading for that place from then on.

1. On location, stand where she'll stand, meter incident toward the camera, and note the EV at ISO 100, with the date, time and weather.
2. Back at the computer, set ② to the date, time and weather of that reading.
3. Put a meter point where you metered (the one in front of her face is fine).
4. ⑤ → Advanced → **Calibrate sky from a measurement**, enter your EV, OK. The add-on switches the artificial lights off, looks at the sky only, and scales it to match your reading.

You should see: **Calibration factor** in ② → Advanced is no longer 1. Click **Meter** again: the reading matches yours.

**Calibrate your lights**

Light presets are generic estimates. Measure your own light once:

1. Light at full power, no gel, meter on axis at 1 m.
2. Select the light and fill in **Measured at 1 m** in ④ → **More settings**: lux for a continuous light; for a flash, the f-number at ISO 100, e.g. 22.
3. To use it in every future project: **Project → My gear → Save measured values to the gear library**. You can also keep all of the light's values with **Save as my light**.

### 5.2 The shoot day

1. Open the plan and follow the schedule.
2. At each shot, meter in front of her face first and compare with the plan's expected reading.
3. If it differs, look at **If the reading on site differs**: e.g. 2/3 stop brighter, and the table gives the shutter. If the weather is completely different, use the **Clear / overcast backup exposures**.
4. After each sheet, record it on the laptop or phone (or later): switch to the shot in ⑥, then **Project → Shoot log and review → Log a sheet**. The planned aperture, shutter and expected light are filled in; you only enter:
   - **Holder / side**: e.g. 3A;
   - **f/** and **s**: the aperture and shutter you really used;
   - **Measured lux** or **EV**: your meter's reading;
   - **Notes**.

## 6 Review afterwards, so next time is more accurate

Take twenty minutes when the film is back. The add-on learns two things from your records: whether your film and development really come out brighter or darker, and how the light on location compared with the model.

1. Open the project, **Project → Shoot log and review**, and select each record in the list:
   - **Developed**: right, or over/under by 1/3, 2/3 or 1 stop;
   - **Scan file**: pick the scan;
   - **Satisfaction**: 0 to 5.
2. Under the list a summary appears, e.g. "Portra 400: average +0.33 stop (3 sheets)", "Sky overcast: measured is ×1.41 the model".
3. Click **Write review results to the library**.

What changes afterwards:

- Next time you use the same film, exposure includes your offset. One record only counts for a little; the more you record the more it trusts them, fully after about six sheets.
- The sky offset is stored per weather. In your next project ② → Advanced shows **Use the calibration from your reviews**; one click applies it.

**Keep what you made**

- The location: ① → Scouting notes → **Save to location library**. Next time "First location" in the new project form lists it, with coordinates, notes and the downloaded site; nothing to download again.
- The lighting: select the person, **Project → My config and libraries → Save as lighting recipe**. Elsewhere, select a person and **Apply lighting recipe**: the lights are placed in the same positions relative to her and the camera. A few recipes come with the add-on.
- The person: **Save to people library** keeps name and height; **Add from people library** later.

## 7 Other situations

### 7.1 A second location

One location is one scene.

1. In ① click **Add another location** and name it, e.g. `Location B`. Format, lens, film and date are copied.
2. Type the address in ①'s search box, click **Find**, then **Import real site**.
3. If ③ has no camera, click **New view camera**; in ① **Add person**; in ⑤ **Add meter point**.
4. Then repeat 4.3 to 4.11.
5. To switch location: the scene name drop-down at the top right of the Blender window.
6. To export every location: **Whole project (all locations)** in ⑥. The schedule is laid out per day, including walking time between locations.
7. Each location has its own sky, weather, sun and render settings; changing one never changes another, also for scenes copied with Blender's own copy.

### 7.2 Carry on with a project

1. **File → Open Recent** and pick your .blend file.
2. Press **N** and click **LFSim**.
3. In ⑥ select a shot and click **Switch to selected**.
4. To keep changes: **Overwrite selected**; to keep both: change the name and **Save as new shot**.
5. Readings marked "out of date": click **Meter** in ⑤ again.
6. **Ctrl + S**.

### 7.3 Indoors, or places with no map

There are no dedicated indoor tools, but you can build the room from boxes.

1. In the new project form choose **Empty location (flat)** as the first location.
2. Paste the place's coordinates (the numbers from right-clicking in Google Maps) into ①'s search box and click **Find**; don't click "Import real site". The sun, sky and time zone use this position; set the time in ②.
3. Walls: menu **Add → Mesh → Cube**, **S** to scale, **S** then **X/Y/Z** to stretch in one direction, G to move. Make the walls, floor and ceiling; leave the windows open and the light comes in through them.
4. Get the sun's direction right: set **North offset (°)** in ② → Advanced to match the real north (the camera view has a north arrow).
5. People, camera, lights and metering work the same as outdoors.

Indoors most light comes through the windows, and a small error in their size changes the brightness a lot, so measure walls and windows carefully.

### 7.4 Blender can't download the site

First see "Site download fails" in chapter 9. If it still fails, download in the browser and import the file:

1. ① → Advanced → **Copy query**.
2. Open overpass-turbo.eu in the browser, paste, click **Run**, then **Export → raw OSM data (JSON)** and save the file.
3. ① → Advanced → **Import from file** and pick it.

Terrain height is downloaded separately; if that fails too, the ground is flat.

### 7.5 Better-looking pictures: render settings

Overview → **Render settings** (folded by default):

- **Quality**: low while working, higher for final pictures.
- **Real materials**: real colours and textures on buildings, ground and people; windows reflect the sky. Downloads textures the first time.
- **Air (haze)** and **Visibility (km)**: distant buildings turn grey as in real air. The sky stays as it is. It only changes how the picture looks, not the meter readings; for haze that really takes light and shows beams, use the hazer in ④.
- **Wet ground**: after rain.
- **Far environment**: the parts far from the person are rendered once into an environment image, which makes metering and rendering faster. It is redone automatically when the time, weather or the person's position changes; you normally don't need to touch it.

These only change how the pictures look, not the meter readings.

### 7.6 Let an AI set up the scene and render

Describe the picture you want to an AI app that supports MCP (Claude Desktop, Cursor and others). It places people, the camera and lights in your Blender, meters, renders, looks at the result and keeps adjusting.

**First time only**

Use an AI app installed on your computer (such as Claude Desktop); a web page cannot reach the Blender on your computer.

1. Save your file. The AI changes the open scene directly.
2. LFSim sidebar → overview → "AI control" → tick "Allow AI control".
3. Click "Copy MCP config". It copies a short piece of text with the path of Blender's own Python and of `mcp/lfsim_mcp.py` in the add-on; no need to change it.
4. Paste it into the AI app's MCP settings. Claude Desktop: Settings → Developer → Edit Config opens `claude_desktop_config.json` (Windows: `%APPDATA%\Claude\`, Mac: `~/Library/Application Support/Claude/`).
   - If the file is empty or just `{}`: replace it with the whole text.
   - If it already has `"mcpServers"`: add only the `"lfsim": {…}` entry, with a comma after the entry before it.
5. Quit the AI app completely and open it again (on Windows, right-click its tray icon → Quit; closing the window is not enough).
6. In a new chat, ask "What's in the LFSim scene now?". If it answers, you're connected.

To test it yourself: with Blender open and "Allow AI control" ticked, run the two paths from the config in a terminal with `--check` after them; "OK" means it works.

**Every time after that**

1. Open Blender and your file, and tick "Allow AI control".
2. Tell the AI what you want, for example: "Palace of Fine Arts, late afternoon, Model A in front of the colonnade, 210 mm portrait orientation, side-back light; show me three film previews from different angles."
3. The AI looks at every render and then changes positions, lights or exposure. You can watch in Blender, change things yourself, or tell it to stop.
4. When you like it, ask it to save the shot and export the shooting plan.

**What it can do**: new project, find a place, download the real site, bring in a scanned real location (Gaussian splat), set date, time and weather; add people, give them their own model and rig it; move and turn anything (people, camera, lights, reflectors, meter points), including relative positions such as "2 m in front of her, to her left"; set lens, format, movements, focus, focus plane on the ground; add lights and change any light setting (RGB colours included), add reflectors, silks and a hazer; meter (colour included) and apply the suggested exposure; render four looks (film, photo, false colour, ground glass); save shots and export plans.

**Safety**: off by default. It only accepts connections from this computer, with a password that changes every time you switch it on; untick to disconnect. The AI can only use the operations LFSim gives it (saving the file and exporting plans included), nothing else on your computer.

**Problems**: if the AI says it can't connect, check that "Allow AI control" is still ticked and Blender is open. Renders are slow; ask it to start small (long side 600–1000).

### 7.7 A scanned real location (Gaussian splat)

A downloaded site has only block buildings. To see the place as it really is (walls, steps, trees, paving), scan it first with a phone or a drone into a Gaussian splat file (.ply or .spz) and bring it in as the backdrop. Blender 5.3 shows and renders splats by itself; nothing else to install.

1. In ① open **Real location (Gaussian splat)**, click **Import real location (Gaussian splat)…** and pick the file. It lands at the 3D cursor (Shift + right-click where you want it first).
2. LFSim finds the largest flat parts of the scan and lays the most floor-like one flat at the cursor's height. If it came out wrong (a wall became the floor), set **Floor** to 1 or 2; if it is upside down, click **Flip** next to it.
3. **Scale**: a scan has no true size. Measure something of known length with Blender's Measure tool (the ruler in the left toolbar), for example a 2 m door, and enter the factor.
4. **Turn**: match real north (the viewfinder shows a north arrow). **Position** is where its floor is.
5. **Backdrop brightness**: the scan's brightness is not a measurement, only a look. Set it by eye so the previews feel like the place.
6. Click **Add a reflecting floor** and give the floor's reflectance (asphalt about 0.1, concrete 0.25, light stone 0.4). The camera doesn't see this floor, but it bounces sun and lamps onto people, and people and stands stand on it.

**Know this**: a splat is a backdrop that only looks right. LFSim's lights don't light it, it blocks, shadows and bounces nothing, and its brightness is not measured, so no meter counts it, and the check says so. For a wall that should bounce light, build one with boxes in the same place as in 7.3 (it can be hidden from the camera: Object properties → Visibility → Camera off).

**4D locations**: a moving capture (4D Gaussian splatting, exported one file per frame: `xxx_0001.ply`, `xxx_0002.ply`…) is recognised when you import any one of its files; the panel shows **4D frame** to pick the moment you want. Position, scale and brightness stay when the frame changes.

### 7.8 Your own person model, with automatic rigging

You can put a scan of the model herself, or an AI-made figure, on an LFSim person.

1. Select the person, click **Use my own model…** in ① and pick the file (.glb .gltf .fbx .obj .ply .vrm). The model is scaled to her height, stands where she stands and faces her way; the mannequin becomes an invisible handle that you still drag and turn. A meter point is put on the face.
2. If the model faces the wrong way, click the **turn 90°** button next to it.
3. **Auto-rig**: without a skeleton a model can't be posed. **Auto-rig** hands the model to the rigging tool installed on your computer, which works in the background (Blender stays usable; the panel shows progress). The rigged model then comes in by itself, with the face meter point on the head bone: turn the head, look down, sit in Pose Mode, and meters, light aim and focus follow the face.
4. After posing her seated or kneeling, tick **Keep height above ground** in ①.

**Install a rigging tool once** (both MIT open source and free; they run on your own computer, the model is never uploaded):

- **SkinTokens** (recommended: skeleton and skin weights in one go, better results): NVIDIA GPU with at least 14 GB.
- **UniRig** (the generation before): NVIDIA GPU with at least 8 GB.

Install it as its GitHub page says (get the code, make the Python environment, download the models). Then in **Edit → Preferences → Extensions → LFSim**: choose the **Rigging tool** and set **Tool folder** to the folder with the code. Leave **Python** empty (its .venv is used); with conda, give the full path of that environment's python. When it says "Ready", you're set. **Custom command** runs any other tool: use `{python}`, `{input}` and `{output}` for the Python, the .glb in and the .glb out.

**If it fails**: the panel shows which step failed and the tool's last lines. Usually the GPU ran out of memory, or the Python environment is incomplete.

## 8 My settings and my gear

### 8.1 My defaults

The add-on's own defaults are neutral. Your usual format, lens, film, person height and time can become your defaults:

1. Set them up in a project.
2. Open **Project → My config and libraries** and click **Save current settings as default**. Tick "Also save this location (lat/long)" to include the place.
3. **New** fills the form in from then on. **Clear** forgets them.

To move to another computer or back up: **Export my config** writes a .json file; on the other computer **Import config**, pick the file, choose **Merge** or **Replace**. These settings live on your own computer, not in the add-on. The file contains locations' coordinates; think before sending it to anyone.

### 8.2 My gear

When your lights or lenses aren't in the database, add them:

- **My light**: easiest is to set up a light in ④ and click **More settings** → **Save as my light**. Or fill one in under **Project → My gear → Add my light**: name, flash or continuous, guide number or 1 m illuminance, colour temperature.
- **My modifier**: select a light and click **Save as my modifier** under **More settings** (or **Project → My gear → Add my modifier**). It starts from the light's current modifier; set diameter, depth, inner/outer diffusers, grid, beam, light loss, tick "These values are measured" with the distance and source; unticked values show as "estimate" in the light info. It is saved as your own entry; built-in presets are never changed. Built in: Ø60, Ø90, Ø120, Ø150 deep parabolics.
- **Measured values**: see "Calibrate your lights" in 5.1.
- **My lens**: in ③ → Advanced enter focal length, maximum aperture and image circle, click **Save as my lens**. Later **Use my lens**; it's also in the new project lens list.
- To edit the file directly: **Edit my gear library**, then ④ → Advanced → **Reload gear library**.

## 9 Questions

| Problem | What to do |
|---|---|
| A sitting person gets lifted and floats | Select her, tick "Keep height above ground" in ①, set the height again. |
| The preview looks washed out, as if foggy; the person is hard to see | Most likely overexposed: not metered yet, or aperture and shutter far from the suggestion. Click Meter in ⑤, set the suggestion, render again. |
| The view is a mess, can't find things | **Restore view** at the top of the overview. |
| Blender shows "Not responding" | Wait a minute or two. If the status bar shows a download or time sweep, press Esc. If nothing moves, quit Blender and open `_lfsim备份.blend` next to your file. |
| Dragging is slow | Use **Place**; switch people to mannequin or sculpture. |
| Previews are slow | Overview → **Beginner setup** → tick NVIDIA rendering; lower **Render long side (px)** in ③ → Advanced; lower the quality in render settings. |
| No LFSim in the sidebar | Mouse over the 3D view, press N. Still missing: Edit → Preferences → Get Extensions, check LFSim is enabled. |
| Site download fails | Edit → Preferences → System → Network → Allow Online Access. Try **Import real site** in ① again after a few minutes. Still failing: see 7.4. |
| Address not found | Use coordinates: right-click the spot in Google Maps, click the numbers on the first line, paste into the search box. |
| A building's height is wrong | Select it, ① → Advanced → **Set building height** (see 4.3). |
| Pictures are all black or all white | The exposure is far off. Click **Meter** in ⑤ and use the suggested shutter or aperture. |
| The ground glass preview is murky | Normal: it simulates the ground glass under a dark cloth, which is dim. Use "Film" to see the photograph. |
| "Focus plane on the ground" says the camera is too close | The camera's height above the ground must be much more than the focal length. Raise the camera, or use three-point focus. |
| "Three-point focus" wants three selected | Shift + left-click exactly three things; the camera doesn't count. |
| Sculpture / Real human buttons are grey | MPFB isn't installed: Get Extensions, search MPFB, install. |
| The lens won't focus | See "longest lens about … mm" in ③; use a shorter lens, or set your camera's longest bellows in **Lens values**; for convertibles untick "rear cell only". |
| Sunrise and sunset are an hour off | Check the time zone in ② → Advanced. It's filled in when you find a place; offline, type it, e.g. America/Los_Angeles. |
| Location readings differ a lot from the plan | Use the plan's "If the reading on site differs"; afterwards do the sky calibration in 5.1 and the review in chapter 6. |
| The interface is in Chinese | Blender's interface language is Chinese; change it and restart Blender. |

## 10 Quick reference

**Keys** (mouse over the 3D view)

| Key | Does |
|---|---|
| N | Open / close the sidebar |
| Middle drag | Orbit |
| Shift + middle drag | Pan |
| Wheel | Zoom |
| Home | Whole scene |
| Numpad . | Zoom to selected |
| Numpad 0 | Camera view |
| Numpad 7 | Top view |
| G | Move (then Z to raise/lower) |
| R then Z | Turn on the spot |
| S | Scale (for walls) |
| Shift + left-click | Select several |
| Shift + right-click | Place the 3D cursor |
| Alt + Shift + Q | LFSim pie: restore view, render a preview, light, place, save shot |
| Ctrl + Z | Undo |
| Ctrl + S | Save |
| Esc | Stop a download, time sweep, preview or click-to-place |

**Panels** (top to bottom)

| Panel | What's there | Section |
|---|---|---|
| LFSim Overview | Restore view, new, demo, manual, beginner setup; status; next step; display; render a preview; views; keep on the ground; check everything | 2, 4.8, 4.12 |
| Overview → Render settings | Quality, realistic materials, haze, wet ground, far environment bake | 7.5 |
| Overview → AI control | Allow AI control, Copy MCP config | 7.6 |
| ① Location and people | Find a place, import the site, people and their look, another location; scouting notes; Advanced: building height, winter, import from file, cursor coordinates | 4.3, 4.4, 5.1 |
| ② Time and weather | Date, time, weather, sunrise and sunset, forecast; Advanced: time zone, calibration factor | 4.7, 5.1 |
| ③ Camera | Format, lens (all lens values editable), focus, aim, plane of focus on the ground, three-point focus, movements, ground glass options; Advanced: my lenses, render long side | 4.5, 4.6 |
| ④ Lights and shaping | Add light, add reflector, list of lights; the selected light's preset, modifier, power, colour temperature and more settings; drag around subject, classic positions; more tools: silks, flags, frame check | 4.9, 5.1 |
| ⑤ Exposure and metering | Film, aperture, shutter, filters, metering, ratios, place on zone, zone analysis; Advanced: calibrate sky | 4.10, 5.1 |
| ⑥ Shots and export | Save and switch shots, time sweep, comparison renders, plan and shot sheet export | 4.7, 4.11, 4.13 |
| Project | Brief, shot log and review, my settings and library, my gear | 5.2, 6, 8 |

## 11 Glossary

- **Incident metering**: the meter is at the subject, facing the camera, and measures the light falling on her, regardless of how light or dark she is. Good for portraits.
- **Spot metering**: measuring how bright a small area of the picture is, from the camera. "Place in zone N" works this way.
- **lux**: illuminance, how much light falls on a surface. Thousands of lux outdoors when overcast, tens of thousands at a sunny noon.
- **EV**: exposure value. +1 EV is twice the light. EV in this add-on always means ISO 100.
- **Stop**: a factor of two in light. 1/3 stop is the usual smallest step.
- **Lighting ratio**: how much brighter the bright side is than the dark side. One stop is 1:2, two stops 1:4.
- **Zone system**: brightness from black to white divided into zones 0 to X, zone V is mid grey. The lit side of Asian skin is usually zone V½ to VI.
- **Latitude**: the range of brightness a film can record. Narrow for slide film, wide for negative film.
- **Bellows factor**: focusing close moves the lens further from the film, the light gets dimmer, and you must give more exposure. Included automatically.
- **Reciprocity failure**: at long exposures (about a second or more) film gets slower and needs more exposure. Included automatically.
- **Movements**: rise/fall, shift, tilt and swing of the front and rear standards. Rise/fall and shift change the framing, not the perspective; tilt and swing move the plane of sharp focus.
- **Plane of focus**: the plane that is sharpest. Without movements it faces the camera; front tilt lays it down, onto the ground if you like.
- **Image circle**: the diameter the lens covers. Too much movement takes you outside it and the corners go dark.
- **Ground glass**: the focusing screen at the back of a view camera, seen under a dark cloth, upside down and reversed.
- **Golden hour / blue hour**: when the sun is low and warm before sunset; when the sky is still bright and blue after sunset.
- **Calibration factor**: what the add-on multiplies the sky brightness by, worked out from your readings. 1 means not calibrated.

Map data © OpenStreetMap contributors (ODbL).
