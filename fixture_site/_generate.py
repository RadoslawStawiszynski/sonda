"""Generates the static fixture site into ./www (run: python fixture_site/_generate.py)."""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).parent / "www"

# path: (lang, title, date, [paragraphs], [(href, label)])
PAGES: dict[str, tuple[str, str, str | None, list[str], list[tuple[str, str]]]] = {
    "index.html": (
        "pl",
        "Strona główna fixture",
        "2025-01-10",
        [
            "Witamy w lokalnej witrynie testowej projektu Sonda. Znajdziesz tu artykuły o wyszukiwarkach, o Krakowie, o chlebie na zakwasie i o kolei.",
            "Witryna służy do testowania robota indeksującego: ma linki, duplikaty, zablokowane ścieżki i mapę witryny.",
        ],
        [
            ("wyszukiwarki.html", "Wyszukiwarki internetowe"),
            ("historia-wyszukiwarek.html", "Historia wyszukiwarek"),
            ("krakow.html", "Kraków"),
            ("chleb-na-zakwasie.html", "Chleb na zakwasie"),
            ("kolej.html", "Kolej w Polsce"),
            ("astronomia.html", "Astronomia"),
            ("jezyk-polski.html", "Język polski"),
            ("roboty-i-etyka.html", "Roboty i etyka"),
            ("blog/index.html", "Blog"),
            ("o-nas.html", "O nas"),
            ("kontakt.html", "Kontakt"),
            ("en/index.html", "English"),
            ("o-nas.html?utm_source=newsletter", "O nas (newsletter)"),
            ("kopia/o-nas.html", "O nas (kopia)"),
            ("stary-adres", "Stary adres"),
            ("nie-istnieje.html", "Brak strony"),
            ("blad.html", "Strona z błędem"),
            ("pliki/raport.pdf", "Raport PDF"),
            ("szkic.html", "Szkic"),
            ("prywatne/tajne.html", "Prywatne"),
            ("wyszukiwarki-druk.html", "Wersja do druku"),
            ("{{ALT}}/o-nas.html", "Ta sama witryna pod inną nazwą hosta"),
        ],
    ),
    "o-nas.html": (
        "pl",
        "O nas",
        "2024-11-02",
        [
            "Jesteśmy fikcyjnym zespołem, który zajmuje się testowaniem robotów indeksujących. Nasza witryna jest mała, ale ma wszystko, co potrzebne.",
            "Pracujemy w Krakowie i lubimy dobrą kawę oraz porządne dane testowe.",
        ],
        [("index.html", "Start")],
    ),
    "kopia/o-nas.html": (
        "pl",
        "O nas",
        "2024-11-02",
        [
            "Jesteśmy fikcyjnym zespołem, który zajmuje się testowaniem robotów indeksujących. Nasza witryna jest mała, ale ma wszystko, co potrzebne.",
            "Pracujemy w Krakowie i lubimy dobrą kawę oraz porządne dane testowe.",
        ],
        [("../index.html", "Start")],
    ),
    "kontakt.html": (
        "pl",
        "Kontakt",
        None,
        [
            "Napisz do nas, jeśli masz pytanie o robota. Odpowiadamy zwykle w ciągu dwóch dni roboczych. To tylko strona testowa, więc adres jest fikcyjny.",
        ],
        [("index.html", "Start")],
    ),
    "wyszukiwarki.html": (
        "pl",
        "Wyszukiwarki internetowe",
        "2025-02-14",
        [
            "Wyszukiwarka internetowa to program, który przeszukuje zasoby sieci i buduje indeks słów. Dzięki indeksowi odpowiedź na zapytanie trwa ułamek sekundy.",
            "Użytkownik wpisuje zapytanie w wyszukiwarce, a system porządkuje wyniki według trafności. Najpopularniejszą miarą trafności jest BM25, rozwinięcie klasycznego TF-IDF.",
            "Dobra wyszukiwarka radzi sobie z odmianą: zapytanie o wyszukiwarkę powinno znaleźć także dokumenty o wyszukiwarkach, wyszukiwarce i wyszukiwarek.",
        ],
        [
            ("historia-wyszukiwarek.html", "Historia"),
            ("roboty-i-etyka.html", "Etyka robotów"),
            ("index.html", "Start"),
        ],
    ),
    "wyszukiwarki-druk.html": (
        "pl",
        "Wyszukiwarki internetowe (druk)",
        "2025-02-14",
        [
            "Wyszukiwarka internetowa to program, który przeszukuje zasoby sieci i buduje indeks słów. Dzięki indeksowi odpowiedź na zapytanie trwa ułamek sekundy.",
            "Użytkownik wpisuje zapytanie w wyszukiwarce, a system porządkuje wyniki według trafności. Najpopularniejszą miarą trafności jest BM25, rozwinięcie klasycznego TF-IDF.",
            "Dobra wyszukiwarka radzi sobie z odmianą: zapytanie o wyszukiwarkę powinno znaleźć także dokumenty o wyszukiwarkach, wyszukiwarce i wyszukiwarek.",
        ],
        [("wyszukiwarki.html", "Oryginał")],
    ),
    "historia-wyszukiwarek.html": (
        "pl",
        "Historia wyszukiwarek",
        "2025-03-01",
        [
            "Pierwsze wyszukiwarki pojawiły się na początku lat dziewięćdziesiątych. Archie indeksował nazwy plików na serwerach FTP, a później powstały roboty, które chodziły po linkach.",
            "Przełomem było uwzględnienie struktury linków: strony, do których prowadzi wiele odnośników, uznawano za ważniejsze. Roboty musiały jednak zachowywać się grzecznie wobec serwerów.",
            "W Polsce popularność zdobywały rodzime portale i katalogi stron, zanim światowe wyszukiwarki objęły polski język.",
        ],
        [("wyszukiwarki.html", "Wyszukiwarki"), ("roboty-i-etyka.html", "Etyka robotów")],
    ),
    "krakow.html": (
        "pl",
        "Kraków",
        "2024-09-20",
        [
            "Kraków to dawna stolica Polski, położona nad Wisłą. Rynek Główny należy do największych średniowiecznych placów w Europie, a Sukiennice przyciągają turystów przez cały rok.",
            "Uniwersytet Jagielloński, założony w 1364 roku, jest jedną z najstarszych uczelni w Europie Środkowej. Studenci zapełniają kawiarnie na Kazimierzu i Podgórzu.",
            "Do Krakowa najwygodniej dojechać koleją; dworzec Kraków Główny jest tuż obok Starego Miasta.",
        ],
        [("kolej.html", "Kolej"), ("index.html", "Start")],
    ),
    "chleb-na-zakwasie.html": (
        "pl",
        "Chleb na zakwasie",
        "2025-04-12",
        [
            "Chleb na zakwasie wymaga cierpliwości. Zakwas to mieszanka mąki i wody, w której rozwijają się dzikie drożdże i bakterie kwasu mlekowego.",
            "Ciasto powinno dojrzewać kilkanaście godzin w chłodnym miejscu. Pieczemy w mocno nagrzanym piekarniku, najlepiej w garnku żeliwnym, który zatrzymuje parę.",
            "Dobrze wypieczona skórka głośno trzeszczy po wyjęciu z pieca. Pierwszy kawałek warto zjeść z masłem.",
        ],
        [("index.html", "Start"), ("en/sourdough.html", "In English")],
    ),
    "kolej.html": (
        "pl",
        "Kolej w Polsce",
        "2025-05-05",
        [
            "Polska kolej ma długą historię. Pierwsza linia kolejowa na ziemiach polskich połączyła Wrocław z Oławą w 1842 roku.",
            "Dziś pociągi dalekobieżne łączą największe miasta, a szybkie składy jeżdżą z Warszawy do Krakowa i Gdańska. Rozkład jazdy zmienia się dwa razy w roku.",
        ],
        [("krakow.html", "Kraków"), ("en/railways.html", "Railways")],
    ),
    "astronomia.html": (
        "pl",
        "Astronomia dla początkujących",
        "2024-12-24",
        [
            "Astronomia to nauka o ciałach niebieskich. Do pierwszych obserwacji wystarczy lornetka i ciemne niebo z dala od miejskich świateł.",
            "Księżyc, Jowisz i Saturn są łatwymi celami. Teleskop pozwala zobaczyć kratery, księżyce Jowisza i pierścienie Saturna.",
            "Gwiazdy układają się w gwiazdozbiory, które pomagają w orientacji na niebie od starożytności.",
        ],
        [("index.html", "Start")],
    ),
    "jezyk-polski.html": (
        "pl",
        "Język polski i wyszukiwanie",
        "2025-06-01",
        [
            "Język polski jest silnie fleksyjny: rzeczownik ma siedem przypadków, więc słowo książka występuje jako książki, książce, książkę, książką i książek.",
            "Dla wyszukiwarki oznacza to, że samo dopasowanie dokładnych ciągów znaków nie wystarcza. Potrzebna jest lematyzacja albo stemming, czyli sprowadzanie form do wspólnego rdzenia.",
            "Drugim problemem są znaki diakrytyczne: ą, ć, ę, ł, ń, ó, ś, ź, ż. Wielu użytkowników pisze bez nich, dlatego zapytanie zolc powinno znaleźć żółć.",
        ],
        [("wyszukiwarki.html", "Wyszukiwarki"), ("en/polish-language.html", "In English")],
    ),
    "roboty-i-etyka.html": (
        "pl",
        "Roboty i etyka indeksowania",
        "2025-07-07",
        [
            "Dobrze wychowany robot indeksujący czyta plik robots.txt i stosuje się do jego reguł. Przestrzega też opóźnienia między zapytaniami, aby nie przeciążać serwera.",
            "Robot przedstawia się uczciwie w nagłówku User-Agent i nie omija blokad. Nie wchodzi na strony chronione hasłem.",
        ],
        [("wyszukiwarki.html", "Wyszukiwarki"), ("en/crawlers-ethics.html", "In English")],
    ),
    "szkic.html": (
        "pl",
        "Szkic niepublikowany",
        None,
        [
            "Ta strona ma znacznik noindex i nie powinna trafić do indeksu, chociaż robot może ją odwiedzić. Zawiera słowo unikatoweslowoszkic.",
        ],
        [("index.html", "Start")],
    ),
    "prywatne/tajne.html": (
        "pl",
        "Tajne",
        None,
        [
            "Ta strona jest zablokowana w pliku robots.txt i nigdy nie powinna zostać pobrana. Słowo: zablokowanetajemnice.",
        ],
        [],
    ),
    "admin/panel.html": (
        "pl",
        "Panel administratora",
        None,
        [
            "Panel administratora jest zablokowany w robots.txt. Słowo: zablokowanypanel.",
        ],
        [],
    ),
    "ukryte/dozwolone.html": (
        "pl",
        "Wyjątek Allow",
        None,
        [
            "Cały katalog ukryte jest zablokowany, ale ta jedna strona ma wyjątek Allow w robots.txt, więc robot może ją pobrać. Słowo: wyjatekallowdozwolony.",
        ],
        [],
    ),
    "ukryte/zakazane.html": (
        "pl",
        "Zakazane",
        None,
        [
            "Strona w zablokowanym katalogu bez wyjątku. Słowo: zakazanatresc.",
        ],
        [],
    ),
    "blog/index.html": (
        "pl",
        "Blog",
        None,
        [
            "Blog o robotach, chlebie i podróżach koleją. Poniżej lista wpisów z ostatnich miesięcy.",
        ],
        [(f"post-{i}.html", f"Wpis {i}") for i in range(1, 6)] + [("../index.html", "Start")],
    ),
    "blog/post-1.html": (
        "pl",
        "Wpis 1: jak działa indeks odwrócony",
        "2025-08-01",
        [
            "Indeks odwrócony przypisuje każdemu słowu listę dokumentów, w których ono występuje. Dzięki temu wyszukiwanie nie wymaga czytania wszystkich dokumentów.",
            "Przy zapytaniu składającym się z kilku słów wystarczy przeciąć listy dokumentów.",
        ],
        [("index.html", "Blog")],
    ),
    "blog/post-2.html": (
        "pl",
        "Wpis 2: pieczenie w piekarniku",
        "2025-08-15",
        [
            "Tym razem o pieczeniu: temperatura piekarnika ma ogromne znaczenie dla chleba. Dwieście czterdzieści stopni na początku, potem niżej.",
        ],
        [("index.html", "Blog"), ("../chleb-na-zakwasie.html", "Chleb")],
    ),
    "blog/post-3.html": (
        "pl",
        "Wpis 3: nocny pociąg do Gdańska",
        "2025-09-02",
        [
            "Podróż nocnym pociągiem to osobna przygoda. Wagon sypialny kołysze, a za oknem przesuwają się światła małych stacji.",
        ],
        [("index.html", "Blog"), ("../kolej.html", "Kolej")],
    ),
    "blog/post-4.html": (
        "pl",
        "Wpis 4: obserwacje nieba w sierpniu",
        "2025-09-20",
        [
            "W sierpniu spadają Perseidy. Najlepiej położyć się na kocu i patrzeć w stronę północnego wschodu. Meteory pojawiają się co kilka minut.",
        ],
        [("index.html", "Blog"), ("../astronomia.html", "Astronomia")],
    ),
    "blog/post-5.html": (
        "pl",
        "Wpis 5: robots.txt w praktyce",
        "2025-10-10",
        [
            "Plik robots.txt to umowa grzecznościowa, nie zabezpieczenie. Zawiera reguły Allow i Disallow oraz opcjonalnie Crawl-delay i adres mapy witryny.",
        ],
        [("index.html", "Blog"), ("../roboty-i-etyka.html", "Etyka")],
    ),
    "en/index.html": (
        "en",
        "Fixture home (English)",
        "2025-01-10",
        [
            "Welcome to the English section of the local test site for the Sonda project. It mirrors the Polish pages in a few topics.",
        ],
        [
            ("search-engines.html", "Search engines"),
            ("sourdough.html", "Sourdough"),
            ("railways.html", "Railways"),
            ("crawlers-ethics.html", "Crawler ethics"),
            ("polish-language.html", "Polish language"),
            ("about.html", "About"),
            ("../index.html", "Polski"),
        ],
    ),
    "en/about.html": (
        "en",
        "About this site",
        "2024-10-10",
        [
            "This is a fictional site used to test a web crawler. It has duplicates, blocked paths, a sitemap and pages in two languages.",
        ],
        [("index.html", "Home")],
    ),
    "en/search-engines.html": (
        "en",
        "How search engines work",
        "2025-02-20",
        [
            "A search engine crawls the web, extracts the main text of each page and stores it in an inverted index. A query is answered by looking up its words in the index.",
            "Results are ranked with a relevance function such as BM25, which rewards rare words and penalizes very long documents.",
            "Searching in a morphologically rich language needs stemming or lemmatization, otherwise inflected forms are missed.",
        ],
        [("crawlers-ethics.html", "Crawler ethics"), ("index.html", "Home")],
    ),
    "en/sourdough.html": (
        "en",
        "Baking sourdough bread",
        "2025-04-13",
        [
            "Sourdough bread needs patience. The starter is a mixture of flour and water that hosts wild yeast and lactic acid bacteria.",
            "Let the dough rest for many hours in a cool place and bake it in a hot cast iron pot that traps steam.",
        ],
        [("index.html", "Home"), ("../chleb-na-zakwasie.html", "Po polsku")],
    ),
    "en/railways.html": (
        "en",
        "Railways of Poland",
        "2025-05-06",
        [
            "The first railway on Polish lands opened in 1842. Today express trains connect Warsaw with Krakow and Gdansk several times a day.",
        ],
        [("index.html", "Home"), ("../kolej.html", "Po polsku")],
    ),
    "en/crawlers-ethics.html": (
        "en",
        "Ethics of web crawling",
        "2025-07-08",
        [
            "A polite crawler reads robots.txt, honors the crawl delay, identifies itself honestly with a User-Agent header and never touches pages behind a login.",
            "Rate limits protect small servers from being overloaded. A good rule of thumb is one request per second per host at most.",
        ],
        [("search-engines.html", "Search engines"), ("index.html", "Home")],
    ),
    "en/polish-language.html": (
        "en",
        "Polish language and search",
        "2025-06-02",
        [
            "Polish has seven grammatical cases and rich inflection, so one noun appears in many surface forms. Diacritics such as the stroked l and the ogonek are often dropped by users.",
        ],
        [("index.html", "Home"), ("../jezyk-polski.html", "Po polsku")],
    ),
}

