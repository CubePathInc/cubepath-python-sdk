# Changelog

## Unreleased

- Notification channel types PagerDuty, Squadcast, Better Stack, signed webhook, Teams and Telegram. `NOTIFICATOR_TYPES` lists them; `type` still accepts any text, so a type the API adds later works. The docstrings of `Notificator` and `CreateNotificatorRequest` describe the `config` of each type.
- `AlertService.list_notificator_types()` (`GET /triggers/notificators/types`) returns the types and their settings as `NotificatorTypeInfo`.
- `AlertService.rotate_notificator_secret(id)` creates a new signing secret for a signed webhook channel; the previous one works for 24 hours.
- `Notificator` has `signing_secret` (only when a signed webhook is created) and `warnings`. Secret settings come back masked for every type, Slack and Discord included.
- `NotificatorTypeInfo` follows what `GET /triggers/notificators/types` serves; the `needs_plan` field it declared is removed because the API never sends it.
