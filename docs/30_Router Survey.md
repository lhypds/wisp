# Router Survey

Open [Router survey](http://127.0.0.1:8765/survey) or [the read-only example](http://127.0.0.1:8765/survey?preview). This mode estimates the approximate horizontal position of a stationary access point. Each stop needs a known position in metres. The Mac cannot infer its path from RSSI alone. No room dimensions or additional receivers are needed.

1. Click **Start survey** and select one to 16 fixed Wi-Fi signals. Choose one BSSID per router. The first saved measurement locks the selection until all points have been removed.
2. Set the first stop to (0, 0). Click **Measure P1** and stay still. Each station takes four scans. Each radio needs readings in at least three of them. Fast CoreWLAN results may be cached, so the survey skips responses under a second. A station times out after two minutes.
3. Move the Mac, keeping its height and orientation consistent. Click the map or enter measured coordinates relative to the same origin, with X right and Y down. For a 6 by 4 metre area, one example walk is (0, 0), (6, 0), (6, 4), (0, 4), (3, 2). Use your own measurements. Include interior points and vary direction. More points can help resolve competing fits.
4. After five usable stations per router, check **Router positions**. Click a router number to inspect station medians. Weak variation, a narrow or circular path, or conflicting fits can leave the result unresolved. You can pan and zoom, add stations or remove a bad one.
5. Put the Mac back in its original position and click **End survey**. The fixed-link monitor recalibrates, and room scanning resumes if it was running before. Closing the tab alone leaves survey mode active.

The solver fits position, signal offset and attenuation using the median and spread at each stop. It measures neither arrival angles nor travel time. The dashed circle describes competing fits in the search, without a statistical coverage guarantee. Walls, reflections and different floors can move the real router outside this circle. Estimates remain separate from your room markers and personnel-location fingerprints.

Selected BSSIDs, measured coordinates and readings are stored locally in `.wisp-survey.json`, with owner-only permissions and no network names. Completed points survive restarts. Use **Clear stations** to keep the current target list but discard stations. Stop Wisp and remove that file to erase all survey data.