NOINDEX = {"szkic.html"}
CANONICAL = {"wyszukiwarki-druk.html": "wyszukiwarki.html"}


def render(
    path: str, lang: str, title: str, date: str | None, paras: list[str], links: list[tuple[str, str]]
) -> str:
    head = [f"<title>{title}</title>", '<meta charset="utf-8">']
    if date:
        head.append(f'<meta name="date" content="{date}">')
    if path in NOINDEX:
        head.append('<meta name="robots" content="noindex">')
    if path in CANONICAL:
        head.append(f'<link rel="canonical" href="/{CANONICAL[path]}">')
    nav = "<ul>" + "".join(f'<li><a href="{h}">{label}</a></li>' for h, label in links) + "</ul>"
    body = "".join(f"<p>{p}</p>" for p in paras)
    return (
        f'<!doctype html>\n<html lang="{lang}"><head>{"".join(head)}</head><body>'
        f"<header><nav>Menu: Start | Blog | Kontakt</nav></header>"
        f"<main><article><h1>{title}</h1>{body}</article></main>"
        f"<aside>{nav}</aside><footer>Stopka witryny testowej</footer></body></html>\n"
    )


def main() -> None:
    if ROOT.exists():
        shutil.rmtree(ROOT)
    for path, (lang, title, date, paras, links) in PAGES.items():
        target = ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render(path, lang, title, date, paras, links), encoding="utf-8")
    (ROOT / "pliki").mkdir()
    (ROOT / "pliki" / "raport.pdf").write_bytes(b"%PDF-1.4 fixture")
    (ROOT / "robots.txt").write_text(
        "# fixture robots.txt\n"
        "User-agent: *\nCrawl-delay: 0.05\nDisallow: /prywatne/\nDisallow: /admin/\n"
        "Disallow: /ukryte/\nAllow: /ukryte/dozwolone.html\nDisallow: /*.pdf$\n\n"
        "User-agent: BadBot\nDisallow: /\n\nSitemap: {{BASE}}/sitemap.xml\n",
        encoding="utf-8",
    )
    urls = [p for p in PAGES if p not in {"kopia/o-nas.html", "prywatne/tajne.html", "admin/panel.html"}]
    sm = "".join(f"<url><loc>{{{{BASE}}}}/{u}</loc></url>" for u in urls)
    # one URL only reachable through the sitemap (no page links to it)
    (ROOT / "tylko-w-mapie.html").write_text(
        render(
            "tylko-w-mapie.html",
            "pl",
            "Strona tylko w mapie witryny",
            "2025-10-11",
            [
                "Ta strona nie ma żadnego linku wejściowego. Robot znajdzie ją wyłącznie przez sitemap.xml. Słowo: sitemapowyskarb."
            ],
            [],
        ),
        encoding="utf-8",
    )
    sm += "<url><loc>{{BASE}}/tylko-w-mapie.html</loc></url>"
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + sm
        + "</urlset>\n",
        encoding="utf-8",
    )
    print(f"generated {sum(1 for _ in ROOT.rglob('*.html'))} html pages in {ROOT}")


if __name__ == "__main__":
    main()
