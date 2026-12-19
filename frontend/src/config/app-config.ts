import packageJson from "../../package.json";

const currentYear = new Date().getFullYear();

export const APP_CONFIG = {
  name: "MOSAIC+",
  tagline: "Clinical Trial Integrity & Compliance Auditing Console",
  url: "http://localhost:3000",
  repository: "",
  version: packageJson.version,
  copyright: `© ${currentYear}, MOSAIC+.`,
  meta: {
    title: "MOSAIC+ — Clinical Trial Integrity & Compliance Auditing Console",
    description:
      "MOSAIC+ audits clinical trial integrity signals, human review decisions, sponsor credibility, and institutional memory.",
  },
};
