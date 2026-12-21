import type { LegalContent } from "@/lib/legal";

export const ptLegal: LegalContent = {
  imprint: {
    title: "Ficha jurídica",
    sections: [
      {
        heading: "Operador e responsável",
        paragraphs: [
          "{operator} opera o Second Brain e é responsável pelo seu conteúdo (responsável na acepção do artigo 18.º, n.º 2, da MStV).",
          "Contacto: {email}. Um endereço postal é fornecido mediante pedido através deste endereço de e-mail.",
        ],
      },
      {
        heading: "Código-fonte e licença",
        paragraphs: [
          "O código-fonte da aplicação está disponível em {repo} sob a licença {license}. As instalações autoalojadas são operadas pelos respetivos operadores, não pelo autor do projeto.",
        ],
      },
      {
        heading: "Responsabilidade pelo conteúdo e ligações",
        paragraphs: [
          "O serviço é mantido com cuidado, mas não é dada garantia de disponibilidade, integridade ou exatidão. As ligações externas estão fora da responsabilidade do operador.",
        ],
      },
    ],
  },
  terms: {
    title: "Termos de utilização",
    sections: [
      {
        heading: "Âmbito",
        paragraphs: [
          "Estes termos aplicam-se à utilização do Second Brain, um espaço de trabalho de conhecimento para notas pessoais e partilhadas, fornecido por {operator} ({email}). Ao criar uma conta, aceita-os.",
        ],
      },
      {
        heading: "Contas",
        paragraphs: [
          "É responsável pelas suas credenciais e pela atividade na sua conta. Forneça dados de registo exatos e mantenha a palavra-passe em segredo.",
        ],
      },
      {
        heading: "Utilização aceitável",
        paragraphs: [
          "Não utilize o serviço para armazenar ou partilhar conteúdo ilícito, violar direitos de terceiros, distribuir malware ou spam, nem perturbar ou sondar o serviço sem autorização. As contas podem ser suspensas por abuso após uma revisão documentada.",
        ],
      },
      {
        heading: "O seu conteúdo",
        paragraphs: [
          "Mantém todos os direitos sobre as notas e ficheiros que cria. Concede ao operador apenas a permissão técnica necessária para armazenar, processar, indexar e salvaguardar o seu conteúdo para operar o serviço. Os espaços de trabalho são isolados entre si; o pessoal de suporte só pode ler o conteúdo das notas através de uma autorização break-glass auditada, limitada no tempo e com motivo indicado.",
        ],
      },
      {
        heading: "Funcionalidades de IA",
        paragraphs: [
          "As funcionalidades de IA são opcionais e usam credenciais fornecidas por si ou pelo seu espaço de trabalho. As respostas podem estar erradas; reveja-as antes de confiar nelas. Os custos são estimativas baseadas no catálogo de preços do fornecedor; o seu fornecedor fatura-o diretamente.",
        ],
      },
      {
        heading: "Planos pagos",
        paragraphs: [
          "Os planos pagos são faturados pela Stripe de acordo com o plano, o intervalo e os preços apresentados no pagamento. Os testes terminam automaticamente. O cancelamento termina a renovação; o espaço de trabalho regressa ao plano Free no fim do período pago e os dados existentes não são eliminados por causa de uma descida de plano.",
        ],
      },
      {
        heading: "Exclusão de responsabilidade",
        paragraphs: [
          "O serviço é fornecido «tal como está» e «conforme disponibilidade», sem garantia de disponibilidade ininterrupta ou de adequação a um fim específico. Nada no Second Brain constitui aconselhamento médico, jurídico, fiscal ou financeiro. Na medida permitida por lei, o operador não é responsável por perdas indiretas ou consequenciais, nem por perdas de dados não causadas pelo operador.",
        ],
      },
      {
        heading: "Alterações, cessação e lei aplicável",
        paragraphs: [
          "Os planos e funcionalidades podem evoluir. Alterações materiais a estes termos serão anunciadas na aplicação antes de produzirem efeitos. Pode deixar de utilizar o serviço e eliminar os seus dados a qualquer momento. Estes termos regem-se pela lei do país de residência do operador, sem prejuízo das proteções obrigatórias do consumidor do seu país.",
        ],
      },
    ],
  },
  privacy: {
    title: "Política de privacidade",
    sections: [
      {
        heading: "Responsável pelo tratamento",
        paragraphs: [
          "{operator}, contacto {email}, é o responsável pelo tratamento dos dados da conta e do espaço de trabalho.",
        ],
      },
      {
        heading: "O que é armazenado",
        paragraphs: [
          "Dados da conta (e-mail, nome de apresentação, hash da palavra-passe), pertença e funções no espaço de trabalho, as suas notas e anexos, o índice de pesquisa e os embeddings locais, metadados de utilização das funcionalidades de IA opcionais (tokens e custo estimado, não o texto das notas), conversas de suporte, eventos de auditoria e identificadores de faturação da Stripe (os dados do cartão ficam na Stripe).",
        ],
      },
      {
        heading: "Finalidades e bases legais",
        paragraphs: [
          "Prestar o serviço que solicitou (execução do contrato), protegê-lo e prevenir abusos (interesse legítimo), cumprir obrigações legais como faturas (obrigação legal) e, para funcionalidades opcionais como o assistente de IA, apenas quando as aciona explicitamente.",
        ],
      },
      {
        heading: "Onde e por quanto tempo",
        paragraphs: [
          "Os dados são armazenados nos servidores autoalojados do operador (PostgreSQL, armazenamento de objetos compatível com S3, índice de pesquisa). As cópias de segurança seguem as mesmas regras de acesso. As notas ficam até as eliminar; as notas eliminadas vão para o Lixo e podem ser restauradas ou eliminadas definitivamente; um espaço de trabalho removido é purgado juntamente com os seus dados. Os eventos de auditoria e os registos de faturação são conservados durante o tempo exigido por segurança e legislação fiscal.",
        ],
      },
      {
        heading: "Partilha",
        paragraphs: [
          "Os dados não são vendidos. Os subcontratantes e destinatários estão listados na lista de subcontratantes: o servidor de correio para e-mails transacionais, a Stripe para pagamentos quando é usado um plano pago, o fornecedor de alojamento e — apenas quando configura e aciona o assistente — o fornecedor de IA que escolher. As suas notas não são enviadas a fornecedores de IA a menos que envie explicitamente um pedido de IA.",
        ],
      },
      {
        heading: "Os seus direitos",
        paragraphs: [
          "Pode aceder, corrigir, exportar e eliminar os seus dados (a exportação do espaço de trabalho está disponível nas Definições). Escreva para {email} para exercer os direitos de acesso, retificação, apagamento, limitação, portabilidade ou oposição, ou para apresentar reclamação à sua autoridade de controlo.",
        ],
      },
      {
        heading: "Segurança",
        paragraphs: [
          "As palavras-passe são armazenadas como hashes scrypt, as credenciais dos fornecedores são cifradas com AES-256-GCM, o acesso é isolado por inquilino com segurança ao nível das linhas, e qualquer acesso a conteúdo por break-glass de um operador é auditado e limitado no tempo.",
        ],
      },
    ],
  },
  cookies: {
    title: "Política de cookies",
    sections: [
      {
        heading: "O que é armazenado no browser",
        paragraphs: [
          "O Second Brain usa apenas armazenamento estritamente necessário. Não existem cookies de análise, publicidade ou rastreio.",
        ],
        items: [
          "sb_session — cookie, sessão — mantém a sessão iniciada — necessário",
          "sb_locale — armazenamento local — idioma da interface",
          "sb_focus_mode — armazenamento local — modo de foco ligado ou desligado",
          "sb_cookie_consent_v1 — armazenamento local — a sua escolha de cookies e a data",
          "fila de captura offline — armazenamento local — capturas à espera de sincronização",
          "escolha de tema — guardada nas preferências do espaço de trabalho",
        ],
      },
      {
        heading: "A sua escolha",
        paragraphs: [
          "Não é necessário consentimento para armazenamento estritamente necessário, mas o banner pede a sua confirmação na primeira utilização. A escolha é armazenada apenas no seu browser e pode ser alterada a qualquer momento em «Definições de cookies» no rodapé ou nas Definições.",
        ],
      },
    ],
  },
  subprocessors: {
    title: "Lista de subcontratantes",
    sections: [
      {
        heading: "Quem trata dados para este serviço",
        items: [
          "Servidor de correio (SMTP): mail.spainip.es (mailcow) — e-mails transacionais: verificação, reposição de palavra-passe, convites e respostas de suporte.",
          "Stripe, Inc. — subscrições e métodos de pagamento quando é comprado um plano pago; os dados do cartão nunca chegam ao Second Brain.",
          "Fornecedor de alojamento — a infraestrutura de servidores onde esta instalação corre (aplicação, PostgreSQL, armazenamento de objetos, índice de pesquisa).",
          "Fornecedores de IA escolhidos por si (por exemplo OpenAI, Anthropic, DeepSeek, Google, Mistral ou OpenRouter) — apenas quando um utilizador envia um pedido de IA com a sua própria chave configurada.",
          "Não são usados subcontratantes de publicidade, análise ou rastreio.",
        ],
      },
      {
        heading: "Alterações",
        paragraphs: [
          "Esta lista foi atualizada pela última vez em {updated}. As alterações são anunciadas nesta página.",
        ],
      },
    ],
  },
};
