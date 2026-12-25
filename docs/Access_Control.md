# Access control: current state and design

**There is no authentication today.** "View as" and the `role` in an API address choose what is shown. They prove nothing about
the person, and hiding a page is not protection.

## What protects the project now

- Everything listens on this computer only: the dashboard (`.streamlit/config.toml`), the API (Uvicorn's default) and the
  containers (`127.0.0.1` in `compose.yaml`). The container database is not reachable from outside at all.
- The API cannot write, train or start a run.
- The dashboard can write one thing: entries in the decision log. The log cannot be edited there, only added to.

This is enough for a demo on your own computer. **Do not put it on a network or the internet in this state.** Changing the
address to `0.0.0.0` gives everyone who can reach it the right to record decisions under any name.

## Why it was not built now

Sign-in needs an identity provider, and none is configured. What could be added without one would only look secure: a password
in the settings that everyone shares, or an `X-Role` header that any client can set. That is worse than an open door with a
clear sign on it.

## Design

```mermaid
flowchart LR
    B[Browser] -->|HTTPS| S[Dashboard]
    B -->|sign in, OIDC| P[Identity provider]
    P -->|identity token| S
    C[API client] -->|HTTPS + access token| A[API]
    A -->|public keys| P
    S & A --> Z[config/permissions.py<br/>one permission table]
    Z --> D[(decision log)]
```

**Provider.** Any OpenID Connect provider, for example Microsoft Entra ID, Google, Auth0 or Keycloak, with one group per role.

**Two modes, chosen by one setting** read at start-up:

| `AUTH_MODE` | Behaviour |
|---|---|
| `demo` (default) | As today. A permanent "Demo, no sign-in" label. Refuses to start on any address other than this computer |
| `oidc` | Every page and endpoint needs a valid identity. Refuses to start if a provider setting is missing |

There is no fallback from `oidc` to `demo`. If the provider is unreachable, access is denied.

**Dashboard.** Streamlit's own `st.login` and `st.user` (Streamlit 1.42 or newer with Authlib), with the settings in
`.streamlit/secrets.toml`, which must be git-ignored first. The identity comes from the signed-in session, never from the
address or an input field. "View as" then offers only the roles the person has.

**API.** Each request needs `Authorization: Bearer <token>`. The server checks the signature against the provider's published
keys, a fixed list of algorithms, issuer, audience and expiry. It never reads a role from another header.

**One interface for both:**

```python
@dataclass(frozen=True)
class Identity:
    subject: str                # the provider's permanent ID, not the name or e-mail address
    name: str
    roles: frozenset[str]       # from the verified token only

def require(identity: Identity | None, permission: str) -> Identity:
    """Return the identity, or raise NotSignedIn (401) or NotAllowed (403)."""
```

**Permissions, checked where the action happens:**

| Permission | Planner | Finance | Growth | MLOps |
|---|:-:|:-:|:-:|:-:|
| Read results of the own role | yes | yes | yes | yes |
| Record or undo order decisions | yes | yes | no | no |
| Record or undo customer follow-ups | no | no | yes | no |
| Read the full decision history | yes | yes | no | yes |
| Start a pipeline run | no | no | no | no |

`database/decisions.py: record()` is the only code that writes a decision, so the check belongs there. It would take an
`Identity` instead of the typed name and store its `subject` in a new column. Existing entries stay marked as unverified.
Runs still start from the command line or a scheduler, even with sign-in.

**Tests that must exist before `oidc` is offered,** for the dashboard's write path and the API: no token, malformed token, wrong
signature, algorithm `none`, wrong issuer or audience, expired token, valid token without the needed role, a role claimed in a
header or address, and an unreachable provider.

**Deployment needs:** HTTPS, a registered redirect address, secrets outside the repository, a database user for the dashboard
that may only add to and read `ai.decision`, and a process for removing people who leave.

## To continue

Needed from the project owner: a provider, a client registration, the group names, and the address it will run on. With these the
design can be built and tested against the real provider.
