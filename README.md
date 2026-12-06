# Sonda

**Uprzejmy robot indeksujący + wyszukiwarka pełnotekstowa z obsługą języka polskiego** (Python, SQLite FTS5).

*English summary below.*

![Wyniki wyszukiwania](docs/screenshots/02-search-results-pl.png)

## Co to jest i po co

Sonda pobiera strony WWW (zgodnie z `robots.txt`), wyciąga z nich główną treść, indeksuje ją
w SQLite FTS5 i pozwala przeszukiwać: z rankingiem BM25, odmianą polskich słów, fragmentami z
podświetleniem, zapytaniami frazowymi i prefiksowymi oraz filtrami. Ma interfejs WWW (FastAPI + Jinja2),
CLI (Typer) i działa lokalnie, bez usług zewnętrznych.

To projekt portfolio, **przebudowany od zera na bazie mojego wczesnego projektu** „wyszukiwarka słów”
(prosty skrypt z `requests` + BeautifulSoup, który budował słownik słów ze stron, z plikiem
`czarna_lista.txt` i `settings.json`). Z tamtego pomysłu zostały: *czarna lista* (teraz listy
dozwolonych/zablokowanych domen), *statystyki słów dla witryny* (zakładka „Statystyki”) i
wykrywanie języka. Reszta (asynchroniczny robot, robots.txt, stan wznawialny, FTS5, UI, testy) jest nowa.

## Etyka i uprzejmość robota

- **robots.txt zawsze obowiązuje** i nie ma przełącznika, który go wyłącza. Własny parser zgodny z
  RFC 9309: najdłuższe dopasowanie reguły, `*` i `$`, grupa `User-agent` dla `SondaBot` ma pierwszeństwo przed `*`,
  `Crawl-delay`, `Sitemap`. Brak robots.txt (4xx) = wolno; błąd serwera lub brak połączenia (5xx) = nie wchodzimy.
- **Limit żądań na domenę**: minimalny odstęp między startami żądań (domyślnie 1 s, wyższy z `--delay` i `Crawl-delay`)
  oraz limit równoległych połączeń na host (domyślnie 2). Interfejs WWW wymusza ≥ 0,5 s dla serwerów innych niż localhost.
- **Uczciwy User-Agent**: `SondaBot/0.1.0 (educational crawler; obeys robots.txt; portfolio project)`, bez danych osobowych.
- Ponowienia tylko dla błędów sieci i `429/503` (z `Retry-After`, max 10 s), limit rozmiaru odpowiedzi (2 MB),
  przekierowania sprawdzane krok po kroku (domena i robots.txt dla każdego celu), tylko `text/html`.
- Szanuje `<meta name="robots" content="noindex/nofollow">` i `rel="nofollow"`.
- Nie loguje się nigdzie i nie wchodzi na strony chronione hasłem. Testy działają wyłącznie na lokalnej witrynie testowej.

## Architektura

```
            +-------------------+     +-----------------+
 seeds ---> | frontier (SQLite) | --> | async workers   |  httpx, per-host rate limit,
 sitemap -> | pending/done/...  |     | robots, redirects|  retries, size cap
            +-------------------+     +--------+--------+
                    ^  nowe linki              | HTML
                    |                          v
                    |                 +--------------------+
                    +-----------------|  extract           |  trafilatura (treść), lxml (linki,
                                      |  lang, meta, hash  |  meta), langdetect
                                      +---------+----------+
                                                | dedup: canonical URL + hash treści
                                                v
 pages (tekst oryginalny) + pages_fts (FTS5: tytuł, treść znormalizowana) + embeddings (opcjonalnie)
                                                |
                      query.py -> search.py (BM25, filtry, snippet) -> CLI / FastAPI
```

| Moduł | Rola |
|---|---|
| `urls.py` | kanonizacja URL (host/port, fragment, kropki, parametry śledzące `utm_*`, sortowanie query), listy domen |
| `robots.py` | parser robots.txt (RFC 9309) i mapowanie statusów HTTP na politykę |
| `crawler.py` | asynchroniczny robot, kolejka z zapisem w SQLite (wznawianie), limity, sitemap, deduplikacja |
| `extract.py`, `sitemap.py` | treść główna, metadane, język, linki; sitemap i sitemapindex |
| `textproc.py` | normalizacja polska (lematyzacja + diakrytyki), tokenizacja, stop-słowa |
| `query.py`, `search.py` | parser zapytań, FTS5/BM25, snippety, przerankowanie semantyczne |
| `embed.py` | opcjonalne embeddingi (Ollama) |
| `web/` | FastAPI + Jinja2, mini-skrypt do odświeżania postępu (bez frameworka JS), PL/EN |
| `fixture_site/` | lokalna witryna testowa (32 strony HTML) + serwer stdlib |

