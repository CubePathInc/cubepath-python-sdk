# Changelog

## 0.24.0 (2026-12-23)

Support for API tokens limited to projects. No existing method changes its signature.

- `is_forbidden(err)` and `APIError.is_forbidden()` for a 403 (with a limited token, every route of the organization answers 403).
- `CubePathClient.limited` is True once an answer carried the `X-CubePath-Limited` header, which the API sends on every answer to a token limited to projects. It never goes back to False.
- `client.account.me()` (`GET /account/me`, scope `account:read`) returns `AccountMe` with `project_access`: mode, the projects the token reaches and whether the token is limited.
- The 404 of `vps.get` and `projects.get` says, with a limited token, that the resource may be outside the projects of the token.
- README: a "not found" can also mean "outside the projects of the token", and a create call without a project id gets `project.id_required`.

## 0.23.0 (2026-12-23)

- `VPSPlan.price_per_hour` and `VPSPlanOption.price_per_hour` are `None` for a plan sold only by period (1, 3, 6 or 12 months), which has no hourly price; they no longer default to `""` / `0.0`. `effective_price_per_hour`, `discount_percent` and `discount_label` are `None` for those plans too.

## 0.22.0 (2026-12-19)

- Notification channel types PagerDuty, Squadcast, signed webhook, Teams and Telegram. `NOTIFICATOR_TYPES` lists them; `type` still accepts any text, so a type the API adds later works. The docstrings of `Notificator` and `CreateNotificatorRequest` describe the `config` of each type.
- `AlertService.list_notificator_types()` (`GET /triggers/notificators/types`) returns the types and their settings as `NotificatorTypeInfo`.
- `AlertService.rotate_notificator_secret(id)` creates a new signing secret for a signed webhook channel; the previous one works for 24 hours.
- `Notificator` has `signing_secret` (only when a signed webhook is created) and `warnings`. Secret settings come back masked for every type, Slack and Discord included.
- `NotificatorTypeInfo` follows what `GET /triggers/notificators/types` serves; the `needs_plan` field it declared is removed because the API never sends it.
