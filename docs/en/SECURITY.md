# Local server security

*[Versión en español](../SECURITY.md)*

The local server holds operational data (addresses, phone numbers, costs, emergency contacts). These are its
defenses:

| Threat | Defense |
|---|---|
| Access without an account | Every data route requires a user session. Passwords are stored with scrypt and a per-user salt, never in plain text. Sessions last 12 hours and travel in an `HttpOnly; SameSite=Strict` cookie. |
| Password guessing | Five failed attempts lock the user for 15 minutes. E-mailed recovery codes expire after 15 minutes. |
| Excess permissions | Implementer, administration, planning, dispatch and read-only roles; the server checks the role on every route. Only the implementer creates or changes accounts. |
| Another computer on the network tries to connect | By default it listens only on `127.0.0.1`. Network mode (`red --activar --hosts <IP>`) opens it to the local network and accepts only the `Host` header of the registered IPs. |
| Any website tries to read or write data | Only requests from the Planner's own origin (`http://127.0.0.1:<port>` or the network-mode IPs) are accepted. CORS preflight from other origins gets 403. |
| DNS rebinding | The `Host` header must be `127.0.0.1:<port>`, `localhost:<port>` or a network-mode IP. |
| Request without preflight (CSRF) | Every data route also requires the `X-LATTIMEX-Runtime-Token` header, which changes on every start. |
| Untraceable changes | Every create, change, deactivation, sign-in and document goes to the audit log with user and time, chained with SHA-256 hashes. Numbered documents are never modified. `implementador estado` verifies the chain. |
| Tampered map (the graph is loaded with `pickle`) | Before loading, its SHA-256 is compared with the one recorded when it was built (`maps/<name>.json`). Build maps yourself; do not load third-party `.gpickle` files. |
| Planner files | Served only from `lattimex/planner_v2/`, never outside that folder, with `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and `Referrer-Policy: same-origin`. |
| Huge requests | 5 MB maximum body (22 MB for images and 3D models), 1000 points and 300 s of computation per run. |

## Connections to the internet

| Destination | When | What is sent |
|---|---|---|
| `server.arcgisonline.com` (Esri) | When viewing the map, if online | Only the coordinates of the visible tiles. |
| Overpass / OpenStreetMap | When preparing or enlarging the map | The map rectangle. |
| `publicacionexterna.azurewebsites.net` (CRE) | Automatic fuel price, at most every 12 h | Nothing: it only downloads two public files (documents with a DTD and files over 40 MB are rejected). |
| Your SMTP server | Password recovery, if configured | The code to the user's e-mail. |

## Network mode

Network mode uses unencrypted HTTP and is meant only for the office's internal network. Do not expose the port
to the internet or open it on public or guest networks. To turn it off: `red --desactivar` and restart the Planner.

Report vulnerabilities to contacto@lattimex.com.