**Wznawianie:** każdy URL w kolejce ma status w tabeli `frontier` (`pending`, `done`, `duplicate`, `robots`,
`filtered`, `noindex`, `error`, `skipped`). `sonda crawl --resume ID` wczytuje to, co zostało `pending`
(np. po przekroczeniu limitu stron lub przerwaniu).

**Deduplikacja:** (1) kanoniczny URL, (2) `rel="canonical"` na tej samej domenie, (3) skrót SHA-256 treści po
normalizacji białych znaków i wielkości liter. Duplikaty są liczone osobno i nie trafiają do indeksu.

## Ranking

Ranking to **BM25** z wbudowanej funkcji `bm25()` SQLite FTS5 z wagami kolumn: **tytuł ×5, treść ×1**.
BM25 nagradza rzadkie słowa, nasycenie częstości (powtórzenie słowa 20 razy nie daje 20× więcej punktów)
i karze za bardzo długie dokumenty. Wynik w UI to `-bm25` (wyżej = lepiej).

**Przerankowanie semantyczne (opcjonalne, `--semantic`)**: z BM25 bierzemy do 50 kandydatów, liczymy embedding
zapytania lokalnym modelem `qwen3-embedding:0.6b` (Ollama, `http://127.0.0.1:11434`) i mieszamy:
`score = 0.5 * bm25_znormalizowany(min-max) + 0.5 * cosinus`. Wektory stron liczy `sonda embed` (lub `crawl --embed`).
Jeśli Ollama nie działa, wyszukiwanie wraca do czystego BM25 z ostrzeżeniem; bez Ollamy wszystko działa.
Uwaga: to *przerankowanie* kandydatów z FTS, więc nie zwiększa pokrycia (zapytanie bez żadnego trafienia słowa nic nie zwróci).

## Język polski

Klucz indeksowy słowa powstaje tak: małe litery → **lemat** (`simplemma`, słownik polski, potem angielski) →
**zwinięcie diakrytyków** (`ł→l`, `ą→a`, …) → obcięcie jednej końcowej samogłoski (lekki stemming, który skleja formy
spoza słownika). Tej samej funkcji używają dokumenty i zapytania. Efekt: zapytanie *wyszukiwarce* znajduje
*wyszukiwarka/wyszukiwarki/wyszukiwarek*, a *zolc* znajduje *żółć*. Snippet podświetla odmienione formy, bo dopasowuje po kluczach.
Zapytania frazowe działają na ciągu kluczy, prefiksowe (`krak*`) na kluczach (FTS5 `prefix`).

Ograniczenia (uczciwie):
- Pakiet `pystempel` (Stempel) jest instalowalny, ale **nie importuje się na Pythonie 3.13**
  (usunięte `importlib.resources.Resource`), więc użyłem `simplemma` (słownikowy lematyzator, bez modelu ML).
- Słownik nie rozstrzyga homonimów po kontekście (np. *kotami → kota*; dalszy krok obcinający samogłoskę zbiega to z *kot*).
  Obcinanie samogłoski bywa zbyt agresywne (skleja np. *kota* z *kot*, ale też różne rzadkie słowa o wspólnym rdzeniu), a słowa spoza słownika (nazwy własne, neologizmy)
  dostają tylko ten lekki stemming.
- Prefiks działa na kluczach (po obcięciu samogłoski), więc `wyszukiwarka*` nie ma sensu, a `wyszuk*` tak.
- Język strony: atrybut `<html lang>`, a gdy go brak, `langdetect` (na krótkich tekstach bywa mylny).

## Uruchomienie

