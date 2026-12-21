import type { LegalContent } from "@/lib/legal";

export const itLegal: LegalContent = {
  imprint: {
    title: "Note legali",
    sections: [
      {
        heading: "Gestore e responsabile",
        paragraphs: [
          "{operator} gestisce Second Brain ed è responsabile dei suoi contenuti (responsabile ai sensi dell’articolo 18, comma 2, MStV).",
          "Contatto: {email}. Un indirizzo postale è fornito su richiesta tramite questo indirizzo e-mail.",
        ],
      },
      {
        heading: "Codice sorgente e licenza",
        paragraphs: [
          "Il codice sorgente dell’applicazione è disponibile su {repo} con licenza {license}. Le installazioni self-hosted sono gestite dai rispettivi operatori, non dall’autore del progetto.",
        ],
      },
      {
        heading: "Responsabilità per contenuti e link",
        paragraphs: [
          "Il servizio è mantenuto con cura, ma non si fornisce alcuna garanzia in merito a disponibilità, completezza o accuratezza. I link esterni non rientrano nella responsabilità del gestore.",
        ],
      },
    ],
  },
  terms: {
    title: "Termini di utilizzo",
    sections: [
      {
        heading: "Ambito",
        paragraphs: [
          "I presenti termini si applicano all’uso di Second Brain, uno spazio di lavoro per la conoscenza con note personali e condivise, fornito da {operator} ({email}). Creando un account li accetti.",
        ],
      },
      {
        heading: "Account",
        paragraphs: [
          "Sei responsabile delle tue credenziali e delle attività svolte con il tuo account. Fornisci dati di registrazione accurati e mantieni segreta la password.",
        ],
      },
      {
        heading: "Uso consentito",
        paragraphs: [
          "Non usare il servizio per memorizzare o condividere contenuti illeciti, violare diritti altrui, diffondere malware o spam, né per disturbare o sondare il servizio senza autorizzazione. Gli account possono essere sospesi per abuso dopo una verifica documentata.",
        ],
      },
      {
        heading: "I tuoi contenuti",
        paragraphs: [
          "Mantieni tutti i diritti sulle note e sui file che crei. Concedi al gestore solo il permesso tecnico necessario a memorizzare, elaborare, indicizzare e eseguire il backup dei tuoi contenuti per erogare il servizio. Gli spazi di lavoro sono isolati tra loro; lo staff di supporto può leggere il contenuto delle note solo tramite un’autorizzazione break-glass sottoposta ad audit, limitata nel tempo e con motivo indicato.",
        ],
      },
      {
        heading: "Funzioni IA",
        paragraphs: [
          "Le funzioni IA sono facoltative e usano le credenziali fornite da te o dal tuo spazio di lavoro. Le risposte possono essere errate; verificale prima di affidarti ad esse. I costi sono stime basate sul catalogo prezzi del fornitore; il fornitore ti fattura direttamente.",
        ],
      },
      {
        heading: "Piani a pagamento",
        paragraphs: [
          "I piani a pagamento sono fatturati da Stripe in base al piano, al periodo e ai prezzi mostrati al pagamento. Le prove terminano automaticamente. La disdetta interrompe il rinnovo; lo spazio di lavoro torna al piano Free alla fine del periodo pagato e i dati esistenti non vengono eliminati a causa del downgrade.",
        ],
      },
      {
        heading: "Esclusione di responsabilità",
        paragraphs: [
          "Il servizio è fornito «così com’è» e «secondo disponibilità», senza garanzia di disponibilità ininterrotta o di idoneità a uno scopo particolare. Nulla in Second Brain costituisce consulenza medica, legale, fiscale o finanziaria. Nella misura consentita dalla legge il gestore non è responsabile di perdite indirette o consequenziali, né di perdite di dati non causate dal gestore.",
        ],
      },
      {
        heading: "Modifiche, cessazione e legge applicabile",
        paragraphs: [
          "Piani e funzionalità possono evolvere. Le modifiche sostanziali a questi termini saranno annunciate nell’app prima di entrare in vigore. Puoi smettere di usare il servizio ed eliminare i tuoi dati in qualsiasi momento. Questi termini sono regolati dalla legge del paese di residenza del gestore, senza pregiudizio delle tutele inderogabili dei consumatori del tuo paese.",
        ],
      },
    ],
  },
  privacy: {
    title: "Informativa sulla privacy",
    sections: [
      {
        heading: "Titolare del trattamento",
        paragraphs: [
          "{operator}, contatto {email}, è il titolare del trattamento dei dati dell’account e dello spazio di lavoro.",
        ],
      },
      {
        heading: "Cosa viene memorizzato",
        paragraphs: [
          "Dati dell’account (e-mail, nome visualizzato, hash della password), appartenenza e ruoli nello spazio di lavoro, le tue note e gli allegati, l’indice di ricerca e gli embedding locali, metadati d’uso per le funzioni IA facoltative (token e costo stimato, non il testo delle note), conversazioni di supporto, eventi di audit e identificativi di fatturazione di Stripe (i dati della carta restano presso Stripe).",
        ],
      },
      {
        heading: "Finalità e basi giuridiche",
        paragraphs: [
          "Fornire il servizio richiesto (esecuzione del contratto), proteggerlo e prevenire abusi (legittimo interesse), adempiere obblighi legali come le fatture (obbligo legale) e, per funzioni facoltative come l’assistente IA, solo quando le attivi esplicitamente.",
        ],
      },
      {
        heading: "Dove e per quanto tempo",
        paragraphs: [
          "I dati sono memorizzati sui server self-hosted del gestore (PostgreSQL, object storage compatibile S3, indice di ricerca). I backup seguono le stesse regole di accesso. Le note restano finché non le elimini; le note eliminate vanno nel Cestino e possono essere ripristinate o eliminate definitivamente; uno spazio di lavoro rimosso viene eliminato insieme ai suoi dati. Gli eventi di audit e i documenti di fatturazione sono conservati per il tempo richiesto da sicurezza e normativa fiscale.",
        ],
      },
      {
        heading: "Condivisione",
        paragraphs: [
          "I dati non vengono venduti. I responsabili del trattamento e i destinatari sono elencati nella lista dei sub-responsabili: il server di posta per le e-mail transazionali, Stripe per i pagamenti quando si utilizza un piano a pagamento, il provider di hosting e — solo quando configuri e attivi l’assistente — il provider IA che scegli. Le tue note non vengono inviate ai provider IA se non invii esplicitamente una richiesta IA.",
        ],
      },
      {
        heading: "I tuoi diritti",
        paragraphs: [
          "Puoi accedere, correggere, esportare ed eliminare i tuoi dati (l’esportazione dello spazio di lavoro è disponibile nelle Impostazioni). Scrivi a {email} per esercitare i diritti di accesso, rettifica, cancellazione, limitazione, portabilità o opposizione, o per presentare reclamo all’autorità di controllo.",
        ],
      },
      {
        heading: "Sicurezza",
        paragraphs: [
          "Le password sono memorizzate come hash scrypt, le credenziali dei provider sono cifrate con AES-256-GCM, l’accesso è isolato per tenant con row-level security e ogni accesso ai contenuti tramite break-glass da parte di un operatore è sottoposto ad audit e limitato nel tempo.",
        ],
      },
    ],
  },
  cookies: {
    title: "Informativa sui cookie",
    sections: [
      {
        heading: "Cosa viene memorizzato nel browser",
        paragraphs: [
          "Second Brain utilizza solo memoria strettamente necessaria. Non ci sono cookie analitici, pubblicitari o di tracciamento.",
        ],
        items: [
          "sb_session — cookie, sessione — mantiene l’accesso — necessario",
          "sb_locale — memoria locale — lingua dell’interfaccia",
          "sb_focus_mode — memoria locale — modalità concentrazione attiva o meno",
          "sb_cookie_consent_v1 — memoria locale — la tua scelta sui cookie e la data",
          "coda di acquisizione offline — memoria locale — acquisizioni in attesa di sincronizzazione",
          "scelta del tema — memorizzata nelle preferenze del tuo spazio di lavoro",
        ],
      },
      {
        heading: "La tua scelta",
        paragraphs: [
          "La memoria strettamente necessaria non richiede consenso, ma il banner chiede la tua conferma al primo utilizzo. La scelta è memorizzata solo nel tuo browser e può essere modificata in qualsiasi momento tramite «Impostazioni cookie» nel piè di pagina o nelle Impostazioni.",
        ],
      },
    ],
  },
  subprocessors: {
    title: "Elenco dei sub-responsabili",
    sections: [
      {
        heading: "Chi tratta i dati per questo servizio",
        items: [
          "Server di posta (SMTP): mail.spainip.es (mailcow) — e-mail transazionali: verifica, reimpostazione password, inviti e risposte del supporto.",
          "Stripe, Inc. — abbonamenti e metodi di pagamento all’acquisto di un piano a pagamento; i dati della carta non arrivano mai a Second Brain.",
          "Provider di hosting — l’infrastruttura server su cui gira questa installazione (applicazione, PostgreSQL, object storage, indice di ricerca).",
          "Provider IA scelti da te (ad esempio OpenAI, Anthropic, DeepSeek, Google, Mistral o OpenRouter) — solo quando un utente invia una richiesta IA con la propria chiave configurata.",
          "Non vengono utilizzati responsabili pubblicitari, analitici o di tracciamento.",
        ],
      },
      {
        heading: "Modifiche",
        paragraphs: [
          "Questo elenco è stato aggiornato l’ultima volta il {updated}. Le modifiche sono annunciate su questa pagina.",
        ],
      },
    ],
  },
};
