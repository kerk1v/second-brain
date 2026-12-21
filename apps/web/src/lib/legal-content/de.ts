import type { LegalContent } from "@/lib/legal";

export const deLegal: LegalContent = {
  imprint: {
    title: "Impressum",
    sections: [
      {
        heading: "Betreiber und Verantwortlicher",
        paragraphs: [
          "{operator} betreibt Second Brain und ist für dessen Inhalte verantwortlich (Verantwortlicher im Sinne von § 18 Abs. 2 MStV).",
          "Kontakt: {email}. Eine Postanschrift wird auf Anfrage über diese E-Mail-Adresse mitgeteilt.",
        ],
      },
      {
        heading: "Quellcode und Lizenz",
        paragraphs: [
          "Der Quellcode der Anwendung ist unter {repo} unter der {license}-Lizenz verfügbar. Selbst gehostete Installationen werden von den jeweiligen Betreibern betrieben, nicht vom Projektautor.",
        ],
      },
      {
        heading: "Haftung für Inhalte und Links",
        paragraphs: [
          "Der Dienst wird mit Sorgfalt betrieben, jedoch wird keine Gewähr für Verfügbarkeit, Vollständigkeit oder Richtigkeit übernommen. Externe Links liegen außerhalb der Verantwortung des Betreibers.",
        ],
      },
    ],
  },
  terms: {
    title: "Nutzungsbedingungen",
    sections: [
      {
        heading: "Geltungsbereich",
        paragraphs: [
          "Diese Bedingungen gelten für die Nutzung von Second Brain, einem Wissensarbeitsbereich für persönliche und geteilte Notizen, angeboten von {operator} ({email}). Mit der Kontoerstellung stimmen Sie ihnen zu.",
        ],
      },
      {
        heading: "Konten",
        paragraphs: [
          "Sie sind für Ihre Zugangsdaten und für Aktivitäten unter Ihrem Konto verantwortlich. Geben Sie bei der Registrierung korrekte Daten an und halten Sie Ihr Passwort geheim.",
        ],
      },
      {
        heading: "Zulässige Nutzung",
        paragraphs: [
          "Nutzen Sie den Dienst nicht, um rechtswidrige Inhalte zu speichern oder zu teilen, Rechte Dritter zu verletzen, Malware oder Spam zu verbreiten oder den Dienst ohne Erlaubnis zu stören oder zu sondieren. Konten können nach dokumentierter Prüfung wegen Missbrauchs gesperrt werden.",
        ],
      },
      {
        heading: "Ihre Inhalte",
        paragraphs: [
          "Sie behalten alle Rechte an den von Ihnen erstellten Notizen und Dateien. Sie erteilen dem Betreiber nur die technische Erlaubnis, die zum Speichern, Verarbeiten, Indexieren und Sichern Ihrer Inhalte erforderlich ist, um den Dienst zu betreiben. Arbeitsbereiche sind voneinander isoliert; Support-Mitarbeiter können Notizinhalte nur über eine auditierte, zeitlich begrenzte Break-Glass-Freigabe mit angegebenem Grund lesen.",
        ],
      },
      {
        heading: "KI-Funktionen",
        paragraphs: [
          "KI-Funktionen sind optional und verwenden Zugangsdaten, die Sie oder Ihr Arbeitsbereich bereitstellen. Antworten können falsch sein; prüfen Sie sie, bevor Sie sich darauf verlassen. Kosten sind Schätzungen auf Basis des Anbieter-Preiskatalogs; Ihr Anbieter rechnet direkt mit Ihnen ab.",
        ],
      },
      {
        heading: "Kostenpflichtige Tarife",
        paragraphs: [
          "Kostenpflichtige Tarife werden von Stripe gemäß Tarif, Abrechnungszeitraum und Preisen an der Kasse abgerechnet. Testphasen enden automatisch. Eine Kündigung beendet die Verlängerung; der Arbeitsbereich wechselt am Ende des bezahlten Zeitraums in den Free-Tarif und vorhandene Daten werden wegen eines Downgrades nicht gelöscht.",
        ],
      },
      {
        heading: "Haftungsausschluss",
        paragraphs: [
          "Der Dienst wird „wie besehen“ und „nach Verfügbarkeit“ bereitgestellt, ohne Gewähr für ununterbrochene Verfügbarkeit oder Eignung für einen bestimmten Zweck. Nichts in Second Brain ist medizinische, rechtliche, steuerliche oder finanzielle Beratung. Soweit gesetzlich zulässig haftet der Betreiber nicht für mittelbare oder Folgeschäden oder für Datenverluste, die nicht vom Betreiber verursacht wurden.",
        ],
      },
      {
        heading: "Änderungen, Beendigung und Recht",
        paragraphs: [
          "Tarife und Funktionen können sich weiterentwickeln. Wesentliche Änderungen dieser Bedingungen werden vor Wirksamwerden in der Anwendung angekündigt. Sie können die Nutzung jederzeit beenden und Ihre Daten löschen. Es gilt das Recht des Wohnsitzlandes des Betreibers, unbeschadet zwingender Verbraucherschutzvorschriften Ihres eigenen Landes.",
        ],
      },
    ],
  },
  privacy: {
    title: "Datenschutzerklärung",
    sections: [
      {
        heading: "Verantwortlicher",
        paragraphs: [
          "{operator}, Kontakt {email}, ist Verantwortlicher für Konto- und Arbeitsbereichsdaten.",
        ],
      },
      {
        heading: "Was gespeichert wird",
        paragraphs: [
          "Kontodaten (E-Mail, Anzeigename, Passwort-Hash), Arbeitsbereichsmitgliedschaften und Rollen, Ihre Notizen und Anhänge, der Suchindex und lokale Embeddings, Nutzungsmetadaten für optionale KI-Funktionen (Tokens und geschätzte Kosten, kein Notiztext), Support-Unterhaltungen, Audit-Ereignisse und Abrechnungsidentifikatoren von Stripe (Kartendaten verbleiben bei Stripe).",
        ],
      },
      {
        heading: "Zwecke und Rechtsgrundlagen",
        paragraphs: [
          "Zur Bereitstellung des von Ihnen angeforderten Dienstes (Vertragserfüllung), zur Absicherung und Missbrauchsprävention (berechtigtes Interesse), zur Erfüllung gesetzlicher Pflichten wie Rechnungen (rechtliche Verpflichtung) und für optionale Funktionen wie den KI-Assistenten nur, wenn Sie sie ausdrücklich auslösen.",
        ],
      },
      {
        heading: "Wo und wie lange",
        paragraphs: [
          "Die Daten werden auf den selbst gehosteten Servern des Betreibers gespeichert (PostgreSQL, S3-kompatibler Objektspeicher, Suchindex). Sicherungen unterliegen denselben Zugriffsregeln. Notizen bleiben, bis Sie sie löschen; gelöschte Notizen gelangen in den Papierkorb und können wiederhergestellt oder endgültig gelöscht werden; ein entfernter Arbeitsbereich wird mitsamt seinen Daten gelöscht. Audit-Ereignisse und Abrechnungsunterlagen werden so lange aufbewahrt, wie es für Sicherheit und Steuerrecht erforderlich ist.",
        ],
      },
      {
        heading: "Weitergabe",
        paragraphs: [
          "Daten werden nicht verkauft. Auftragsverarbeiter und Empfänger sind in der Liste der Subunternehmer aufgeführt: der Mailserver für Transaktions-E-Mails, Stripe für Zahlungen bei kostenpflichtigen Tarifen, der Hosting-Anbieter und — nur wenn Sie den Assistenten konfigurieren und auslösen — der von Ihnen gewählte KI-Anbieter. Ihre Notizen werden nur dann an KI-Anbieter gesendet, wenn Sie ausdrücklich eine KI-Anfrage senden.",
        ],
      },
      {
        heading: "Ihre Rechte",
        paragraphs: [
          "Sie können Ihre Daten einsehen, berichtigen, exportieren und löschen (der Arbeitsbereichsexport ist in den Einstellungen verfügbar). Schreiben Sie an {email}, um Auskunft, Berichtigung, Löschung, Einschränkung, Datenübertragbarkeit oder Widerspruch auszuüben oder Beschwerde bei Ihrer Aufsichtsbehörde einzulegen.",
        ],
      },
      {
        heading: "Sicherheit",
        paragraphs: [
          "Passwörter werden als scrypt-Hashes gespeichert, Anbieter-Zugangsdaten mit AES-256-GCM verschlüsselt, Zugriffe sind mandantengetrennt durch Row-Level-Security, und jeder Break-Glass-Inhaltszugriff durch einen Betreiber wird auditiert und ist zeitlich begrenzt.",
        ],
      },
    ],
  },
  cookies: {
    title: "Cookie-Richtlinie",
    sections: [
      {
        heading: "Was in Ihrem Browser gespeichert wird",
        paragraphs: [
          "Second Brain verwendet ausschließlich unbedingt erforderlichen Speicher. Es gibt keine Analyse-, Werbe- oder Tracking-Cookies.",
        ],
        items: [
          "sb_session — Cookie, Sitzung — hält Sie angemeldet — erforderlich",
          "sb_locale — lokaler Speicher — Ihre Oberflächensprache",
          "sb_focus_mode — lokaler Speicher — Fokusmodus an oder aus",
          "sb_cookie_consent_v1 — lokaler Speicher — Ihre Cookie-Entscheidung und deren Datum",
          "Offline-Erfassungswarteschlange — lokaler Speicher — Erfassungen, die auf Synchronisierung warten",
          "Themenauswahl — gespeichert in Ihren Arbeitsbereichseinstellungen",
        ],
      },
      {
        heading: "Ihre Wahl",
        paragraphs: [
          "Für unbedingt erforderlichen Speicher ist keine Einwilligung nötig, dennoch fragt das Banner bei der ersten Nutzung nach Ihrer Bestätigung. Die Wahl wird nur in Ihrem Browser gespeichert und kann jederzeit über „Cookie-Einstellungen“ in der Fußzeile oder in den Einstellungen geändert werden.",
        ],
      },
    ],
  },
  subprocessors: {
    title: "Liste der Subunternehmer",
    sections: [
      {
        heading: "Wer Daten für diesen Dienst verarbeitet",
        items: [
          "Mailserver (SMTP): mail.spainip.es (mailcow) — Transaktions-E-Mails: Verifizierung, Passwort-Reset, Einladungen und Support-Antworten.",
          "Stripe, Inc. — Abonnements und Zahlungsmethoden beim Kauf eines kostenpflichtigen Tarifs; Kartendaten gelangen nie zu Second Brain.",
          "Hosting-Anbieter — die Serverinfrastruktur, auf der diese Installation läuft (Anwendung, PostgreSQL, Objektspeicher, Suchindex).",
          "Von Ihnen gewählte KI-Anbieter (zum Beispiel OpenAI, Anthropic, DeepSeek, Google, Mistral oder OpenRouter) — nur wenn ein Nutzer eine KI-Anfrage mit seinem eigenen konfigurierten Schlüssel sendet.",
          "Es werden keine Werbe-, Analyse- oder Tracking-Verarbeiter eingesetzt.",
        ],
      },
      {
        heading: "Änderungen",
        paragraphs: [
          "Diese Liste wurde zuletzt aktualisiert am {updated}. Änderungen werden auf dieser Seite angekündigt.",
        ],
      },
    ],
  },
};
