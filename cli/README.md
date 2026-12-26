# testfailiq (command line)

Send a failed CI or test log to a TestFailIQ server and get the likely root cause, next steps and similar
past failures. It only uses the Python standard library.

```bash
python -m testfailiq.cli diagnose build.log
cat build.log | python -m testfailiq.cli diagnose -
python -m testfailiq.cli diagnose build.log --json
```

By default it uses the public demo server. To use your own, set `TESTFAILIQ_API_URL` or pass `--api-url`.
Common secrets are masked by the server before the log is analysed, but do not send confidential logs to a
server you do not control.