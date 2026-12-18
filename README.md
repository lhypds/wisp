# Wisp

Wisp estimates motion from changes in the signal strength (RSSI) of your computer’s Wi-Fi connection. It runs locally on macOS and Linux. The dashboard plots signal history in 3D. One RSSI stream cannot locate people in space, count them, or establish that someone is present and stationary.

## Run

Use Python 3.9 or newer and connect to Wi-Fi. On macOS, setup installs the CoreWLAN Python bindings. On Linux, install `iw` with your system package manager.

```sh
./setup.sh
./start.sh
```

Keep the area still for the first **8 seconds**. Open [the local dashboard](http://127.0.0.1:8765/) in a modern browser. If an older Wisp process is already running, use `./restart.sh` to load the new version. Use `./stop.sh` to stop it.

The dashboard listens on IPv4 loopback only. All scripts, charts and controls run locally. The background launcher appends timestamped readings to `wisp.log`. This file can grow over time and may reveal activity patterns. The dashboard keeps about a minute of readings and the five latest motion events in memory.

To try the display without Wi-Fi or installed bindings, run `python3 main.py --demo --port 8766` and visit [the demo](http://127.0.0.1:8766/). This mode generates simulated readings and labels them **Demo**. Stop it with Ctrl+C.

## Read the dashboard

- **3D** shows the last 30 seconds. Each ridge represents the distribution of signal levels in the preceding two seconds, smoothed over 1 dB. Height shows how often readings fell near that level. A tall, steady ridge can indicate a quiet link. Orange marks detected motion. Drag or use the arrow keys to rotate.
- **Trace** shows the original signal strength in dBm. **Motion activity** compares the filtered variation with the current detection threshold. A threshold crossing alone may be a brief disturbance.
- **Pause** freezes the display while sensing and logging continue. **Calibrate** measures the background for eight seconds. Stay still and leave normal sources of Wi-Fi interference running. Wisp keeps this measurement as a minimum noise estimate until the next calibration, restart, or link interruption.
- Start with **Normal** sensitivity. Choose **Low** for fewer alerts or **High** for smaller changes. Dashboard adjustments last until the process restarts.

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
```

Interface selection is automatic by default. Use `--interface` to select a specific adapter in either `main.py` or `check_motion.py`. The tests use synthetic signals, mocked Wi-Fi interfaces, and an ephemeral loopback server.
