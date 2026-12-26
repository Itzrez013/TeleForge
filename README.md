# TeleForge
A Telegram Bot Manager

## API authentication

The REST API uses JWT bearer authentication. Register with `POST /register/`,
activate the account with `POST /register/otp/`, or sign in with
`POST /login/`. Successful activation and sign-in responses include `access`
and `refresh` tokens alongside the existing message.

Send the access token on protected API requests:

```http
Authorization: Bearer <access>
```

## API reference

Interactive API documentation is available at `/docs/` (Swagger UI) and
`/redoc/` (ReDoc). The OpenAPI 3 schema is available at `/schema/` in YAML or
JSON format. It describes the available methods, path and request fields,
responses, and authentication requirements.

Access tokens expire after 5 minutes. Exchange a refresh token with
`POST /token/refresh/` using `{"refresh": "<refresh>"}`; refresh tokens rotate
on use, so persist the newly returned refresh token securely in the Flutter
client. Sign out with an authenticated `POST /logout/` containing the current
refresh token; this revokes it. Django sessions remain enabled for the built-in
admin, but are not used to authenticate REST API requests.

## Production domains

The production frontend origin is `https://teleforge.ir`; the API and Telegram
webhook use `https://api.teleforge.ir`. CORS is restricted to the frontend
origin in production. Local development CORS origins are enabled only when
`DEBUG=True`. The API host is included in `ALLOWED_HOSTS`; any additional host
names can be supplied through the `ALLOWED_HOSTS` environment variable.

Set `DEBUG=False` in the production environment. This enables HTTPS
redirection, secure session/CSRF cookies, and one year of HSTS for the API
host by default. Keep the API reachable over HTTPS before enabling HSTS. If TLS
terminates at a reverse proxy, set
`USE_X_FORWARDED_PROTO=True` only when that trusted proxy removes any
client-supplied `X-Forwarded-Proto` header and sets the correct value itself.
