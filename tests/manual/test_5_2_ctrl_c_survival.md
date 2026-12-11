# Manual check: launched apps survive Ctrl+C of the dock (Req 2.2, 2.3, 2.4)

1. In a terminal, run `make run` to start the dock.
2. Launch an app from the dock (e.g. Kate, Firefox, a Terminal=true app).
3. Press Ctrl+C in the terminal running the dock.
4. Expected: the dock exits; the launched app keeps running.
5. Repeat from a systemd user service (INVOCATION_ID set) and confirm the app
   appears in its own `app-*.scope` (`systemctl --user status`), and survives
   `systemctl --user restart` of the dock service.
