import type { LegalContent } from "@/lib/legal";

export const plLegal: LegalContent = {
  imprint: {
    title: "Nota prawna",
    sections: [
      {
        heading: "Operator i osoba odpowiedzialna",
        paragraphs: [
          "{operator} prowadzi Second Brain i odpowiada za jego treść (osoba odpowiedzialna w rozumieniu § 18 ust. 2 MStV).",
          "Kontakt: {email}. Adres pocztowy jest udostępniany na zapytanie za pośrednictwem tego adresu e-mail.",
        ],
      },
      {
        heading: "Kod źródłowy i licencja",
        paragraphs: [
          "Kod źródłowy aplikacji jest dostępny pod adresem {repo} na licencji {license}. Instalacje self-hosted są prowadzone przez ich operatorów, a nie przez autora projektu.",
        ],
      },
      {
        heading: "Odpowiedzialność za treść i linki",
        paragraphs: [
          "Usługa jest utrzymywana z należytą starannością, ale nie udziela się gwarancji dostępności, kompletności ani dokładności. Linki zewnętrzne pozostają poza odpowiedzialnością operatora.",
        ],
      },
    ],
  },
  terms: {
    title: "Warunki korzystania",
    sections: [
      {
        heading: "Zakres",
        paragraphs: [
          "Niniejsze warunki dotyczą korzystania z Second Brain, przestrzeni roboczej wiedzy do prywatnych i współdzielonych notatek, udostępnianej przez {operator} ({email}). Tworząc konto, akceptujesz je.",
        ],
      },
      {
        heading: "Konta",
        paragraphs: [
          "Odpowiadasz za swoje dane logowania oraz aktywność na swoim koncie. Podawaj dokładne dane rejestracyjne i chroń hasło.",
        ],
      },
      {
        heading: "Dopuszczalne użycie",
        paragraphs: [
          "Nie używaj usługi do przechowywania lub udostępniania nielegalnych treści, naruszania praw innych, rozpowszechniania złośliwego oprogramowania lub spamu ani do zakłócania czy sondowania usługi bez zgody. Konta mogą zostać zawieszone za nadużycia po udokumentowanym przeglądzie.",
        ],
      },
      {
        heading: "Twoje treści",
        paragraphs: [
          "Zachowujesz wszystkie prawa do tworzonych notatek i plików. Udzielasz operatorowi wyłącznie technicznego pozwolenia potrzebnego do przechowywania, przetwarzania, indeksowania i tworzenia kopii zapasowych Twoich treści w celu świadczenia usługi. Przestrzenie robocze są od siebie odizolowane; personel wsparcia może czytać treść notatek wyłącznie na podstawie audytowanego, ograniczonego w czasie dostępu break-glass z podaniem powodu.",
        ],
      },
      {
        heading: "Funkcje AI",
        paragraphs: [
          "Funkcje AI są opcjonalne i korzystają z poświadczeń dostarczonych przez Ciebie lub Twoją przestrzeń roboczą. Odpowiedzi mogą być błędne; sprawdź je, zanim na nich polegniesz. Koszty są szacunkami na podstawie katalogu cen dostawcy; dostawca rozlicza Cię bezpośrednio.",
        ],
      },
      {
        heading: "Plany płatne",
        paragraphs: [
          "Plany płatne są rozliczane przez Stripe zgodnie z planem, okresem i cenami pokazanymi przy płatności. Okresy próbne kończą się automatycznie. Anulowanie kończy odnowienie; po zakończeniu opłaconego okresu przestrzeń wraca do planu Free, a istniejące dane nie są usuwane z powodu obniżenia planu.",
        ],
      },
      {
        heading: "Wyłączenie odpowiedzialności",
        paragraphs: [
          "Usługa jest świadczona „tak jak jest” i „w miarę dostępności”, bez gwarancji nieprzerwanej dostępności ani przydatności do określonego celu. Nic w Second Brain nie stanowi porady medycznej, prawnej, podatkowej ani finansowej. W zakresie dozwolonym przez prawo operator nie odpowiada za straty pośrednie lub wynikowe ani za utratę danych nie spowodowaną przez operatora.",
        ],
      },
      {
        heading: "Zmiany, zakończenie i prawo",
        paragraphs: [
          "Plany i funkcje mogą się zmieniać. Istotne zmiany niniejszych warunków będą ogłaszane w aplikacji przed wejściem w życie. Możesz w każdej chwili zaprzestać korzystania z usługi i usunąć swoje dane. Warunki podlegają prawu kraju zamieszkania operatora, bez uszczerbku dla bezwzględnie obowiązujących przepisów ochrony konsumentów w Twoim kraju.",
        ],
      },
    ],
  },
  privacy: {
    title: "Polityka prywatności",
    sections: [
      {
        heading: "Administrator danych",
        paragraphs: [
          "{operator}, kontakt {email}, jest administratorem danych konta i przestrzeni roboczej.",
        ],
      },
      {
        heading: "Co jest przechowywane",
        paragraphs: [
          "Dane konta (e-mail, nazwa wyświetlana, hash hasła), członkostwo i role w przestrzeniach roboczych, Twoje notatki i załączniki, indeks wyszukiwania i lokalne osadzenia, metadane użycia opcjonalnych funkcji AI (tokeny i szacowany koszt, bez treści notatek), rozmowy ze wsparciem, zdarzenia audytu i identyfikatory rozliczeń od Stripe (dane karty pozostają w Stripe).",
        ],
      },
      {
        heading: "Cele i podstawy prawne",
        paragraphs: [
          "Świadczenie usługi, o którą prosisz (wykonanie umowy), zabezpieczenie jej i zapobieganie nadużyciom (prawnie uzasadniony interes), wypełnianie obowiązków prawnych, takich jak faktury (obowiązek prawny), a w przypadku funkcji opcjonalnych, jak asystent AI, wyłącznie gdy wyraźnie je uruchomisz.",
        ],
      },
      {
        heading: "Gdzie i jak długo",
        paragraphs: [
          "Dane są przechowywane na własnych serwerach operatora (PostgreSQL, magazyn obiektów zgodny z S3, indeks wyszukiwania). Kopie zapasowe podlegają tym samym zasadom dostępu. Notatki pozostają, dopóki ich nie usuniesz; usunięte notatki trafiają do Kosza i można je przywrócić lub usunąć na zawsze; usunięta przestrzeń robocza jest czyszczona wraz z danymi. Zdarzenia audytu i zapisy rozliczeniowe są przechowywane tak długo, jak wymaga tego bezpieczeństwo i prawo podatkowe.",
        ],
      },
      {
        heading: "Udostępnianie",
        paragraphs: [
          "Dane nie są sprzedawane. Podmioty przetwarzające i odbiorcy są wymienieni na liście podprocesorów: serwer pocztowy do e-maili transakcyjnych, Stripe do płatności przy korzystaniu z płatnego planu, dostawca hostingu oraz — tylko jeśli skonfigurujesz i uruchomisz asystenta — wybrany przez Ciebie dostawca AI. Twoje notatki nie są wysyłane do dostawców AI, chyba że wyraźnie wyślesz żądanie AI.",
        ],
      },
      {
        heading: "Twoje prawa",
        paragraphs: [
          "Możesz uzyskać dostęp do swoich danych, sprostować je, wyeksportować i usunąć (eksport przestrzeni roboczej jest dostępny w Ustawieniach). Napisz na {email}, aby skorzystać z praw dostępu, sprostowania, usunięcia, ograniczenia, przenoszenia lub sprzeciwu, albo złożyć skargę do organu nadzorczego.",
        ],
      },
      {
        heading: "Bezpieczeństwo",
        paragraphs: [
          "Hasła są przechowywane jako hashe scrypt, poświadczenia dostawców szyfrowane AES-256-GCM, dostęp jest izolowany według najemcy przez zabezpieczenia na poziomie wierszy, a każdy dostęp operatora do treści przez break-glass jest audytowany i ograniczony w czasie.",
        ],
      },
    ],
  },
  cookies: {
    title: "Polityka cookies",
    sections: [
      {
        heading: "Co jest przechowywane w Twojej przeglądarce",
        paragraphs: [
          "Second Brain używa wyłącznie niezbędnego przechowywania. Nie ma plików cookie analitycznych, reklamowych ani śledzących.",
        ],
        items: [
          "sb_session — cookie, sesja — utrzymuje zalogowanie — niezbędne",
          "sb_locale — pamięć lokalna — język interfejsu",
          "sb_focus_mode — pamięć lokalna — tryb skupienia włączony lub wyłączony",
          "sb_cookie_consent_v1 — pamięć lokalna — Twój wybór cookies i jego data",
          "kolejka zapisów offline — pamięć lokalna — zapisy oczekujące na synchronizację",
          "wybór motywu — zapisany w preferencjach Twojej przestrzeni roboczej",
        ],
      },
      {
        heading: "Twój wybór",
        paragraphs: [
          "Niezbędne przechowywanie nie wymaga zgody, ale baner prosi o potwierdzenie przy pierwszym użyciu. Wybór jest zapisywany tylko w Twojej przeglądarce i można go zmienić w każdej chwili przez „Ustawienia cookies” w stopce lub w Ustawieniach.",
        ],
      },
    ],
  },
  subprocessors: {
    title: "Lista podprocesorów",
    sections: [
      {
        heading: "Kto przetwarza dane dla tej usługi",
        items: [
          "Serwer pocztowy (SMTP): mail.spainip.es (mailcow) — e-maile transakcyjne: weryfikacja, reset hasła, zaproszenia i odpowiedzi wsparcia.",
          "Stripe, Inc. — subskrypcje i metody płatności przy zakupie płatnego planu; dane karty nigdy nie trafiają do Second Brain.",
          "Dostawca hostingu — infrastruktura serwerowa, na której działa to wdrożenie (aplikacja, PostgreSQL, magazyn obiektów, indeks wyszukiwania).",
          "Wybrani przez Ciebie dostawcy AI (na przykład OpenAI, Anthropic, DeepSeek, Google, Mistral lub OpenRouter) — tylko gdy użytkownik wyśle żądanie AI ze swoim skonfigurowanym kluczem.",
          "Nie są używani podmioty przetwarzający dane na potrzeby reklamy, analityki ani śledzenia.",
        ],
      },
      {
        heading: "Zmiany",
        paragraphs: [
          "Ta lista została ostatnio zaktualizowana {updated}. Zmiany są ogłaszane na tej stronie.",
        ],
      },
    ],
  },
};
