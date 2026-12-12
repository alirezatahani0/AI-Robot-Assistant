# EVE MongoDB persistence

Date: 2026-12-12

## Goal

Replace JSON file persistence for EVE personality with MongoDB. The Nest dashboard, BOOT voice loop, and Realtime `set_trait` path keep the same HTTP behavior. Local Mac now uses Homebrew MongoDB. Cloud later uses `MONGODB_URI` only.

Visual inspection is MongoDB Compass against the local server. The EVE dashboard stays the trait editor.

## Out of scope

- Auth, roles, purchase, and multi-customer accounts
- Postgres
- Instruction/audio logs
- Changing the dashboard UI

## Runtime

- Engine: MongoDB 8.x already installed on this Mac (`mongod`, `mongosh`, Compass)
- Driver: official `mongodb` Node driver
- URI: `MONGODB_URI`, default `mongodb://127.0.0.1:27017`
- Database: `eve`
- Collection: `eves`

`mongod` must be running before Nest starts. Nest fails boot if Mongo is unreachable and logs the connection error.

## Document shape

One document per EVE:

```json
{
  "_id": "default",
  "name": "EVE",
  "pronouns": "she/her",
  "traits": {
    "humor": 70,
    "directness": 85,
    "warmth": 40,
    "formality": 55,
    "energy": 60,
    "patience": 45,
    "curiosity": 60,
    "rudenessSensitivity": 80
  },
  "updatedAt": "2026-12-12T22:38:31.870Z"
}
```

Trait values stay integers clamped to 0–100. `_id` is the EVE id used by `/dashboards/:id` and `/api/eves/:id`.

## Boot and import

1. Connect to Mongo.
2. Ensure database `eve` and collection `eves`.
3. If `default` is missing, import `server/data/eves/default.json` when that file exists; otherwise write the starter EVE profile.
4. Load every document into the in-memory EVE registry used by the dashboard and voice loop.

JSON files remain a one-time import source. After a document exists, Mongo is the live store.

## Reads and writes

- Dashboard GET personality reads the in-memory profile loaded from Mongo.
- Dashboard PUT, reset, and voice personality tools update memory and immediately `replaceOne`/`updateOne` the Mongo document.
- Voice turns compile Realtime instructions from the in-memory profile, same as today.
- A failed Mongo write returns an API error. The dashboard must not show a successful save for a failed write.

## Health

`GET /api/health` reports process health and Mongo connectivity.

## Tests

- Unit tests cover document mapping, trait clamping, and JSON import.
- HTTP tests keep the current dashboard/personality coverage, backed by Mongo when `mongod` is reachable.
- A live check: after a dashboard save, Compass or `mongosh` shows the updated trait on `eve.eves`.

## Local check

```bash
brew services start mongodb-community
# or start the installed mongod the same way it was installed
```

Then open Compass at `mongodb://127.0.0.1:27017`, database `eve`, collection `eves`.

CLI:

```bash
mongosh --eval 'db.getSiblingDB("eve").eves.find()'
```