Wymagania: Python ≥ 3.12 (testowane na 3.13). Z [`uv`](https://docs.astral.sh/uv/) albo zwykłym venv:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# witryna testowa (osobny terminal)
python fixture_site/server.py --port 8791

# indeksowanie, wyszukiwanie, statystyki
sonda crawl http://127.0.0.1:8791/ --max-pages 100 --max-depth 3 --delay 0.1
sonda search 'wyszukiwarce'
sonda search '"język polski" lang:pl' --json
sonda search 'krak* -chleb' --since 2025-01-01
sonda stats --domain 127.0.0.1:8791 --top 15
sonda crawls                        # lista indeksowań
sonda crawl --resume 1 --max-pages 200

# interfejs WWW na http://127.0.0.1:8000
sonda serve

# opcjonalnie: embeddingi i przerankowanie (wymaga Ollamy z qwen3-embedding:0.6b)
sonda embed && sonda search 'pieczenie chleba' --semantic
```

Domyślna baza to `./sonda.db` (`--db` lub `SONDA_DB`). Opcje `crawl`: `--max-pages`, `--max-depth`, `--delay`,
`--concurrency`, `--allow DOMENA`, `--deny DOMENA`, `--deny-file plik.txt` (jedna domena lub glob w wierszu, `#` to komentarz),
`--no-sitemap`, `--embed`. Lista zablokowanych ma pierwszeństwo przed dozwolonymi; domyślnie indeksowane są tylko domeny startowe.

Składnia zapytań: `słowa` (AND), `"fraza"`, `prefiks*`, `-wykluczenie`, `site:domena`, `lang:pl`; filtry dat i domeny w UI/CLI/API.
JSON: `GET /api/search?q=...&lang=pl&date_from=2025-01-01`, `GET /api/stats`, `GET /api/crawls/{id}`, dokumentacja `/api/docs`.

> Serwer WWW domyślnie nasłuchuje tylko na `127.0.0.1` i **nie ma uwierzytelniania**: panel uruchamia zapytania HTTP
> z Twojej maszyny, więc nie wystawiaj go publicznie.

## Testy i jakość

```bash
pytest          # 74 testy (robots, limity, kanonizacja, dedup, stemmer, ranking, snippety, API, CLI)
ruff check . && ruff format --check .
mypy            # strict, src/sonda i fixture_site
```

Testy indeksują lokalną witrynę z `fixture_site/` (≈ 32 strony PL/EN: linki, robots.txt z blokadami i wyjątkiem `Allow`,
sitemap ze stroną dostępną tylko przez mapę, duplikaty, przekierowanie 301, 404/500, `noindex`, PDF, alias hosta `localhost`).
Odstępy między żądaniami mierzone są po stronie serwera testowego. Test z prawdziwą Ollamą jest pomijany, gdy usługa nie działa.
Zrzuty ekranu: `python tools/screenshots.py UI_URL FIXTURE_URL` (Python Playwright sterujący systemowym Chrome).

| | |
|---|---|
| ![Start](docs/screenshots/01-search-home.png) | ![Panel indeksowania](docs/screenshots/05-crawl-finished.png) |
| ![Prefiks i filtry](docs/screenshots/03-prefix-filter.png) | ![Statystyki słów](docs/screenshots/06-word-stats.png) |

## Znane ograniczenia

- Brak JavaScriptu po stronie robota (strony renderowane w przeglądarce nie zostaną w pełni wyciągnięte), brak PDF.
- Indeks to jeden plik SQLite; statystyki słów liczone są „w locie” z tekstów stron (dobre dla tysięcy, nie milionów stron).
- Embeddingi liczone z pierwszych ≈ 2000 znaków strony; porównanie cosinusowe w czystym Pythonie na ≤ 50 kandydatach.
- Wynik wyszukiwania jest dokładnością „AND”: wszystkie podane słowa muszą wystąpić.
- Interfejs WWW nie ma uwierzytelniania (patrz wyżej).

## English summary

**Sonda** is a polite asynchronous web crawler plus a full-text search engine with Polish-language support,
built with Python, httpx, trafilatura, SQLite FTS5, FastAPI/Jinja2 and Typer. It was rebuilt from scratch as a
portfolio piece, inspired by an early "word finder" crawler script of mine (blacklist and per-site word statistics survive as
deny lists and the Statistics page).

- **Crawler:** robots.txt (own RFC 9309 parser, `Crawl-delay`, wildcards), per-host rate limit and concurrency,
  max depth/pages, allow/deny domain lists, sitemap discovery, dedup by canonical URL and content hash, honest
  User-Agent, resumable frontier stored in SQLite. There is deliberately no switch to ignore robots.txt.
- **Search:** FTS5 with BM25 (title weighted 5x), Polish lemmatization (`simplemma`) + diacritics folding + light
  vowel stemming, phrase / prefix / negation queries, `site:` and `lang:` operators, date filters, highlighted snippets that
  match inflected forms. Optional semantic re-ranking with local Ollama embeddings (`qwen3-embedding:0.6b`), falling back to BM25 when unavailable.
- **UI/CLI:** Polish UI with English toggle, crawl dashboard with live progress, errors and robots-blocked counts, per-site top words;
  `sonda crawl | search | stats | embed | serve`.
- **Quality:** 74 pytest tests against a bundled local fixture site, ruff and strict mypy clean.
- **Known limits:** the `pystempel` package does not import on Python 3.13, so a dictionary lemmatizer is used;
  no JavaScript rendering, no PDFs, no authentication on the web UI (bind to localhost only).

Licence: MIT.
