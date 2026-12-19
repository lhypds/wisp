# Wisp

Wisp senses Wi-Fi signal changes on a local computer. It runs on macOS and Linux, and its dashboard is available in English, Chinese and Japanese (switch at the top right).

- **Signal monitor** tracks the RSSI of the connected Wi-Fi link and flags motion. One Wi-Fi network is enough.
- **Room map** estimates which previously sampled floor zone a person is in. It needs at least three access points.
- **Router survey** estimates where a fixed router is, from measurements taken while moving one Mac.

## Run

Use Python 3.9 or newer and connect to Wi-Fi. On macOS, setup installs the CoreWLAN Python bindings. On Linux, install `iw` with your system package manager.

```sh
./setup.sh     # create .venv and install requirements
./start.sh     # start in the background, logging to wisp.log
./restart.sh   # load a new version
./stop.sh
```

Keep the area still for the first 8 seconds while the detector calibrates, then open <http://127.0.0.1:8765/>.

The dashboard listens on IPv4 loopback only, and all data stays on this computer. `wisp.log` grows over time and may reveal activity patterns.

## Docs

1. [Signal Monitor](docs/10_Signal%20Monitor.md): reading the charts, checking detection in your room, how detection works
2. [Room Map](docs/20_Room%20Map.md): setting up the room, capturing zones, example and demo mode
3. [Router Survey](docs/30_Router%20Survey.md): locating a fixed router with one moving Mac
4. [Learning Experiment](docs/40_Learning%20Experiment.md): testing a model on walking versus stillness
5. [Command Line](docs/50_Command%20Line.md): options and tests
