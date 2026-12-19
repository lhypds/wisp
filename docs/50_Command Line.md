# Command Line

`./start.sh` and `./restart.sh` forward options to `main.py`. Each launch uses defaults unless you supply options again.

```sh
./restart.sh --sensitivity low --port 8765
./restart.sh --interface wlp2s0 --no-web
.venv/bin/python main.py --help
.venv/bin/python -m unittest discover -v
node --test tests/guide.test.mjs
```

Interface selection is automatic by default. Use `--interface` to select a specific adapter in either `main.py` or `check_motion.py`. The tests use synthetic signals, mocked Wi-Fi interfaces, and an ephemeral loopback server.
