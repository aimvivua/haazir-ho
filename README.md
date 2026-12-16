# Haazir Ho

A private study and leisure app. It opens with a password.

- `index.html` is the whole app, encrypted.
- `data/news.json` holds law headlines. The workflow in `.github/workflows/news.yml` refreshes it five times a day.
- `data/notices.json` is for checked law updates. Add one like this, newest first, and change `updated`:

```json
{"updated":"2027-01-10T09:00:00Z","items":[
  {"t":"Short title","w":"January 2027","d":"What changed, in two lines.","u":"https://official-source"}
]}
```

To refresh the news by hand, open Actions, choose "Collect law news" and press Run workflow.
