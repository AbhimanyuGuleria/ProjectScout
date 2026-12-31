import type {
  DifficultyLevel,
  DurationBucket,
  HardwareLevel,
  TaxonomyResponse,
} from "@/lib/types";

export const EXAMPLE_SEARCH_SENTENCE =
  "I'm a CSE student. I know Python and want an intermediate AI project related to healthcare, software-only.";

export interface ParsedSearchIntent {
  /** Concise keyword query derived from the sentence. */
  query: string;
  branchId: string | null;
  skillIds: string[];
  domainIds: string[];
  difficulty: DifficultyLevel | null;
  duration: DurationBucket | null;
  hardware: HardwareLevel | null;
}

const BRANCH_ALIASES: Record<string, string[]> = {
  "computer-science": [
    "cse",
    "computer science",
    "computer science and engineering",
    "computer engineering",
    "software engineering student",
  ],
  "electronics-communication": [
    "ece",
    "electronics and communication",
    "electronics & communication",
    "electronics",
    "communication engineering",
  ],
  "electrical-engineering": [
    "electrical engineering",
    "electrical",
    "power engineering",
  ],
  "mechanical-mechatronics": [
    "mechanical engineering",
    "mechanical",
    "mechatronics",
    "mech",
  ],
  "civil-environmental": [
    "civil engineering",
    "civil",
    "environmental engineering",
  ],
  "biomedical-life-sciences": [
    "biomedical engineering",
    "biomedical",
    "biotechnology",
    "life sciences",
    "bioinformatics student",
  ],
  "mathematics-statistics": [
    "mathematics",
    "maths",
    "math student",
    "statistics student",
  ],
  "interdisciplinary-other": ["interdisciplinary", "cross disciplinary"],
};

const DOMAIN_ALIASES: Record<string, string[]> = {
  "artificial-intelligence": [
    "ai",
    "artificial intelligence",
    "generative ai",
    "genai",
    "deep learning",
  ],
  "machine-learning": ["ml", "machine learning"],
  "natural-language-processing": [
    "nlp",
    "natural language processing",
    "chatbot",
    "language model",
    "text analysis",
  ],
  "computer-vision": [
    "cv",
    "computer vision",
    "image recognition",
    "image classification",
    "object detection",
  ],
  "data-science": [
    "data science",
    "data analytics",
    "data analysis",
    "analytics",
  ],
  "web-mobile": [
    "web",
    "web app",
    "web application",
    "web development",
    "mobile",
    "mobile app",
    "full stack",
    "fullstack",
    "frontend",
    "front end",
    "backend",
    "back end",
  ],
  "software-engineering": ["software engineering", "software development"],
  cybersecurity: ["cybersecurity", "cyber security", "security"],
  "systems-networking": ["networking", "computer networks", "operating systems"],
  "cloud-devops": ["cloud", "devops", "cloud computing"],
  "databases-data-engineering": [
    "database",
    "databases",
    "data engineering",
  ],
  "human-computer-interaction": [
    "hci",
    "human computer interaction",
    "ux",
    "user experience",
  ],
  "robotics-control": [
    "robotics",
    "robot",
    "robots",
    "control systems",
    "autonomous systems",
  ],
  "embedded-iot": [
    "embedded",
    "embedded systems",
    "iot",
    "internet of things",
  ],
  "signal-image-processing": [
    "signal processing",
    "image processing",
    "audio processing",
  ],
  "vlsi-hardware": ["vlsi", "chip design", "hardware design"],
  "wireless-communications": [
    "wireless",
    "wireless communications",
    "5g",
    "communication systems",
  ],
  "power-energy": [
    "power systems",
    "power electronics",
    "energy systems",
    "renewable energy",
  ],
  "mechanical-cad": ["cad", "mechanical design", "3d modeling", "3d modelling"],
  "civil-infrastructure": [
    "civil engineering",
    "infrastructure",
    "construction",
    "structural engineering",
  ],
  "environmental-climate": [
    "environmental",
    "environment",
    "climate",
    "climate change",
    "sustainability",
  ],
  "remote-sensing-gis": ["gis", "remote sensing", "mapping", "satellite"],
  "health-bioinformatics": [
    "healthcare",
    "health care",
    "health",
    "medical",
    "bioinformatics",
    "genomics",
    "clinical",
    "biology",
  ],
  "medical-imaging": [
    "medical imaging",
    "radiology",
    "x-ray",
    "xray",
    "mri",
    "ct scan",
  ],
  "biomedical-engineering": [
    "biomedical",
    "medical devices",
    "prosthetics",
    "wearable health",
  ],
  "scientific-computing": [
    "scientific computing",
    "simulation",
    "computational science",
  ],
  "mathematics-optimization": [
    "optimization",
    "optimisation",
    "mathematics",
    "mathematical",
    "probability",
  ],
  "blockchain-decentralized": [
    "blockchain",
    "web3",
    "smart contracts",
    "cryptocurrency",
  ],
  "quantum-computing": ["quantum", "quantum computing"],
};

