# Learning Experiment

Run `.venv/bin/python learn_motion.py --live` to test whether a model can distinguish walking from stillness in this room. Leave the computer and router fixed, keep the terminal visible, and follow the bilingual prompts for about 3 minutes and 20 seconds. The script takes eight seconds to calibrate, then alternates 16 seconds of stillness with 16 seconds of walking for six rounds. It discards the first four seconds of each phase to allow time to respond.

The first four rounds train a regularized logistic regression on signal spread, changes between readings, and frequency content. The last two rounds compare the model with Wisp's Normal mode at the end of each non-overlapping four-second window. Both methods see the same readings. Look for fewer false alarms while still and more hits while walking. There are only six test windows per activity, so repeat the test at another time to check consistency. The labels assume you followed the cues.

With `--live`, the terminal continues showing estimates once per second from the latest four seconds. Omit the flag to stop after the comparison. The experiment keeps its samples and model in memory, leaves the dashboard and background detector unchanged, and exits on Ctrl+C.
