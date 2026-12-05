# Database migrations (Alembic)

The chat history tables (`app/history/`) are versioned here. On Postgres the service applies pending migrations at
start-up (`DB_AUTO_MIGRATE=true`, the default). SQLite, used only by tests, gets `create_all` instead.

**Change a table**
1. Edit the table in `app/history/models*.py`.
2. `alembic revision --autogenerate -m "add x to messages" --rev-id 0002` (needs `DATABASE_URL` pointing at a database
   at the current head; run `alembic upgrade head` first). Read the generated file and fix it by hand if needed.
3. Commit the model and the migration together. Never edit a migration that has been released.

**Run by hand** (e.g. a release step, with `DB_AUTO_MIGRATE=false`): `alembic upgrade head`, from `ai-layer`.

`0001` is the schema as first released. A database created before migrations existed (by the old start-up
`create_all`) is adopted by it: nothing is changed, the version is just recorded.

With several service instances starting at once, run `alembic upgrade head` once as a release step and set
`DB_AUTO_MIGRATE=false` on the instances.
