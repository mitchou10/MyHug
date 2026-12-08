# Notifications

The backend tells a person that something happened (an answer to their feedback, a change of status); the frontend shows
a badge and a list.

## The API

Short messages that applications send to users, read in the app. Nothing leaves the app: no e-mail, no push. One page
for everybody, the same for a user and for an admin.

| Who | Route |
| --- | --- |
| A user | `GET /api/notifications` (`unread`, `limit`, `offset`), `GET /api/notifications/unread-count` (the badge) |
| | `PATCH /api/notifications/{id}` (`{"read": true}`, or `false`), `POST /api/notifications/read-all` |
| An application | `POST /api/emit/notifications`, authenticated by the `X-Api-Key` header |

A notification has a **title**, a **description**, an optional **link** (`url`), the application that **emitted** it
(`source`), its **recipient** (`user_id`, the `sub` of the user) and whether it was **read** (`read_at`). Each
recipient has their own copy, with their own read state.

- **Emitting** is for the other applications, not for users: each has a key in `NOTIFICATION_API_KEYS`
  (`billing=<key>,reports=<key>`). The `source` is the name the key belongs to, so an application cannot claim to be
  another. Nobody can emit while the setting is empty.

  ```bash
  curl -X POST http://localhost:8000/api/emit/notifications \
    -H "X-Api-Key: dev-only-key-not-for-prod" -H "Content-Type: application/json" \
    -d '{"user_ids": ["<sub of the user>"], "title": "Invoice ready",
         "description": "Your invoice for October is available.",
         "url": "https://billing.example.com/invoices/42"}'
  ```

- **The link** is a path of this app (`/feedback/…`, opened in the app) or an `http(s)` address of another application
  (opened in a new tab). Nothing else is accepted, not `javascript:` nor `//host`, in the API and in the database.
- Somebody else's notification does not exist (404). Reading twice keeps the first read date.

## The screens

What the applications tell the user, read in `/notifications`: the same page for a user and for an admin, reached from
*Notifications* in the profile menu (it is not in the sidebar). The code is in `src/features/notifications/`, on the
[notifications API](#the-api), through the same `src/lib/api.ts` client as the feedback module.

- **The badge**: a red dot on the avatar (shadcn's `AvatarBadge`), the count in the profile menu (`99+` above 99), and a
  dot on the sidebar button on a phone, where the avatar is hidden. The count is asked again every 30 seconds while a
  page is open (`UNREAD_POLL_MS`) and when the window gets the focus again, so a notification emitted meanwhile shows
  without a reload. Screen readers get *Open the user menu, 3 unread notifications* (the plural is translated).
- **The page**: newest first, by pages of 10 (*Show more*), with *All* and *Unread (n)* tabs, *Mark all as read*, and
  for each notification the application that emitted it, its date and its description. *Mark as read* and *as unread* are
  one click.
- **The link**: a path of the app is opened in the app, the address of another application in a new tab
  (`rel="noopener noreferrer"`, the host is shown on the button). Following a link reads the notification.
- **Tests** use `src/test/fakeNotificationsApi.ts`, the API in memory: `stubBackend(user, undefined, { notifications: [...] })`
  starts a user with some, and `emit()` adds one while a test runs.