const SKILL_ALIASES: Record<string, string[]> = {
  python: ["python"],
  javascript: ["javascript"],
  typescript: ["typescript"],
  c: ["c language", "c programming"],
  cpp: ["c++", "cpp"],
  csharp: ["c#", "csharp", "c sharp"],
  java: ["java"],
  go: ["golang", "go language"],
  rust: ["rust"],
  "r-lang": ["r language", "r programming"],
  matlab: ["matlab"],
  sql: ["sql"],
  bash: ["bash", "shell scripting"],
  react: ["react", "react.js", "reactjs"],
  nextjs: ["next.js", "nextjs"],
  nodejs: ["node.js", "nodejs", "node"],
  fastapi: ["fastapi"],
  django: ["django"],
  flutter: ["flutter"],
  "react-native": ["react native"],
  pytorch: ["pytorch", "torch"],
  tensorflow: ["tensorflow"],
  jax: ["jax"],
  "scikit-learn": ["scikit-learn", "scikit learn", "sklearn"],
  "hugging-face-transformers": [
    "hugging face transformers",
    "huggingface transformers",
    "transformers",
  ],
  opencv: ["opencv"],
  mlflow: ["mlflow"],
  pandas: ["pandas"],
  numpy: ["numpy"],
  scipy: ["scipy"],
  "apache-spark": ["apache spark", "spark"],
  "apache-airflow": ["apache airflow", "airflow"],
  dbt: ["dbt"],
  jupyter: ["jupyter"],
  postgresql: ["postgresql", "postgres"],
  mongodb: ["mongodb", "mongo"],
  redis: ["redis"],
  docker: ["docker"],
  kubernetes: ["kubernetes", "k8s"],
  linux: ["linux"],
  git: ["git"],
  aws: ["aws", "amazon web services"],
  gcp: ["gcp", "google cloud"],
  azure: ["azure"],
  terraform: ["terraform"],
  arduino: ["arduino"],
  "raspberry-pi": ["raspberry pi", "raspberrypi"],
  verilog: ["verilog"],
  systemverilog: ["systemverilog", "system verilog"],
  fpga: ["fpga"],
  ros: ["ros", "robot operating system"],
  solidworks: ["solidworks"],
  autocad: ["autocad"],
  ansys: ["ansys"],
  simulink: ["simulink"],
  latex: ["latex"],
  qiskit: ["qiskit"],
  solidity: ["solidity"],
  qgis: ["qgis"],
};

const DIFFICULTY_ALIASES: Record<DifficultyLevel, string[]> = {
  beginner: [
    "beginner",
    "beginner friendly",
    "beginner-friendly",
    "easy",
    "entry level",
    "entry-level",
    "starter",
    "starting out",
    "new to",
  ],
  intermediate: [
    "intermediate",
    "medium",
    "moderate",
    "some experience",
    "comfortable",
  ],
  advanced: ["advanced", "hard", "challenging", "ambitious", "expert"],
};

const DURATION_ALIASES: Record<DurationBucket, string[]> = {
  up_to_1_month: [
    "1 month",
    "one month",
    "a month",
    "few weeks",
    "2 weeks",
    "two weeks",
    "3 weeks",
    "three weeks",
    "short project",
    "quick project",
    "under a month",
    "less than a month",
  ],
  "1_to_3_months": [
    "2 months",
    "two months",
    "3 months",
    "three months",
    "1-3 months",
    "one to three months",
    "2-3 months",
    "semester",
    "this semester",
    "term project",
  ],
  "3_plus_months": [
    "over 3 months",
    "more than 3 months",
    "3+ months",
    "4 months",
    "four months",
    "5 months",
    "6 months",
    "six months",
    "semester long",
    "year long",
    "long term",
    "long-term",
    "final year",
  ],
};

