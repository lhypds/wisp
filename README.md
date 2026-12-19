# Wisp

Wisp runs locally on macOS and Linux. The [room map](http://127.0.0.1:8765/) uses a fixed computer and several Wi-Fi access points to estimate which **previously sampled floor zone** best matches the current signal. The [signal monitor](http://127.0.0.1:8765/signal) tracks changes in the RSSI of the computer's connected Wi-Fi link. A single connected Wi-Fi network is enough for **信号监测**. Only **空间定位** requires at least three detectable access points. Click **怎么用** on the room map for a walkthrough.

## Run

Use Python 3.9 or newer and connect to Wi-Fi. On macOS, setup installs the CoreWLAN Python bindings. On Linux, install `iw` with your system package manager.

```sh
./setup.sh
./start.sh
```

Keep the area still for the first **8 seconds** while the single-link detector calibrates. Open [the local dashboard](http://127.0.0.1:8765/) in a modern browser. If an older Wisp process is already running, use `./restart.sh` to load the new version. Use `./stop.sh` to stop it.

The dashboard listens on IPv4 loopback only. All scripts, charts and controls run locally. The background launcher appends timestamped readings to `wisp.log`. This file can grow over time and may reveal activity patterns. The dashboard keeps about a minute of readings and the five latest motion events in memory.

Open [查看示例](http://127.0.0.1:8765/?preview) for a read-only simulated room with ten radios. It uses separate synthetic data and leaves live scanning unchanged. To try interactive setup without Wi-Fi or installed bindings, run `python3 main.py --demo --port 8766` and visit [the demo](http://127.0.0.1:8766/). Changes in demo mode stay in memory. Stop it with Ctrl+C.

## Estimate a fixed router's location with one moving Mac

Open [路由器测绘](http://127.0.0.1:8765/survey) or [the read-only example](http://127.0.0.1:8765/survey?preview). This mode estimates the approximate horizontal position of a stationary access point. Each stop needs a known position in metres. The Mac cannot infer its path from RSSI alone. No room dimensions or additional receivers are needed.

1. Click **开始测绘** and select one to 16 fixed Wi-Fi signals. Choose one BSSID per router. The first saved measurement locks the selection until all points have been removed.
2. Set the first stop to (0, 0). Click **采集 P1** and stay still. Each station takes four scans. Each radio needs readings in at least three of them. Fast CoreWLAN results may be cached, so the survey skips responses under a second. A station times out after two minutes.
3. Move the Mac, keeping its height and orientation consistent. Click the map or enter measured coordinates relative to the same origin, with X right and Y down. For a 6 by 4 metre area, one example walk is (0, 0), (6, 0), (6, 4), (0, 4), (3, 2). Use your own measurements. Include interior points and vary direction. More points can help resolve competing fits.
4. After five usable stations per router, check **路由器位置**. Click a router number to inspect station medians. Weak variation, a narrow or circular path, or conflicting fits can leave the result unresolved. You can pan and zoom, add stations or remove a bad one.
5. Put the Mac back in its original position and click **结束测绘**. The fixed-link monitor recalibrates, and room scanning resumes if it was running before. Closing the tab alone leaves survey mode active.

The solver fits position, signal offset and attenuation using the median and spread at each stop. It measures neither arrival angles nor travel time. The dashed circle describes competing fits in the search, without a statistical coverage guarantee. Walls, reflections and different floors can move the real router outside this circle. Estimates remain separate from your room markers and personnel-location fingerprints.

Selected BSSIDs, measured coordinates and readings are stored locally in `.wisp-survey.json`, with owner-only permissions and no network names. Completed points survive restarts. Use **清空测点** to keep the current target list but discard stations. Stop Wisp and remove that file to erase all survey data.

## Set up the room map

Keep the Mac stationary, including its lid angle. The person being detected does not carry a device. Start with one person and a few large zones.

1. Open **房间设置** at the top right of the map. Replace the default dimensions and receiver coordinates with measurements in metres. Try two columns and one row first. In **俯视** view, the upper left is the origin, X increases to the right, Y down, and Z is height above the floor. A1 is the upper-left cell.
2. Click **开始扫描**. On macOS, allow Wisp Scanner in Location Services so CoreWLAN can reveal Wi-Fi identifiers. Wisp uses the authorization to read Wi-Fi data and never requests geographic coordinates. The first scan builds and signs the helper locally in `.build/` with the Xcode Command Line Tools. If those tools are absent, Wisp tries the existing Python bindings. If identifiers are hidden, install the tools with `xcode-select --install` and retry. Linux requires permission to run `iw dev <interface> scan`.
3. After several scans, click **选择 Wi-Fi**. Choose one stable BSSID per physical router at different locations, at least three and up to 32. One router may broadcast many BSSIDs. Check **近期可见** for availability over the last ten scans. Wisp can read broadcast signals without joining these networks or asking for their passwords. Click **保存选择**. Coordinates are optional. Add them later under **管理 Wi-Fi** to show the access points on the map. Arrows indicate the direction of routers outside the room.
4. Click **开始采集空房**. You have eight seconds to leave. Wait until six usable scans have completed. The guide selects A1 automatically. Click **开始采集 A1 区** and move there within eight seconds. You can also choose a different zone on the map or in the menu. Stay there and move gently until the capture finishes. Sample at least two different cells and ideally every cell. Keep other people out of the area throughout.
5. Return to the cells in a different order, then leave the room again. Check whether Wisp can repeatedly distinguish the cells and the empty baseline. If their fingerprints look too similar, repeat the captures, try larger cells or choose better separated routers. Changing the room, receiver coordinates or selected signals clears saved captures after confirmation. Editing markers for the same access points preserves the captures.

**Timing and interpretation.** A full Wi-Fi scan can take several seconds. The worker waits another 1.5 seconds between calls. **扫描间隔** shows the observed time between results. A position requires at least two consecutive matching scans. Scanning may affect Wi-Fi throughput and the connected link. Use **停止扫描** to stop further scans and cancel any unfinished capture. Closing the browser leaves the worker running. Scans start disabled each time the service restarts.

The matcher compares median RSSI on common, frequently observed links. It reduces the weight of noisy signals using median absolute deviation and caps outliers. At least three links and two thirds of the selection must be usable. At least two links must favor the cell over the empty baseline. If a scan returns in under one second and repeats all readings on enough shared links, Wisp skips it as a possible cached result. An ambiguous match, too little overlap or a result older than 15 seconds hides the position. A dashed outline marks the selected cell, hatching marks recorded cells and a black fill identifies the estimated zone.

The 3D view shows the measured equipment layout and highlights a **floor zone**. Router coordinates place the markers. The location estimate comes from examples recorded in the room. Unknown areas may resemble trained cells. The system cannot measure body height or pose, track multiple people, or reliably distinguish a still person from an empty room. Recollect fingerprints after moving the receiver, changing routers or rearranging the space.

**Local data.** Layout, selected BSSIDs and their labelled RSSI samples are stored in the user-only file `.wisp-room.json`, excluded from Git. Nearby names and unselected identifiers are excluded from this file. The dashboard exposes recent scan results on loopback. Treat them as private. Stop Wisp and remove this file to erase the saved layout and fingerprints.

## Read the single-link signal monitor

- **3D 分布** shows the last 30 seconds. Each ridge represents the distribution of signal levels in the preceding two seconds, smoothed over 1 dB. Height shows how often readings fell near that level. A tall, steady ridge can indicate a quiet link. Heavier lines mark periods of elevated variation. Drag or use the arrow keys to rotate.
- **曲线** shows the original signal strength in dBm. **波动幅度** compares the filtered variation with the current detection threshold. A threshold crossing alone may be a brief disturbance.
- **暂停显示** freezes the display while sensing and logging continue. **重新校准** measures the background for eight seconds. Stay still and leave normal sources of Wi-Fi interference running. Wisp keeps this measurement as a minimum noise estimate until the next calibration, restart, or link interruption.
- Start with **标准** sensitivity. Choose **低** for fewer alerts or **高** for smaller changes. Dashboard adjustments last until the process restarts.

## Check detection in your room

Keep the computer and router fixed. For a repeatable comparison, run the following in a terminal and follow the still and walking prompts for about a minute.

```sh
.venv/bin/python check_motion.py
```

The check reads Wi-Fi independently and leaves the running monitor unchanged. It compares all sensitivity levels with the original 20-sample, 4 dB detector on the same measurements. It excludes calibration and the first four seconds after each cue. Look for a low percentage of alerts while still and high coverage while walking. These figures assume you followed the cues. Repeat trials in different parts of the room before choosing a setting.

Radio interference, other activity, changes of access point and a moving laptop can all cause alerts. Some drivers update RSSI slowly and some movements barely affect the link. Recalibrate while the room is still if the setup changes or motion stays active continuously. Use a location where the path between the router and computer passes through the area of interest.

## Single-device learning experiment

Run `.venv/bin/python learn_motion.py --live` to test whether a model can distinguish walking from stillness in this room. Leave the computer and router fixed, keep the terminal visible, and follow the bilingual prompts for about 3 minutes and 20 seconds. The script takes eight seconds to calibrate, then alternates 16 seconds of stillness with 16 seconds of walking for six rounds. It discards the first four seconds of each phase to allow time to respond.

The first four rounds train a regularized logistic regression on signal spread, changes between readings, and frequency content. The last two rounds compare the model with Wisp's Normal mode at the end of each non-overlapping four-second window. Both methods see the same readings. Look for fewer false alarms while still and more hits while walking. There are only six test windows per activity, so repeat the test at another time to check consistency. The labels assume you followed the cues.

With `--live`, the terminal continues showing estimates once per second from the latest four seconds. Omit the flag to stop after the comparison. The experiment keeps its samples and model in memory, leaves the dashboard and background detector unchanged, and exits on Ctrl+C.

## How detection works

Wisp requests a reading every 200 ms. In each 10-sample window it limits the highest and lowest values to their nearest neighbors before computing the sample standard deviation. It uses the 75th percentile of recent background variations so that brief quiet stretches have less influence. Normal sensitivity adds 1.1 dB to that estimate and uses a minimum threshold of 2 dB.

Wisp checks for repeated rises and falls in two separate one-second intervals. Slower changes can also trigger detection if they produce larger swings across two separate two-second intervals. This reduces false alarms from a single dip, but short or subtle movements may be missed. Background learning waits until a window can no longer confirm a new event and pauses during detected motion. Five consecutive weak readings end an event. Losing Wi-Fi or missing over a second of samples restarts calibration.

## Command line

`./start.sh` and `./restart.sh` forward options to `main.py`. Each launch uses defaults unless you supply options again.

```sh
./restart.sh --sensitivity low --port 8765
./restart.sh --interface wlp2s0 --no-web
.venv/bin/python main.py --help
.venv/bin/python -m unittest discover -v
node --test tests/guide.test.mjs
```

Interface selection is automatic by default. Use `--interface` to select a specific adapter in either `main.py` or `check_motion.py`. The tests use synthetic signals, mocked Wi-Fi interfaces, and an ephemeral loopback server.
