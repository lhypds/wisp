# Command Line

`./start.sh` and `./restart.sh` forward options to `main.py`. Each launch uses defaults unless you supply options again.

```sh
./restart.sh --sensitivity low --port 8765
./restart.sh --interface wlp2s0 --no-web
.venv/bin/python main.py --help
.venv/bin/python -m unittest discover -v
```

Interface selection is automatic by default. Use `--interface` to select a specific adapter in either `main.py` or `check_motion.py`. Run `python3 main.py --demo --port 8766` to try the dashboard and a router survey with simulated signals, without Wi-Fi or installed bindings. Demo stations stay in memory. Stop it with Ctrl+C.

The tests use synthetic signals, mocked Wi-Fi interfaces, and an ephemeral loopback server.
