import type { LegalContent } from "@/lib/legal";

export const nlLegal: LegalContent = {
  imprint: {
    title: "Colofon",
    sections: [
      {
        heading: "Exploitant en verantwoordelijke",
        paragraphs: [
          "{operator} exploiteert Second Brain en is verantwoordelijk voor de inhoud ervan (verantwoordelijke in de zin van artikel 18 lid 2 MStV).",
          "Contact: {email}. Een postadres wordt op aanvraag via dit e-mailadres verstrekt.",
        ],
      },
      {
        heading: "Broncode en licentie",
        paragraphs: [
          "De broncode van de applicatie is beschikbaar op {repo} onder de {license}-licentie. Zelfgehoste installaties worden beheerd door hun eigen exploitanten, niet door de auteur van het project.",
        ],
      },
      {
        heading: "Aansprakelijkheid voor inhoud en links",
        paragraphs: [
          "De dienst wordt zorgvuldig onderhouden, maar er wordt geen garantie gegeven voor beschikbaarheid, volledigheid of juistheid. Externe links vallen buiten de verantwoordelijkheid van de exploitant.",
        ],
      },
    ],
  },
  terms: {
    title: "Gebruiksvoorwaarden",
    sections: [
      {
        heading: "Toepassingsgebied",
        paragraphs: [
          "Deze voorwaarden gelden voor het gebruik van Second Brain, een kenniswerkruimte voor persoonlijke en gedeelde notities, aangeboden door {operator} ({email}). Door een account aan te maken, ga je ermee akkoord.",
        ],
      },
      {
        heading: "Accounts",
        paragraphs: [
          "Je bent verantwoordelijk voor je inloggegevens en voor activiteit onder je account. Geef nauwkeurige registratiegegevens op en houd je wachtwoord geheim.",
        ],
      },
      {
        heading: "Aanvaardbaar gebruik",
        paragraphs: [
          "Gebruik de dienst niet om onwettige inhoud op te slaan of te delen, rechten van anderen te schenden, malware of spam te verspreiden, of de dienst zonder toestemming te verstoren of te sonderen. Accounts kunnen na een gedocumenteerde beoordeling worden opgeschort wegens misbruik.",
        ],
      },
      {
        heading: "Jouw inhoud",
        paragraphs: [
          "Je behoudt alle rechten op de notities en bestanden die je maakt. Je verleent de exploitant alleen de technische toestemming die nodig is om je inhoud op te slaan, te verwerken, te indexeren en te back-uppen om de dienst te draaien. Werkruimtes zijn van elkaar geïsoleerd; supportmedewerkers kunnen notitie-inhoud alleen lezen via een gecontroleerde, tijdelijke break-glass-toegang met een opgegeven reden.",
        ],
      },
      {
        heading: "AI-functies",
        paragraphs: [
          "AI-functies zijn optioneel en gebruiken inloggegevens die jij of je werkruimte aanlevert. Antwoorden kunnen onjuist zijn; controleer ze voordat je erop vertrouwt. Kosten zijn schattingen op basis van de prijscatalogus van de aanbieder; je aanbieder factureert je rechtstreeks.",
        ],
      },
      {
        heading: "Betaalde abonnementen",
        paragraphs: [
          "Betaalde abonnementen worden gefactureerd door Stripe volgens het plan, de periode en de prijzen die bij het afrekenen worden getoond. Proefperiodes eindigen automatisch. Opzeggen beëindigt de verlenging; de werkruimte gaat aan het einde van de betaalde periode terug naar het Free-plan en bestaande gegevens worden niet verwijderd vanwege een downgrade.",
        ],
      },
      {
        heading: "Vrijwaring",
        paragraphs: [
          "De dienst wordt geleverd „zoals deze is” en „zoals beschikbaar”, zonder garantie van ononderbroken beschikbaarheid of geschiktheid voor een bepaald doel. Niets in Second Brain is medisch, juridisch, fiscaal of financieel advies. Voor zover wettelijk toegestaan is de exploitant niet aansprakelijk voor indirecte of gevolgschade, of voor gegevensverlies dat niet door de exploitant is veroorzaakt.",
        ],
      },
      {
        heading: "Wijzigingen, beëindiging en recht",
        paragraphs: [
          "Abonnementen en functies kunnen veranderen. Materiële wijzigingen van deze voorwaarden worden in de app aangekondigd voordat ze van kracht worden. Je kunt elk moment stoppen met het gebruik van de dienst en je gegevens verwijderen. Deze voorwaarden worden beheerst door het recht van het land waar de exploitant woont, onverminderd dwingende consumentenbescherming in jouw eigen land.",
        ],
      },
    ],
  },
  privacy: {
    title: "Privacybeleid",
    sections: [
      {
        heading: "Verwerkingsverantwoordelijke",
        paragraphs: [
          "{operator}, contact {email}, is de verwerkingsverantwoordelijke voor account- en werkruimtegegevens.",
        ],
      },
      {
        heading: "Wat wordt opgeslagen",
        paragraphs: [
          "Accountgegevens (e-mail, weergavenaam, wachtwoordhash), lidmaatschap en rollen van werkruimtes, je notities en bijlagen, de zoekindex en lokale embeddings, gebruiksmetadata voor optionele AI-functies (tokens en geschatte kosten, niet de notitietekst), supportgesprekken, auditgebeurtenissen en facturatie-identificatiegegevens van Stripe (kaartgegevens blijven bij Stripe).",
        ],
      },
      {
        heading: "Doeleinden en rechtsgronden",
        paragraphs: [
          "Om de dienst te leveren die je hebt aangevraagd (uitvoering van een overeenkomst), om deze te beveiligen en misbruik te voorkomen (gerechtvaardigd belang), om wettelijke verplichtingen zoals facturen na te komen (wettelijke verplichting) en, voor optionele functies zoals de AI-assistent, alleen wanneer je ze uitdrukkelijk activeert.",
        ],
      },
      {
        heading: "Waar en hoe lang",
        paragraphs: [
          "Gegevens worden opgeslagen op de zelfgehoste servers van de exploitant (PostgreSQL, S3-compatibele objectopslag, zoekindex). Back-ups volgen dezelfde toegangsregels. Notities blijven tot je ze verwijdert; verwijderde notities gaan naar de prullenbak en kunnen worden hersteld of definitief verwijderd; een verwijderde werkruimte wordt samen met de gegevens gewist. Auditgebeurtenissen en facturatiegegevens worden bewaard zolang beveiliging en belastingwetgeving dat vereisen.",
        ],
      },
      {
        heading: "Delen",
        paragraphs: [
          "Gegevens worden niet verkocht. Verwerkers en ontvangers staan in de lijst van subverwerkers: de mailserver voor transactionele e-mail, Stripe voor betalingen wanneer een betaald abonnement wordt gebruikt, de hostingaanbieder en — alleen wanneer je de assistent configureert en activeert — de AI-aanbieder die je kiest. Je notities worden alleen naar AI-aanbieders gestuurd als je uitdrukkelijk een AI-verzoek verstuurt.",
        ],
      },
      {
        heading: "Je rechten",
        paragraphs: [
          "Je kunt je gegevens inzien, corrigeren, exporteren en verwijderen (werkruimte-export is beschikbaar in Instellingen). Schrijf naar {email} om je rechten op inzage, rectificatie, wissing, beperking, overdraagbaarheid of bezwaar uit te oefenen, of om een klacht in te dienen bij je toezichthoudende autoriteit.",
        ],
      },
      {
        heading: "Beveiliging",
        paragraphs: [
          "Wachtwoorden worden opgeslagen als scrypt-hashes, inloggegevens van aanbieders versleuteld met AES-256-GCM, toegang is per tenant geïsoleerd met row-level security, en elke break-glass-inhoudstoegang door een operator wordt geaudit en is tijdelijk.",
        ],
      },
    ],
  },
  cookies: {
    title: "Cookiebeleid",
    sections: [
      {
        heading: "Wat in je browser wordt opgeslagen",
        paragraphs: [
          "Second Brain gebruikt alleen strikt noodzakelijke opslag. Er zijn geen analytische, advertentie- of trackingcookies.",
        ],
        items: [
          "sb_session — cookie, sessie — houdt je ingelogd — noodzakelijk",
          "sb_locale — lokale opslag — je interfacetaal",
          "sb_focus_mode — lokale opslag — focusmodus aan of uit",
          "sb_cookie_consent_v1 — lokale opslag — je cookiekeuze en de datum",
          "offline-opnamewachtrij — lokale opslag — opnamen die wachten op synchronisatie",
          "themakeuze — opgeslagen in je werkruimtevoorkeuren",
        ],
      },
      {
        heading: "Je keuze",
        paragraphs: [
          "Voor strikt noodzakelijke opslag is geen toestemming nodig, maar de banner vraagt bij het eerste gebruik om je bevestiging. De keuze wordt alleen in je browser opgeslagen en kan altijd worden gewijzigd via „Cookie-instellingen” in de voettekst of in Instellingen.",
        ],
      },
    ],
  },
  subprocessors: {
    title: "Lijst van subverwerkers",
    sections: [
      {
        heading: "Wie gegevens verwerkt voor deze dienst",
        items: [
          "Mailserver (SMTP): mail.spainip.es (mailcow) — transactionele e-mail: verificatie, wachtwoordreset, uitnodigingen en supportantwoorden.",
          "Stripe, Inc. — abonnementen en betaalmethoden bij aankoop van een betaald plan; kaartgegevens bereiken Second Brain nooit.",
          "Hostingaanbieder — de serverinfrastructuur waarop deze installatie draait (applicatie, PostgreSQL, objectopslag, zoekindex).",
          "Door jou gekozen AI-aanbieders (bijvoorbeeld OpenAI, Anthropic, DeepSeek, Google, Mistral of OpenRouter) — alleen wanneer een gebruiker een AI-verzoek verstuurt met zijn eigen geconfigureerde sleutel.",
          "Er worden geen verwerkers voor advertenties, analyses of tracking gebruikt.",
        ],
      },
      {
        heading: "Wijzigingen",
        paragraphs: [
          "Deze lijst is voor het laatst bijgewerkt op {updated}. Wijzigingen worden op deze pagina aangekondigd.",
        ],
      },
    ],
  },
};