const SPECIALIZED_HARDWARE_ALIASES = [
  "robot",
  "robotics",
  "arduino",
  "raspberry pi",
  "sensor",
  "sensors",
  "fpga",
  "microcontroller",
  "drone",
  "lab equipment",
  "oscilloscope",
];

const SOFTWARE_ONLY_ALIASES = [
  "software only",
  "software-only",
  "no hardware",
  "without hardware",
  "no special hardware",
  "laptop only",
  "laptop-only",
  "just a laptop",
  "only a laptop",
  "no gpu",
  "without gpu",
  "no equipment",
];

const STOP_WORDS = new Set([
  "i",
  "im",
  "i'm",
  "a",
  "an",
  "the",
  "am",
  "is",
  "are",
  "be",
  "been",
  "being",
  "student",
  "studying",
  "study",
  "know",
  "knows",
  "knowing",
  "want",
  "wants",
  "wanted",
  "need",
  "needs",
  "needed",
  "would",
  "like",
  "looking",
  "for",
  "to",
  "in",
  "on",
  "of",
  "and",
  "or",
  "with",
  "without",
  "related",
  "about",
  "into",
  "my",
  "me",
  "that",
  "this",
  "some",
  "something",
  "project",
  "projects",
  "idea",
  "ideas",
  "good",
  "great",
  "best",
  "help",
  "build",
  "make",
  "create",
  "work",
  "working",
  "use",
  "using",
  "based",
  "interested",
  "interest",
  "can",
  "could",
  "should",
  "please",
  "find",
  "show",
  "give",
  "also",
  "very",
  "more",
  "most",
  "any",
  "all",
  "one",
  "two",
  "level",
  "experience",
  "skills",
  "skill",
]);

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function containsPhrase(haystack: string, phrase: string): boolean {
  const normalized = phrase.trim().toLowerCase();
  if (!normalized) {
    return false;
  }
  const startsAlnum = /^[a-z0-9]/.test(normalized);
  const endsAlnum = /[a-z0-9]$/.test(normalized);
  const prefix = startsAlnum ? "(?<![a-z0-9])" : "";
  const suffix = endsAlnum ? "(?![a-z0-9])" : "";
  const pattern = new RegExp(`${prefix}${escapeRegExp(normalized)}${suffix}`);
  return pattern.test(haystack);
}

function matchDifficulty(lowerText: string): DifficultyLevel | null {
  const order: DifficultyLevel[] = ["advanced", "intermediate", "beginner"];
  for (const level of order) {
    if (DIFFICULTY_ALIASES[level].some((alias) => containsPhrase(lowerText, alias))) {
      return level;
    }
  }
  return null;
}

function matchDuration(lowerText: string): DurationBucket | null {
  const order: DurationBucket[] = [
    "3_plus_months",
    "1_to_3_months",
    "up_to_1_month",
  ];
  for (const bucket of order) {
    if (DURATION_ALIASES[bucket].some((alias) => containsPhrase(lowerText, alias))) {
      return bucket;
    }
  }
  return null;
}

function matchHardware(lowerText: string): HardwareLevel | null {
  if (SOFTWARE_ONLY_ALIASES.some((alias) => containsPhrase(lowerText, alias))) {
    return "none";
  }
  if (containsPhrase(lowerText, "gpu")) {
    return "gpu";
  }
  if (
    SPECIALIZED_HARDWARE_ALIASES.some((alias) =>
      containsPhrase(lowerText, alias),
    )
  ) {
    return "specialized";
  }
  if (
    containsPhrase(lowerText, "laptop") ||
    containsPhrase(lowerText, "pc") ||
    containsPhrase(lowerText, "desktop")
  ) {
    return "basic";
  }
  return null;
}

