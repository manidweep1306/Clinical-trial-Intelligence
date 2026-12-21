import packageJson from "../../package.json";

const currentYear = new Date().getFullYear();

export const APP_CONFIG = {
  name: "TrialGuard",
  tagline: "Clinical Trial Integrity Console",
  url: "http://localhost:3000",
  repository: "",
  version: packageJson.version,
  copyright: `© ${currentYear}, TrialGuard.`,
  meta: {
    title: "TrialGuard — Clinical Trial Integrity Console",
    description:
      "TrialGuard audits clinical trial integrity signals, human review decisions, sponsor credibility, and institutional memory.",
  },
};
