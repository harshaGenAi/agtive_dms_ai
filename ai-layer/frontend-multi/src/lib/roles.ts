/** Each portal gets its own colour, so side-by-side panels are told apart at a glance. */
const BY_ORG: Record<string, string> = {
  PARTNER: "#3F51B5",
  DEALER: "#9A5B00",
  SUB_DEALER: "#0F7C78",
  RETAILER: "#B02A6B",
  FARMER: "#4F7A12",
  INFLUENCER: "#7B3FC4",
  FPO: "#0B6A94",
  PLATFORM: "#C2410C", // Super Admin and other platform-level users
};
const FALLBACK = "#55636B";

export function accentFor(orgType: string, role: string): string {
  const byOrg = BY_ORG[orgType.toUpperCase()];
  if (byOrg) return byOrg;
  const r = role.toLowerCase();
  if (r.includes("sub-dealer") || r.includes("sub_dealer")) return BY_ORG.SUB_DEALER;
  const hit = Object.keys(BY_ORG).find((k) => r.includes(k.toLowerCase()));
  return hit ? BY_ORG[hit] : FALLBACK;
}

export function initials(name: string): string {
  const words = name.trim().split(/[\s@._+-]+/).filter(Boolean);
  if (words.length === 0) return "?";
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}
