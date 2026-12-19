# Signal Monitor

- **3D distribution** shows the last 30 seconds. Each ridge represents the distribution of signal levels in the preceding two seconds, smoothed over 1 dB. Height shows how often readings fell near that level. A tall, steady ridge can indicate a quiet link. Heavier lines mark periods of elevated variation. Drag or use the arrow keys to rotate.
- **Line** shows the original signal strength in dBm. **Variation** compares the filtered variation with the current detection threshold. A threshold crossing alone may be a brief disturbance.
- **Pause display** freezes the display while sensing and logging continue. **Recalibrate** measures the background for eight seconds. Stay still and leave normal sources of Wi-Fi interference running. Wisp keeps this measurement as a minimum noise estimate until the next calibration, restart, or link interruption.
- Start with **Normal** sensitivity. Choose **Low** for fewer alerts or **High** for smaller changes. Dashboard adjustments last until the process restarts.

## Check detection in your room

Keep the computer and router fixed. For a repeatable comparison, run the following in a terminal and follow the still and walking prompts for about a minute.

```sh
.venv/bin/python check_motion.py
```

The check reads Wi-Fi independently and leaves the running monitor unchanged. It compares all sensitivity levels with the original 20-sample, 4 dB detector on the same measurements. It excludes calibration and the first four seconds after each cue. Look for a low percentage of alerts while still and high coverage while walking. These figures assume you followed the cues. Repeat trials in different parts of the room before choosing a setting.

Radio interference, other activity, changes of access point and a moving laptop can all cause alerts. Some drivers update RSSI slowly and some movements barely affect the link. Recalibrate while the room is still if the setup changes or motion stays active continuously. Use a location where the path between the router and computer passes through the area of interest.

## How detection works

Wisp requests a reading every 200 ms. In each 10-sample window it limits the highest and lowest values to their nearest neighbors before computing the sample standard deviation. It uses the 75th percentile of recent background variations so that brief quiet stretches have less influence. Normal sensitivity adds 1.1 dB to that estimate and uses a minimum threshold of 2 dB.

Wisp checks for repeated rises and falls in two separate one-second intervals. Slower changes can also trigger detection if they produce larger swings across two separate two-second intervals. This reduces false alarms from a single dip, but short or subtle movements may be missed. Background learning waits until a window can no longer confirm a new event and pauses during detected motion. Five consecutive weak readings end an event. Losing Wi-Fi or missing over a second of samples restarts calibration.
