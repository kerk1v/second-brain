import type { LegalContent } from "@/lib/legal";

export const frLegal: LegalContent = {
  imprint: {
    title: "Mentions légales",
    sections: [
      {
        heading: "Exploitant et responsable",
        paragraphs: [
          "{operator} exploite Second Brain et est responsable de son contenu (responsable au sens de l’article 18, paragraphe 2, MStV).",
          "Contact : {email}. Une adresse postale est fournie sur demande via cette adresse e-mail.",
        ],
      },
      {
        heading: "Code source et licence",
        paragraphs: [
          "Le code source de l’application est disponible sur {repo} sous licence {license}. Les installations auto-hébergées sont exploitées par leurs propres exploitants, et non par l’auteur du projet.",
        ],
      },
      {
        heading: "Responsabilité du contenu et des liens",
        paragraphs: [
          "Le service est maintenu avec soin, mais aucune garantie n’est donnée quant à sa disponibilité, son exhaustivité ou son exactitude. Les liens externes échappent à la responsabilité de l’exploitant.",
        ],
      },
    ],
  },
  terms: {
    title: "Conditions d’utilisation",
    sections: [
      {
        heading: "Champ d’application",
        paragraphs: [
          "Les présentes conditions régissent l’utilisation de Second Brain, un espace de travail de connaissances pour notes personnelles et partagées, fourni par {operator} ({email}). En créant un compte, vous les acceptez.",
        ],
      },
      {
        heading: "Comptes",
        paragraphs: [
          "Vous êtes responsable de vos identifiants et de toute activité effectuée sous votre compte. Fournissez des données d’inscription exactes et gardez votre mot de passe secret.",
        ],
      },
      {
        heading: "Utilisation acceptable",
        paragraphs: [
          "N’utilisez pas le service pour stocker ou partager des contenus illicites, enfreindre les droits d’autrui, diffuser des logiciels malveillants ou du spam, ou perturber ou sonder le service sans autorisation. Les comptes peuvent être suspendus pour abus après un examen documenté.",
        ],
      },
      {
        heading: "Vos contenus",
        paragraphs: [
          "Vous conservez tous les droits sur les notes et fichiers que vous créez. Vous n’accordez à l’exploitant que l’autorisation technique nécessaire pour stocker, traiter, indexer et sauvegarder vos contenus afin d’exploiter le service. Les espaces de travail sont isolés les uns des autres ; le personnel d’assistance ne peut lire le contenu des notes qu’au moyen d’une autorisation break-glass auditée, limitée dans le temps et motivée.",
        ],
      },
      {
        heading: "Fonctions d’IA",
        paragraphs: [
          "Les fonctions d’IA sont facultatives et utilisent les identifiants fournis par vous ou votre espace de travail. Les réponses peuvent être erronées ; vérifiez-les avant de vous y fier. Les coûts sont des estimations fondées sur le catalogue tarifaire du fournisseur ; votre fournisseur vous facture directement.",
        ],
      },
      {
        heading: "Offres payantes",
        paragraphs: [
          "Les offres payantes sont facturées par Stripe selon l’offre, la période et les prix affichés au paiement. Les essais prennent fin automatiquement. La résiliation met fin au renouvellement ; l’espace de travail revient à l’offre Free à la fin de la période payée et les données existantes ne sont pas supprimées en raison d’une rétrogradation.",
        ],
      },
      {
        heading: "Avertissement",
        paragraphs: [
          "Le service est fourni « en l’état » et « selon disponibilité », sans garantie de disponibilité ininterrompue ni d’adéquation à un usage particulier. Rien dans Second Brain ne constitue un conseil médical, juridique, fiscal ou financier. Dans la mesure permise par la loi, l’exploitant n’est pas responsable des pertes indirectes ou consécutives, ni des pertes de données non causées par lui.",
        ],
      },
      {
        heading: "Modifications, résiliation et droit applicable",
        paragraphs: [
          "Les offres et fonctionnalités peuvent évoluer. Les modifications substantielles des présentes conditions sont annoncées dans l’application avant leur entrée en vigueur. Vous pouvez cesser d’utiliser le service et supprimer vos données à tout moment. Ces conditions sont régies par le droit du pays de résidence de l’exploitant, sans préjudice des protections impératives des consommateurs de votre propre pays.",
        ],
      },
    ],
  },
  privacy: {
    title: "Politique de confidentialité",
    sections: [
      {
        heading: "Responsable du traitement",
        paragraphs: [
          "{operator}, contact {email}, est responsable du traitement des données de compte et d’espace de travail.",
        ],
      },
      {
        heading: "Données stockées",
        paragraphs: [
          "Données de compte (e-mail, nom affiché, hachage du mot de passe), appartenance et rôles dans les espaces de travail, vos notes et pièces jointes, l’index de recherche et les embeddings locaux, les métadonnées d’usage des fonctions d’IA facultatives (jetons et coût estimé, pas le texte des notes), les conversations d’assistance, les événements d’audit et les identifiants de facturation de Stripe (les données de carte restent chez Stripe).",
        ],
      },
      {
        heading: "Finalités et bases légales",
        paragraphs: [
          "Fournir le service que vous avez demandé (exécution du contrat), le sécuriser et prévenir les abus (intérêt légitime), respecter des obligations légales telles que les factures (obligation légale) et, pour les fonctions facultatives comme l’assistant IA, uniquement lorsque vous les déclenchez explicitement.",
        ],
      },
      {
        heading: "Où et combien de temps",
        paragraphs: [
          "Les données sont stockées sur les serveurs auto-hébergés de l’exploitant (PostgreSQL, stockage objet compatible S3, index de recherche). Les sauvegardes suivent les mêmes règles d’accès. Les notes restent jusqu’à ce que vous les supprimiez ; les notes supprimées vont dans la corbeille et peuvent être restaurées ou supprimées définitivement ; un espace de travail supprimé est purgé avec ses données. Les événements d’audit et les documents de facturation sont conservés aussi longtemps que l’exigent la sécurité et le droit fiscal.",
        ],
      },
      {
        heading: "Partage",
        paragraphs: [
          "Les données ne sont pas vendues. Les sous-traitants et destinataires figurent dans la liste des sous-traitants : le serveur de messagerie pour les e-mails transactionnels, Stripe pour les paiements lorsqu’une offre payante est utilisée, l’hébergeur et — uniquement lorsque vous configurez et déclenchez l’assistant — le fournisseur d’IA que vous choisissez. Vos notes ne sont envoyées à des fournisseurs d’IA que si vous envoyez explicitement une requête d’IA.",
        ],
      },
      {
        heading: "Vos droits",
        paragraphs: [
          "Vous pouvez accéder à vos données, les corriger, les exporter et les supprimer (l’export de l’espace de travail est disponible dans les Paramètres). Écrivez à {email} pour exercer vos droits d’accès, de rectification, d’effacement, de limitation, de portabilité ou d’opposition, ou pour introduire une réclamation auprès de votre autorité de contrôle.",
        ],
      },
      {
        heading: "Sécurité",
        paragraphs: [
          "Les mots de passe sont stockés sous forme de hachages scrypt, les identifiants des fournisseurs sont chiffrés avec AES-256-GCM, l’accès est isolé par locataire avec la sécurité au niveau des lignes, et tout accès au contenu par break-glass par un opérateur est audité et limité dans le temps.",
        ],
      },
    ],
  },
  cookies: {
    title: "Politique relative aux cookies",
    sections: [
      {
        heading: "Ce qui est stocké dans votre navigateur",
        paragraphs: [
          "Second Brain n’utilise que des stockages strictement nécessaires. Il n’y a aucun cookie d’analyse, de publicité ou de suivi.",
        ],
        items: [
          "sb_session — cookie, session — vous maintient connecté — nécessaire",
          "sb_locale — stockage local — langue de l’interface",
          "sb_focus_mode — stockage local — mode concentration activé ou non",
          "sb_cookie_consent_v1 — stockage local — votre choix de cookies et sa date",
          "file d’attente de capture hors ligne — stockage local — captures en attente de synchronisation",
          "choix de thème — enregistré dans les préférences de votre espace de travail",
        ],
      },
      {
        heading: "Votre choix",
        paragraphs: [
          "Aucun consentement n’est requis pour le stockage strictement nécessaire, mais la bannière demande votre confirmation lors de la première utilisation. Le choix est stocké uniquement dans votre navigateur et peut être modifié à tout moment via « Paramètres des cookies » dans le pied de page ou dans les Paramètres.",
        ],
      },
    ],
  },
  subprocessors: {
    title: "Liste des sous-traitants",
    sections: [
      {
        heading: "Qui traite les données pour ce service",
        items: [
          "Serveur de messagerie (SMTP) : mail.spainip.es (mailcow) — e-mails transactionnels : vérification, réinitialisation de mot de passe, invitations et réponses de l’assistance.",
          "Stripe, Inc. — abonnements et moyens de paiement lors de l’achat d’une offre payante ; les données de carte n’atteignent jamais Second Brain.",
          "Hébergeur — l’infrastructure serveur sur laquelle cette installation fonctionne (application, PostgreSQL, stockage objet, index de recherche).",
          "Fournisseurs d’IA choisis par vous (par exemple OpenAI, Anthropic, DeepSeek, Google, Mistral ou OpenRouter) — uniquement lorsqu’un utilisateur envoie une requête d’IA avec sa propre clé configurée.",
          "Aucun sous-traitant de publicité, d’analyse ou de suivi n’est utilisé.",
        ],
      },
      {
        heading: "Modifications",
        paragraphs: [
          "Cette liste a été mise à jour pour la dernière fois le {updated}. Les modifications sont annoncées sur cette page.",
        ],
      },
    ],
  },
};
