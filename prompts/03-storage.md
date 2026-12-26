Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Define SQLite migrations, SQLAlchemy models and services for one desk, anonymous customer tickets, jobs, pricing snapshot, timestamps, temporary file references and transition history. Use integer paise and UTC. Model Pending, Queued, Processing, Ready, Failed, Cancelled and Expired. Protect transitions atomically, handle restarts and keep files outside static directories. Test migration, restart, illegal transitions and competing claims against disposable databases.

Follow the verification and reporting instructions in AGENTS.md.
