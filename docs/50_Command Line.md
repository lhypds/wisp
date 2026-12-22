# Command Line

`./start.sh` and `./restart.sh` forward options to `main.py`. Each launch uses defaults unless you supply options again.

```sh
./restart.sh --sensitivity low --port 8765
./restart.sh --interface wlp2s0 --no-web
.venv/bin/python main.py --help
.venv/bin/python -m unittest discover -v
```

Interface selection is automatic by default. Use `--interface` to select a specific adapter in either `main.py` or `check_motion.py`. Run `python3 main.py --demo --port 8766` to try the dashboard and a router survey with simulated signals, without Wi-Fi or installed bindings. Demo stations stay in memory. Stop it with Ctrl+C.

`--phone [PORT]` accepts positions from the Wisp iPhone app on the local network, on port 8767 unless another is given. This port takes position posts that carry the pairing code and serves nothing else. The dashboard stays on loopback. The code is created on first use and kept in `.wisp-phone.json`. Remove that file to get a new one.

The tests use synthetic signals, mocked Wi-Fi interfaces, and an ephemeral loopback server.
