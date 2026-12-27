// AEGIS-CI — public marketing site content.
// Single copy file per the frontend rebuild brief. All visitor-visible strings live here.
// Constraint checklist:
//   - Plain English only: no SQL, query, schema, LLM, RAG, embedding, vector, prompt, API, database in copy.
//   - Name rules: "AEGIS-CI" full name; "AEGIS" only inside the hero wordmark; "APCI" never shown to visitors.
//   - Two portals: public Complainant Portal + restricted Police Workbench.
//   - Offline / prototype honesty: synthetic data, local workstation only.
//   - Tamil: Noto Sans Tamil fallback; no uppercase; letter-spacing 0; line-height 1.15+.
//     NOTE: Tamil strings below are best-effort placeholders and must be proofread by a Tamil speaker
//     before the site is shown publicly. Marked with [[TAMIL-TODO]].

export interface TamilString {
  en: string; // English
  ta?: string; // Tamil (Tamil script). Fill in after review.
}

export interface SiteContent {
  name: string;            // "AEGIS-CI" (full, used in header / footer / meta)
  nameShort: string;       // "AEGIS" (hero wordmark only)
  hero: {
    eyebrow: TamilString;
    headline: TamilString;
    subhead: TamilString;
    ctaComplainant: string;
    ctaPolice: string;
  };
  header: {
    complainantPortal: string;
    policeWorkbench: string;
  };
  prototypeNotice: {
    title: TamilString;
    body: TamilString;
  };
  product: {
    heading: TamilString;
    body: TamilString;
    items: { title: TamilString; desc: TamilString }[];
  };
  questions: {
    heading: TamilString;
    intro: TamilString;
    items: { q: TamilString; a: TamilString }[];
  };
  demo: {
    heading: TamilString;
    note: TamilString;
    label: TamilString;
  };
  howItWorks: {
    heading: TamilString;
    steps: { n: string; title: TamilString; desc: TamilString }[];
  };
  fromTheBuild: {
    heading: TamilString;
    body: TamilString;
    card: { title: TamilString; desc: TamilString }[];
  };
  cta: {
    heading: TamilString;
    body: TamilString;
    button: string;
  };
  footer: {
    tagline: TamilString;
    madeFor: TamilString;
    rights: string;
    links: { label: string; href: string }[];
  };
}