function tokensOf(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9+#]+/g, " ")
    .split(/\s+/)
    .map((token) => token.replace(/^[+#]+|[+#]+$/g, ""))
    .filter(Boolean);
}

/**
 * Parses a free-text sentence into searchable fields. It only maps to
 * taxonomy entries that actually exist, so parsed chips are always valid.
 */
export function parseNaturalLanguageSearch(
  text: string,
  taxonomy: TaxonomyResponse | null,
): ParsedSearchIntent {
  const lower = text.toLowerCase();
  const branchAliases = Object.entries(BRANCH_ALIASES);
  const domainAliases = Object.entries(DOMAIN_ALIASES);
  const skillAliases = Object.entries(SKILL_ALIASES);

  let branchId: string | null = null;
  if (taxonomy) {
    for (const [slug, aliases] of branchAliases) {
      if (!aliases.some((alias) => containsPhrase(lower, alias))) {
        continue;
      }
      const branch = taxonomy.branches.find((item) => item.slug === slug);
      if (branch) {
        branchId = branch.id;
        break;
      }
    }
  }

  const domainIds: string[] = [];
  const matchedDomainNames: string[] = [];
  if (taxonomy) {
    for (const [slug, aliases] of domainAliases) {
      const matchedAlias = aliases.find((alias) =>
        containsPhrase(lower, alias),
      );
      if (!matchedAlias) {
        continue;
      }
      const domain = taxonomy.domains.find((item) => item.slug === slug);
      if (domain && !domainIds.includes(domain.id)) {
        domainIds.push(domain.id);
        // Expand short acronyms ("ai", "ml", "nlp") so keyword search also
        // sees the full topic name; long phrases are already in the sentence.
        if (matchedAlias.length <= 4 && !matchedAlias.includes(" ")) {
          matchedDomainNames.push(domain.name);
        }
      }
    }
  }

  const skillIds: string[] = [];
  if (taxonomy) {
    const matchedSlugs: string[] = [];
    for (const [slug, aliases] of skillAliases) {
      if (!aliases.some((alias) => containsPhrase(lower, alias))) {
        continue;
      }
      const skill = taxonomy.skills.find((item) => item.slug === slug);
      if (skill) {
        matchedSlugs.push(slug);
        if (!skillIds.includes(skill.id)) {
          skillIds.push(skill.id);
        }
      }
    }
    // "React Native" already covers React; avoid adding a noisy extra chip.
    if (matchedSlugs.includes("react-native") && matchedSlugs.includes("react")) {
      const skill = taxonomy.skills.find((item) => item.slug === "react");
      if (skill) {
        const index = skillIds.indexOf(skill.id);
        if (index >= 0) {
          skillIds.splice(index, 1);
        }
      }
    }
  }

  const difficulty = matchDifficulty(lower);
  const duration = matchDuration(lower);
  const hardware = matchHardware(lower);

  const wordsToDrop = new Set<string>();
  for (const aliases of Object.values(BRANCH_ALIASES)) {
    for (const alias of aliases) {
      for (const token of tokensOf(alias)) {
        wordsToDrop.add(token);
      }
    }
  }
  if (difficulty) {
    for (const alias of DIFFICULTY_ALIASES[difficulty]) {
      for (const token of tokensOf(alias)) {
        wordsToDrop.add(token);
      }
    }
  }
  if (duration) {
    for (const alias of DURATION_ALIASES[duration]) {
      for (const token of tokensOf(alias)) {
        wordsToDrop.add(token);
      }
    }
  }
  if (hardware) {
    for (const alias of [
      ...SOFTWARE_ONLY_ALIASES,
      ...SPECIALIZED_HARDWARE_ALIASES,
      "gpu",
      "laptop",
      "desktop",
      "pc",
    ]) {
      for (const token of tokensOf(alias)) {
        wordsToDrop.add(token);
      }
    }
  }
  for (const alias of ["student", "only", "software", "hardware", "special"]) {
    wordsToDrop.add(alias);
  }

  const queryTokens: string[] = [];
  const seen = new Set<string>();
  const pushToken = (value: string) => {
    const key = value.toLowerCase();
    if (!key || seen.has(key)) {
      return;
    }
    seen.add(key);
    queryTokens.push(value);
  };

  for (const token of tokensOf(text)) {
    if (STOP_WORDS.has(token) || wordsToDrop.has(token)) {
      continue;
    }
    pushToken(token);
  }
  for (const name of matchedDomainNames) {
    for (const token of tokensOf(name)) {
      pushToken(token);
    }
  }

  let query = queryTokens.join(" ").trim();
  if (!query) {
    query = text.trim().replace(/\s+/g, " ");
  }
  if (query.length > 300) {
    query = query.slice(0, 300).trim();
  }

  return {
    query,
    branchId,
    skillIds,
    domainIds,
    difficulty,
    duration,
    hardware,
  };
}
