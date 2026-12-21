# study hub flashcard bridge (chrome mv3 extension)

Side panel extension that sits next to Kaplan Learn, VitalSource Bookshelf, or any web page so you can highlight a concept, draft an AI flashcard via Study Hub's existing `/gemini/flashcard` endpoint, edit it, and save it straight into your Study Hub deck.

## install (no build step)

1. Start Study Hub locally:
   ```bash
   python3 -B server.py --port 8750
   ```
2. Open `chrome://extensions` in Chrome.
3. Turn on **Developer mode** (top right).
4. Click **Load unpacked** and select `study-hub/extension/`.

## workflow

1. Click the **study hub flashcard bridge** icon in Chrome's toolbar to open the side panel next to your reading tab.
2. Pick your **workspace** (e.g. `frm part 1`) and **chapter / module** (e.g. `[FRM-1] The Building Blocks of Risk Management`).
3. Highlight any text you want to memorize, then click **grab selection** (or right-click -> **send selection to study hub flashcard**).
4. Click **draft ai flashcard** (uses Study Hub's cheapest Gemini model via `/api/<slug>/gemini/flashcard`).
5. Tweak the front/back/tag if needed and click **save to study hub** (`/api/<slug>/progress/flashcard-add`).
6. Click **open hub** to review your flashcards inside Study Hub.

## notes

- Only reads text you explicitly highlight and send — zero background scraping.
- The backend (`core/backend/http_app.py`) only sends CORS headers for `chrome-extension://` origins on `/api/*` requests.
- Use the gear icon in the side panel if your Study Hub server runs on a different URL or port.