export const site: SiteContent = {
  name: "AEGIS-CI",
  nameShort: "AEGIS",

  header: {
    complainantPortal: "Complainant Portal",
    policeWorkbench: "Police Workbench",
  },

  hero: {
    eyebrow: {
      en: "Tamil Nadu Police · Cybercrime Investigation",
      ta: "தமிழ்நாடு காவல்துறை · சைபர் குற்றம் விசாரണം", // [[TAMIL-TODO]]
    },
    headline: {
      en: "A local-first platform for reporting and investigating cybercrime.",
      ta: "", // [[TAMIL-TODO]]
    },
    subhead: {
      en: "Citizens file complaints through the public Complainant Portal. Investigating officers review and act through the restricted Police Workbench. Everything runs on this local workstation with synthetic demonstration data.",
      ta: "", // [[TAMIL-TODO]]
    },
    ctaComplainant: "Open Complainant Portal",
    ctaPolice: "Police Workbench (restricted)",
  },

  prototypeNotice: {
    title: {
      en: "Prototype notice",
      ta: "", // [[TAMIL-TODO]]
    },
    body: {
      en: "AEGIS-CI is a hackathon prototype. It runs only on this workstation using synthetic demonstration data. It is not connected to NCRP, 1930, banks, or telecom operators, and it is not a substitute for official emergency reporting.",
      ta: "", // [[TAMIL-TODO]]
    },
  },

  product: {
    heading: {
      en: "What AEGIS-CI does",
      ta: "", // [[TAMIL-TODO]]
    },
    body: {
      en: "AEGIS-CI helps police receive, triage, and investigate cybercrime complaints end to end, with a clear record at every step.",
      ta: "", // [[TAMIL-TODO]]
    },
    items: [
      {
        title: { en: "File a complaint", ta: "" },
        desc: { en: "Citizens submit a complaint through a guided form and receive a reference number to track it.", ta: "" },
      },
      {
        title: { en: "Review and triage", ta: "" },
        desc: { en: "Investigating officers see incoming complaints in a queue, assign cases, and record decisions.", ta: "" },
      },
      {
        title: { en: "Manage evidence", ta: "" },
        desc: { en: "Documents and digital evidence are attached to a case and kept in a traceable log.", ta: "" },
      },
      {
        title: { en: "Produce reports", ta: "" },
        desc: { en: "Closed cases generate a traceable PDF report that can be handed over or archived.", ta: "" },
      },
    ],
  },

  questions: {
    heading: {
      en: "Questions people ask",
      ta: "", // [[TAMIL-TODO]]
    },
    intro: {
      en: "Straight answers about what this prototype is and is not.",
      ta: "", // [[TAMIL-TODO]]
    },
    items: [
      {
        q: { en: "Is this a real police portal?", ta: "" },
        a: { en: "No. It is a local demonstration prototype built for a hackathon. It uses synthetic data and is not linked to any official police system.", ta: "" },
      },
      {
        q: { en: "Can I file a real complaint here?", ta: "" },
        a: { en: "Not through this prototype. For an actual complaint, contact your nearest police station or the official cybercrime helpline.", ta: "" },
      },
      {
        q: { en: "Who can use the Police Workbench?", ta: "" },
        a: { en: "Only provisioned Investigating Officers and Administrators, with role-based access to assigned cases.", ta: "" },
      },
      {
        q: { en: "Is my data safe?", ta: "" },
        a: { en: "Everything in this prototype is synthetic demonstration data. It runs offline on this workstation and is not transmitted anywhere.", ta: "" },
      },
    ],
  },

  demo: {
    heading: {
      en: "See it in action",
      ta: "", // [[TAMIL-TODO]]
    },
    note: {
      en: "The screens below are from the synthetic sample case built into the prototype.",
      ta: "", // [[TAMIL-TODO]]
    },
    label: { en: "Open the sample case", ta: "" },
  },

  howItWorks: {
    heading: {
      en: "How a complaint moves through AEGIS-CI",
      ta: "", // [[TAMIL-TODO]]
    },
    steps: [
      { n: "1", title: { en: "File", ta: "" }, desc: { en: "A citizen submits a complaint through the Complainant Portal and gets a reference number.", ta: "" } },
      { n: "2", title: { en: "Receive", ta: "" }, desc: { en: "The complaint lands in the Police Workbench queue for an Investigating Officer.", ta: "" } },
      { n: "3", title: { en: "Assign", ta: "" }, desc: { en: "The officer assigns the case, opens it, and starts recording evidence.", ta: "" } },
      { n: "4", title: { en: "Investigate", ta: "" }, desc: { en: "Evidence and findings are logged against the case with a traceable timeline.", ta: "" } },
      { n: "5", title: { en: "Report", ta: "" }, desc: { en: "A closed case produces a traceable report for handover or archiving.", ta: "" } },
    ],
  },

  fromTheBuild: {
    heading: {
      en: "From the build",
      ta: "", // [[TAMIL-TODO]]
    },
    body: {
      en: "Notes from building the prototype, straight from the sample case.",
      ta: "", // [[TAMIL-TODO]]
    },
    card: [
      {
        title: { en: "Refusal detail — card 6", ta: "" },
        desc: { en: "The synthetic sample case surfaces 180 candidate matches. Card 6 shows how the prototype refuses to act on low-confidence matches and flags them for manual review instead.", ta: "" },
      },
    ],
  },

  cta: {
    heading: {
      en: "Start here",
      ta: "", // [[TAMIL-TODO]]
    },
    body: {
      en: "Use the public Complainant Portal to file a demonstration complaint, or the restricted Police Workbench if you are a provisioned officer.",
      ta: "", // [[TAMIL-TODO]]
    },
    button: "Open Complainant Portal",
  },

  footer: {
    tagline: {
      en: "AEGIS-CI — cybercrime investigation, built local-first.",
      ta: "", // [[TAMIL-TODO]]
    },
    madeFor: {
      en: "Built for the Tamil Nadu Police cybercrime investigation stream.",
      ta: "", // [[TAMIL-TODO]]
    },
    rights: "AEGIS-CI. Hackathon prototype. Synthetic data only.",
    links: [
      { label: "Complainant Portal", href: "/complainant/login" },
      { label: "Police Workbench", href: "/police/login" },
      { label: "Prototype notice", href: "#prototype-notice" },
    ],
  },
};
