Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Build a Windows start.bat plus documented setup and stop commands. Use uv and npm lockfiles, build React and serve it from FastAPI on a single origin at port 8765. Handle spaces in paths, missing prerequisites, port conflicts, failures and restarts. Default to loopback with an explicit trusted-LAN demo option. Never change firewall rules automatically. Check that the QR targets the current network, admin stays on loopback, and subsequent offline starts work after setup. Provide a same-laptop fallback. Run clean-install and restart checks where supported. Clearly label Windows and phone tests requiring actual devices.

Follow the verification and reporting instructions in AGENTS.md.
