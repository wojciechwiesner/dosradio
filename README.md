# AmbiRadio

> **AmbiRadio — Ambitnie dla Ciebie.** Prywatna stacja radiowa ze sztuczną inteligencją. Muzyka generowana w locie przez Google Lyria RealTime, 14 stacji z dedykowanymi prowadzącymi, AI Mood Composer, cogodzinne wydania wiadomości i pełne PWA z odtwarzaniem w tle na telefonie.

**Live:** [https://ambiradio.com](https://ambiradio.com) (stary adres https://dosradio.theones.io nadal działa)

---

## Czym jest AmbiRadio?

AmbiRadio to eksperyment z formatem radiowym przyszłości stworzony dla osób pracujących głęboko (np. programistów, osób z ADHD), które potrzebują ciągłego, nieinwazyjnego tła muzycznego i spokojnych, krótkich wejść głosowych bez dotykania telefonu czy przełączania zakładek.

Muzyka nie pochodzi z żadnej bazy gotowych plików ani serwisów streamingowych — powstaje na żywo z wag promptów i parametrów DSP modelu **Google Lyria RealTime**.

---

## Kluczowe możliwości

- **14 stacji z charakterem i prowadzącymi**:
  - *Ambi Groove* (Kuba) — minimal deep tech do pracy (122 BPM)
  - *Lo-fi Nauka* (Ola) — ciepłe bity z winyla i miękkie pianino (82 BPM)
  - *Microhouse* (Rafał) — organiczny rumuński minimal i detal (124 BPM)
  - *Głęboki Ambient* (Ida) — bez perkusji, medytacyjna przestrzeń (60 BPM)
  - *Stoa* (Marek) — wiolonczela, fortepian i spokój stoików (66 BPM)
  - *Poranna Kawa* (Zosia) — słoneczny, ciepły deep house (120 BPM)
  - *Liquid DnB* (Lena) — płynne połamane bity i głęboki bas (174 BPM)
  - *Neo Funk* (Tadek) — bujający bas i vintage gitara (112 BPM)
  - *Klubowy Dance* (Max) — sprężysty tech-house (128 BPM)
  - *Minimal Techno* (Igor) — hipnotyczny, precyzyjny puls (126 BPM)
  - *Mocne Techno* (Wiktor) — ciężki industrialny warehouse groove (134 BPM)
  - *Nocny Jazz* (Helena) — miotełki, kontrabas i Rhodes (86 BPM)
  - *Trip-hop Wieczór* (Marta) — leniwy winylowy dół (92 BPM)
  - *Nocny Dub* (Szymon) — przestrzenne akordy i głęboki oddech (84 BPM)

- **AI Mood Composer („Twój nastrój”)**:
  Opisz swój stan słowami (np. *„deszczowy wieczór z herbatą i kodowaniem”*). Gemini 3.8 Flash przekształca opis w precyzyjne parametry muzyczne w ułamku sekundy, a radio natychmiast płynnie morphuje dźwięk.

- **Tryb „Tylko muzyka” (No-Host)**:
  Jeden klik wyłącza wszystkie wejścia lektorskie i wiadomości, zostawiając 100% czystego, nieprzerwanego flow state.

- **PWA i granie w tle na telefonie**:
  - Obsługa instalacji jako aplikacja na ekranie głównym iOS i Androida.
  - Sterowanie z poziomu ekranu blokady / Dynamic Island (**MediaSession API**).
  - Wyciszona pętla keep-alive gwarantująca, że system mobilny nie ubije AudioContextu po zablokowaniu ekranu.

- **Zero Dead Air & Strażnik ciszy**:
  Połączenia Lyria RealTime mają twardy limit 10 minut od Google. Watchdog w ułamku sekundy wyłapuje spadek poziomu audio, odpala miękki dżingiel stacji i wznawia strumień bez ani jednej sekundy ciszy dla słuchacza.

- **Skala: Bufor 100h i miks 70/30**:
  Serwer w tle nagrywa stacje do segmentów Ogg/Opus 96 kbps z automatyczną rotacją FIFO najstarszych plików. Słuchacze otrzymują miks 70% rotowanego archiwum + 30% świeżego live pool, co pozwala obsłużyć tysiące użytkowników przy stałym, minimalnym koszcie API.

- **Powiadomienia i analityka na Telegramie**:
  Automatyczny raport na Telegram po każdej rejestracji (email, stan kont, liczba nagranych godzin w archiwum, zużycie CPU i RAM serwera).

---

## Architektura techniczna

```
┌─────────────────────────────────────────────────────────────┐
│                 Przeglądarka / PWA                          │
│  [ Web Audio Context ] <──> [ MediaSession Lock Screen ]    │
│            │                                                │
│     ChunkStreamer (Opus 70/30) / Lyria WS Proxy             │
│            │ (ducking)                                      │
│     VoiceGainNode (Wiadomości / Host Greetings / Jingles)   │
└─────────────────────────────┬───────────────────────────────┘
                              │ HTTPS / WSS
┌─────────────────────────────▼───────────────────────────────┐
│                    Nginx (Reverse Proxy)                    │
│     dosradio.theones.io  (Cloudflare Tunnel + SSL)          │
└─────────────────────────────┬───────────────────────────────┘
                              │
┌─────────────────────────────▼───────────────────────────────┐
│                   FastAPI Backend (:3015)                   │
│  ├── /radio-api/station/{id}/next-chunk (70/30 hybrid)      │
│  ├── /radio-api/mood (Gemini Flash Mood Composer)           │
│  ├── /radio-api/news (Hourly Grounded News Editions)        │
│  ├── /radio-api/{welcome,jingle}/{id}.wav (Host Assets)     │
│  ├── /radio-ws/lyria/ (WebSocket Key Injector Proxy)        │
│  └── StationRecorder Worker (Lyria -> Opus 100h FIFO)       │
└─────────────────────────────────────────────────────────────┘
```

---

## Szybki start (lokalnie)

### Wymagania
- Node.js 20+
- Python 3.11+
- ffmpeg (z koderem `libopus`)
- Klucz Google Gemini API (`GEMINI_API_KEY`)

### Uruchomienie backendu
```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export GEMINI_API_KEY="twój-klucz"
export DOSRADIO_SECRET="dowolny-sekret-min-32-znaki-losowe"
export DOSRADIO_DATA_DIR="./data"

uvicorn app.main:app --port 3015 --reload
```

### Fallback LLM i TTS (gdy Gemini nie działa)

Każde wywołanie tekstu i mowy idzie łańcuchem: Gemini bezpośrednio, potem endpoint
OpenAI-compatible (domyślnie `llm.borg.tools`). Po 429 albo 401 Gemini jest pomijane
przez czas cooldownu (429: `retryDelay`/`Retry-After`, inaczej 10 min, z podwajaniem przy
kolejnych; 401: 30 min). Newsy w fallbacku powstają wyłącznie z prawdziwych pozycji RSS
(`server/app/news_fallback.py`); kategoria bez świeżego źródła zwraca błąd, nic nie jest
wymyślane. TTS fallback to `grok-tts` z jedną tabelą głosów (`server/app/tts_fallback.py`).

```bash
export DOSRADIO_LLM_FALLBACK_URL="https://llm.borg.tools/v1"   # domyślnie
export DOSRADIO_LLM_FALLBACK_TOKEN="token"                       # pusty = brak fallbacku
export DOSRADIO_LLM_FALLBACK_MODELS="grok-4.20-0309-non-reasoning,gemini-3.1-flash-lite,grok-4.3"
export DOSRADIO_TTS_FALLBACK_MODEL="grok-tts"                    # domyślnie
```

### Uruchomienie frontendu
```bash
npm install
npm run dev
```

Strona otwiera się pod `http://localhost:5202`.

---

## YouTube Live (restream + moderowany czat)

Każda stacja może iść na żywo na swój kanał YouTube: ffmpeg bierze strumień Ogg ze `StreamHub`, dokleja planszę
1280x720 (nazwa stacji, prowadzący, teraz gra, ostatni zatwierdzony komentarz) i wysyła RTMPS do YouTube.
Wiadomości z czatu YouTube trafiają do kolejki moderacji. Na antenę idą tylko te zatwierdzone przez admina.

**Przepływ czatu:** `liveChatMessages.list` (poller z limitem quoty i resetem o północy Pacific) -> filtr
deterministyczny (linki, caps, spam, bany, flood) -> sędzia LLM (fail-open) -> kolejka `review` w zakładce
**YouTube Live** w `/admin.html` -> admin klika Zatwierdź / Odrzuć / Banuj -> zatwierdzony komentarz wchodzi w
normalny pipeline wejść prowadzącego (`source=youtube`). Odpowiedzi na czacie (`liveChatMessages.insert`) są
wyłączone, dopóki nie ustawisz `YOUTUBE_POST_REPLIES=1` (wymaga OAuth).

**Zmienne środowiskowe** (placeholdery w `server/youtube.env.example`):

| Zmienna | Po co |
|---|---|
| `YOUTUBE_STREAM_KEY_<STACJA>` / `YOUTUBE_STREAM_KEY` | klucz transmisji per kanał (np. `_DOS_GROOVE`) albo globalny |
| `YOUTUBE_CHANNELS` | stacje widoczne w zakładce, zanim mają klucz |
| `YOUTUBE_API_KEY` + `YOUTUBE_VIDEO_ID[_<STACJA>]` lub `YOUTUBE_LIVE_CHAT_ID[_<STACJA>]` | czytanie czatu bez OAuth |
| `YOUTUBE_OAUTH_CLIENT_ID` / `_CLIENT_SECRET` / `_REFRESH_TOKEN` | czat aktywnej transmisji + odpowiedzi |
| `YOUTUBE_DAILY_QUOTA`, `YOUTUBE_CHAT_LIST_COST`, `YOUTUBE_FPS`, `YOUTUBE_VIDEO_KBPS`, `YOUTUBE_POST_REPLIES` | strojenie |

**API admina** (nagłówek `X-Admin-Token`, prefiks `/radio-api/admin/youtube`): `GET /status`,
`POST /channels/{id}/start|stop`, `POST /channels/{id}/chat/start|stop`, `GET /channels/{id}/frame.png`,
`GET /queue?status=review|yt_blocked|pending|aired|rejected`, `POST /comments/{id}/approve|reject|ban`,
`DELETE /bans/{author_channel_id}`. Klucz transmisji nigdy nie wychodzi w odpowiedzi ani w logu (maskowany `****`).

**Dry run bez YouTube** (prawdziwy `RestreamManager`, wyjście do pliku zamiast RTMPS):
```bash
cd server && python scripts/youtube_dry_run.py /tmp/ytdry
ffprobe -v error -show_entries stream=codec_name,width,height -of compact /tmp/ytdry/out.flv
```

---

## Testy

```bash
# Testy Pythona (backend, auth, 100h rotacja archiwum)
cd server && pytest tests -q

# Weryfikacja TypeScript i build frontendu
npm run build
```

---

## Licencja & Prawa autorskie

Cała muzyka w AmbiRadio jest generowana w czasie rzeczywistym przez model sztucznej inteligencji i nie pochodzi z nagrań artystów, płyt ani serwisów streamingowych. Nie odtwarzamy cudzych utworów. Sygnał audio zawiera niesłyszalny cyfrowy znak wodny SynthID oznaczający treść wygenerowaną przez AI.

Kod: MIT License.

Developed by Wojciech Wiesner <wojciech@theones.io>
-= join.theones.io =- be The One Who Is Many -
