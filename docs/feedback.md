# Feedback

People can report a bug, give an idea or ask a question from the app; the people who run it answer. The backend holds the
API, the frontend the screens.

## The API

Users send feedback and follow it; admins answer and move it forward. The data model is drawn in
[docs/data-model.png](data-model.png) (`uv run python scripts/draw_model.py`, needs Graphviz's `dot`, after a model
change).

| Who | Route |
| --- | --- |
| Everybody | `GET /api/feedback-types`, `GET /api/feedback-statuses` (archived ones included, flagged) |
| | `POST /api/feedback` (multipart: `title`, `description`, `type_id`, `page`, `files`) |
| | `GET /api/feedback` (mine), `GET /api/feedback/{id}`, `PATCH /api/feedback/{id}` (status, type) |
| | `GET`, `POST /api/feedback/{id}/messages`, `GET /api/feedback/{id}/attachments/{id}` |
| Admins | `GET /api/admin/feedback` (all of it) |
| | `POST`, `PATCH /api/admin/feedback-types` and `/api/admin/feedback-statuses` |

- **Visibility**: a feedback is seen by its author and by admins; for anybody else it does not exist (404).
- **Changes**: admins change the status and the type freely. An author can only close their feedback (status
  `closed`) or reopen it (`new`). Every change of status is written in the follow-up, between the answers.
- **Types and statuses are data**: the migration ships the defaults, admins add, rename, recolor, reorder and archive
  them (an archived value stays on its feedback but cannot be chosen again). The statuses with the keys `new` and
  `closed` are used by the app itself: they can be renamed, never archived.
- **Screenshots**: up to 5 per feedback or answer, PNG, JPEG or WebP of 5 MB at most, checked on their bytes, all
  of them before any is stored. They are in the object storage and served by the API, to whoever may see the feedback.
- **Pagination**: the list takes `limit` (1 to 50), `offset`, `status` (an id, or `open` for every status that is not
  final) and `type_id`, and answers `{items, total, limit, offset}`. The follow-up is read from the newest message:
  `limit` and `before` (the `next_before` of the previous page, an opaque cursor), and answers
  `{items, total, next_before}` with the items oldest first. The cursor holds `(created_at, id)`: a message added
  meanwhile moves nothing.
- **Errors** are raised by the services (`services/errors.py`) and turned into status codes in one place,
  `routers/errors.py`.

## The screens

Users send feedback (title, description, type, screenshots) from their profile menu and follow it; admins answer and
move it forward. The screens are in `src/features/feedback/` and talk to the backend's [feedback API](#the-api)
through [TanStack Query](https://tanstack.com/query):

```
api/            client.ts (fetch + the errors of the backend), wire.ts (what it sends), mappers.ts, types.ts (what the
                screens use), and one file per need: references, list, detail, thread, create
components/     the screens' pieces, one per file
pages/          the pages
```

- The screens never call `fetch`: they use the hooks of `api/` (`useFeedbackList`, `useThread`, `useReply`...), which
  keep the cache and refresh it after a change. The cache keys are in `api/keys.ts`.
- **The lists** are paginated by the server (`limit` and `offset`): *Show more* fetches the next page, and changing a
  filter starts again. The follow-up is paginated by cursor from the newest message. When messages are added, the newest
  page is **merged** into the cache (`refreshNewest`) rather than refetched: refetching an infinite query reloads every
  page from its saved cursor, which would leave a gap. The open feedback is refreshed every 15 seconds
  (`useLiveRefresh`), only while the page is visible.
- **Errors** of the backend become a sentence (`api/errors.ts`, the translations `feedback.errors.*`).
- **Tests** run against `src/test/fakeFeedbackApi.ts`, the API in memory with the rules of the real one (who sees what,
  who may change what, filters, pages, cursors). The real backend is tested on its own side.

One page per side, with the list on the left and the selected feedback on the right (they take turns on a phone).
The address says which one is open (`/feedback/<id>`), so it can be shared:

- **User** (`/feedback`): *My feedback*. The profile menu has a *Feedback* group: *Give feedback* (a dialog) and *Manage my feedback*.
- **Admin** (`/admin/feedback`): every feedback, with a second tab for the types and the statuses. It is in an
  *Administration* group of the profile menu, which only admins see. The sidebar stays light on purpose.

**Give feedback** is a modal, opened from the profile menu, the *New feedback* button or the keyboard shortcut
**Ctrl+Shift+F** (⌘⇧F on a Mac) from anywhere in the app. Plain Ctrl+F is the browser's "find in page", so it is not
taken; the key is one constant, `SHORTCUT_KEY` in `shortcut.ts`. The modal is mounted once in the app layout
(`FeedbackLauncher`) and its state is in `FeedbackDialogProvider`. The page the user is on when it opens (path and query)
is captured at that moment and offered as a checkbox, *Attach the page I am on*; the feedback then shows it as a link,
which tells the team where the problem was.

Nothing scrolls the page: the list, the follow-up and the description each scroll in their own box.

- **Follow-up**: opens on the latest message and goes back there when one is added. Only the latest 10 messages are
  shown; *Show older messages* loads the previous page at the top without moving what is being read. Changes of
  status are part of it.
- **List**: pages of 10 with *Show more* and a count (`10 of 34`); a new search starts again from the first page, and
  the feedback being read always stays in the list. The page size is `LIST_PAGE_SIZE` (`pagination.ts`), sent to the backend as
  `limit`.

Types and statuses are data, not code: an admin adds, edits or archives them. An author can close or reopen their own
feedback; only admins change the status or the type. To see it: `docker compose up` (the `dev` / `dev` user of the Keycloak realm is an admin, `user` / `user` is a plain user: a
plain author can only close or reopen their feedback), or run the backend with `AUTH_MODE=full-access` (a fixed admin)
and `pnpm dev` with `BACKEND_URL` pointing to it.
