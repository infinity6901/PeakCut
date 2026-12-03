# PeakCut

Turn long videos and live streams into captioned vertical clips, ready to post. Free and open source: run it on
your own computer or server, with your own AI key.

Paste a YouTube, Twitch or Kick link (or upload a file) and PeakCut finds the moments worth clipping, cuts them to
9:16, adds word-by-word captions and a hook, and can post them to your connected accounts. It can also record a
creator's live stream and clip the highlights while the stream is still running.

## What it does

- **Clips from any video.** Transcribes the audio, asks an AI which moments would hold a stranger's attention, and
  renders each one with captions in one of three styles.
- **Live clipping.** Records a stream into a rolling buffer and clips as it happens, using loudness, chat activity
  and the transcript.
- **Hand-made live clips.** On a live recording, **Clip last 30s / 60s** and **Mark moment** (a clip from 25 seconds
  before the press to 10 after) start at once, without waiting for the AI.
- **Chat on past videos.** A past YouTube stream's chat replay is read like live chat: moments where it got much
  busier are marked for the AI, and a clip with no AI heading gets one from what chat felt. Only counts are kept,
  never what anyone wrote. (`PEAKCUT_REPLAY_CHAT=0` turns it off. Twitch and Kick past streams are not read yet.)
- **Editing a finished clip.** Change the big text, captions, style and trim (a filmstrip with two handles), and add
  music and pictures (see [Editing a clip](#editing-a-clip)).
- **Workspaces per creator.** Channels, clip settings, posting rules and an activity log for each creator you clip.
- **Posting.** Connect YouTube, Instagram and TikTok in one click, then queue or auto-post finished clips, with
  spacing and daily caps (see [DEPLOY.md](DEPLOY.md#connecting-youtube-instagram-and-tiktok) for the one-time setup).
- **Sign-in is on by default**, so a copy that other people can reach is never open to them: email or Google
  sign-in, each person sees only their own videos, and an admin dashboard. On your own computer, put
  `PEAKCUT_ACCOUNTS=0` in `.env` to open straight into the dashboard with no sign-in.
- **Your own AI.** Gemini, OpenAI, Grok, Groq, OpenRouter, Claude, a local model through Ollama, or anything that
  speaks the OpenAI chat format. A working AI key is needed: without one, no clips are made.

## Quick start

You need Python 3.10 or newer and `ffmpeg`. On Windows: `winget install Gyan.FFmpeg`. On a Mac: `brew install ffmpeg`.
On Linux: `sudo apt install ffmpeg`. PeakCut finds it by itself and tells you in the dashboard if it is missing.

Put PeakCut in a short folder that stays put: `C:\peakcut` on Windows, `~/peakcut` on a Mac or Linux. Not inside a
temporary folder or an AI assistant's workspace: those get cleaned up, and on Windows a folder that deep stops the
speech model from loading (Windows can't open files whose full path is over 260 characters). If an AI assistant
installs it for you, it should ask you where to put it first ([AGENTS.md](AGENTS.md) tells it to).

On Windows:

```bash
git clone <this repository> C:\peakcut
```

```bash
cd C:\peakcut
```

On a Mac or Linux:

```bash
git clone <this repository> ~/peakcut
```

```bash
cd ~/peakcut
```

```bash
pip install -r requirements.txt
```

Start the server:

```bash
python -m studio.server
```

The first start downloads the speech model by itself (about 480 MB, once).

Open http://127.0.0.1:8765. There is no sign-in: it opens straight into the dashboard. Open the **AI** page (the AI card at the bottom of the sidebar), choose
your AI service, paste your key and press **Save and test** (see [Choose your AI](#choose-your-ai)).

## Choose your AI

PeakCut needs a chat model that can return JSON. The easy way is in the dashboard: the **AI** page. Pick the
service, paste your key, press **Find models** to choose from the service's own list, then **Save and test**. The
key is kept in the data folder on your machine and is never shown again.

If you prefer a file (or run a server), the same three things can go in `.env`. What is saved in the dashboard wins:

```ini
PEAKCUT_AI_PROVIDER=gemini
PEAKCUT_AI_MODELS=gemini-2.5-flash
PEAKCUT_AI_KEY=your-key-here
```

| `PEAKCUT_AI_PROVIDER` | Service | Where to get a key |
|---|---|---|
| `gemini` | Google Gemini | https://aistudio.google.com/apikey |
| `openai` | OpenAI | https://platform.openai.com/api-keys |
| `xai` | Grok (xAI) | https://console.x.ai |
| `groq` | Groq | https://console.groq.com/keys |
| `openrouter` | OpenRouter (many models, one key) | https://openrouter.ai/keys |
| `anthropic` | Claude | https://console.anthropic.com |
| `deepseek` | DeepSeek | https://platform.deepseek.com/api_keys |
| `mistral` | Mistral | https://console.mistral.ai/api-keys |
| `together`, `fireworks`, `cerebras`, `nvidia` | Hosted open models | each service's own site |
| `moonshot`, `qwen` | Kimi, Qwen | each service's own site |
| `lmstudio` | A model on your own machine, no key | https://lmstudio.ai |
| `ollama` | A model on your own machine, no key | https://ollama.com |
| `custom` | Any OpenAI-compatible address: also set `PEAKCUT_AI_BASE_URL` | |

- `PEAKCUT_AI_MODELS` is the model id exactly as the service names it. Model names change often, so check the
  service's current list. Several ids separated by commas are tried in order, which gives you a fallback.
- A fast, inexpensive model is the right choice. A one-hour video is read in about four requests.
- You pay the AI service directly for what you use. The **AI usage** page in the app shows how many requests and
  tokens each video took.
- Speech to text does not use the AI service. It runs on your own machine, so audio never leaves it.

### More than one key

On the **AI** page, under **More keys**, you can add up to two extra keys for the same service. When the service
says a key has hit its limit (HTTP 429), the next call uses the next key. Keys are stored locked in `data/ai.json`
(see [Security](#security)) and are never shown again, only their last four characters. Typing new extra keys
replaces the saved ones. This is a dashboard setting only: `.env` holds one key.

### Videos in Arabic

PeakCut hears English by default. To clip videos in Arabic, add the Arabic speech model once in
**Settings → Speech models** (about 107 MB), or choose **Arabic** under Options when adding a video and PeakCut
offers to download it. Set a creator's language on their Setup page so their live recordings use it too.
It understands Modern Standard Arabic and everyday dialects, and the AI turns English words said in between
back into English. Captions on the clips are in English.

## Editing a clip

Open a finished clip to change it. Nothing is re-made until you press **Update video**.

- **Trim.** Drag the two handles on the filmstrip, or focus one and use the arrow keys (0.5 s a step, 0.1 s with
  Shift). A clip can be 3 to 180 seconds long, and can only move inside the part of the video still kept.
- **Studio.** Add a **music** track (MP3, M4A, WAV, OGG, AAC or FLAC, up to 25 MB) with a volume, and up to 6
  **pictures** (PNG, JPG, WebP or GIF, up to 8 MB), each with a start and end second, a place and a size. The music
  loops, fades out at the end and sits under the clip's own sound, which is loudness-matched first. Files are kept
  per account in `data/users/<id>/studio/` (30 of each kind) and can be reused on other clips. The live preview shows
  the pictures but not the music. Downloading several clips as a zip also gives each one a `.txt` with its title,
  description and hashtags, for posting by hand.
- **Watermark.** On the **Styles** page, upload one picture that goes on every clip, with a place, a size and how
  see-through it is. A campaign's own logo is used instead on that campaign's clips. Clips already made keep their
  look until they are made again.
- **Kinds of content.** In a streamer's settings, *Kind of content* (gaming, just chatting or IRL, podcast or
  interview, sports or live events) tells the AI what makes a good clip there and what to skip, for videos and live
  checks. Add your own as `data/niches/<id>.json` (`name`, `description`, `what_counts`, `skip`, `min_len`,
  `max_len`); a file with a built-in id replaces it.
- **Approve from your phone.** In **Settings > Phone**, add a Telegram bot token (make one with @BotFather, send it a
  message) and your chat id, and switch on *Send every finished clip to my phone*. Each clip arrives with **Approve**
  and **Skip** buttons; reply to it with some words to change its title. Only your chat is obeyed. Approving does not
  post anything; it marks the clip and saves its heading to the hook bank. Clips over 50 MB arrive as a message only. Under *When I approve a clip, also queue it for* you can pick accounts: Approve then also puts the clip in the post queue for them (the Approve and Skip buttons are on every clip card in the page too).
  Telegram is checked every 8 seconds, and one bot should serve one PeakCut. Untested against real Telegram here:
  the sandbox cannot reach it, so the tests use a stand-in.
- **Daily summary** (Telegram/Discord, same hour as before) now also says the best clip of the day, how many clips wait for Approve or Skip, hits with new headings, reply drafts waiting and any new lesson.
- **Hook bank.** Headings of approved clips are kept (up to 60, in **Settings > Phone**, where you can remove them).
  A few are shown to the AI when it looks for clips, as examples of the style you like, never to copy.
- **Search tags and a pinned comment.** Each clip now also gets 6 to 10 search phrases and a one-line question for the
  pinned comment. Both can be edited in the clip window and are included in the post text of downloaded clips.
- **Lessons from results.** A few days after a clip is posted, its views (already tracked for the post queue) are compared
  with the middle of that account's last 10 posts. 3x or more is a hit and its heading goes to the hook bank; half or
  less is a flop and the AI writes one short, testable lesson from it. Up to 5 lessons are shown to the AI when it looks
  for clips, as hints and never rules. See and remove them in **Settings > Audience**. Needs at least 3 earlier posts.
- **Comment reply drafts (YouTube and Instagram).** Switch on *Draft replies to comments* in **Settings > Audience** and describe how you talk.
  New comments on YouTube clips from the last 14 days get a short drafted answer (spam and links are skipped), checked
  every 30 minutes or with *Check comments now*. Nothing is posted until you press **Post**. This needs a new Google
  permission (`youtube.force-ssl` for YouTube, `instagram_business_manage_comments` for Instagram; with Facebook login also `instagram_manage_comments` on the app): disconnect the account and connect it again once. TikTok has no comment API for posting apps, so it is not covered. Untested against real
  YouTube here: the sandbox cannot reach it, so the tests use stand-ins.
- **Sound events.** An admin can download a small sound model (28 MB, **Settings > Speech models > Sound events**).
  Videos then mark the lines where it heard laughter, screaming, cheering, a gasp or a bang, and the AI scout is told,
  next to the loudness and chat marks. It runs on the CPU (about 3 seconds per 10 minutes of video) and uses
  `sherpa-onnx`, which PeakCut already installs. Without the model nothing changes. Checked against the model's own
  sample sounds (it found the laughter and nothing else); not yet on a real stream. Clips that would be cut while a laugh, cheer or scream is still going are let finish (up to 4 seconds longer, never past the longest clip length you set). Videos only, not live recordings.
- **Style test.** In **Settings > Audience**, pick 2 to 4 styles and switch the test on. New clips take turns wearing
  each style's captions and heading (the layout and webcam stay as they are), and once each style has 5 posted clips
  with views it shows which got more. It only advises; clips already made are never changed.
- **Remix a hit.** When a clip does 3x or more, the AI suggests 3 other headings for it. Pick one in **Settings >
  Audience** and a new copy is made with that heading; the original and its posts stay as they are.
- **Handle on posted clips.** On the **Styles** page, *Handle on posted clips* puts a short line (your @handle) on the
  copy that is uploaded, chosen per account, then per platform, then the account name, then a default. The clip you
  download is never changed, the copy is made once and reused, and if making it fails the post goes out without it.
- **Push-in.** Under Studio, tick *Push in on the loudest moment*: the picture zooms in 12% for a moment at the
  loudest point of the clip (not the first second or the last two), under the captions. A silent clip gets none.
- **Webcam.** With the gameplay layout, a clip whose webcam shows nobody is drawn without the webcam. If PeakCut
  cannot tell, it keeps the webcam.

## Settings

Everything is set through environment variables, normally in a `.env` file next to this README.
[`.env.example`](.env.example) lists every setting with a short explanation. The ones that matter first:

| Setting | What it is for |
|---|---|
| `PEAKCUT_AI_PROVIDER`, `PEAKCUT_AI_MODELS`, `PEAKCUT_AI_KEY` | The AI that picks clips and writes titles (or set it in the dashboard) |
| `PEAKCUT_ACCOUNTS` | Everyone signs in by default. `0` turns sign-in off, only for a copy that nobody else can reach |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional: Sign in with Google, and connecting YouTube |
| `PEAKCUT_SMTP_*`, `PEAKCUT_MAIL_FROM` | Optional: confirmation and password emails |
| `PEAKCUT_DATA` | Where videos, clips and the database are kept (default `./data`) |

`.env`, the `secrets/` folder and all user data are ignored by git. Keep keys there, never in the code.

## Admins

This only matters with sign-in on (the default); with `PEAKCUT_ACCOUNTS=0` you are the owner and can do
everything. An account is an admin only when the database says so. No email address is special in the code and no web request
can change a role. Do it on the machine that runs PeakCut:

```bash
python -m studio.admin grant you@example.com
```

`revoke` and `list` work the same way. The admin dashboard is at `/admin` and answers "not found" to everyone else.

## How it is built

| Part | What it is |
|---|---|
| `studio/` | The server: FastAPI, the clip pipeline, live recording, accounts |
| `studio/ai.py` | The only file that talks to an AI service. Add a provider here |
| `web/` | The pages: landing, sign-in, the app, the admin dashboard (plain HTML, CSS and JavaScript, no build step) |
| `tests/` | Tests that run against a throwaway copy of the app |
| `deploy/`, `Dockerfile`, `docker-compose.yml` | One-server deployment with PostgreSQL and automatic HTTPS |

Video work is done with `ffmpeg` and `yt-dlp`. Speech is transcribed with `sherpa-onnx` and NVIDIA's Parakeet
model (English) and FastConformer Arabic model, both released by NVIDIA under the Creative Commons Attribution 4.0
licence (CC-BY-4.0). The Arabic model was converted for sherpa-onnx with `tools/export_arabic_model.py`.
Data is kept per user: accounts in the database (SQLite on your own computer, PostgreSQL on a server), videos and
clips in each user's own folder. [AGENTS.md](AGENTS.md) is a short map of the code for contributors and AI coding
assistants.

## Where your videos and clips are kept

Everything PeakCut keeps is in one folder: videos, clips, recordings, creators, settings and the speech model. By
default it is the `data` folder inside PeakCut. **Settings, Storage** shows the folder and how much room its drive
has, opens it in one click, and lets you move it to another drive: choose the new folder, and PeakCut moves
everything there the next time it starts. If the drive is nearly full, PeakCut says so and stops taking new videos
until there is room. (`PEAKCUT_DATA` in `.env` still works and takes priority.)

### Reaching it from your phone or another computer

On Windows, double-click `run-server-windows.bat` instead of `run-windows.bat`. It does the same setup, listens on
`0.0.0.0` (all network addresses of the computer) and prints the address to open from another device on the same
network, such as `http://192.168.1.20:8765`. Allow Python through Windows Firewall on private networks when it asks.
Sign-in is on by default, so people on that network need an account. If you set `PEAKCUT_ACCOUNTS=0` in `.env`, anyone
on that network could use PeakCut and your AI key. Elsewhere, set `PEAKCUT_HOST=0.0.0.0` yourself.

## Updating

With a git install, press **Update now** on the notice in the dashboard, or switch on **Settings, Updates, Update
automatically** (off by default). It waits until nothing is recording or being made, and keeps the old version if the
new one can't start. To do it by hand instead:

PeakCut checks GitHub once a minute while it runs. When a newer version is out, the dashboard shows a notice
within a minute or two (no restart needed), with what changed
and how to update: ask your AI coding assistant to do it (the notice has a sentence to paste), or run
`git pull && pip install -r requirements.txt` in the PeakCut folder and restart it (with Docker:
`git pull && docker compose up -d --build`). Your `.env`, keys and clips are not touched. Only the two commit ids
are sent to GitHub; set `PEAKCUT_UPDATE_CHECK=0` to turn the check off.

## Deploy

[DEPLOY.md](DEPLOY.md) walks through a single server with Docker: the app, PostgreSQL, and Caddy for HTTPS.

```bash
docker compose up -d --build
```

## How it behaves under load

- The page asks the server one small question every few seconds. When nothing has changed, the answer comes
  straight from memory.
- Each person's videos wait in their own line and the lines take turns, so one person cannot hold everyone up.
- The server measures its own processor, memory and disk every second. Extra videos and recordings start only
  while there is room, wait briefly when it is nearly full, and continue the moment it frees up.
- There are no limits on upload size, video length, recordings, creators or storage unless you set them in
  `.env`. Five videos can be sent at once. Request sizes are always capped, so junk can't fill the memory.

## Tests

```bash
python tests/run.py
```

This starts a copy of the app on a spare port with an empty temporary data folder, runs the permission, abuse and
queue tests against it, then removes it. It needs no keys and never touches real data.

## Security

- With sign-in off, PeakCut listens on this computer only (`127.0.0.1`), refuses changes sent by other websites,
  and only answers to its own address. Do not expose it to the internet that way: turn accounts on.
- Passwords are stored only as salted scrypt hashes. Sessions are random tokens stored hashed; cookies are HTTP-only.
- Every route works out who is asking from the session, never from the request, so users only reach their own data.
- Only known video sites are fetched, and text from videos is treated as data when it is shown to the AI.
- Found a problem? Please report it privately through the repository's security advisories instead of opening a
  public issue.

## Using it responsibly

Clip videos you made, or have permission to use. You are responsible for the rights to what you download, clip and
post, and for following the terms of the sites you fetch from and post to.

## Licence

[MIT](LICENSE). Caption fonts in `studio/fonts/` (Anton, Archivo Black, Poppins) are under the SIL Open Font
License; the licence texts are in the same folder.

The licence covers the code, not the PeakCut name or logo: see [TRADEMARKS.md](TRADEMARKS.md).
