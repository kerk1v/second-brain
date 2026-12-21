import type { LegalContent } from "@/lib/legal";

export const esLegal: LegalContent = {
  imprint: {
    title: "Aviso legal",
    sections: [
      {
        heading: "Operador y persona responsable",
        paragraphs: [
          "{operator} opera Second Brain y es responsable de su contenido (persona responsable en el sentido del artículo 18 (2) MStV).",
          "Contacto: {email}. La dirección postal se facilita bajo petición a través de esta dirección de correo.",
        ],
      },
      {
        heading: "Código fuente y licencia",
        paragraphs: [
          "El código fuente de la aplicación está disponible en {repo} bajo la licencia {license}. Las instalaciones autoalojadas las opera su respectivo operador, no el autor del proyecto.",
        ],
      },
      {
        heading: "Responsabilidad por contenidos y enlaces",
        paragraphs: [
          "El servicio se mantiene con cuidado, pero no se garantiza su disponibilidad, integridad o exactitud. Los enlaces externos quedan fuera de la responsabilidad del operador.",
        ],
      },
    ],
  },
  terms: {
    title: "Términos de uso",
    sections: [
      {
        heading: "Ámbito",
        paragraphs: [
          "Estos términos se aplican al uso de Second Brain, un espacio de conocimiento para notas personales y compartidas, prestado por {operator} ({email}). Al crear una cuenta los aceptas.",
        ],
      },
      {
        heading: "Cuentas",
        paragraphs: [
          "Eres responsable de tus credenciales y de la actividad de tu cuenta. Facilita datos de registro exactos y mantén tu contraseña en secreto.",
        ],
      },
      {
        heading: "Uso aceptable",
        paragraphs: [
          "No utilices el servicio para guardar o difundir contenido ilícito, vulnerar derechos de terceros, distribuir malware o spam, ni para interrumpir o sondear el servicio sin permiso. Las cuentas pueden suspenderse por abuso tras una revisión documentada.",
        ],
      },
      {
        heading: "Tu contenido",
        paragraphs: [
          "Conservas todos los derechos sobre las notas y archivos que creas. Solo concedes al operador el permiso técnico necesario para almacenar, procesar, indexar y respaldar tu contenido para prestar el servicio. Los espacios están aislados entre sí; el personal de soporte solo puede leer el contenido de las notas mediante un acceso excepcional auditado y limitado en el tiempo con un motivo declarado.",
        ],
      },
      {
        heading: "Funciones de IA",
        paragraphs: [
          "Las funciones de IA son opcionales y usan credenciales de proveedor que tú o tu espacio aportáis. Las respuestas pueden ser incorrectas; revísalas antes de confiar en ellas. Los costes son estimaciones del catálogo de precios del proveedor; tu proveedor te factura directamente.",
        ],
      },
      {
        heading: "Planes de pago",
        paragraphs: [
          "Los planes de pago los factura Stripe según el plan, el intervalo y los precios mostrados al pagar. Las pruebas terminan automáticamente. Cancelar detiene la renovación; el espacio vuelve al plan Free al terminar el periodo pagado y los datos existentes no se borran por bajar de plan.",
        ],
      },
      {
        heading: "Exención de responsabilidad",
        paragraphs: [
          "El servicio se presta «tal cual» y «según disponibilidad», sin garantía de disponibilidad ininterrumpida ni de idoneidad para un fin concreto. Nada en Second Brain constituye asesoramiento médico, legal, fiscal o financiero. En la medida permitida por la ley, el operador no responde de daños indirectos o consecuentes ni de pérdidas de datos no causadas por el operador.",
        ],
      },
      {
        heading: "Cambios, terminación y ley aplicable",
        paragraphs: [
          "Los planes y funciones pueden cambiar. Los cambios sustanciales de estos términos se anunciarán en la aplicación antes de entrar en vigor. Puedes dejar de usar el servicio y borrar tus datos cuando quieras. Estos términos se rigen por la ley del país de residencia del operador, sin perjuicio de las protecciones imperativas del consumidor de tu país.",
        ],
      },
    ],
  },
  privacy: {
    title: "Política de privacidad",
    sections: [
      {
        heading: "Responsable del tratamiento",
        paragraphs: [
          "{operator}, contacto {email}, es el responsable del tratamiento de los datos de cuenta y de los espacios.",
        ],
      },
      {
        heading: "Qué se almacena",
        paragraphs: [
          "Datos de cuenta (correo, nombre visible, hash de contraseña), pertenencia y roles en espacios, tus notas y adjuntos, el índice de búsqueda y los embeddings locales, metadatos de uso de las funciones opcionales de IA (tokens y coste estimado, no el texto de las notas), conversaciones de soporte, eventos de auditoría e identificadores de facturación de Stripe (los datos de tarjeta quedan en Stripe).",
        ],
      },
      {
        heading: "Finalidades y bases jurídicas",
        paragraphs: [
          "Prestar el servicio solicitado (ejecución de un contrato), protegerlo y prevenir abusos (interés legítimo), cumplir obligaciones legales como la facturación (obligación legal) y, en funciones opcionales como el asistente de IA, solo cuando las activas explícitamente.",
        ],
      },
      {
        heading: "Dónde y durante cuánto tiempo",
        paragraphs: [
          "Los datos se almacenan en los servidores autoalojados del operador (PostgreSQL, almacenamiento de objetos compatible con S3, índice de búsqueda). Las copias de seguridad siguen las mismas reglas de acceso. Las notas permanecen hasta que las borras; las notas borradas van a la papelera y pueden restaurarse o eliminarse definitivamente; un espacio eliminado se purga con sus datos. Los eventos de auditoría y los registros de facturación se conservan mientras exijan la seguridad y la normativa fiscal.",
        ],
      },
      {
        heading: "Comunicación de datos",
        paragraphs: [
          "Los datos no se venden. Los encargados y destinatarios figuran en la lista de encargados de tratamiento: el servidor de correo para correo transaccional, Stripe para pagos cuando se usa un plan de pago, el proveedor de alojamiento y —solo cuando configuras y activas el asistente— el proveedor de IA que elijas. Tus notas no se envían a proveedores de IA salvo que envíes explícitamente una petición de IA.",
        ],
      },
      {
        heading: "Tus derechos",
        paragraphs: [
          "Puedes acceder, corregir, exportar y borrar tus datos (la exportación del espacio está en Ajustes). Escribe a {email} para ejercer los derechos de acceso, rectificación, supresión, limitación, portabilidad u oposición, o para reclamar ante tu autoridad de control.",
        ],
      },
      {
        heading: "Seguridad",
        paragraphs: [
          "Las contraseñas se guardan como hashes scrypt, las credenciales de proveedor cifradas con AES-256-GCM, el acceso está aislado por espacio con seguridad a nivel de fila, y cualquier acceso excepcional de un operador al contenido queda auditado y limitado en el tiempo.",
        ],
      },
    ],
  },
  cookies: {
    title: "Política de cookies",
    sections: [
      {
        heading: "Qué se guarda en tu navegador",
        paragraphs: [
          "Second Brain solo usa almacenamiento estrictamente necesario. No hay cookies de analítica, publicidad ni seguimiento.",
        ],
        items: [
          "sb_session — cookie, sesión — mantiene tu sesión iniciada — necesaria",
          "sb_locale — almacenamiento local — idioma de la interfaz",
          "sb_focus_mode — almacenamiento local — modo enfoque activado o desactivado",
          "sb_cookie_consent_v1 — almacenamiento local — tu elección de cookies y su fecha",
          "cola de capturas sin conexión — almacenamiento local — capturas pendientes de sincronizar",
          "tema elegido — guardado en las preferencias de tu espacio",
        ],
      },
      {
        heading: "Tu elección",
        paragraphs: [
          "El almacenamiento estrictamente necesario no requiere consentimiento, pero el aviso pide tu confirmación en el primer uso. La elección se guarda solo en tu navegador y puedes cambiarla en cualquier momento con «Configuración de cookies» en el pie o en Ajustes.",
        ],
      },
    ],
  },
  subprocessors: {
    title: "Lista de encargados de tratamiento",
    sections: [
      {
        heading: "Quién procesa datos para este servicio",
        items: [
          "Servidor de correo (SMTP): mail.spainip.es (mailcow) — correo transaccional: verificación, restablecimiento de contraseña, invitaciones y respuestas de soporte.",
          "Stripe, Inc. — facturación de suscripciones y métodos de pago cuando se compra un plan de pago; los datos de tarjeta nunca llegan a Second Brain.",
          "Proveedor de alojamiento — la infraestructura de servidores de este despliegue (aplicación, PostgreSQL, almacenamiento de objetos, índice de búsqueda).",
          "Proveedores de IA elegidos por ti (por ejemplo OpenAI, Anthropic, DeepSeek, Google, Mistral u OpenRouter) — solo cuando un usuario envía una petición de IA con su propia clave configurada.",
          "No se usan encargados de publicidad, analítica ni seguimiento.",
        ],
      },
      {
        heading: "Cambios",
        paragraphs: [
          "Esta lista se actualizó por última vez el {updated}. Los cambios se anuncian en esta página.",
        ],
      },
    ],
  },
};
